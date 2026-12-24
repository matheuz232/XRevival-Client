"""Builds data/services.json: the addresses and identifiers the game was built with, read from its own module. The local server answers under them.

web = host of the web services; domains = the ones that have to lead to this computer; protocol = name agreed in the TLS of the match;
company and platform = what the game expects to see in an account."""

import re

import paths
from gamefiles import image

SIGNS = dict(
    web=rb"\0(?:\{env\})?(public-[a-z]+\.[a-z]+\.com)\0",
    company=rb"-pks\.[a-z]+\.([a-z]+)\.com\0",
    protocol=rb"\0([a-z]+\.[a-z]+\.keel/)\0",
    platform=rb"gifting_service_(?!client)([a-z]+)\0",
)


def read(module):
    found = {}
    for name, sign in SIGNS.items():
        m = re.search(sign, module)
        if not m:
            raise ValueError(f"{name} is not in the module: is it the last version of the game?")
        found[name] = m[1].decode()
    company = found["company"]
    return found | dict(domains=[f"{company}.com", found["web"].split(".", 1)[1], f"{company}.org"])


if __name__ == "__main__":
    image.receive()
    paths.save_json(paths.data("services.json"), read(image.current().everything()), indent=1)
