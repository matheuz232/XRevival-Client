"""Regression tests for dynamic local web-service ports and Steam's 8080 port."""

from launcher import session
from server import web_services


def test_steam_webhelper_8080_is_not_a_busy_port(monkeypatch):
    monkeypatch.setattr(session, "listening", lambda port: port == 8080)
    assert 8080 not in session.PORTS
    assert session.busy_ports(False) == []


def test_match_ports_remain_protected(monkeypatch):
    port = session.MATCH_PORTS[0]
    monkeypatch.setattr(session, "listening", lambda candidate: candidate == port)
    assert session.busy_ports(False) == [port]


def test_configure_local_ports_sets_telemetry():
    web_services.configure_local_ports(53127, 53128)
    assert web_services.PARAMETERS["us-sdkClientUrls"]["telemetryUrl"] == "http://127.0.0.1:53127"


def test_configure_local_ports_rejects_invalid():
    try:
        web_services.configure_local_ports(0, 53128)
    except ValueError:
        return
    raise AssertionError("port 0 must be rejected")
