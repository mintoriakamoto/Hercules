"""Item 6 — config-driven hosted tier lists + Qwen4 metadata, off by default.

These pin that the tier → model mapping and the per-tier reasoning_effort are
read from config, that the built-in defaults are returned byte-for-byte when no
config key is set (so delegation routing behaves exactly as before), and that
Qwen4's context length is registered. They assert nothing turns routing *on* —
that stays the caller's choice.
"""

from __future__ import annotations

from agent.model_metadata import DEFAULT_CONTEXT_LENGTHS
from agent.routing_types import ModelTier
from agent.task_aware_model_router import (
    _DEFAULT_MODEL_TIER_MAPPING,
    TaskAwareModelRouter,
    _coerce_tier,
    load_model_tier_mapping,
    load_tier_reasoning_effort,
)


# --- defaults preserved (off by default) -------------------------------------

def test_no_config_returns_builtin_defaults():
    mapping = load_model_tier_mapping(config={})
    assert mapping == _DEFAULT_MODEL_TIER_MAPPING
    # and it is a copy — mutating the result must not corrupt the default
    mapping[ModelTier.BALANCED].append("tampered")
    assert "tampered" not in _DEFAULT_MODEL_TIER_MAPPING[ModelTier.BALANCED]


def test_missing_key_returns_defaults():
    assert load_model_tier_mapping(config={"routing": {}}) == _DEFAULT_MODEL_TIER_MAPPING


def test_reasoning_effort_empty_by_default():
    assert load_tier_reasoning_effort(config={}) == {}


# --- config overrides --------------------------------------------------------

def test_override_replaces_only_named_tier():
    mapping = load_model_tier_mapping(overrides={"balanced": ["qwen4-35b-a3b"]})
    assert mapping[ModelTier.BALANCED] == ["qwen4-35b-a3b"]
    # other tiers untouched
    assert mapping[ModelTier.CAPABLE] == _DEFAULT_MODEL_TIER_MAPPING[ModelTier.CAPABLE]


def test_override_accepts_enum_and_name_keys():
    mapping = load_model_tier_mapping(
        overrides={ModelTier.FAST_CHEAP: ["a"], "CAPABLE": ["b"]}
    )
    assert mapping[ModelTier.FAST_CHEAP] == ["a"]
    assert mapping[ModelTier.CAPABLE] == ["b"]


def test_unknown_tier_and_bad_value_ignored():
    mapping = load_model_tier_mapping(
        overrides={"nonsense": ["x"], "balanced": "not-a-list"}
    )
    # unknown key dropped; bad value falls back to the default for that tier
    assert mapping[ModelTier.BALANCED] == _DEFAULT_MODEL_TIER_MAPPING[ModelTier.BALANCED]


def test_mapping_read_from_passed_config():
    cfg = {"routing": {"model_tiers": {"capable": ["qwen4-35b-a3b", "claude-opus-5"]}}}
    mapping = load_model_tier_mapping(config=cfg)
    assert mapping[ModelTier.CAPABLE] == ["qwen4-35b-a3b", "claude-opus-5"]


def test_reasoning_effort_read_and_coerced():
    cfg = {"routing": {"tier_reasoning_effort": {"capable": "xhigh", "BALANCED": "low"}}}
    effort = load_tier_reasoning_effort(config=cfg)
    assert effort[ModelTier.CAPABLE] == "xhigh"
    assert effort[ModelTier.BALANCED] == "low"


def test_reasoning_effort_drops_bad_entries():
    cfg = {"routing": {"tier_reasoning_effort": {"nope": "high", "capable": ""}}}
    assert load_tier_reasoning_effort(config=cfg) == {}


# --- _coerce_tier ------------------------------------------------------------

def test_coerce_tier_forms():
    assert _coerce_tier(ModelTier.BALANCED) is ModelTier.BALANCED
    assert _coerce_tier("balanced") is ModelTier.BALANCED
    assert _coerce_tier("CAPABLE") is ModelTier.CAPABLE
    assert _coerce_tier("not-a-tier") is None
    assert _coerce_tier(7) is None


# --- router uses injected config ---------------------------------------------

def test_router_uses_injected_mapping_and_effort():
    router = TaskAwareModelRouter(
        model_tier_mapping={
            ModelTier.FAST_CHEAP: ["qwen4-35b-a3b"],
            ModelTier.BALANCED: ["qwen4-35b-a3b"],
            ModelTier.CAPABLE: ["qwen4-35b-a3b"],
            ModelTier.EXTENDED: ["qwen4-35b-a3b"],
        },
        tier_reasoning_effort={tier: "high" for tier in ModelTier},
    )
    decision = router.analyze_task("read the file and list its contents")
    assert decision.recommended_model == "qwen4-35b-a3b"
    assert decision.reasoning_effort == "high"


def test_router_default_effort_is_none():
    # With no effort configured, decisions carry no effort hint — nothing passed.
    router = TaskAwareModelRouter(
        model_tier_mapping=dict(_DEFAULT_MODEL_TIER_MAPPING),
        tier_reasoning_effort={},
    )
    decision = router.analyze_task("summarize this paragraph")
    assert decision.reasoning_effort is None


# --- Qwen4 context metadata --------------------------------------------------

def test_qwen4_context_lengths_registered():
    assert DEFAULT_CONTEXT_LENGTHS["qwen4-35b-a3b"] == 1048576
    assert DEFAULT_CONTEXT_LENGTHS["qwen4"] == 262144


def test_qwen4_specific_id_wins_longest_substring():
    model = "qwen4-35b-a3b"
    matches = [k for k in DEFAULT_CONTEXT_LENGTHS if k in model]
    # the resolver picks the longest matching key; it must be the specific id
    assert max(matches, key=len) == "qwen4-35b-a3b"
