"""The local_lean toolset stays small for small-context local models."""
import toolsets


def test_local_lean_exists_and_is_small():
    ts = toolsets.TOOLSETS["local_lean"]
    assert 0 < len(ts["tools"]) <= 20
    assert not ts.get("includes")


def test_local_lean_has_the_essentials_and_no_offensive_bulk():
    tools = set(toolsets.TOOLSETS["local_lean"]["tools"])
    assert {"read_file", "write_file", "terminal", "web_search"} <= tools
    assert not any(t.startswith(("arsenal_", "tempest_", "catalog_")) for t in tools)
