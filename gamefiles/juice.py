"""Reader of "juice", the text form of the game's data sheets.

Type name < uid=... > : parent
{
    field value
    field < uid=... > = target TARGET_UID
    list
    {
        Type name
        {
"""

import re

HEAD = re.compile(
    r"""(?P<kind>\w+)
    (?:\s+(?P<name>"(?:[^"\\]|\\.)*"|[^\s"<=:]\S*))?
    (?:\s+(?P<label>[A-Za-z_]\w*))?
    (?:\s+<\s*uid=(?P<uid>[0-9A-F]{32})\s*>)?
    (?:\s*=\s*(?P<target>"(?:[^"\\]|\\.)*"|\S+)(?:\s+(?P<target_uid>[0-9A-F]{32}))?)?
    (?:\s*:\s*(?P<parent>"(?:[^"\\]|\\.)*"|\S+))?\s*$""",
    re.X,
)
TEXT_ID = re.compile(r"guid = #([0-9A-F]{32})")
TEXT_BODY = re.compile(r'lineVersion = (-?\d+), text = \\"(.*)\\"', re.S)


def unquote(s):
    return s[1:-1] if s and s[0] == '"' else s


class Sheet:
    """One definition, or one block inside it."""

    __slots__ = ("kind", "name", "uid", "target", "target_uid", "parent", "value", "items")

    def __init__(self, line):
        m = HEAD.match(line)
        self.kind = m["kind"] if m else line.split(None, 1)[0]
        self.name = unquote(m["name"]) if m else None
        self.uid, self.target_uid = (m["uid"], m["target_uid"]) if m else (None, None)
        self.target, self.parent = (unquote(m["target"]), unquote(m["parent"])) if m else (None, None)
        rest = line.split(None, 1)
        self.value = m["label"] if m and m["label"] else unquote(rest[1].strip()) if len(rest) > 1 else ""
        self.items = []

    def child(self, kind):
        return next((x for x in self.items if x.kind == kind), None)


def parse(source):
    """Every top level definition of a file."""
    top, stack, last = [], [], None
    for raw in source.replace("\r", "").split("\n"):
        line = raw.strip()
        if not line or line.startswith(("include ", "//")):
            continue
        if line == "{":
            stack.append(last)
        elif line == "}":
            if stack:
                stack.pop()
        else:
            last = Sheet(line)
            (stack[-1].items if stack and stack[-1] else top).append(last)
    return top


def enum(source, name):
    """Names of an enum of a .fruit file, in order."""
    body = re.search(r"enum %s\b[^{]*\{(.*?)\n\s*\}" % name, source, re.S)[1]
    body = re.sub(r"<[^>]*>|//[^\n]*", "", body)
    return re.findall(r"^\s*([A-Za-z_]\w*)", body, re.M)


def defaults(source):
    """Default values of the plain fields of a .fruit file."""
    return dict(re.findall(r"^\s*(?:float|int|bool|uint)\s+(my\w+)\s+([-\w.]+)", source, re.M))


class Library:
    """Definitions by name and by uid, with inheritance."""

    def __init__(self, archive, names, nested=()):
        """nested: kinds that are also indexed when they are inside another definition"""
        self.by_name, self.by_uid, self.by_kind, self.defaults = {}, {}, {}, {}
        for n in names:
            top = parse(archive.read(n).decode("utf-8", "replace"))
            pending = [(sheet, True) for sheet in reversed(top)]
            while pending:
                sheet, outer = pending.pop()
                if nested:
                    pending += [(x, False) for x in reversed(sheet.items)]
                if sheet.name is None or not outer and sheet.kind not in nested:
                    continue
                self.by_name.setdefault(sheet.name.lower(), {}).setdefault(sheet.kind, sheet)
                self.by_kind.setdefault(sheet.kind, []).append(sheet)
                if sheet.uid:
                    self.by_uid[sheet.uid] = sheet

    def named(self, name, kind=None):
        """A definition by name; different kinds can share it."""
        found = self.by_name.get((name or "").lower()) or {}
        return found.get(kind) or next(iter(found.values()), None)

    def get(self, sheet, field):
        """A field of a definition, or of the nearest ancestor that has it."""
        for _ in range(20):
            if sheet is None:
                return None
            found = sheet.child(field)
            if found is not None:
                return found
            sheet = self.named(sheet.parent, sheet.kind.removeprefix("my"))
        return None

    def value(self, sheet, field, default=None):
        found = self.get(sheet, field)
        return found.value if found is not None and found.value != "" else self.defaults.get(field, default)

    def number(self, sheet, field, default=0.0):
        value = self.value(sheet, field)
        try:
            return float(value) if value is not None else default
        except ValueError:
            return default

    def text(self, sheet, field):
        """Key of a text in the language packs."""
        found = TEXT_ID.search(self.value(sheet, field) or "")
        return found and found[1]

    def original_text(self, sheet, field):
        """(version, English) of a text as the sheet has it"""
        found = TEXT_BODY.search(self.value(sheet, field) or "")
        return [int(found[1]), found[2]] if found else [0, ""]

    def items(self, sheet, field):
        found = self.get(sheet, field) if sheet is not None else None
        return found.items if found is not None else []

    def target(self, sheet, field):
        """The definition a field points at, or the one written in place."""
        found = self.get(sheet, field)
        if found is None:
            return None
        return self.by_uid.get(found.target_uid) if found.target_uid else found if found.parent or found.items else None

    def target_uid(self, sheet, field):
        found = self.get(sheet, field)
        return found.target_uid if found is not None else None
