# Builders of the Keel messages.
# Layout of proxy_list.priv_update_connection: FUN_142fb5c70 (deserializer of the client).
# Only builds bytes; it sends nothing.


def leb128(n: int) -> bytes:
    """Unsigned LEB128 varint (same as FUN_140181e70 of the client)."""
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def keel_str(s) -> bytes:
    """String with its length in LEB128 in front (len<=0x3f here)."""
    b = s.encode() if isinstance(s, str) else bytes(s)
    assert len(b) <= 0x3F, "address longer than 63 bytes: the client rejects it (parse req error)"
    return leb128(len(b)) + b


def build_priv_update_connection(session_id32: bytes, servers) -> bytes:
    """
    Body of proxy_list.priv_update_connection, read by FUN_142fb5c70.

      [32 raw bytes]                    # session id/token (FUN_140181770 reads exactly 0x20)
      leb128 N1                         # addresses in the pool
      N1 x { leb128 L (<=0x3f); L bytes }  # pool of strings (addresses)
      leb128 N2                         # entries
      N2 x { leb128 idx(<N1); leb128 A; leb128 B; leb128 sel(<=1); 1 byte D }

    servers: list of dicts {addr:str, A:int, B:int, sel:int(0|1), D:int(0..255)}.
    """
    assert len(session_id32) == 0x20, "session_id has to be exactly 32 bytes"
    # pool of unique addresses, in order of appearance
    pool = []
    idx_of = {}
    for srv in servers:
        a = srv["addr"]
        if a not in idx_of:
            idx_of[a] = len(pool)
            pool.append(a)

    out = bytearray()
    out += session_id32
    out += leb128(len(pool))
    for a in pool:
        out += keel_str(a)
    out += leb128(len(servers))
    for srv in servers:
        out += leb128(idx_of[srv["addr"]])
        out += leb128(int(srv.get("A", 0)))
        out += leb128(int(srv.get("B", 0)))
        sel = int(srv.get("sel", 0))
        assert sel <= 1, "sel has to be 0 or 1 (the client checks sel<=1)"
        out += leb128(sel)
        out += bytes([int(srv.get("D", 0)) & 0xFF])
    return bytes(out)
