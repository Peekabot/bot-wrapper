from test_runner import test, run_all
import bot_wrapper as bw


@test("router.etag_query_routes_to_network")
def _():
    top = bw.route_query("http etag cache header", top_k=1)
    assert top[0][0] == "network", f"got {top}"


@test("router.sqlite_query_routes_to_systems")
def _():
    top = bw.route_query("sqlite fts5 disk mmap", top_k=1)
    assert top[0][0] == "systems", f"got {top}"


@test("router.deterministic")
def _():
    a = bw.route_query("cve sandbox exploit", top_k=2)
    b = bw.route_query("cve sandbox exploit", top_k=2)
    assert a == b, f"unstable: {a} vs {b}"


@test("router.empty_query_returns_something")
def _():
    top = bw.route_query("", top_k=2)
    assert len(top) == 2, f"got {top}"
    # All domains have baseline 0.25, so tie-break must be stable
    assert top == bw.route_query("", top_k=2)


if __name__ == "__main__":
    exit(run_all("router."))
