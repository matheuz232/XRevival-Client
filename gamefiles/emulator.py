"""Runs the message classes of the game (Unicorn, over the parts of its program in memory) to create, write and read match messages.

    e = Emulator()
    message = e.new(147)
    e.write(message + 0x18, uid)
    data = e.serialize(message)
    message, ok, valid, left = e.parse(147, data)

Nothing of the game runs on the processor: only its serializers, inside the emulator.

Besides the licence of the project, this file can be used under the GNU GPL, version 2 or later, which is that of Unicorn (THIRD_PARTY.md)."""

import re
import struct

from capstone import CS_ARCH_X86, CS_MODE_64, Cs
from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_HOOK_MEM_INVALID, UC_MEM_FETCH_UNMAPPED, UC_MODE_64, Uc, UcError
from unicorn.x86_const import UC_X86_REG_GS_BASE, UC_X86_REG_R8, UC_X86_REG_R9, UC_X86_REG_RAX, UC_X86_REG_RCX, UC_X86_REG_RDX, UC_X86_REG_RIP, UC_X86_REG_RSP

import paths
from gamefiles import image, memory
from gamefiles.wire import varint

HEAP, HEAP_SIZE = 0x10000000, 0x8000000
STACK, STACK_SIZE = 0x7000000, 0x200000
TRAP = 0x6000000  # calls to these addresses are answered here
THREAD = 0x5000000
ARGUMENTS = (UC_X86_REG_RCX, UC_X86_REG_RDX, UC_X86_REG_R8, UC_X86_REG_R9)

# Offsets in the module
ALLOCATE = {0x349DA60, 0x349E180, 0x2E4AFE0, 0x2D85300}
ALLOCATE_ALIGNED = 0x2E4AFE0
RELEASE = {0x349DA90, 0x349E1A0, 0x2E649C0}
SCAN_TEXT = 0x439CE38  # __stdio_common_vsscanf
CLOCK = 0x27F86E0
CPU_FEATURES = 0x6A20720  # __isa_available
# GetLastError and SetLastError in the C library: where they are called and where they come back. There is no error to keep here, and skipping them
# spares reading the code of the packer, which wraps both calls
WINDOWS_CALLS = {0x43BBB0B: 0x43BBB11, 0x43BBBA9: 0x43BBBAF}
TYPE_NAME = 0x4380998  # type_info::name, called by the registration of every message
FACTORIES = (0x25881E0, 0x258CA47)
FACTORIES_INLINE = ((0x2120000, 0x2138000), (0x2169CC0, 0x21705D6))
CODE = (0x1000, 0x4400000)
MESSAGE_IDS = "message_ids.json"


def find_message_ids(module):
    """Global variable that keeps the number of each message: number. Every registration calls type_info::name and stores the number."""
    start, end = CODE
    code, sites, p = module[start:end], [], -1
    while (p := code.find(b"\xe8", p + 1)) >= 0:
        at = start + p
        if at + 5 + struct.unpack_from("<i", code, p + 1)[0] == TYPE_NAME:
            sites.append(at)
    found = {}
    for k, at in enumerate(sites):
        limit = sites[k + 1] if k + 1 < len(sites) and sites[k + 1] - at < 0x400 else at + 0x200
        for m in re.finditer(rb"\x66(?:\x44)?\x89[\x05\x0d\x15\x1d\x2d\x35\x3d](....)", module[at:limit], re.S):
            where = at + m.end() + struct.unpack("<i", m[1])[0]
            if 0x6000000 < where < 0x8000000:
                found[where] = struct.unpack_from("<H", module, where)[0]
                break
    return found


