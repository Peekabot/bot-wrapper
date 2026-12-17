"""
bot_wrapper.py — Pythonista on-demand dispatcher for MC-RAG over SQLite/FTS5.

Trigger via:
  - pythonista3://.../bot_wrapper.py?argv=rag&argv=How%20do%20ETag%20headers%20help
  - Apple Shortcuts -> Run Pythonista Script (with sys.argv payload)
  - Console:  import bot_wrapper; bot_wrapper.run_bot(["rag", "your query"])
"""

from __future__ import annotations
import json
import math
import os
import random
import re
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass

# --- Configuration (tune per device) ---
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
RAG_DB_PATH = "mc_rag_domains.db"          # persistent, not :memory:
STATE_DB_PATH = "bot_state.db"
OLLAMA_SCORE_EVERY = 3                     # only hit LLM every N steps
DEFAULT_MODEL = "llama3.2:3b"

# --- RAG Store (unchanged semantics, but bounded cache) ---
@dataclass
class Chunk:
    chunk_id: int
    domain: str
    source: str
    text: str

class DomainSQLiteStore:
    DOMAINS = ("network", "security", "systems", "notes")

    def __init__(self, db_path: str | None = None):
        self.db_path = db_path or RAG_DB_PATH  # resolve at call time so bw.RAG_DB_PATH can be patched
        self.conn = sqlite3.connect(self.db_path)
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA cache_size=-4000;")  # ~4 MB page cache
        self._init_partitions()

    def _init_partitions(self):
        with self.conn:
            for dom in self.DOMAINS:
                self.conn.execute(
                    f"""CREATE TABLE IF NOT EXISTS chunks_{dom} (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        source TEXT NOT NULL,
                        text TEXT NOT NULL);"""
                )
                self.conn.execute(
                    f"""CREATE VIRTUAL TABLE IF NOT EXISTS fts_{dom}
                        USING fts5(text, content='chunks_{dom}', content_rowid='id');"""
                )
                self.conn.execute(
                    f"""CREATE TRIGGER IF NOT EXISTS trg_{dom}_ai
                        AFTER INSERT ON chunks_{dom} BEGIN
                        INSERT INTO fts_{dom}(rowid, text) VALUES (new.id, new.text);
                    END;"""
                )

    def add_chunk(self, domain: str, source: str, text: str):
        if domain not in self.DOMAINS:
            raise ValueError(f"Unknown domain: {domain}")
        with self.conn:
            self.conn.execute(
                f"INSERT INTO chunks_{domain} (source, text) VALUES (?, ?);",
                (source, text.strip()),
            )

    @staticmethod
    def _sanitize(query: str) -> str:
        """Turn a plain-English question into a safe FTS5 OR query.

        Drops question/filler words, then keeps at most 8 content words. Each
        word is widened to its other forms and synonyms (deep -> depth,
        square foot -> sq ft). Every term is wrapped in quotes, so FTS5
        operators or punctuation in the query can never change the syntax.
        """
        terms = expand_query(query)
        return " OR ".join(f'"{t}"' for t in terms)

    def search_domain(self, domain: str, query: str, limit: int = 8) -> list[Chunk]:
        fts_q = self._sanitize(query)
        if not fts_q:
            rows = self.conn.execute(
                f"SELECT id, source, text FROM chunks_{domain} ORDER BY id DESC LIMIT ?;",
                (limit,),
            ).fetchall()
            return [Chunk(r[0], domain, r[1], r[2]) for r in rows]
        rows = self.conn.execute(
            f"""SELECT c.id, c.source, c.text
                FROM fts_{domain} f JOIN chunks_{domain} c ON c.id = f.rowid
                WHERE fts_{domain} MATCH ? ORDER BY bm25(fts_{domain}) LIMIT ?;""",
            (fts_q, limit),
        ).fetchall()
        if not rows:
            rows = self.conn.execute(
                f"SELECT id, source, text FROM chunks_{domain} LIMIT ?;", (limit,)
            ).fetchall()
        return [Chunk(r[0], domain, r[1], r[2]) for r in rows]

    def search_scored(self, domain: str, query: str, limit: int = 10) -> list[tuple[float, str, str, str]]:
        """Raw FTS5 bm25 hits in one domain: (score, domain, source, snippet).

        Unlike search_domain, this never falls back to unrelated rows: no match
        means an empty list. Hostile characters are stripped by _sanitize.
        """
        if domain not in self.DOMAINS:
            raise ValueError(f"Unknown domain: {domain}")
        fts_q = self._sanitize(query)
        if not fts_q:
            return []
        try:
            rows = self.conn.execute(
                f"""SELECT bm25(fts_{domain}), c.source,
                           snippet(fts_{domain}, 0, '[', ']', '...', 16)
                    FROM fts_{domain} f JOIN chunks_{domain} c ON c.id = f.rowid
                    WHERE fts_{domain} MATCH ? ORDER BY bm25(fts_{domain}) LIMIT ?;""",
                (fts_q, limit),
            ).fetchall()
        except sqlite3.OperationalError:
            # Older SQLite without snippet(): fall back to the start of the text
            rows = self.conn.execute(
                f"""SELECT bm25(fts_{domain}), c.source, substr(c.text, 1, 120)
                    FROM fts_{domain} f JOIN chunks_{domain} c ON c.id = f.rowid
                    WHERE fts_{domain} MATCH ? ORDER BY bm25(fts_{domain}) LIMIT ?;""",
                (fts_q, limit),
            ).fetchall()
        return [(float(r[0]), domain, r[1], " ".join(r[2].split())) for r in rows]

    def stats(self) -> dict:
        out = {}
        for dom in self.DOMAINS:
            n = self.conn.execute(f"SELECT COUNT(*) FROM chunks_{dom};").fetchone()[0]
            out[dom] = n
        return out


