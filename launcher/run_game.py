"""Starts the local server, the game and its two companions, and closes the server when the game ends.  py -m launcher.run_game
It prints "game=PID". It only ever stops what it has started itself."""

import os
import subprocess
import sys
import time

import paths

HIDDEN = 0x08000000
# The game is told to accept the certificates made on this computer and not to wait for services that are gone
ARGUMENTS = """
    -online -sdfonly -login_{service} -uplay_launcher -dnatracking -retail_frontend -use_battlecat_flow -startgame -adapter auto -performance_tracking
    -security_should_verify_certificate 0 -keel_local_bypass_server_cert_verification 1 -disable_pow 1 -disable_game_server_pow 1
    -disable_proxy_timeout 1 -keel.disable_timeout 1 -disable_proxy_pinger 1
""".split()


def console_python():
    """pythonw has no output to write to"""
    return paths.python_executable(console=True)


def module(name, *arguments, log, env=None):
    """py -m NAME in the background, with everything it says in state/LOG"""
    with open(paths.state(log), "w") as f:
        return subprocess.Popen(
            [paths.python_executable(console=True), "-u", "-m", name, *map(str, arguments)],
            cwd=paths.ROOT,
            stdout=f,
            stderr=f,
            creationflags=HIDDEN,
            env=(env or os.environ) | {"PYTHONIOENCODING": "utf-8"},
        )


def stop(process):
    """that process and the ones it started"""
    if process.poll() is None:
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, creationflags=HIDDEN)


def wait_for_web_ports(process, timeout=25):
    """Wait for front_door to bind and publish both local web listeners."""
    path = paths.state("web_ports.json")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = paths.load_json(path, {})
        if isinstance(value, dict):
            try:
                http_port, https_port = int(value["http"]), int(value["https"])
                if 1 <= http_port <= 65535 and 1 <= https_port <= 65535:
                    return http_port, https_port
            except (KeyError, TypeError, ValueError):
                pass
        if process.poll() is not None:
            raise RuntimeError(
                f"Local server exited during startup ({process.returncode}). "
                f"See {paths.state('server_errors.log')} and {paths.state('server.log')}."
            )
        time.sleep(0.1)
    raise TimeoutError(f"Local server did not publish web ports within {timeout}s; see {paths.state('server_errors.log')}.")


def main():
    folder = paths.game()
    for leftover in (os.path.join(folder, "events.log"), paths.state("orders.txt"), paths.state("inside.txt"), paths.state("web_ports.json")):
        if os.path.exists(leftover):
            os.remove(leftover)
    certificate = paths.state("web_cert.pem")
    services = paths.load_json(paths.data("services.json"))
    service = services["web"].split(".")[0].removeprefix("public-")
    env = os.environ | {"FR_HOSTS": " ".join(services["domains"]), "SSL_CERT_FILE": certificate, "SSL_CERT_DIR": paths.STATE}
    server = module("server.front_door", log="server_errors.log", env=env)
    try:
        http_port, https_port = wait_for_web_ports(server)
        game_env = env | {"FR_HTTP_PORT": str(http_port), "FR_HTTPS_PORT": str(https_port)}
        game = subprocess.Popen([paths.program(folder), *(x.format(service=service) for x in ARGUMENTS)], cwd=folder, env=game_env)
        print(f"game={game.pid}", flush=True)
        module("companion.watcher", game.pid, log="watcher.log")
        module("companion.helper", game.pid, os.environ.get("FR_SERVER") or "127.0.0.1", log="helper.log")
        print("ended with code", game.wait(), flush=True)
    finally:
        stop(server)


if __name__ == "__main__":
    main()
