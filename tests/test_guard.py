"""A command started without Control Flow Guard: same output, same exit code and the protection off, also for a program that brings it on."""

import ctypes as C
import os
import subprocess
import sys
from ctypes import wintypes as W

from gamefiles import guard

if sys.argv[1:] == ["child"]:
    print("on" if guard.on() else "off")
    sys.exit(7)
if sys.argv[1:] == ["again"]:
    guard.on = lambda: True
    guard.leave()
    print("second time")
    sys.exit()
if sys.argv[1:] == ["parent"]:
    sys.exit(guard.run([sys.executable, "-m", "tests.test_guard", "child"]))


def run(name):
    r = subprocess.run([sys.executable, "-m", "tests.test_guard", name], capture_output=True, text=True, creationflags=guard.HIDDEN)
    return r.returncode, r.stdout.strip(), r.stderr


assert run("parent") == (7, "off", "")
assert run("again") == (0, "second time", "")  # once only: it does not keep starting itself
# cmd.exe carries the protection in its own file
shell = os.path.join(os.environ["SystemRoot"], "System32", "cmd.exe")
k = guard._kernel()


def protected(process):
    flags = W.DWORD()
    assert k.GetProcessMitigationPolicy(W.HANDLE(int(process)), guard.POLICY, C.byref(flags), 4)
    return bool(flags.value & 1)


p = subprocess.Popen([shell, "/k"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, creationflags=guard.HIDDEN)
assert protected(p._handle)
p.communicate(b"exit\r\n")
seen, wait = [], k.WaitForSingleObject


class Watched:
    def __getattr__(self, name):
        return getattr(k, name)

    def WaitForSingleObject(self, process, most):
        seen.append(protected(process))
        return wait(process, most)


guard._kernel = Watched
assert guard.run([shell, "/c", "ping -n 2 127.0.0.1 >nul"]) == 0
assert seen == [False], seen
print("ok")
