#!/usr/bin/env python3
"""Add Look A (header, screens, level meters, keyboard) to a built Helix Floor image. PC only, never shared.

  python stage_look.py BASE.hxf OUT.hxf --donor STOCK.hxf     (BASE.hxf.live.json beside BASE, or HX_LIVE_JSON)

BASE is a Floor 3.80.0 build with the DSP meter and the Focus View pictures. Only Entry 0 changes:
  - segment 1 grows to hold the header module, the reset copy (m4/look_reset.s) and the screen module;
  - segment 2 gets the SDRAM parts appended (font, screen module's far part, meters, boot code), which the reset copy
    puts in place before the reset code zeroes there;
  - segment 3 (the audio core) gets the receive hooks (m4/m0_idle.s) and their three branches;
  - two words: the reset code's call of its zeroing goes by the copy, and the system delay's branch by the boot code
    (m4/look_boot.c), which switches the screens on once the home screen is up, with the RAM loaders' checks.
The output goes through floor_hxf.pack, so the partition guard runs on it."""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from upstream import TOOLS  # noqa: E402
sys.path.insert(0, TOOLS)
import l6ia  # noqa: E402
import patch_amp as pa  # noqa: E402
import floor_hxf  # noqa: E402
import hxf  # noqa: E402,F401
import look_boot as lb  # noqa: E402
import stage_main  # noqa: E402

SEGMENTS = ((0x10000000, 0x1FAA0), (0x10088A30, 0x4290), (0x28000000, 0x156D20), (0x20000000, 0x66C4))
RESET_CALL = (0x10000118, 0x10000144)       # the instruction, and the zeroing it calls
DELAY_SLOT, DELAY_STOCK = 0x28156AF4, 0x1008971D
M0_START_CALL, M0_START_STOCK = 0x200034B4, 0x200007A8          # the stream start's mutex take
M0_STOP_LITERAL, M0_STOP_STOCK = 0x200009B8, 0x200045C9         # the I2S stop pointer the start-up hands out
M0_END_AT, M0_END_STOCK = 0x200009A6, bytes.fromhex("012003b0")  # movs r0, #1; add sp, #12


def bl(at, to):
    """The Thumb-2 BL at `at` to `to`."""
    off = to - (at + 4)
    assert off % 2 == 0 and -(1 << 24) <= off < (1 << 24), (hex(at), hex(to))
    s = off >> 24 & 1
    j1, j2 = (off >> 23 & 1) ^ 1 ^ s, (off >> 22 & 1) ^ 1 ^ s
    return struct.pack("<2H", 0xF000 | s << 10 | off >> 12 & 0x3FF, 0xD000 | j1 << 13 | j2 << 11 | off >> 1 & 0x7FF)


