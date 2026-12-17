import tempfile, os
from test_runner import test, run_all
import bot_wrapper as bw

# Temp DBs, same pattern as the other tests
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name
_store = bw.DomainSQLiteStore(_tmp)
_store.add_chunk("notes", "capital_costs",
                 "Capital Region NY build cost per sq ft: ADU $230-$420 per sq ft.")
_store.add_chunk("systems", "frost_depth",
                 "Albany NY frost depth is 48 inches for footings. NY exempts freestanding "
                 "accessory structures of 600 sq ft or less from frost-protected footings.")
_store.add_chunk("systems", "foundation_pylons",
                 "Foundation uses poured concrete Sonotube pylons with standoff post bases; "
                 "skirt slip gap 2-3 inches above frost-heave gravel with flashing.")
_store.add_chunk("network", "etag_notes",
                 "ETag headers let a cache answer with 304 when the payload is unchanged.")
_store.add_chunk("security", "sandbox_notes",
                 "A sandbox isolates untrusted code; audit every syscall it makes.")

# The rest of the seed_specs.sh chunks, so plain-question tests see the same 7 notes
_store.add_chunk("notes", "shed_benchmark",
                 "12x16 Mohawk Valley shed costs $6,599. A 12x16 6x6 post-and-beam shell is about "
                 "$1,985 raw materials (~$10 per sq ft) or $3,000-$4,500 dried in, roughly 4,000 lb total.")
_store.add_chunk("systems", "permit_threshold",
                 "Albany and Saratoga building permit threshold for detached accessory structures is 144 sq ft.")
_store.add_chunk("systems", "cassette_weight",
                 "Thin brick on mesh weighs about 8-10 lb per sq ft, so a 4x8 brick cassette is about "
                 "250-350 lb. Never lift bare cement board; use a rigid framed cassette (cement board on "
                 "stud frame). A raw brick pallet weighs 2,200-2,500 lb.")
_store.add_chunk("notes", "carbon_black_mix",
                 "Carbon-black cement supercapacitor bench mix: OPC plus 4-5% carbon black, 0.45 water-cement "
                 "ratio, 2x2, 4x4 and 6x6 inch plates 3/8 inch thick, 1M KCl electrolyte, coffee-filter "
                 "separator, 316 stainless mesh or graphite collectors, 1.0 V max per cell.")

bw.RAG_DB_PATH = _tmp
bw.STATE_DB_PATH = _tmp + ".state"
# search must never touch the network; make the wiki fallback explode if called
def _no_wiki(*a, **k):
    raise AssertionError("search called wiki_search")
bw.wiki_search = _no_wiki


def _hit_lines(out):
    return [ln for ln in out.splitlines()
            if ln.strip() and ln.lstrip()[0] in "-0123456789" and "/" in ln]


@test("search.frost_depth_beats_foundation_pylons")
def _():
    out = bw.run_bot(["search", "frost depth"])
    lines = _hit_lines(out)
    names = [ln.split()[1] for ln in lines]
    assert "systems/frost_depth" in names, f"frost_depth missing: {out}"
    assert "systems/foundation_pylons" in names, f"foundation_pylons missing: {out}"
    assert names.index("systems/frost_depth") < names.index("systems/foundation_pylons"), \
        f"wrong order: {names}"
    scores = [float(ln.split()[0]) for ln in lines]
    assert scores == sorted(scores), f"not sorted best (most negative) first: {scores}"
    assert "[frost]" in out, f"snippet should mark the match: {out}"


@test("search.covers_every_domain")
def _():
    # One word that lives only in network, one only in security: both must show up
    out = bw.run_bot(["search", "etag sandbox"])
    assert "network/etag_notes" in out, f"network not searched: {out}"
    assert "security/sandbox_notes" in out, f"security not searched: {out}"
    assert "router would pick:" in out, f"router line missing: {out}"
    assert "more negative" in out, f"legend missing: {out}"


@test("search.shows_hits_outside_routed_domains")
def _():
    # 'audit' routes to security, but the network chunk must still be searched
    _store.add_chunk("network", "audit_note", "audit log of http requests")
    out = bw.run_bot(["search", "audit"])
    assert "network/audit_note" in out and "security/sandbox_notes" in out, out


@test("search.empty_query_shows_usage")
def _():
    for args in (["search"], ["search", "   "], ["search", "?!*()"]):
        out = bw.run_bot(args)
        assert out.startswith("Usage: search"), f"{args} -> {out!r}"


