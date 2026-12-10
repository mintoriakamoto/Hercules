"""The live brain: render the proposer's brief and call a real model.

:func:`agent.self_improve.proposer.propose` takes a ``Brain`` —
``ProposalRequest -> raw response text`` — and is deliberately agnostic about
what sits behind it; the package shipped with only test stubs for that seam.
This module supplies the live one, and nothing else gains any authority by it:
the brain renders :func:`~agent.self_improve.proposer.build_subagent_brief`
(which states the protected paths and forbids rail-weakening *in the prompt*)
and hands it to an injected text-completion callable. The proposer still reads
the touch set from the returned diff and runs the rail screen before a candidate
is ever produced, so no string a model emits can edit a protected path or skip
verification.

The completion is a ``str -> str`` seam, mirroring how the gate keeps command
execution behind an injected runner. Two adapters are provided:

* :func:`openai_chat_completion` — one call to any OpenAI-compatible chat
  endpoint. This is the Qwen4 hook: a local server (Ollama, vLLM, llama.cpp, LM
  Studio) speaks exactly this transport, so pointing it at, say,
  ``qwen4-35b-a3b`` on ``http://localhost:11434/v1`` is just a base_url + model,
  and ``reasoning_effort`` is passed straight through when set.
* :func:`make_local_completion` — resolves a ``custom`` provider client through
  :mod:`agent.auxiliary_client` with ``api_mode="chat_completions"`` and binds a
  completion to it, so the loop never imports a provider SDK directly.

Nothing here applies a patch, runs a command, or signs a verdict. It reaches a
model and returns text; that is all.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

from agent.self_improve.proposer import Brain, ProposalRequest, build_subagent_brief

# complete(prompt) -> raw model text. The one seam that reaches a model.
Completion = Callable[[str], str]


def make_brain(complete: Completion) -> Brain:
    """Wrap a text-completion callable as a proposer :data:`Brain`.

    The returned brain renders :func:`build_subagent_brief` for the request —
    the prompt that already names the protected paths and forbids rail-weakening
    — and calls *complete* on it, returning the raw text unchanged. The proposer
    is what parses that text, derives the authoritative touch set from the diff,
    and screens the rails; this wrapper adds nothing the proposer must trust.
    """

    def brain(request: ProposalRequest) -> str:
        return complete(build_subagent_brief(request))

    return brain


def openai_chat_completion(
    client: Any,
    model: str,
    prompt: str,
    *,
    system: Optional[str] = None,
    temperature: float = 0.0,
    max_tokens: Optional[int] = None,
    reasoning_effort: Optional[str] = None,
    extra: Optional[dict] = None,
) -> str:
    """One OpenAI-compatible chat call; return the assistant's text.

    *client* is anything exposing ``client.chat.completions.create(**kwargs)`` —
    the shape :mod:`agent.auxiliary_client` builds for the ``chat_completions``
    transport, which every local server speaks. For a reasoning model such as
    Qwen4, pass ``reasoning_effort`` (``"xhigh"``/``"high"``/``"low"``/``"off"``);
    it is sent only when set, so a model that does not take it is unaffected.
    """
    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
    }
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    if reasoning_effort is not None:
        kwargs["reasoning_effort"] = reasoning_effort
    if extra:
        kwargs.update(extra)

    return _text_of(client.chat.completions.create(**kwargs))


def _text_of(resp: Any) -> str:
    """Pull the assistant text out of a chat.completions response.

    Tolerates both the SDK object form (``resp.choices[0].message.content``) and
    a plain-dict form, and returns ``""`` rather than raising on an unexpected
    shape — an empty response simply fails the proposer's parse with a clear
    error instead of blowing up the attempt here.
    """
    try:
        choice = resp.choices[0]
    except (AttributeError, KeyError, IndexError, TypeError):
        return ""
    msg = getattr(choice, "message", None)
    if msg is None and isinstance(choice, dict):
        msg = choice.get("message")
    content = getattr(msg, "content", None)
    if content is None and isinstance(msg, dict):
        content = msg.get("content")
    return content or ""


def make_local_completion(
    model: str,
    base_url: str,
    *,
    api_key: Optional[str] = None,
    reasoning_effort: Optional[str] = None,
    temperature: float = 0.0,
    max_tokens: Optional[int] = None,
) -> Completion:
    """Build a ``str -> str`` completion bound to a local OpenAI-compatible model.

    Resolves a ``custom`` provider client through
    :func:`agent.auxiliary_client.resolve_provider_client` with
    ``api_mode="chat_completions"`` — the transport every local server speaks —
    and returns a completion that sends one chat turn. This is the Qwen4 hook::

        make_local_completion(
            "qwen4-35b-a3b", "http://localhost:11434/v1", reasoning_effort="high"
        )

    It is off by default: nothing in the package calls it unless a caller opts in
    with an endpoint. Raises :class:`RuntimeError` if no client can be resolved
    for the given model and base_url.
    """
    from agent.auxiliary_client import resolve_provider_client

    client, resolved = resolve_provider_client(
        "custom",
        model=model,
        explicit_base_url=base_url,
        explicit_api_key=api_key,
        api_mode="chat_completions",
    )
    if client is None:
        raise RuntimeError(
            f"could not resolve a local client for model {model!r} at {base_url!r}"
        )

    def complete(prompt: str) -> str:
        return openai_chat_completion(
            client,
            resolved or model,
            prompt,
            reasoning_effort=reasoning_effort,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    return complete


__all__ = [
    "Completion",
    "make_brain",
    "openai_chat_completion",
    "make_local_completion",
]
