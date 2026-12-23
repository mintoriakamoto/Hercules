"""Regression coverage for fail-closed URL and file guards.

All DNS responses are mocked; no target requests or real credential reads.
"""

import socket
from unittest.mock import patch

import pytest

from agent.file_safety import raise_if_read_blocked
from tools import url_safety


def _addresses(*ips):
    return [
        (
            socket.AF_INET6 if ":" in ip else socket.AF_INET,
            socket.SOCK_STREAM,
            0,
            "",
            (ip, 0),
        )
        for ip in ips
    ]


@pytest.mark.parametrize(
    ("ips", "expected"),
    [
        (("8.8.8.8",), True),
        (("127.0.0.1",), False),
        (("8.8.8.8", "127.0.0.1"), False),
        (("169.254.169.254",), False),
        (("::ffff:169.254.169.254",), False),
        ((), False),
    ],
)
@pytest.mark.asyncio
async def test_both_url_guards_check_all_addresses(ips, expected):
    with (
        patch.object(url_safety, "_resolve", return_value=_addresses(*ips)),
        patch.object(url_safety, "_global_allow_private_urls", return_value=False),
    ):
        assert url_safety.is_safe_url("https://example.test") is expected
        assert await url_safety.async_is_safe_url("https://example.test") is expected


@pytest.mark.asyncio
async def test_failed_dns_denied_by_both_guards():
    with patch.object(url_safety, "_resolve", side_effect=socket.gaierror("mock")):
        assert not url_safety.is_safe_url("https://example.test")
        assert not await url_safety.async_is_safe_url("https://example.test")


@pytest.mark.asyncio
async def test_non_http_and_metadata_host_rejected_before_dns():
    with patch.object(url_safety, "_resolve") as resolver:
        for url in ("file:///tmp/data", "https://", "http://metadata.google.internal"):
            assert not url_safety.is_safe_url(url)
            assert not await url_safety.async_is_safe_url(url)
        resolver.assert_not_called()


@pytest.mark.asyncio
async def test_explicit_private_opt_in_preserves_metadata_floor():
    with patch.object(url_safety, "_global_allow_private_urls", return_value=True):
        with patch.object(url_safety, "_resolve", return_value=_addresses("127.0.0.1")):
            assert url_safety.is_safe_url("http://localhost")
            assert await url_safety.async_is_safe_url("http://localhost")
        with patch.object(
            url_safety, "_resolve", return_value=_addresses("169.254.169.254")
        ):
            assert not url_safety.is_safe_url("http://example.test")
            assert not await url_safety.async_is_safe_url("http://example.test")
            assert url_safety.is_always_blocked_url("http://example.test")


def test_direct_file_read_guard_blocks_secret_but_allows_docs(tmp_path):
    with pytest.raises(ValueError, match="Access denied"):
        raise_if_read_blocked(str(tmp_path / ".env"))
    raise_if_read_blocked(str(tmp_path / ".env.example"))
