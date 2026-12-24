"""respawn_button.py [0|1]: flag "there is a killcam" of the replay manager of the client (byte +0x10, read by Replay:BCClient_ReplayIsAvailableNode).
The killcam needs a recording that the original server used to send; with the flag set the death screen waits for it and shows neither the countdown nor the
respawn button. Same path as node 0xf4ffe0."""

import sys

from companion.process import M, client, d, q, rd, ror, write


def manager():
    v = client()
    if not v:
        return 0
    r = q(v + 0x5D8) ^ q(v + 0x5D0) ^ 0x7ABE9754C3A072E7
    return r and ror(ror(q(r + 0xF20), d(r + 0xF18)), 0x21) & M


def set_killcam(value):
    at = manager() + 0x10
    if rd(at, 1)[0] in (0, 1):
        write(at, bytes([value]))


if __name__ == "__main__":
    set_killcam(int(sys.argv[1]))
