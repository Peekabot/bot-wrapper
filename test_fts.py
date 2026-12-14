import tempfile, os
from test_runner import test, run_all
import bot_wrapper as bw

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name
_store = bw.DomainSQLiteStore(_tmp)
_store.add_chunk("network", "a", "ETag headers prevent re-download")
_store.add_chunk("network", "b", "TCP handshake latency budget")
_store.add_chunk("network", "c", "DNS resolution cache TTL")


@test("fts.bm25_ranks_relevant_first")
def _():
    hits = _store.search_domain("network", "etag cache", limit=3)
    assert hits, "no hits returned"
    assert "ETag" in hits[0].text or "cache" in hits[0].text, \
        f"top hit unrelated: {hits[0].text}"


@test("fts.sanitizer_handles_operators")
def _():
    # FTS5 special chars must not raise
    for q in ['AND OR NOT', 'foo"bar', '*', '()', 'NEAR/3(x y)', 'a OR b']:
        _store.search_domain("network", q, limit=2)


@test("fts.empty_query_falls_back")
def _():
    hits = _store.search_domain("network", "", limit=2)
    assert len(hits) > 0, "empty query should return recent rows"


@test("fts.no_match_falls_back_to_rows")
def _():
    hits = _store.search_domain("network", "zzzznotpresent", limit=2)
    assert len(hits) > 0, "no-match should fall back per current impl"


if __name__ == "__main__":
    code = run_all("fts.")
    try:
        os.unlink(_tmp)
    except OSError:
        pass
    exit(code)
