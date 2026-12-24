"""Regression tests for dynamic local web ports and the Steam 8080 false positive."""

from launcher import session
from server import web_services


def test_steam_webhelper_on_8080_is_not_a_launcher_conflict(monkeypatch):
    monkeypatch.setattr(session, "listening", lambda port: port == 8080)
    assert 8080 not in session.PORTS
    assert session.busy_ports(False) == []


def test_real_game_server_ports_still_block(monkeypatch):
    port = session.MATCH_PORTS[0]
    monkeypatch.setattr(session, "listening", lambda candidate: candidate == port)
    assert session.busy_ports(False) == [port]


def test_configure_local_ports_updates_telemetry_and_https_redirect():
    web_services.configure_local_ports(53127, 53128)
    urls = web_services.PARAMETERS["us-sdkClientUrls"]
    assert urls["telemetryUrl"] == "http://127.0.0.1:53127"
    assert urls["websocketUrl"] == f"wss://{web_services.NAMES['web']}"


def test_configure_local_ports_rejects_zero():
    import pytest

    with pytest.raises(ValueError):
        web_services.configure_local_ports(0, 53128)
