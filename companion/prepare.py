"""prepare.py [LAYER]: started by the helper as soon as the character is alive (op3). It makes the match playable:
switches on the layer of the map, asks for the equipment and releases what is still locked. It only writes in the memory of the open game."""

import ctypes
import os
import sys
import time

import paths

ORDERS = paths.state("orders.txt")
START = time.time()


def ask(order, patience=None):
    """an order to the server, once the helper has taken the previous one. patience = seconds to wait for that"""
    limit = patience and time.time() + patience
    while os.path.exists(ORDERS):
        if limit and time.time() > limit:
            return False
        time.sleep(0.05)
    with open(ORDERS + ".tmp", "w") as f:
        f.write(order)
    os.replace(ORDERS + ".tmp", ORDERS)
    return True


def main(layer):
    from companion import map_layer, process, respawn_button, unlock

    def step(what, f, *a):
        if not process.alive():
            sys.exit("the game has closed")  # going on would send orders to the next match
        try:
            f(*a)
            done = True
        except (Exception, SystemExit) as e:
            done = repr(e)
        print(f"{time.time() - START:5.1f}s {what}: {'done' if done is True else done}", flush=True)
        return done is True

    k = ctypes.windll.kernel32
    k.CreateMutexW.restype = ctypes.c_void_p
    turn = ctypes.c_void_p(k.CreateMutexW(None, False, "former_rebel_prepare"))  # one at a time: two at once step on each other
    k.WaitForSingleObject(turn, 120000)
    step("map layer", map_layer.show, layer)
    step("equipment", ask, "equip")  # everything in choice.json; the server delivers it (server/equipment.py)
    step("ability slots", unlock.ability_slots)
    step("respawn button", respawn_button.set_killcam, 0)
    step("reloading", unlock.reloading)
    for _ in range(5):
        if step("walking", unlock.walking):
            break
        time.sleep(2)


if __name__ == "__main__":
    main(sys.argv[1])
