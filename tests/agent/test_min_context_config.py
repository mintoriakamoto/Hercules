"""model.min_context_length lets an operator run a small local model."""
from unittest import mock

import agent.model_metadata as mm


def _cfg(value):
    return mock.patch(
        "hercules_cli.config.load_config_readonly",
        return_value={"model": {"min_context_length": value}},
    )


def test_default_is_64k():
    with mock.patch("hercules_cli.config.load_config_readonly", return_value={}):
        assert mm.get_minimum_context_length() == mm.MINIMUM_CONTEXT_LENGTH == 64_000


def test_operator_can_lower_it():
    with _cfg(32_000):
        assert mm.get_minimum_context_length() == 32_000


def test_clamped_to_floor():
    with _cfg(10):
        assert mm.get_minimum_context_length() == 4_096


def test_non_integer_falls_back_to_default():
    with _cfg("abc"):
        assert mm.get_minimum_context_length() == 64_000


def test_bool_is_ignored():
    with _cfg(True):
        assert mm.get_minimum_context_length() == 64_000


def test_zero_or_negative_falls_back_to_default():
    with _cfg(0):
        assert mm.get_minimum_context_length() == 64_000
    with _cfg(-5):
        assert mm.get_minimum_context_length() == 64_000


def test_read_failure_falls_back_to_default():
    with mock.patch(
        "hercules_cli.config.load_config_readonly", side_effect=OSError("boom")
    ):
        assert mm.get_minimum_context_length() == 64_000
