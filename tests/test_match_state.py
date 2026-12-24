"""server/match_state.py without the game: a full cycle with a simulated clock and every message through the real deserializer."""

from gamefiles.emulator import Emulator
from server.match_state import *


def run(script, **k):
    t = [0.0]
    o = []
    p = Match(lambda op, b, x: o.append((op, b, x)), watch=lambda: t[0], **k)
    p.begins()
    state = [p.stage]
    for i in range(4000):
        t[0] += 0.5
        p.turn()
        script(p, i)
        if state[-1] != p.stage:
            state.append(p.stage)
        if state.count(11) == 2:
            break
    return o, state, p


e = Emulator()
for n, g, k, wins in (
    ("win on points", lambda p, i: p.kill() if i % 4 == 0 else None, dict(minutes=5, limit=5), [0]),
    ("lose on points", lambda p, i: p.dies() if i % 4 == 0 else None, dict(minutes=5, limit=5), [1]),
    ("draw on time", lambda p, i: None, dict(minutes=1, limit=5, warmup=0), []),
    ("win on time", lambda p, i: p.kill() if i == 60 else None, dict(minutes=1, limit=0), [0]),
):
    o, state, p = run(g, **k)
    assert state == ([10] if p.warmup else []) + [11, 15, 17] + ([10] if p.warmup else []) + [11], (n, state)
    assert [x for op, b, x in o if op == 278][1] == f"op278 winner {wins}", n
    for op, b, x in {(a, b): (a, b, x) for a, b, x in o}.values():
        r = e.parse(op, b)
        assert r[1:] == (True, 1, 0), (n, x, b.hex(), r)
    print("good:", n, state, len(o), "messages")

# final summary: op285 exact (not a byte missing or left over) and with the teams in their place
from gamefiles.emulator import Emulator
from server.match_state import op285

_e = Emulator()
_e.uids = [bytes(16)] + [i.to_bytes(16, "little") for i in range(1, 400)]
for _E in ([], [[5]], [[1, 200], [9, 300, 7]], [[1, 2, 3, 4], [5, 6, 7, 8]], [[1, 2, 3, 4, 5, 6], [7, 8, 9, 10, 11, 12]]):
    _o, *_r = _e.parse(285, op285(1, 0, 0, _E))
    assert _r == [True, 1, 0], (_E, _r)
    _p = _e.read_u64(_o + 0x58)
    assert [_e.read_u32(_p + x) for x in (0xDFE0, 0xDFE4, 0xDFE8)] == [1, 0, 0]
    for _k in range(12):
        _a = _p + 0x268 + 0x1268 * _k
        _j = _e.read_u64(_a + 8)
        _n = _e.read_u32(_a + 0x10) & 0x7FFFFFFF
        assert [(int.from_bytes(_e.read(_j + 0x308 * i + 0x200, 16), "little"), _e.read_u32(_j + 0x308 * i + 0x210)) for i in range(_n)] == [
            (x, _k) for x in (_E[_k] if _k < len(_E) else [])
        ]
print("final summary fine")