def add(e0, dm_cfg, built=None):
    """Entry 0 with Look A -> (the new bytes, what went where)."""
    segs = stage_main.segments(e0)
    assert tuple((d, n) for _, _, n, d, _ in segs) == SEGMENTS, \
        "not the segments of the expected build: " + str([(hex(d), hex(n)) for _, _, n, d, _ in segs])
    assert segs[-1][4] == len(e0), "bytes after the last segment"
    data = [bytearray(e0[p:p + n]) for _, p, n, _, _ in segs]
    built = built or lb.parts()
    boot, syms = lb.boot(dm_cfg, built)
    reset = lb.reset()
    m0, m0_syms = lb.audio()

    def at(addr, n):
        for k, (base, size) in enumerate(SEGMENTS):
            if base <= addr and addr + n <= base + len(data[k]):
                return data[k], addr - base
        raise SystemExit(f"{addr:#x} not in a segment")

    def swap(addr, want, new):
        seg, o = at(addr, len(want))
        assert bytes(seg[o:o + len(want)]) == want, f"{addr:#x} is not as expected: {bytes(seg[o:o + len(want)]).hex()}"
        seg[o:o + len(new)] = new

    def append(k, addr, code, limit):
        """code at addr, at or after segment k's end, the gap zero."""
        end = SEGMENTS[k][0] + len(data[k])
        assert end <= addr and addr + len(code) <= limit, f"{addr:#x} + {len(code)}: segment {k} ends at {end:#x}"
        data[k] += bytes(addr - end) + code

    # segment 1: header, reset copy, screens (spare local SRAM the live trials ran in; the top 4 KB stay free)
    append(1, *built["header"], lb.RESET_VA)
    append(1, lb.RESET_VA, reset, lb.RESET_END)
    append(1, *built["panel"], 0x10091000)
    # segment 2: the SDRAM parts after the program, for the reset copy
    sdram = [built["font"], built["far"], built["meter"], (lb.VA, boot)]
    spans = sorted((a, a + len(b)) for a, b in sdram)
    assert all(x[1] <= y[0] for x, y in zip(spans, spans[1:])), spans
    assert all(len(b) % 4 == 0 and a % 4 == 0 and 0x29F00000 <= a < 0x2A000000 for a, b in sdram)
    blob = struct.pack("<2I", lb.MAGIC, len(sdram)) + b"".join(struct.pack("<2I", a, len(b) // 4) + b for a, b in sdram)
    assert lb.BLOB_AT == SEGMENTS[2][0] + SEGMENTS[2][1] and lb.BLOB_AT + len(blob) < 0x285A3210
    data[2] += blob
    # segment 3: the audio core's hooks
    append(3, lb.M0_AT, m0, lb.M0_END)
    # the branches
    swap(RESET_CALL[0], bl(*RESET_CALL), bl(RESET_CALL[0], lb.RESET_VA))
    swap(DELAY_SLOT, struct.pack("<I", DELAY_STOCK), struct.pack("<I", syms["lb_delay"] | 1))
    swap(M0_START_CALL, bl(M0_START_CALL, M0_START_STOCK), bl(M0_START_CALL, m0_syms["pre"]))
    swap(M0_STOP_LITERAL, struct.pack("<I", M0_STOP_STOCK), struct.pack("<I", m0_syms["idle"] | 1))
    swap(M0_END_AT, M0_END_STOCK, bl(M0_END_AT, m0_syms["boot"]))
    out = bytearray(e0[:0x34])
    for k, (base, _) in enumerate(SEGMENTS):
        out += struct.pack("<3I", len(data[k]), base, len(out) + 12 + len(data[k])) + data[k]
    struct.pack_into("<I", out, 4, len(out))
    out = l6ia.fix_internal_crcs(bytes(out))
    info = {"boot": lb.VA, "symbols": syms, "m0": m0_syms, "blob": len(blob),
            "segments": [(base, len(d)) for (base, _), d in zip(SEGMENTS, data)]}
    return out, info


def main():
    a = sys.argv[1:]
    if len(a) != 4 or a[2] != "--donor":
        sys.exit(__doc__)
    base, out, stock = a[0], a[1], a[3]
    live = json.load(open(os.environ.get("HX_LIVE_JSON") or base + ".live.json"))
    raw = open(base, "rb").read()
    assert hashlib.md5(raw).hexdigest() == live["hxf_md5"], "the live.json is not this base build's"
    donor = open(stock, "rb").read()
    assert hashlib.md5(donor).hexdigest() == floor_hxf.FLOOR_MD5, "the donor must be the stock Floor 3.80.0 .hxf"
    data, _ = pa.load_l6ia_from_any(base)
    e0 = pa.get_entry_swapped(data, 0)
    new, info = add(e0, int(live["dm_cfg"], 16))
    img, _, _ = l6ia.rebuild_archive(data, {0: new})
    assert pa.get_entry_swapped(img, 0) == new and pa.get_entry_swapped(img, 1) == pa.get_entry_swapped(data, 1)
    count = len(l6ia.parse(data))
    assert len(l6ia.parse(img)) == count
    for i in range(1, count):
        assert pa.get_entry_swapped(img, i) == pa.get_entry_swapped(data, i), f"Entry {i} changed"
    packed = floor_hxf.pack(img, donor)
    open(out, "wb").write(packed)
    live = dict(live, hxf_md5=hashlib.md5(packed).hexdigest())
    json.dump(live, open(out + ".live.json", "w"), indent=1)
    for base_, n in info["segments"]:
        print(f"  segment {base_:#x}: {n:#x} bytes")
    print(f"Entry 0 {len(e0):#x} -> {len(new):#x}; SDRAM parts {info['blob']} bytes; boot code at {info['boot']:#x}")
    print(f"wrote {out}\nPersonal build. MD5 {hashlib.md5(packed).hexdigest()}")


if __name__ == "__main__":
    main()
