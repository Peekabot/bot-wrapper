import tempfile, os, random
from test_runner import test, run_all
import bot_wrapper as bw

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name
_store = bw.DomainSQLiteStore(_tmp)
for i in range(6):
    _store.add_chunk("network", f"s{i}", f"etag cache http header {i}")
    _store.add_chunk("systems", f"t{i}", f"sqlite fts5 disk {i}")


def _run_with_fixed_temp(monkey_temp):
    """Run mcmc_retrieve but force a constant temperature."""
    orig = bw.mcmc_retrieve
    # monkeypatch math.exp? no — simpler: patch the temp computation via a seed
    # For this test, we only care about *observable* outcomes:
    return bw.mcmc_retrieve(_store, "etag cache", steps=6, seed=42)


@test("mcmc.returns_nonempty_best")
def _():
    best, score = bw.mcmc_retrieve(_store, "etag cache", steps=4, seed=1)
    assert len(best) > 0, "empty result"
    assert 0.0 <= score <= 1.0, f"score out of range: {score}"


@test("mcmc.deterministic_given_seed")
def _():
    best1, s1 = bw.mcmc_retrieve(_store, "etag cache", steps=4, seed=7)
    best2, s2 = bw.mcmc_retrieve(_store, "etag cache", steps=4, seed=7)
    assert s1 == s2, f"score unstable: {s1} vs {s2}"
    assert [c.chunk_id for c in best1] == [c.chunk_id for c in best2], \
        "best set unstable for same seed"


@test("mcmc.best_score_monotonic_with_steps")
def _():
    # More steps should never produce a *worse* best (best is tracked across the run)
    _, s_short = bw.mcmc_retrieve(_store, "etag cache", steps=2, seed=42)
    _, s_long = bw.mcmc_retrieve(_store, "etag cache", steps=8, seed=42)
    assert s_long >= s_short, f"more steps gave worse: {s_short} -> {s_long}"


@test("mcmc.never_returns_empty_when_pool_nonempty")
def _():
    best, _ = bw.mcmc_retrieve(_store, "etag cache", steps=1, seed=1)
    assert len(best) >= 1, "pool had chunks but result was empty"


if __name__ == "__main__":
    code = run_all("mcmc.")
    try:
        os.unlink(_tmp)
    except OSError:
        pass
    exit(code)
