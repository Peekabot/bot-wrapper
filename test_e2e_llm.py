from test_runner import test, run_all
import bot_wrapper as bw


def _ollama_up() -> bool:
    return bw.ollama_chat("llama3.2:3b", "say 'ok'", timeout=3.0) is not None


@test("llm.optional_skip_if_down")
def _():
    if not _ollama_up():
        print("      (skipped: ollama not reachable)")
        return
    # If we get here, run the real check
    out = bw.run_bot(["rag", "how do ETag headers help"])
    assert out and "ETag" in out, f"llm path failed: {out[:200]}"


@test("llm.graceful_degradation")
def _():
    # Simulate Ollama down
    orig = bw.ollama_chat
    bw.ollama_chat = lambda *a, **k: None
    try:
        out = bw.run_bot(["rag", "how do ETag headers help"])
        assert out and len(out) > 10, f"fallback empty: {out!r}"
    finally:
        bw.ollama_chat = orig


if __name__ == "__main__":
    exit(run_all("llm."))
