"""How the launcher follows a match (launcher/session.py), with a pretend game: another map of another part of the game closes it and opens it again, once."""

import time

import paths


from launcher import session

LOG = {k: paths.state(k + ".log") for k in ("run", "helper", "server")}
session.RUN_LOG, session.HELPER_LOG, session.SERVER_LOG, session.SETTINGS_FILE = LOG["run"], LOG["helper"], LOG["server"], paths.state("launcher.json")
session.driver_failed = lambda: False
session.heavy_programs = lambda: []
session.busy_ports = lambda server_is_far: []
session.chosen_map = lambda: MAP[0]
session.paths.program = lambda folder=None: "game.exe"
MAP = ["midway"]
opened, closed = [], []


class Game:
    code = None

    def poll(self):
        return self.code


def write(log, text):
    with open(LOG[log], "a", encoding="utf-8") as f:
        f.write(text + "\n")


def module(name, log, env):
    opened.append(Game())
    open(LOG["run"], "w").close()
    write("run", f"game={len(opened)}")
    return opened[-1]


def close(command, **k):
    closed.append(int(command[2]))
    opened[closed[-1] - 1].code = 0


def wait(until, seconds=20):
    limit = time.time() + seconds
    while not until():
        assert time.time() < limit, (S.state(), len(opened), closed)
        time.sleep(0.05)


session.run_game.module, session.subprocess.run = module, close
S = session.Session()
assert S.play() is None and S.state()["map"] == "midway"
write("server", "INSIDE")
wait(lambda: S.state()["phase"] == "inside")
MAP[0] = "dumbo"
write("helper", "12:00:00 REFUSED world | ")
wait(lambda: len(opened) == 2)
wait(lambda: S.state()["phase"] == "entering")
assert closed == [1] and S.state()["map"] == "dumbo" and not S.state()["error"], S.state()
write("server", "INSIDE")
wait(lambda: S.state()["phase"] == "inside")
time.sleep(2)
assert len(opened) == 2, "it opens again only once"
write("helper", "12:00:00 REFUSED expelled | bye")
wait(lambda: S.state()["error"])
assert "bye" in S.state()["text"]
S.stop()
wait(lambda: S.state()["phase"] == "stopped")
time.sleep(1.5)
assert closed == [1, 2] and len(opened) == 2
print("good")
