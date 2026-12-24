"""The web services the game calls before the match (session, parameters, profile, update manifest), answered on this computer.
Nothing here is an account: the identifiers are made up and the same for everybody."""

import base64
import ctypes
import gzip
import json
import os
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import paths
from server import manifest
from server.tables import services

SPACE = "83044e69-1111-2222-3333-444444444444"
PROFILE = "11111111-2222-3333-4444-555555555555"
NAMES = services()
SERVICES = "https://" + NAMES["web"]  # the host the game was built with; client/local_client.cpp sends it to 127.0.0.1
OFF = {"enabled": False}
KEEL = {
    "ServerRegion": "localhost",
    "serverRegion": "localhost",
    "ProxylistServerAddress": "127.0.0.1:11001",
    "PublicKeyStoreAddress": "127.0.0.1:11000",
    "ShouldVerifyGameServerServerCertificate": False,
    "GameServerHeartbeatTimeoutMs": 600000,
    "Mtu": 1200,
}
PARAMETERS = {
    "us-staging": {"environment": "Prod"},
    "us-sdkClientUrlsPlaceholders": {"env": "prod", "spaceId": SPACE},
    "us-sdkClientUrls": {
        **{k + "Url": SERVICES for k in ("backend", "gateway", "auth", "users", "profiles", "spaces", "applications", "entities")},
        "telemetryUrl": "http://127.0.0.1:8080",  # replaced after the OS allocates the HTTP listener
        "websocketUrl": f"wss://{NAMES['web']}",  # port 443 is redirected by the native client
    },
    "us-sdkClientHttpConfig": {"timeoutMs": 30000, "maxRetries": 3},
    "us-sdkClientFeaturesSwitches": {
        "enableTelemetry": False,
        "enableAntiCheat": False,
        "enableAntiCheatCheck": False,
        "offlineMode": False,
        "skipAuthTokenValidation": True,
        "useWebSocket": False,
    },
    "us-sdkClientLogin": {"rememberMeEnabled": True},
    "us-sdkClientChina": {"isChina": False},
    "us-sdkClientGlobalAppConfig": {"environment": "Prod", "spaceId": SPACE},
    "us-GlobalSpaceConfig": {"status": "Active", "spaceId": SPACE},
    "us-sdkClientSettings": {"cacheTTLSec": 3600},
    "us-sdkClientSettingsHttpGame": {"timeoutMs": 30000},
    "us-sdkClientSettingsHttpInternal": {"timeoutMs": 30000},
    "us-sdkClientSettingsCacheTTL": {"defaultTTL": 3600},
    "us-sdkClientNotificationsSpaceIds": {"spaceIds": []},
    "us-override": {},
    **{
        k: OFF
        for k in (
            "us-sdkClientAegirSettings",
            "us-sdkClientClub",
            "us-sdkClient" + NAMES["platform"].capitalize(),
            NAMES["web"].split(".")[1].capitalize() + "Connect",
            "us-sdkClientFleet",
            "us-sdkClientRemoteGaming",
            "us-sdkClientTelemetry",
            "us-sdkClientRemoteLogsGame",
            "us-sdkClientRemoteLogsInternal",
            "us-sdkClientMocks",
            "us-simulation",
            "us-sdkClientNotificationsGame",
            "us-sdkClientNotificationsInternal",
            "us-sdkClientSettingsSecondaryStoreSync",
            "us-sdkClientStorm",
            "us-sdkClientSettingsWebSocketGame",
            "us-sdkClientSettingsWebSocketInternal",
            "battlecat-clientTelemetry",
        )
    },
    "battlecat-serverEnvironmentSettings": {
        "environment": "Prod",
        "env": "prod",
        "status": "ONLINE",
        "serverStatus": "ONLINE",
        **KEEL,
        "IsServerUnderMaintenance": False,
        "region": "eu-west-1",
    },
    "battlecat-serverMaintenanceStatus": {"isUnderMaintenance": False, "maintenance": False, "status": "ONLINE", "message": ""},
    "battlecat-baseFeatureSwitches": {
        "enableClientPatching": False,
        "bypassNetworkValidation": True,
        "enableMatchmaking": True,
        "enableCustomGames": True,
        "enablePracticeZone": True,
    },
    "battlecat-customSettings": {},
    "battlecat-liveEventSettings": {"activeEvents": []},
    "battlecat-keelSettings": {
        "enabled": True,
        **KEEL,
        "baseUrl": SERVICES,
        "timeoutMs": 30000,
        "connectTimeoutMs": 30000,
        "connectionTimeoutMs": 30000,
        "harbour.keel.terminal.connection.timeout": 30000,
        "harbour.keel.terminal.connection.session_resumption.timeout": 30000,
        "keel.disable_timeout": True,
    },
    "battlecat-microServiceKillSwitches": {},
}
WITH_FIELDS = {"battlecat-keelSettings"}  # read by the game as group -> "fields" -> value (0x14029e9d6); without it everything stays at its default


