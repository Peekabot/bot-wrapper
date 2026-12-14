from test_runner import test, run_all
import bot_wrapper as bw


@test("scorer.lexical_in_range")
def _():
    chunks = [bw.Chunk(1, "network", "a", "etag cache http")]
    s = bw.lexical_score("etag cache", chunks)
    assert 0.0 <= s <= 1.0, f"out of range: {s}"


@test("scorer.lexical_perfect_coverage")
def _():
    chunks = [bw.Chunk(1, "network", "a", "etag cache")]
    s = bw.lexical_score("etag cache", chunks)
    assert s > 0.7, f"perfect coverage scored {s}"


@test("scorer.lexical_zero_overlap_low")
def _():
    chunks = [bw.Chunk(1, "network", "a", "unrelated words here")]
    s = bw.lexical_score("etag cache", chunks)
    assert s < 0.3, f"zero overlap scored {s}"


@test("scorer.llm_failure_falls_back_to_lexical")
def _():
    # Force ollama_chat to return None
    orig = bw.ollama_chat
    bw.ollama_chat = lambda *a, **k: None
    try:
        chunks = [bw.Chunk(1, "network", "a", "etag cache http")]
        s = bw.score_evidence_set("etag cache", chunks, "any", use_llm=True)
        lex = bw.lexical_score("etag cache", chunks)
        assert s == lex, f"expected {lex}, got {s}"
    finally:
        bw.ollama_chat = orig


@test("scorer.use_llm_false_skips_ollama")
def _():
    called = {"n": 0}
    orig = bw.ollama_chat
    bw.ollama_chat = lambda *a, **k: (called.update(n=called["n"] + 1) or "0.5")
    try:
        chunks = [bw.Chunk(1, "network", "a", "etag cache")]
        bw.score_evidence_set("etag cache", chunks, "any", use_llm=False)
        assert called["n"] == 0, f"ollama called {called['n']} times"
    finally:
        bw.ollama_chat = orig


if __name__ == "__main__":
    exit(run_all("scorer."))
