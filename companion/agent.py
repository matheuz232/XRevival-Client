"""The characters (vt 0x47412c0) of the running game."""

from companion.process import B, b1, find, q, rva

K = 0x2D7C724999E26CB9  # [agent+0x348] ^ [agent+0x340] ^ K = movement controller
CHARACTER, WORLD = 0x47412C0, "4c42e88"


def agents():
    return [a for a, _ in find([B + CHARACTER])]


def _is_local(a):
    return b1(a + 0x1732) == 1 and rva(q(q(a + 0xC0))) == WORLD


def local():
    """The player's own character. Copies (for instance on the stack) are left out by asking for a valid world"""
    for a in agents():
        try:
            if _is_local(a):
                return a
        except OSError:
            pass
    raise SystemExit("without a local character")


_known = 0


def local_fast():
    """local() remembering the address, because the sweep takes several seconds; it is checked before using it again"""
    global _known
    try:
        if _known and rva(q(_known)) == "47412c0" and _is_local(_known):
            return _known
    except OSError:
        pass
    _known = local()
    return _known
