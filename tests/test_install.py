"""launcher/install: the certificates are made and work, every file the game opens without looking is placed, and uninstalling leaves the folder as it was."""

import os
import ssl
import tempfile

import paths
from launcher import install

# the game closes when one of these is missing
OPENED_BLINDLY = {"certs/servercert.pem", "certs/clientcert.pem", "certs/clientkey.pem"}
assert OPENED_BLINDLY <= {place.replace(os.sep, "/") for _, place, _ in install.CHANGES}


def contents(folder):
    found = {}
    for place, _, names in os.walk(folder):
        for name in names:
            with open(os.path.join(place, name), "rb") as f:
                found[os.path.relpath(os.path.join(place, name), folder)] = f.read()
    return found


with tempfile.TemporaryDirectory() as made, tempfile.TemporaryDirectory() as game:
    here = lambda f: os.path.join(made, os.path.basename(f))
    install.CHANGES = tuple((here(ours), place, suffix) for ours, place, suffix in install.CHANGES)
    install.WEB, install.MATCH, install.CLIENT = (tuple(map(here, pair)) for pair in (install.WEB, install.MATCH, install.CLIENT))
    install.game_open = lambda: False
    paths.load_json, load = lambda *a: dict(domains=["example.com"], web="web.example.com"), paths.load_json
    install.make_certificates()
    paths.load_json = load
    assert install.certificates_ok()
    # the same check the game does: the certificate and the key, opened with its password, go together
    ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_cert_chain(*install.CLIENT, password="1234")
    with open(install.CLIENT[1]) as f:
        assert "ENCRYPTED" in f.readline()

    with open(here("upc_r2_loader64.dll"), "wb") as f:
        f.write(b"ours")
    os.makedirs(os.path.join(game, "certs", "dev"))
    for place in ("upc_r2_loader64.dll", os.path.join("certs", "dev", "ssl_remote_cert.pem")):
        with open(os.path.join(game, place), "wb") as f:
            f.write(b"original")
    before = contents(game)
    install.place_files(game)
    install.place_files(game)  # twice: the originals are not lost
    assert install.files_placed(game)
    assert install.restore(game) == 2
    after = contents(game)
    assert {k: after[k] for k in before} == before
    assert not {k for k in after.keys() - before.keys() if ".orig" not in k}, after.keys()