# --- Plain-English query cleanup (used by search and rag) ---
# Question and filler words. They appear in almost every note, so matching
# them only adds noise ("a" once ranked the cassette note above the permit).
STOPWORDS = frozenset("""
    a an the this that these those there
    i me my mine we our us you your it its
    is are was were be been am do does did done
    have has had can could should would will shall may might must need needs
    how what whats which who whom whose why when where
    of in on at to for from by with about into onto per as
    and or but if then than so not no
    go goes going get got much many any some please tell
""".split())

# Word forms that mean the same thing. Any word in a group also searches
# for the other words in that group.
WORD_FORMS = (
    ("deep", "deeper", "deepest", "depth", "depths"),
    ("heavy", "heavier", "heaviest", "weight", "weights", "weigh", "weighs"),
    ("cost", "costs", "costing", "costed"),
    ("permit", "permits", "permitted", "permitting"),
    ("footing", "footings"),
    ("foundation", "foundations"),
    ("structure", "structures"),
    ("addition", "additions"),
)

# Synonyms: a word on the left also searches for the words on the right.
# Keep this short and add your own lines as you find misses.
SYNONYMS = {
    "price": ("cost",),
    "prices": ("cost",),
    "pricing": ("cost",),
    "shed": ("accessory", "structure"),
    "sheds": ("accessory", "structure"),
    "garage": ("accessory", "structure"),
    "garages": ("accessory", "structure"),
    "footing": ("foundation",),
    "footings": ("foundation",),
    "foundation": ("footing",),
    "foundations": ("footing",),
}

MAX_QUERY_TERMS = 8  # content words kept, counted AFTER stopwords are dropped

_FORMS = {}
for _group in WORD_FORMS:
    for _w in _group:
        _FORMS.setdefault(_w, set()).update(_group)


def _tokens(query: str) -> list[str]:
    # Drop apostrophes first so "what's" stays one word ("whats").
    q = query.lower().replace("'", "").replace("\u2019", "")
    return re.findall(r"[a-z0-9_]+", q)


def query_terms(query: str) -> list[str]:
    """Content words of a question, in order, at most MAX_QUERY_TERMS.

    'square foot/feet' becomes 'sq ft'. If the question is nothing but
    filler words, the original words are kept so the search still runs.
    """
    toks = _tokens(query)
    merged = []
    i = 0
    while i < len(toks):
        if toks[i] == "square" and i + 1 < len(toks) and toks[i + 1] in ("foot", "feet", "footage"):
            merged.extend(("sq", "ft"))
            i += 2
            continue
        merged.append(toks[i])
        i += 1
    content = [t for t in merged if t not in STOPWORDS]
    if not content:
        content = merged  # all filler: fall back to the original words
    return content[:MAX_QUERY_TERMS]


