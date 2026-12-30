#!/usr/bin/env python3
"""
Langfuse Observability Integration for Hercules Agent

This module instruments the Hercules agent runtime with Langfuse tracing:
- Captures agent conversations as traces
- Tracks LLM model calls (generations)
- Monitors tool execution
- Records token usage and costs
- Captures errors and retries
- Enables performance analytics and debugging

Usage:
    from langfuse_integration import LangfuseObserver

    # Initialize with Langfuse credentials
    observer = LangfuseObserver(
        public_key="pk-lf-...",
        secret_key="sk-lf-...",
        base_url="https://cloud.langfuse.com",
    )

    # Wrap agent creation
    agent = observer.instrument_agent(agent)

    # Run agent - traces auto-capture
    response = agent.run_conversation(user_prompt)
"""

import os
import json
import time
import logging
from typing import Optional, Dict, Any, Callable, List
from functools import wraps
from datetime import datetime
from contextlib import contextmanager

logger = logging.getLogger(__name__)


class LangfuseObserver:
    """Instruments Hercules agent with Langfuse observability."""

    def __init__(
        self,
        public_key: Optional[str] = None,
        secret_key: Optional[str] = None,
        base_url: Optional[str] = None,
        enable_async: bool = False,
    ):
        """Initialize Langfuse observer.

        Args:
            public_key: Langfuse public API key (from Settings → API Keys)
            secret_key: Langfuse secret API key
            base_url: Langfuse instance URL (e.g., https://cloud.langfuse.com)
            enable_async: Whether to use async flush (non-blocking)
        """
        # Read from env if not provided
        self.public_key = public_key or os.getenv("LANGFUSE_PUBLIC_KEY")
        self.secret_key = secret_key or os.getenv("LANGFUSE_SECRET_KEY")
        self.base_url = base_url or os.getenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com")

        if not self.public_key or not self.secret_key:
            raise ValueError(
                "Langfuse credentials not provided. Set LANGFUSE_PUBLIC_KEY "
                "and LANGFUSE_SECRET_KEY environment variables or pass to constructor."
            )

        self.enable_async = enable_async
        self._client = None
        self._traces_stack = []
        self._current_trace = None
        self._current_span = None
        self._spans_stack = []

    @property
    def client(self):
        """Lazy-load Langfuse client on first access."""
        if self._client is None:
            try:
                from langfuse import Langfuse
                self._client = Langfuse(
                    public_key=self.public_key,
                    secret_key=self.secret_key,
                    host=self.base_url,
                    enabled=True,
                    flush_at=1 if self.enable_async else 100,
                    flush_interval=0.5 if self.enable_async else 5.0,
                )
                logger.info(f"✓ Langfuse client initialized: {self.base_url}")
            except ImportError:
                raise ImportError(
                    "Langfuse not installed. Install with: pip install langfuse"
                )
        return self._client

    def start_trace(self, name: str, user_id: Optional[str] = None,
                   metadata: Optional[Dict[str, Any]] = None) -> str:
        """Start a new trace (top-level observation).

        Args:
            name: Trace name (e.g., "agent-conversation")
            user_id: User ID for attribution
            metadata: Custom metadata dict

        Returns:
            Trace ID for reference
        """
        trace = self.client.trace(
            name=name,
            user_id=user_id or "anonymous",
            metadata=metadata or {},
        )
        self._current_trace = trace
        self._traces_stack.append(trace)
        return trace.id

    def end_trace(self, metadata: Optional[Dict[str, Any]] = None):
        """End current trace."""
        if self._current_trace:
            if metadata:
                self._current_trace.update(metadata=metadata)
            self._current_trace = None
        if self._traces_stack:
            self._traces_stack.pop()

    def start_span(self, name: str, span_type: str = "span",
                  metadata: Optional[Dict[str, Any]] = None):
        """Start a named span under current trace.

        Args:
            name: Span name (e.g., "tool-execution")
            span_type: Type of span (span, generation, event, etc.)
            metadata: Custom metadata
        """
        if not self._current_trace:
            raise RuntimeError("No active trace. Call start_trace() first.")

        span = self._current_trace.span(
            name=name,
            metadata=metadata or {},
        )
        self._current_span = span
        self._spans_stack.append(span)
        return span

    def end_span(self, metadata: Optional[Dict[str, Any]] = None):
        """End current span."""
        if self._current_span:
            if metadata:
                self._current_span.update(metadata=metadata)
            self._current_span = None
        if self._spans_stack:
            self._spans_stack.pop()

    @contextmanager
    def trace_context(self, name: str, user_id: Optional[str] = None,
                     metadata: Optional[Dict[str, Any]] = None):
        """Context manager for automatic trace lifecycle.

        Example:
            with observer.trace_context("my-trace") as trace_id:
                # do work
        """
        trace_id = self.start_trace(name, user_id, metadata)
        try:
            yield trace_id
        finally:
            self.end_trace()

    @contextmanager
    def span_context(self, name: str, metadata: Optional[Dict[str, Any]] = None):
        """Context manager for automatic span lifecycle."""
        self.start_span(name, metadata=metadata)
        try:
            yield self._current_span
        finally:
            self.end_span()

    def log_generation(self, model: str, prompt: str, completion: str,
                      input_tokens: int, output_tokens: int,
                      cost_usd: Optional[float] = None,
                      name: str = "llm-call"):
        """Log an LLM generation (model call).

        Args:
            model: Model name (e.g., "claude-opus-4")
            prompt: Input prompt/messages
            completion: Model response
            input_tokens: Tokens used in input
            output_tokens: Tokens in output
            cost_usd: Estimated cost in USD
            name: Generation name
        """
        if not self._current_trace:
            raise RuntimeError("No active trace for generation logging.")

        generation = self._current_trace.generation(
            name=name,
            model=model,
            input=prompt,
            output=completion,
            usage={
                "input": input_tokens,
                "output": output_tokens,
            },
            metadata={
                "cost_usd": cost_usd,
                "total_tokens": input_tokens + output_tokens,
            },
        )
        return generation

    def log_tool_call(self, tool_name: str, tool_input: Dict[str, Any],
                     tool_output: Any, success: bool = True,
                     error: Optional[str] = None, duration_ms: float = 0):
        """Log a tool execution.

        Args:
            tool_name: Name of tool called
            tool_input: Input arguments to tool
            tool_output: Result from tool
            success: Whether tool succeeded
            error: Error message if failed
            duration_ms: Execution time in milliseconds
        """
        if not self._current_trace:
            raise RuntimeError("No active trace for tool logging.")

        with self.span_context(f"tool-{tool_name}") as span:
            span.update(
                input=tool_input,
                output=tool_output if success else None,
                metadata={
                    "tool_name": tool_name,
                    "success": success,
                    "duration_ms": duration_ms,
                    "error": error,
                },
            )

    def instrument_agent(self, agent):
        """Wrap an AIAgent instance to auto-trace conversations.

        Args:
            agent: AIAgent instance to instrument

        Returns:
            Agent instance with instrumentation applied
        """
        original_run_conversation = agent.run_conversation

        @wraps(original_run_conversation)
        def traced_run_conversation(user_prompt: str, *args, **kwargs):
            """Wrapped version with Langfuse tracing."""
            user_id = kwargs.pop("user_id", None)

            with self.trace_context(
                name="agent-conversation",
                user_id=user_id,
                metadata={
                    "model": getattr(agent, "model", "unknown"),
                    "source": "run_conversation",
                }
            ) as trace_id:
                logger.info(f"[Langfuse] Started trace: {trace_id}")

                start_time = time.time()
                try:
                    # Call original method
                    result = original_run_conversation(user_prompt, *args, **kwargs)

                    # Log successful completion
                    duration_s = time.time() - start_time
                    self.end_trace(metadata={
                        "status": "completed",
                        "duration_seconds": duration_s,
                        "user_prompt_length": len(str(user_prompt)),
                        "response_length": len(str(result)) if result else 0,
                    })

                    logger.info(f"[Langfuse] Trace completed in {duration_s:.2f}s")
                    return result

                except Exception as e:
                    # Log failed trace
                    self.end_trace(metadata={
                        "status": "failed",
                        "error": str(e),
                        "error_type": type(e).__name__,
                        "duration_seconds": time.time() - start_time,
                    })
                    logger.error(f"[Langfuse] Trace failed: {e}")
                    raise

        agent.run_conversation = traced_run_conversation
        return agent

    def score(
        self,
        name: str = "quality",
        value: Any = None,
        *,
        trace_id: Optional[str] = None,
        data_type: str = "",
        comment: str = "",
    ) -> bool:
        """Score the current or specified trace.

        Args:
            name: Score name (e.g. "quality", "relevance", "helpfulness")
            value: Score value — numeric (0.0–1.0) or string for categorical
            trace_id: Explicit trace ID; uses current trace if omitted
            data_type: "NUMERIC", "BOOLEAN", or "CATEGORICAL"
            comment: Free-text explanation

        Returns:
            True if score was submitted
        """
        tid = trace_id or (self._current_trace.id if self._current_trace else None)
        if not tid:
            logger.warning("[Langfuse] No active trace to score")
            return False

        kwargs: Dict[str, Any] = {"trace_id": tid, "name": name, "value": value}
        if data_type:
            kwargs["data_type"] = data_type
        if comment:
            kwargs["comment"] = comment

        try:
            _score_fn = getattr(self.client, "create_score", None) or self.client.score
            _score_fn(**kwargs)
            return True
        except Exception as exc:
            logger.warning(f"[Langfuse] Scoring failed: {exc}")
            return False

    def get_prompt(
        self,
        name: str,
        *,
        version: Optional[int] = None,
        label: str = "",
        cache_ttl_seconds: int = 300,
    ) -> Any:
        """Fetch a prompt template from Langfuse prompt management.

        Args:
            name: Prompt name as registered in Langfuse
            version: Specific version number (latest if omitted)
            label: Version label (e.g. "production", "staging")
            cache_ttl_seconds: Local cache TTL

        Returns:
            Langfuse prompt object, or None on failure
        """
        kwargs: Dict[str, Any] = {"name": name}
        if version is not None:
            kwargs["version"] = version
        if label:
            kwargs["label"] = label
        if cache_ttl_seconds:
            kwargs["cache_ttl_seconds"] = cache_ttl_seconds

        try:
            return self.client.get_prompt(**kwargs)
        except Exception as exc:
            logger.warning(f"[Langfuse] get_prompt('{name}') failed: {exc}")
            return None

    def compile_prompt(
        self,
        name: str,
        variables: Optional[Dict[str, str]] = None,
        **kwargs,
    ) -> Optional[str]:
        """Fetch and compile a prompt template with variables.

        Args:
            name: Prompt name in Langfuse
            variables: Template variable substitutions
            **kwargs: Passed to get_prompt()

        Returns:
            Rendered prompt string, or None on failure
        """
        prompt = self.get_prompt(name, **kwargs)
        if prompt is None:
            return None
        try:
            return prompt.compile(**(variables or {}))
        except Exception as exc:
            logger.warning(f"[Langfuse] compile_prompt('{name}') failed: {exc}")
            return None

    def flush(self):
        """Flush all pending events to Langfuse."""
        if self._client:
            self._client.flush()
            logger.info("Langfuse events flushed")


def observe(name: Optional[str] = None, *, as_type: Optional[str] = None):
    """Decorator for automatic function-level Langfuse tracing.

    Falls back to a no-op when the Langfuse SDK is not installed.

    Example::

        @observe(name="retrieve-docs")
        def retrieve(query: str) -> list:
            ...
    """
    try:
        from langfuse.decorators import observe as _obs
        kwargs: Dict[str, Any] = {}
        if name is not None:
            kwargs["name"] = name
        if as_type is not None:
            kwargs["as_type"] = as_type
        return _obs(**kwargs)
    except Exception:
        def _passthrough(fn):
            return fn
        return _passthrough


def get_observer(enable: bool = True) -> Optional[LangfuseObserver]:
    """Get or create a Langfuse observer instance.

    Args:
        enable: Whether to enable observability

    Returns:
        LangfuseObserver instance or None if disabled
    """
    if not enable:
        return None

    try:
        return LangfuseObserver()
    except ValueError as e:
        logger.warning(f"Langfuse observer disabled: {e}")
        return None
