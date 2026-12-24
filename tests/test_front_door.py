"""What is answered before the match: the greeting, the answers of the web services and the profile. No sockets are opened."""

import json
import os
import tempfile

from server import front_door, manifest, service_auth, service_profile, web_services
from server.proxy import rd_varint, varint

# frames: varint(length * 2) + contents
for f in (*front_door.GREETING, front_door.frame(3, b"x" * 200)):
    size, start = rd_varint(f, 0)
    assert size >> 1 == len(f) - start, f
for n in (0, 1, 127, 128, 300, 2**31):
    assert rd_varint(varint(n), 0) == (n, len(varint(n)))

# the web services never send the game anywhere outside this computer, except for the names that lead back to it
groups = web_services.parameters({"parameterGroups": ["battlecat-keelSettings,us-staging", "made-up"]})["parameters"]
assert set(groups) == {"battlecat-keelSettings", "us-staging", "made-up"}
assert groups["battlecat-keelSettings"]["fields"]["ProxylistServerAddress"].startswith("127.0.0.1:")
for path in ("/v3/profiles/sessions", "/v3/users/me", "/v3/profiles", "/v1/spaces/x/entities", "/v1/news", "/anything"):
    assert json.dumps(web_services.answer(path, {}))
assert web_services.answer("/v3/profiles/sessions", {})["nameOnPlatform"] == web_services.player_name()

# the list of profiles is empty until the game creates one
request = varint(7)
profile = service_profile.Profile(lambda text: None)
before = profile.handle(1, request)[0]
assert profile.handle(5, request) and len(profile.handle(1, request)[0]) > len(before)
assert service_auth.Auth(lambda text: None).handle(3, b"") == []

# the manifest describes the folder, without the files that change
with tempfile.TemporaryDirectory() as folder:
    os.makedirs(os.path.join(folder, "hunter", "sdf", "pc", "data"))
    for name, text in {
        "version.txt": "main_x_1234_5",
        "a.txt": "abc",
        "b.dll": "",
        "c.pem.orig_dev": "",
        "hunter/sdf/pc/data/sdf.sdfver": "0: 3 500 77\nother\n1: 2 600 88\n",
    }.items():
        with open(os.path.join(folder, name), "w") as f:
            f.write(text)
    m = manifest.build(folder)
assert m["version"] == "main_1234" and m["fileList"] == ["a.txt", "version.txt"], m
assert [(a["id"], a["size"], a["hash"]) for a in m["archives"]] == [(0, 500, "77"), (1, 600, "88")]
print("all fine")