def expand_query(query: str) -> list[str]:
    """query_terms plus their word forms and synonyms, no duplicates."""
    out = []
    for t in query_terms(query):
        for v in [t] + sorted(_FORMS.get(t, ())) + list(SYNONYMS.get(t, ())):
            for w in [v] + sorted(_FORMS.get(v, ())):
                if w not in out:
                    out.append(w)
    return out

# --- Router ---
DOMAIN_KEYWORDS = {
    "network": {"http", "etag", "cache", "tcp", "socket", "dns", "header", "status", "proxy", "latency"},
    "security": {"cve", "sandbox", "syscall", "auth", "token", "advisory", "exploit", "isolation", "audit"},
    "systems": {"sqlite", "mmap", "ram", "disk", "thread", "queue", "process", "kernel", "buffer", "storage",
                "frost", "depth", "footing", "permit", "sq", "ft", "cassette", "weight", "load", "pier", "foundation"},
    "notes": {"todo", "idea", "summary", "log", "draft", "note", "experiment", "session",
              "cost", "capital", "region", "carbon", "black", "bench", "mix", "cement", "adu", "addition", "shed"},
}

def route_query(query: str, top_k: int = 2) -> list[tuple[str, float]]:
    words = set(expand_query(query))  # same cleanup as search: deep counts as depth
    scored = []
    for dom, kw in DOMAIN_KEYWORDS.items():
        score = 0.25 + float(len(words & kw))
        scored.append((dom, score))
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:top_k]

# --- Ollama (with hard timeout, swallow errors) ---
def ollama_chat(model: str, prompt: str, timeout: float = 8.0) -> str | None:
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": {"temperature": 0.2},
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("message", {}).get("content", "").strip()
    except Exception:
        return None

def lexical_score(query: str, chunks: list[Chunk]) -> float:
    if not chunks:
        return 0.0
    q_terms = set(re.findall(r"[a-z0-9_]+", query.lower()))
    joined = "\n---\n".join(f"[{c.domain}:{c.source}] {c.text[:400]}" for c in chunks)
    corpus_terms = set(re.findall(r"[a-z0-9_]+", joined.lower()))
    coverage = len(q_terms & corpus_terms) / max(1, len(q_terms))
    diversity = len({(c.domain, c.source) for c in chunks}) / max(1, len(chunks))
    return round(0.75 * coverage + 0.25 * diversity, 4)

def score_evidence_set(query: str, chunks: list[Chunk], model: str, use_llm: bool) -> float:
    if not chunks:
        return 0.0
    if not use_llm:
        return lexical_score(query, chunks)
    joined = "\n---\n".join(f"[{c.domain}:{c.source}] {c.text[:400]}" for c in chunks)
    reply = ollama_chat(
        model,
        f"Rate 0.0-1.0 how completely these snippets answer the query. "
        f"Reply with ONLY a number.\n\nQuery: {query}\n\nSnippets:\n{joined}",
    )
    if reply:
        m = re.search(r"\b(0(?:\.\d+)?|1(?:\.0+)?)\b", reply)
        if m:
            return max(0.0, min(1.0, float(m.group(1))))
    return lexical_score(query, chunks)