def configure_local_ports(http_port, https_port):
    """Set the loopback HTTP endpoint and remember the OS-selected TLS redirect port."""
    http_port, https_port = int(http_port), int(https_port)
    if not (1 <= http_port <= 65535 and 1 <= https_port <= 65535):
        raise ValueError("invalid local web-service port")
    urls = PARAMETERS["us-sdkClientUrls"]
    urls["telemetryUrl"] = f"http://127.0.0.1:{http_port}"
    # The game still requests the retired HTTPS hostname on port 443. The native
    # client redirects that connection to FR_HTTPS_PORT on loopback.
    urls["websocketUrl"] = f"wss://{NAMES['web']}"


def player_name():
    return os.environ.get("FR_NAME", "Player")


def language():
    """the one of Windows, such as es-ES"""
    name = ctypes.create_unicode_buffer(85)
    ctypes.windll.kernel32.GetUserDefaultLocaleName(name, 85)
    return name.value if "-" in name.value else "en-US"


def parameters(query):
    groups = [g.strip() for item in query.get("parameterGroups", []) for g in item.split(",") if g.strip()] or list(PARAMETERS)
    found = {g: PARAMETERS.get(g, {"status": "Active", "enabled": True}) for g in groups}
    for g in WITH_FIELDS & found.keys():
        found[g] = {**found[g], "fields": found[g], "relatedPopulation": None}
    return {"parameters": found}


def session():
    return {
        "platformType": NAMES["platform"],
        "ticket": "dummy_session_ticket_base64_valid",
        "twoFactorAuthenticationTicket": None,
        "profileId": PROFILE,
        "userId": PROFILE,
        "nameOnPlatform": player_name(),
        "environment": "Prod",
        "expiration": "2099-01-01T00:00:00.0000000Z",
        "spaceId": SPACE,
        "clientIp": "127.0.0.1",
        "clientIpCountry": language()[-2:],
        "serverTime": "2026-12-02T17:45:00.0000000Z",
        "sessionId": "22222222-3333-4444-5555-666666666666",
        "sessionKey": base64.b64encode(b"sessionkeydummy1234567890123456").decode(),
        "rememberMeTicket": "dummy_remember_me_ticket",
    }


def answer(path, query):
    if "/sessions" in path:
        return session()
    if "/parameters" in path or "/configurations" in path:
        return parameters(query)
    if "/v3/users/" in path:
        return {
            "userId": PROFILE,
            "profileId": PROFILE,
            "username": player_name(),
            "nameOnPlatform": player_name(),
            "country": language()[-2:],
            "preferredLanguage": language(),
            "status": "Active",
            "accountType": NAMES["company"].capitalize(),
        }
    if "/v3/profiles" in path:
        profile = {"profileId": PROFILE, "userId": PROFILE, "platformType": NAMES["platform"], "idOnPlatform": PROFILE, "nameOnPlatform": player_name()}
        return profile if path.partition("/v3/profiles/")[2] else {"profiles": [profile]}
    if "/entities" in path:
        return {"entities": []}
    if "/news" in path or "/popups" in path:
        return {"news": [], "popups": []}
    if any(x in path for x in ("/inventory", "/items", "/progression")):
        return {"profiles": [], "items": [], "inventory": [], "success": True}
    return {"success": True}


class Handler(BaseHTTPRequestHandler):
    timeout = 10
    log = staticmethod(print)

    def log_message(self, *_):
        pass

    def reply(self, status, body, kind="application/json", **headers):
        self.send_response(status)
        for k, v in {"Content-Type": kind, "Content-Length": len(body), "Connection": "close", **headers}.items():
            self.send_header(k.replace("_", "-"), str(v))
        self.end_headers()
        self.wfile.write(body)

    def handle_any(self):
        try:
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            host, url = self.headers.get("Host", ""), urlparse(self.path)
            self.log(f"[WEB] {self.command} {host}{self.path[:200]}")
            if "static" in host or "manifest.json" in url.path:
                return self.reply(200, gzip.compress(json.dumps(manifest.build()).encode()), Content_Encoding="gzip")
            self.reply(200, json.dumps(answer(url.path, parse_qs(url.query))).encode())
        except OSError as e:  # the game hangs up; ssl.SSLError is one of these
            self.log(f"[WEB] {e!r}")

    do_GET = do_POST = do_PUT = do_DELETE = handle_any


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass


def serve(port, log, secure=False):
    Handler.log = staticmethod(log)
    server = Server(("127.0.0.1", port), Handler)
    if secure:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(paths.state("web_cert.pem"), paths.state("web_key.pem"))
        context.minimum_version = ssl.TLSVersion.TLSv1
        context.set_ciphers("ALL:@SECLEVEL=0")
        context.set_alpn_protocols(["http/1.1"])
        server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    actual_port = server.server_address[1]
    log(f"[WEB] listening on 127.0.0.1:{actual_port}")
    return actual_port