class Emulator:
    def __init__(self, makers=()):
        """makers: what factories() finds, for the messages that are known beforehand. Without them the whole program is needed"""
        self.image = image.current()
        self.base = self.image.base
        self.cpu = cpu = Uc(UC_ARCH_X86, UC_MODE_64)
        for at, part in self.image.parts.items():
            cpu.mem_map(self.base + at, (len(part) + 0xFFF) & ~0xFFF)
            cpu.mem_write(self.base + at, part)
        cpu.mem_map(HEAP, HEAP_SIZE)
        cpu.mem_map(STACK, STACK_SIZE)
        cpu.mem_map(TRAP, 0x1000)
        cpu.mem_write(TRAP, b"\xc3" * 0x1000)
        cpu.mem_map(THREAD, 0x10000)
        cpu.reg_write(UC_X86_REG_GS_BASE, THREAD)
        cpu.mem_write(THREAD + 0x58, struct.pack("<Q", THREAD + 0x1000))
        cpu.mem_write(THREAD + 0x1000, struct.pack("<Q", THREAD + 0x4000) * 64)
        self.top, self.uids = HEAP + 0x1000, [bytes(16)]
        self.input, self.position, self.writing, self.error = b"", 0, False, None
        self.makers = dict(makers)
        for at in ALLOCATE | RELEASE:
            cpu.hook_add(UC_HOOK_CODE, self._memory, None, self.base + at, self.base + at)
        cpu.hook_add(UC_HOOK_CODE, self._trap, None, TRAP, TRAP + 0x100)
        cpu.hook_add(UC_HOOK_CODE, self._scan_text, None, self.base + SCAN_TEXT, self.base + SCAN_TEXT)
        cpu.hook_add(UC_HOOK_CODE, lambda *_: self._return(1000), None, self.base + CLOCK, self.base + CLOCK)
        for at, back in WINDOWS_CALLS.items():
            cpu.hook_add(UC_HOOK_CODE, lambda *a: cpu.reg_write(UC_X86_REG_RIP, a[-1]), self.base + back, self.base + at, self.base + at)
        cpu.hook_add(UC_HOOK_MEM_INVALID, self._invalid)
        # Stream: reader at +0, buffer at +0x4078, position at +0x4080, capacity at +0x4084
        self.stream, self.buffer = self.allocate(0x5000), self.allocate(0x100000)
        reader, table = self.allocate(0x40), self.allocate(0x80)
        self.write_u64(self.stream, reader)
        self.write_u64(reader, table)
        for k in range(16):
            self.write_u64(table + 8 * k, TRAP + 0x10)
        self.write_u64(self.stream + 0x4078, self.buffer)
        self.write_u32(self.stream + 0x4084, 0x100000)
        uid_table, table = self.allocate(0x40), self.allocate(0x80)
        self.write_u64(uid_table, table)
        self.write_u64(table + 8, TRAP + 0x20)
        self.context = self.allocate(0x40)
        self.write(self.context, struct.pack("<4Q", 0, uid_table, 0, 0))
        self.write_u32(self.base + CPU_FEATURES, 1)  # SSE2: Unicorn has no AVX

    # Memory
    def allocate(self, size):
        at = self.top
        self.top = (at + size + 31) & ~15
        return at

    def write(self, at, data):
        self.cpu.mem_write(at, bytes(data))

    def read(self, at, size):
        return bytes(self.cpu.mem_read(at, size))

    def write_u64(self, at, value):
        self.write(at, struct.pack("<Q", value & 2**64 - 1))

    def write_u32(self, at, value):
        self.write(at, struct.pack("<I", value & 0xFFFFFFFF))

    def read_u64(self, at):
        return struct.unpack("<Q", self.read(at, 8))[0]

    def read_u32(self, at):
        return struct.unpack("<I", self.read(at, 4))[0]

    def read_text(self, at, limit=400):
        return self.read(at, limit).split(b"\0")[0].decode("latin1")

    def write_string(self, at, text):
        """The string of the game: up to 14 characters in place, longer ones behind a pointer."""
        data = text.encode()
        if len(data) < 15:
            self.write(at, data.ljust(16, b"\0"))
        else:
            copy = self.allocate(len(data) + 1)
            self.write(copy, data + b"\0")
            self.write(at, struct.pack("<QIHBB", copy, len(data), 0, 0, 0x80))

    def write_array(self, at, pointer, count):
        self.write(at, struct.pack("<QII", pointer, count, count))

    # Answers to what the serializers call
    def _return(self, value):
        sp = self.cpu.reg_read(UC_X86_REG_RSP)
        self.cpu.reg_write(UC_X86_REG_RAX, value)
        self.cpu.reg_write(UC_X86_REG_RSP, sp + 8)
        self.cpu.reg_write(UC_X86_REG_RIP, self.read_u64(sp))

    def _memory(self, cpu, address, *_):
        at = address - self.base
        if at in RELEASE:
            return self._return(0)
        size = cpu.reg_read(UC_X86_REG_RCX)
        if at == ALLOCATE_ALIGNED:
            size = max(size, cpu.reg_read(UC_X86_REG_RDX) & 0xFFFFFF)
        self._return(self.allocate(size & 0xFFFFFF))

    def _scan_text(self, cpu, *_):
        """sscanf(options, text, limit, format, locale, arguments), only for whole numbers"""
        text, form = self.read_text(cpu.reg_read(UC_X86_REG_RDX)), self.read_text(cpu.reg_read(UC_X86_REG_R9))
        arguments = self.read_u64(cpu.reg_read(UC_X86_REG_RSP) + 0x30)
        sizes = re.findall(r"%\d*(h*)[ud]", form)
        found = re.match(re.sub(r"%\d*h*[ud]", r"(-?\\d+)", form), text)
        for k, (short, value) in enumerate(zip(sizes, found.groups() if found else ())):
            self.write(self.read_u64(arguments + 8 * k), (int(value) & 0xFFFFFFFF).to_bytes(4, "little")[: 2 if short else 4])
        self._return(len(sizes) if found else 0)

    def _trap(self, cpu, address, *_):
        if address == TRAP:
            cpu.emu_stop()
        elif address == TRAP + 0x10:  # read bytes
            target, size = cpu.reg_read(UC_X86_REG_RDX), cpu.reg_read(UC_X86_REG_R8) & 0xFFFFFFFF
            data = self.input[self.position : self.position + size]
            self.position += size
            self.write(target, data)
            self._return(len(data))
        elif address == TRAP + 0x20:  # identifiers travel as an index into the table of op26
            target = cpu.reg_read(UC_X86_REG_RDX)
            if self.writing:
                uid = self.read(target, 16)
                if uid not in self.uids:
                    self.uids.append(uid)
                data, position = varint(self.uids.index(uid)), self.read_u32(self.stream + 0x4080)
                self.write(self.buffer + position, data)
                self.write_u32(self.stream + 0x4080, position + len(data))
                return self._return(1)
            value = shift = 0
            while self.position < len(self.input):
                byte = self.input[self.position]
                self.position += 1
                value |= (byte & 0x7F) << shift
                shift += 7
                if byte < 0x80:
                    break
            known = value < len(self.uids)
            if known:
                self.write(target, self.uids[value])
            self._return(int(known))

    def _invalid(self, cpu, kind, address, *_):
        inside = self.base <= address < self.base + memory.SIZE
        if kind == UC_MEM_FETCH_UNMAPPED and address > 0x7FF000000000 and not inside:  # Windows API: come back doing nothing
            cpu.mem_map(address & ~0xFFF, 0x2000)
            cpu.mem_write(address & ~0xFFF, b"\xc3" * 0x2000)
            return True
        self.error = f"access to {address:x} at {cpu.reg_read(UC_X86_REG_RIP) - self.base:x}"
        return False

    # Calls
    def call(self, function, *arguments, limit=20000000):
        sp = STACK + 0x180000
        self.write_u64(sp, TRAP)
        self.cpu.reg_write(UC_X86_REG_RSP, sp)
        self.error = None
        for register, value in zip(ARGUMENTS, arguments):
            self.cpu.reg_write(register, value)
        try:
            self.cpu.emu_start(self.base + function if function < self.base else function, TRAP, count=limit)
        except UcError as e:
            raise RuntimeError(f"{e} {self.error}") from e
        rip = self.cpu.reg_read(UC_X86_REG_RIP)
        if rip != TRAP:
            raise RuntimeError(f"does not end, rip={rip - self.base:x}")
        return self.cpu.reg_read(UC_X86_REG_RAX)

    def factories(self):
        """Number of message: ("function", what builds its factory) or ("table", virtual table of its factory)"""
        module, saved = self.image.parts[0], paths.load_json(paths.state(MESSAGE_IDS))
        if saved is None:
            saved = {str(k): v for k, v in find_message_ids(module).items()}
            paths.save_json(paths.state(MESSAGE_IDS), saved)
        ids = {int(k): v for k, v in saved.items()}
        decoder = Cs(CS_ARCH_X86, CS_MODE_64)

        def instructions(start, end):
            for i in decoder.disasm(module[start:end], start):
                target = re.search(r"rip \+ (0x\w+)", i.op_str)
                yield i, i.address + i.size + int(target[1], 16) if target else None

        current = None
        for i, target in instructions(*FACTORIES):
            if i.mnemonic == "mov" and target in ids and i.op_str.startswith("word ptr [rip"):
                current = ids[target]
            elif i.mnemonic == "call" and current is not None and i.op_str.startswith("0x"):
                self.makers[current] = ("function", int(i.op_str, 16))
                current = None
        for part in FACTORIES_INLINE:
            current = None
            for i, target in instructions(*part):
                if i.mnemonic == "movzx" and target in ids:
                    current = ids[target]
                elif i.mnemonic == "lea" and i.op_str.startswith("rcx") and target and 0x4C00000 < target < 0x4E00000 and current is not None:
                    self.makers[current] = ("table", target)
                    current = None
        return self.makers

    # Messages
    def new(self, number):
        if number not in self.makers:
            self.factories()
        kind, at = self.makers[number]
        table = self.read_u64(self.call(at)) if kind == "function" else self.base + at
        factory = self.allocate(0x40)
        self.write_u64(factory, table)
        return self.call(self.read_u64(table + 8), factory)

    def _archive(self, writing):
        at = self.allocate(0x200)
        self.write_u64(at + 0xB8, self.stream)
        self.write_u64(at + 0xC0, self.context)
        self.write(at + 0xF0, bytes(16))
        self.write(at + 0xF5, bytes([0xFF, writing]))
        return at

    def serialize(self, message):
        self.writing = True
        self.write_u32(self.stream + 0x4080, 0)
        archive = self._archive(1)
        self.call(self.read_u64(self.read_u64(message) + 8), message, archive)
        if self.read(archive + 0xFA, 1) != b"\0":
            raise RuntimeError("the message cannot be written")
        return self.read(self.buffer, self.read_u32(self.stream + 0x4080))

    def parse(self, number, data):
        """(message, ok, valid, bytes left). Less than zero left: the message is too short and the game would hang up."""
        self.writing, self.input, self.position = False, data, 0
        self.write_u32(self.stream + 8, len(data))
        message, archive = self.new(number), self._archive(0)
        table = self.read_u64(message)
        self.call(self.read_u64(table + 8), message, archive)
        ok = self.read(archive + 0xFA, 1) == b"\0"
        valid = self.call(self.read_u64(table + 0x10), message) & 0xFF if ok else None
        return message, ok, valid, len(data) - self.position

    def uid_message(self):
        """Body of op26: every identifier used so far"""
        pairs = (struct.unpack("<QQ", x) for x in self.uids)
        return varint(0) + varint(len(self.uids)) + b"".join(varint(low) + varint(high) for high, low in pairs)
