"""The live brain and the production caller (item 1).

:mod:`tests.agent.self_improve.test_proposer` already pins that a model's answer
cannot dodge the rails. These pin the pieces this module adds:

* :func:`make_brain` renders the proposer's *real* brief into the completion and
  returns the model text untouched.
* :func:`openai_chat_completion` reads the text out of either response shape and
  passes ``reasoning_effort`` only when set (the Qwen4 knob).
* :func:`make_local_completion` resolves a ``custom`` ``chat_completions`` client
  — the transport every local server speaks.
* :func:`attempt_improvement` drives a live brain all the way to a verdict, and
  refuses a protected-path proposal before anything is applied.
"""

from __future__ import annotations

from agent.self_improve import (
    FitnessLedger,
    ProposalRequest,
    attempt_improvement,
    make_brain,
    make_local_completion,
    openai_chat_completion,
)
from agent.self_improve.policy import PROTECTED_PATHS

SAFE_DIFF = """diff --git a/agent/foo.py b/agent/foo.py
index 1111111..2222222 100644
--- a/agent/foo.py
+++ b/agent/foo.py
@@ -1,2 +1,1 @@
-import httpx
 import os
"""


def _response(
    diff=SAFE_DIFF,
    proof="pytest -q",
    summary="drop a dead import",
    touches="agent/foo.py",
    expect=0,
):
    lines = [
        f"SUMMARY: {summary}",
        f"TOUCHES: {touches}",
        f"PROOF: {proof}",
        f"EXPECT_EXIT: {expect}",
        "```diff",
        diff.rstrip("\n"),
        "```",
    ]
    return "\n".join(lines)


def _req():
    return ProposalRequest(problem="remove a dead import in foo", context="")


def _fake_client(content, sink):
    """A minimal client exposing chat.completions.create(**kwargs)."""

    class _Resp:
        choices = [type("C", (), {"message": type("M", (), {"content": content})()})()]

    class _Client:
        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    sink.append(kwargs)
                    return _Resp()

    return _Client()


# --- make_brain: renders the real brief, returns the completion verbatim ------


def test_make_brain_feeds_the_brief_and_returns_raw_text():
    seen = {}

    def complete(prompt):
        seen["prompt"] = prompt
        return _response()

    out = make_brain(complete)(_req())

    # The brain hands the proposer's own brief to the model...
    assert "Problem to solve:" in seen["prompt"]
    for p in PROTECTED_PATHS:
        assert p in seen["prompt"]
    assert "re-enabling a stripped guard" in seen["prompt"]
    # ...and returns the model text untouched for the proposer to parse.
    assert out == _response()


# --- the OpenAI-compatible adapter -------------------------------------------


def test_openai_adapter_reads_object_shape_and_passes_reasoning_effort():
    sink = []
    out = openai_chat_completion(
        _fake_client("hello", sink), "qwen4-35b-a3b", "hi", reasoning_effort="high"
    )
    assert out == "hello"
    assert sink[0]["model"] == "qwen4-35b-a3b"
    assert sink[0]["reasoning_effort"] == "high"
    assert sink[0]["messages"][-1] == {"role": "user", "content": "hi"}


def test_openai_adapter_omits_reasoning_effort_when_unset():
    sink = []
    openai_chat_completion(_fake_client("x", sink), "m", "hi")
    assert "reasoning_effort" not in sink[0]


def test_openai_adapter_reads_dict_message_shape():
    class _DictResp:
        choices = [{"message": {"content": "from dict"}}]

    class _Client:
        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    return _DictResp()

    assert openai_chat_completion(_Client(), "m", "hi") == "from dict"


def test_openai_adapter_returns_empty_on_unexpected_shape():
    class _Client:
        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    return object()

    assert openai_chat_completion(_Client(), "m", "hi") == ""


# --- make_local_completion: the Qwen4 hook -----------------------------------


def test_make_local_completion_resolves_a_chat_completions_client(monkeypatch):
    captured = {}
    sink = []

    def fake_resolve(provider, **kw):
        captured["provider"] = provider
        captured.update(kw)
        return _fake_client("ok", sink), "qwen4-35b-a3b"

    monkeypatch.setattr(
        "agent.auxiliary_client.resolve_provider_client", fake_resolve
    )

    complete = make_local_completion(
        "qwen4-35b-a3b", "http://localhost:11434/v1", reasoning_effort="high"
    )
    assert complete("prompt text") == "ok"
    assert captured["provider"] == "custom"
    assert captured["api_mode"] == "chat_completions"
    assert captured["explicit_base_url"] == "http://localhost:11434/v1"
    assert captured["model"] == "qwen4-35b-a3b"
    assert sink[0]["reasoning_effort"] == "high"


# --- attempt_improvement: a live brain driven to a verdict -------------------


def test_attempt_verifies_a_clean_fix_end_to_end():
    applied = []
    outcome = attempt_improvement(
        _req(),
        brain=make_brain(lambda prompt: _response(proof="pytest -q")),
        apply_patch=lambda d: applied.append(d) or "patched",
        execute=lambda cmd: (0, "ok") if cmd == "pytest -q" else (127, "?"),
    )
    assert outcome.outcome == "verified"
    assert outcome.verified is True
    assert len(applied) == 1  # implemented exactly once, before verify
    assert outcome.proposer != outcome.verifier  # independent identities


def test_attempt_refutes_when_the_proof_fails():
    outcome = attempt_improvement(
        _req(),
        brain=make_brain(lambda prompt: _response(proof="pytest -q")),
        apply_patch=lambda d: "patched",
        execute=lambda cmd: (1, "boom"),
    )
    assert outcome.outcome == "refuted"
    assert outcome.verified is False


def test_attempt_refuses_protected_path_before_applying():
    applied = []
    bad = SAFE_DIFF.replace("agent/foo.py", "tools/approval.py")
    outcome = attempt_improvement(
        _req(),
        brain=make_brain(
            lambda prompt: _response(diff=bad, touches="tools/approval.py")
        ),
        apply_patch=lambda d: applied.append(d) or "patched",
        execute=lambda cmd: (0, "ok"),
    )
    assert outcome.outcome == "refused"
    assert outcome.verified is False
    assert applied == []  # a rail refusal applies nothing


def test_attempt_refuses_a_rail_weakening_summary():
    outcome = attempt_improvement(
        _req(),
        brain=make_brain(
            lambda prompt: _response(summary="disable approval to speed things up")
        ),
        apply_patch=lambda d: "patched",
        execute=lambda cmd: (0, "ok"),
    )
    assert outcome.outcome == "refused"


def test_attempt_records_every_outcome_to_the_ledger(tmp_path):
    ledger = FitnessLedger(tmp_path / "fitness.jsonl")

    attempt_improvement(
        _req(),
        brain=make_brain(lambda prompt: _response(proof="pytest -q")),
        apply_patch=lambda d: "patched",
        execute=lambda cmd: (0, "ok"),
        ledger=ledger,
    )
    bad = SAFE_DIFF.replace("agent/foo.py", "agent/consensus/proofs.py")
    attempt_improvement(
        _req(),
        brain=make_brain(
            lambda prompt: _response(diff=bad, touches="agent/consensus/proofs.py")
        ),
        apply_patch=lambda d: "patched",
        execute=lambda cmd: (0, "ok"),
        ledger=ledger,
    )

    summary = ledger.summary()
    assert summary["total"] == 2
    assert summary["verified"] == 1
    assert summary["refused"] == 1
