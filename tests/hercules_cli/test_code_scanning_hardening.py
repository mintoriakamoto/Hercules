"""Regression tests for fixes prompted by code-scanning alerts."""

import socket

import pytest


def _fake_getaddrinfo(mapping):
    def fake(host, *args, **kwargs):
        if host not in mapping:
            raise socket.gaierror("no such host")
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", (addr, 0))
            for addr in mapping[host]
        ]

    return fake


class TestProbeBaseUrlCheck:
    @pytest.fixture
    def check(self):
        pytest.importorskip("fastapi")
        from hercules_cli.web_server import _is_safe_outbound_base_url

        return _is_safe_outbound_base_url

    @pytest.mark.parametrize(
        "url",
        [
            "http://127.0.0.1:8000/v1",
            "http://[::1]:11434/v1",
            "http://192.168.1.5:8080",
            "http://10.0.0.7/v1",
            "https://8.8.8.8/v1",
        ],
    )
    def test_local_and_public_ip_literals_are_allowed(self, check, url):
        assert check(url) is True

    @pytest.mark.parametrize(
        "url",
        [
            "http://169.254.169.254/latest/meta-data/",
            "http://[fd00:ec2::254]/",
            "http://[::ffff:169.254.169.254]/",
            "http://[fe80::1]/",
            "http://0.0.0.0:8000/",
            "http://224.0.0.1/",
            "ftp://example.com/",
            "file:///etc/passwd",
            "http://",
            "",
        ],
    )
    def test_metadata_link_local_and_non_http_are_refused(self, check, url):
        assert check(url) is False

    def test_hostname_resolving_to_metadata_is_refused(self, check, monkeypatch):
        monkeypatch.setattr(
            socket, "getaddrinfo", _fake_getaddrinfo({"meta.example": ["169.254.169.254"]})
        )
        assert check("http://meta.example/v1") is False

    def test_hostname_with_any_blocked_address_is_refused(self, check, monkeypatch):
        monkeypatch.setattr(
            socket,
            "getaddrinfo",
            _fake_getaddrinfo({"mixed.example": ["93.184.216.34", "169.254.169.254"]}),
        )
        assert check("http://mixed.example/v1") is False

    def test_hostname_resolving_to_lan_or_public_is_allowed(self, check, monkeypatch):
        monkeypatch.setattr(
            socket,
            "getaddrinfo",
            _fake_getaddrinfo({"ollama.lan": ["192.168.1.20"], "api.example": ["93.184.216.34"]}),
        )
        assert check("http://ollama.lan:11434/v1") is True
        assert check("https://api.example/v1") is True

    def test_unresolvable_hostname_is_refused_as_unreachable(self, check, monkeypatch):
        from hercules_cli.web_server import _probe_base_url_problem

        monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo({}))
        assert check("http://nowhere.example/v1") is False
        assert _probe_base_url_problem("http://nowhere.example/v1") == "unresolvable"
        assert _probe_base_url_problem("http://169.254.169.254/") == "blocked"
        assert _probe_base_url_problem("http://127.0.0.1:8000/v1") is None

    def test_ipv6_forms_carrying_a_blocked_ipv4_address_are_refused(self, check):
        assert check("http://[2002:a9fe:a9fe::1]/") is False
        assert check("http://[::ffff:169.254.169.254]/") is False

    def test_userinfo_does_not_change_which_host_is_checked(self, check, monkeypatch):
        monkeypatch.setattr(
            socket, "getaddrinfo", _fake_getaddrinfo({"example.com": ["93.184.216.34"]})
        )
        assert check("http://169.254.169.254:80@example.com/") is True
        assert check("http://user:pw@169.254.169.254/") is False


class TestNameValidationRejectsTrailingNewline:
    """``$`` matches before a trailing newline; these names reach paths and a shell."""

    def test_profile_name(self):
        from hercules_cli.profiles import validate_profile_name

        validate_profile_name("work")
        with pytest.raises(ValueError):
            validate_profile_name("work\n")

    def test_remaining_name_patterns(self):
        from hercules_cli.kanban_db import _BOARD_SLUG_RE
        from hercules_cli.projects_db import _SLUG_RE
        from hercules_cli.service_manager import _VALID_PROFILE_RE
        from tools.skill_manager_tool import VALID_NAME_RE

        for pattern in (_BOARD_SLUG_RE, _SLUG_RE, _VALID_PROFILE_RE, VALID_NAME_RE):
            assert pattern.match("abc-1")
            assert not pattern.match("abc-1\n")
