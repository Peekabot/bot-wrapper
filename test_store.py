import sqlite3, tempfile, os
from test_runner import test, run_all
import bot_wrapper as bw

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name


@test("store.partition_isolation")
def _():
    store = bw.DomainSQLiteStore(_tmp)
    store.add_chunk("network", "src_a", "http etag cache")
    store.add_chunk("systems", "src_b", "sqlite fts5 disk")
    n_rows = store.conn.execute(
        "SELECT COUNT(*) FROM chunks_network;").fetchone()[0]
    s_rows = store.conn.execute(
        "SELECT COUNT(*) FROM chunks_systems;").fetchone()[0]
    assert n_rows == 1, f"network has {n_rows} rows, expected 1"
    assert s_rows == 1, f"systems has {s_rows} rows, expected 1"


@test("store.reject_unknown_domain")
def _():
    store = bw.DomainSQLiteStore(_tmp)
    try:
        store.add_chunk("not_a_domain", "x", "y")
        raise AssertionError("should have raised ValueError")
    except ValueError:
        pass


@test("store.stats_matches_writes")
def _():
    store = bw.DomainSQLiteStore(_tmp)
    before = store.stats()
    store.add_chunk("notes", "scratch", "todo item")
    after = store.stats()
    assert after["notes"] == before["notes"] + 1


if __name__ == "__main__":
    code = run_all("store.")
    try:
        os.unlink(_tmp)
    except OSError:
        pass
    exit(code)
