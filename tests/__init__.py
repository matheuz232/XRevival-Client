"""The tests keep what they write in a folder of their own: the settings of whoever runs them stay as they were. Only the keys and the place of the game are copied."""

import atexit
import glob
import os
import shutil
import tempfile

if not os.environ.get("FR_STATE_FOLDER"):
    real = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state")
    os.environ["FR_STATE_FOLDER"] = tempfile.mkdtemp(prefix="former_rebel_")
    for file in [*glob.glob(os.path.join(real, "*.pem")), os.path.join(real, "game.json")]:
        if os.path.exists(file):
            shutil.copy(file, os.environ["FR_STATE_FOLDER"])
    atexit.register(shutil.rmtree, os.environ["FR_STATE_FOLDER"], ignore_errors=True)