# --- MCMC retrieval (LLM scoring gated to save cycles) ---
def mcmc_retrieve(
    store: DomainSQLiteStore,
    query: str,
    model: str = DEFAULT_MODEL,
    steps: int = 6,
    subset_size: int = 3,
    temp_start: float = 0.4,
    temp_end: float = 0.05,
    seed: int = 42,
) -> tuple[list[Chunk], float]:
    rng = random.Random(seed)
    routed = [d for d, _ in route_query(query, top_k=2)]

    pool, seen = [], set()
    q_tokens = query_terms(query)  # filler words would only pull in noise
    for dom in routed:
        for c in store.search_domain(dom, query, limit=8):
            k = (c.domain, c.chunk_id)
            if k not in seen:
                seen.add(k); pool.append(c)
    if not pool:
        return [], 0.0

    current = rng.sample(pool, min(subset_size, len(pool)))
    # Always score initial with LLM if possible
    current_score = score_evidence_set(query, current, model, use_llm=True)
    best, best_score = list(current), current_score

    for step in range(steps):
        frac = step / max(1, steps - 1)
        temp = max(1e-3, temp_start * ((temp_end / temp_start) ** frac))

        if step % 3 == 2 and q_tokens:
            sub = " ".join(rng.sample(q_tokens, min(2, len(q_tokens))))
            dom = rng.choice(routed)
            for c in store.search_domain(dom, sub, limit=4):
                k = (c.domain, c.chunk_id)
                if k not in seen:
                    seen.add(k); pool.append(c)

        candidate = list(current)
        if len(pool) > 1 and candidate:
            idx = rng.randrange(len(candidate))
            in_use = {(x.domain, x.chunk_id) for x in candidate}
            alts = [c for c in pool if (c.domain, c.chunk_id) not in in_use]
            if alts:
                candidate[idx] = rng.choice(alts)

        use_llm = (step % OLLAMA_SCORE_EVERY == 0) or (step == steps - 1)
        cand_score = score_evidence_set(query, candidate, model, use_llm=use_llm)
        delta = cand_score - current_score

        if delta >= 0 or rng.random() < math.exp(delta / temp):
            current, current_score = candidate, cand_score
            if current_score > best_score:
                best, best_score = list(current), current_score

    return best, best_score

def synthesize(query: str, evidence: list[Chunk], score: float, model: str) -> str:
    if not evidence:
        return "[no evidence retrieved]"
    ctx = "\n".join(f"[{c.domain}/{c.source}] {c.text}" for c in evidence)
    reply = ollama_chat(
        model,
        f"Answer concisely using ONLY the evidence.\n\n"
        f"Evidence (score={score}):\n{ctx}\n\nQuestion: {query}",
        timeout=20.0,
    )
    return reply or f"[Fallback | score={score}]\n{ctx}"

