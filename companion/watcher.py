"""watcher.py PID: started with the game, ends when it closes.
1) Skips the accessibility setup, the notice and the logos: sets the flag 0x1 ("logos seen") that the game only sets at the end of that sequence.
   Flags: *(*(client+0x550)+0x48), 4 B (node SplashScreenDone, 0x19c7980). It is reset on start: repeated until the match begins (0x20000, "reached the menu").
2) Watches for the engine lockup (unfreeze.py) and undoes it: without this the game stays stuck for ever."""

import ctypes as C
import sys
import time


def log_line(*x):
    print(time.strftime("%H:%M:%S"), *x, flush=True)


if __name__ == "__main__":
    from companion import process, unfreeze
    from companion.process import client, d, q

    k = unfreeze.k
    P = int(sys.argv[1]) if len(sys.argv) > 1 else process._pid()
    w = k.OpenProcess(0x38, False, P)
    s = k.OpenProcess(0x100000, False, P)
    k.WaitForSingleObject.argtypes = [C.c_void_p, C.c_ulong]
    alive = lambda ms: k.WaitForSingleObject(s, ms) == 258
    put_on = False
    while alive(50):
        try:
            p = q(q(client() + 0x550) + 0x48)
            v = d(p)
        except (OSError, TypeError, ValueError):
            continue
        if v & 0x20000:
            break
        if not v & 1:
            k.WriteProcessMemory(w, p, C.byref(C.c_uint(v | 1)), 4, None)
            put_on or log_line("start screens skipped")
            put_on = True
    log_line("in the match: watching for the lockup")
    A = {}
    t0 = time.time()
    while alive(2000):
        try:
            N = {}
            for i in unfreeze.threads(P):
                x = k.OpenThread(0x40, False, i)
                if x:
                    N[i] = unfreeze.cpu(x)
                    k.CloseHandle(x)
            dt = time.time() - t0
            t0 = time.time()
            a = [i for i in N if N[i] - A.get(i, N[i]) > dt * 0.85]
            A = N  # busy threads: the lockup leaves at least two
            if len(a) > 1 and unfreeze.unfreeze(P):
                log_line("engine lockup undone")
        except (OSError, ValueError) as e:
            log_line("notice", repr(e))
    log_line("game closed")
