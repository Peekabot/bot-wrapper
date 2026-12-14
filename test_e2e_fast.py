import tempfile, os, time
from test_runner import test, run_all
import bot_wrapper as bw

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name
_store = bw.DomainSQLiteStore(_tmp)
_store.add_chunk("network", "http_notes",
                 "ETag and If-Modified-Since avoid re-downloading HTTP payloads")
_store.add_chunk("systems", "sqlite_notes",
                 "SQLite FTS5 provides BM25 ranking on disk without a vector DB")
_store.add_chunk("security", "sandbox_notes",
                 "Isolating untrusted execution limits filesystem blast radius")

# Force lexical-only mode by making Ollama always fail
bw.ollama_chat = lambda *a, **k: None

# Point run_bot/cmd_rag/cmd_stats at the seeded store (and keep the state log out of cwd)
bw.RAG_DB_PATH = _tmp
bw.STATE_DB_PATH = _tmp + ".state"


@test("e2e.fast_path_completes_in_budget")
def _():
    t0 = time.time()
    out = bw.run_bot(["rag", "how do ETag headers help with caching"])
    elapsed = time.time() - t0
    assert elapsed < 5.0, f"took {elapsed:.2f}s, budget 5s"
    assert out and len(out) > 10, f"empty output: {out!r}"


@test("e2e.fast_path_returns_etag_chunk")
def _():
    out = bw.run_bot(["rag", "ETag caching http"])
    assert "ETag" in out or "etag" in out.lower(), \
        f"expected etag content, got: {out[:200]}"


@test("e2e.unknown_command_returns_error")
def _():
    out = bw.run_bot(["nonexistent_cmd", "foo"])
    assert "Unknown" in out, f"expected error message, got: {out[:200]}"


@test("e2e.stats_returns_valid_json")
def _():
    import json
    out = bw.run_bot(["stats"])
    parsed = json.loads(out)
    assert "network" in parsed, f"missing domain: {parsed}"


if __name__ == "__main__":
    code = run_all("e2e.")
    try:
        os.unlink(_tmp)
    except OSError:
        pass
    exit(code)