# --- Bot state log ---
def get_state_db() -> sqlite3.Connection:
    conn = sqlite3.connect(STATE_DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS bot_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL,
            command TEXT NOT NULL,
            target TEXT NOT NULL,
            status TEXT NOT NULL,
            detail TEXT NOT NULL);"""
    )
    return conn

def log_run(command: str, target: str, status: str, detail: str):
    conn = get_state_db()
    with conn:
        conn.execute(
            "INSERT INTO bot_runs (ts, command, target, status, detail) VALUES (?, ?, ?, ?, ?);",
            (time.time(), command, target, status, detail[:2000]),
        )
    conn.close()

# --- External search fallback (Wikipedia) ---
def wiki_search(query: str) -> str | None:
    url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query",
        "list": "search",
        "srsearch": query,
        "format": "json",
        "srlimit": 1,
    })
    req = urllib.request.Request(url, headers={"User-Agent": "bot-wrapper/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode())
        hits = data.get("query", {}).get("search", [])
        if hits:
            snippet = re.sub(r"<[^>]+>", "", hits[0]["snippet"])
            return snippet.strip()[:400]
    except Exception:
        pass
    return None

# --- Command handlers ---
def cmd_rag(query: str) -> str:
    if not query:
        return "Usage: rag <query>"
    store = DomainSQLiteStore()
    evidence, score = mcmc_retrieve(store, query)
    if not evidence:
        snippet = wiki_search(query)
        if snippet:
            store.add_chunk("notes", "wiki:" + query[:40], snippet)
            return f"[wiki fallback]\n{snippet}"
        return "[no evidence retrieved]"
    return synthesize(query, evidence, score, DEFAULT_MODEL)

def cmd_search(query: str, limit_per_domain: int = 10) -> str:
    """search <query> - raw bm25 score and snippet for every domain."""
    if not DomainSQLiteStore._sanitize(query):
        return "Usage: search <query>"
    store = DomainSQLiteStore()
    hits = []
    for dom in store.DOMAINS:  # every partition, not only the routed ones
        hits.extend(store.search_scored(dom, query, limit=limit_per_domain))
    routed = ", ".join(d for d, _ in route_query(query, top_k=2))
    header = f"search: {query}\nrouter would pick: {routed}"
    if not hits:
        return header + "\nno matches in any domain"
    hits.sort(key=lambda h: h[0])  # bm25: more negative = better, so ascending
    lines = [header]
    for score, dom, src, snip in hits:
        lines.append(f"{score:7.2f}  {dom}/{src}  {snip}")
    lines.append("legend: raw SQLite bm25 score; more negative = stronger match; [brackets] mark matched words")
    return "\n".join(lines)

def cmd_ingest(args: str) -> str:
    """ingest <domain> <source> <text...>"""
    parts = args.split(None, 2)
    if len(parts) < 3:
        return "Usage: ingest <domain> <source> <text>"
    dom, src, text = parts
    store = DomainSQLiteStore()
    store.add_chunk(dom, src, text)
    return f"stored in {dom}/{src} ({len(text)} chars)"

def cmd_stats(_: str = "") -> str:
    store = DomainSQLiteStore()
    return json.dumps(store.stats(), indent=2)

def cmd_history(_: str = "") -> str:
    conn = get_state_db()
    rows = conn.execute(
        "SELECT id, command, target, status, detail FROM bot_runs ORDER BY id DESC LIMIT 5;"
    ).fetchall()
    conn.close()
    if not rows:
        return "No runs yet."
    return "\n".join(f"#{r[0]} [{r[1]}] {r[2][:40]} -> {r[3]}: {r[4][:120]}" for r in rows)

def cmd_github(args: str) -> str:
    """github <owner/repo> [path] — pull package files and ingest deps"""
    parts = args.split()
    if not parts:
        return "Usage: github <owner/repo> [path]"
    owner_repo = parts[0]
    path = parts[1] if len(parts) > 1 else ""
    try:
        owner, repo = owner_repo.split("/", 1)
    except ValueError:
        return "Need owner/repo"
    candidates = [
        "requirements.txt", "package.json", "pyproject.toml",
        "Pipfile", "setup.py", "Cargo.toml", "go.mod"
    ]
    if path:
        candidates = [path]
    store = DomainSQLiteStore()
    ingested = []
    for fname in candidates:
        url = f"https://raw.githubusercontent.com/{owner}/{repo}/main/{fname}"
        try:
            with urllib.request.urlopen(url, timeout=10) as r:
                text = r.read().decode("utf-8", errors="ignore")
        except Exception:
            continue
        deps = []
        if fname == "package.json":
            try:
                data = json.loads(text)
                deps = list((data.get("dependencies") or {}).keys()) + list((data.get("devDependencies") or {}).keys())
            except Exception:
                deps = []
        elif fname in ("requirements.txt", "Pipfile"):
            deps = [line.split("==")[0].split(">=")[0].strip()
                    for line in text.splitlines()
                    if line.strip() and not line.startswith("#")]
        else:
            deps = [fname]
        chunk = f"{owner}/{repo} needs: {', '.join(deps[:30])}" if deps else text[:500]
        store.add_chunk("systems", f"gh:{owner}/{repo}:{fname}", chunk)
        ingested.append(fname)
    return f"ingested {ingested or 'nothing'} from {owner_repo}"

HANDLERS = {
    "rag": cmd_rag,
    "search": cmd_search,
    "ingest": cmd_ingest,
    "stats": cmd_stats,
    "history": cmd_history,
    "github": cmd_github,
}

def run_bot(args: list[str]) -> str:
    cmd = args[0] if args else "history"
    target = " ".join(args[1:]) if len(args) > 1 else ""
    handler = HANDLERS.get(cmd)
    if not handler:
        msg = f"Unknown '{cmd}'. Try: {', '.join(HANDLERS)}"
        log_run(cmd, target, "error", msg)
        return msg
    try:
        out = handler(target)
        log_run(cmd, target, "ok", out)
        return out
    except Exception as exc:
        err = f"{type(exc).__name__}: {exc}"
        log_run(cmd, target, "error", err)
        return err

if __name__ == "__main__":
    # Pythonista URL scheme passes ?argv=...&argv=...
    # Direct sys.argv works too.
    if len(sys.argv) > 1:
        print(run_bot(sys.argv[1:]))
    else:
        print(run_bot(["history"]))