@test("search.hostile_characters_do_not_crash")
def _():
    for q in ['frost" OR depth', "NEAR(frost depth)", "frost*", "(frost", "frost; DROP TABLE chunks_notes;--",
              "NOT frost", "^frost", "frost-depth"]:
        out = bw.run_bot(["search", q])
        assert "OperationalError" not in out and "Error" not in out, f"{q!r} -> {out!r}"
        assert out.startswith("search:"), f"{q!r} -> {out!r}"
    n = _store.conn.execute("SELECT COUNT(*) FROM chunks_notes;").fetchone()[0]
    assert n == 3, f"notes table damaged: {n} rows"


@test("search.no_match_message")
def _():
    out = bw.run_bot(["search", "zzzznotpresent"])
    assert "no matches in any domain" in out, f"expected no-match message, got: {out!r}"
    assert not _hit_lines(out), f"no-match should not list rows: {out!r}"


@test("search.plain_question_permit_shed_ranks_permit_first")
def _():
    out = bw.run_bot(["search", "do I need a permit for a small shed"])
    names = [ln.split()[1] for ln in _hit_lines(out)]
    assert names and names[0] == "systems/permit_threshold", f"permit not first: {out}"
    assert "systems/cassette_weight" not in names, f"filler word 'a' still matching: {out}"


@test("search.deep_matches_depth")
def _():
    out = bw.run_bot(["search", "how deep does the frost go"])
    lines = _hit_lines(out)
    assert lines and lines[0].split()[1] == "systems/frost_depth", f"frost_depth not first: {out}"
    assert "[depth]" in out, f"'deep' should match 'depth': {out}"
    out = bw.run_bot(["search", "how deep should my footings be in albany"])
    names = [ln.split()[1] for ln in _hit_lines(out)]
    assert names and names[0] == "systems/frost_depth", out
    assert "notes/shed_benchmark" not in names, f"filler word 'in' still matching: {out}"


@test("search.square_foot_synonym")
def _():
    out = bw.run_bot(["search", "addition price per square foot"])
    lines = _hit_lines(out)
    assert lines and lines[0].split()[1] == "notes/capital_costs", f"capital_costs not first: {out}"
    assert "[sq]" in out and "[ft]" in out, f"'square foot' should match 'sq ft': {out}"
    assert "[cost]" in out, f"'price' should match 'cost': {out}"


@test("search.all_stopword_query_does_not_crash")
def _():
    for q in ("what is the", "how do I", "what's it"):
        out = bw.run_bot(["search", q])
        assert out.startswith("search:"), f"{q!r} -> {out!r}"
        assert "Error" not in out, f"{q!r} -> {out!r}"
    assert bw.query_terms("what is the") == ["what", "is", "the"], bw.query_terms("what is the")


@test("search.stopwords_do_not_use_up_the_term_cap")
def _():
    # 9 filler words before the real one: the old [:8] cap would have dropped 'frost'
    q = "so how do I know what the is a frost"
    assert bw.query_terms(q) == ["know", "frost"], bw.query_terms(q)
    out = bw.run_bot(["search", q])
    assert "systems/frost_depth" in out, out
    many = "frost depth footing permit cost shed brick cassette carbon mix bench albany"
    assert len(bw.query_terms(many)) == 8, bw.query_terms(many)


@test("search.hostile_characters_still_safe_after_cleanup")
def _():
    for q in ['how "deep" OR (frost*)', "NEAR(deep footing)", "what's; DROP TABLE chunks_notes;--",
              "deep-frost", "^how deep", "NOT deep"]:
        out = bw.run_bot(["search", q])
        assert out.startswith("search:"), f"{q!r} -> {out!r}"
        assert "Error" not in out, f"{q!r} -> {out!r}"
    n = _store.conn.execute("SELECT COUNT(*) FROM chunks_notes;").fetchone()[0]
    assert n == 3, f"notes table damaged: {n} rows"
    for t in bw.expand_query('x" OR "y deep'):
        assert t.replace("_", "").isalnum(), f"unsafe term {t!r}"


@test("search.rag_finds_local_note_for_deep_footings_question")
def _():
    bw.ollama_chat = lambda *a, **k: None
    out = bw.run_bot(["rag", "how deep should my footings be in albany"])
    assert "wiki fallback" not in out and "frost_depth" in out, f"rag missed local note: {out!r}"


@test("search.rag_still_works")
def _():
    bw.ollama_chat = lambda *a, **k: None
    out = bw.run_bot(["rag", "frost depth"])
    assert "frost" in out.lower(), f"rag broke: {out!r}"


if __name__ == "__main__":
    code = run_all("search.")
    for p in (_tmp, _tmp + ".state", _tmp + "-wal", _tmp + "-shm",
              _tmp + ".state-wal", _tmp + ".state-shm"):
        try:
            os.unlink(p)
        except OSError:
            pass
    exit(code)
