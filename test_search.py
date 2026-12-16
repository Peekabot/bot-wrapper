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
    assert n == 1, f"notes table damaged: {n} rows"


@test("search.no_match_message")
def _():
    out = bw.run_bot(["search", "zzzznotpresent"])
    assert "no matches in any domain" in out, f"expected no-match message, got: {out!r}"
    assert not _hit_lines(out), f"no-match should not list rows: {out!r}"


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
