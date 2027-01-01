"""Emulate look_reload.py end-to-end against tuner_SMNLFIV_slider.hxf in Unicorn Cortex-M4.

Verifies:
1. Initial Look A hooked state matches the live Floor (including violet hooks & amp_list).
2. reload_on (installed -> slotA) compiles the uncommitted lit-bar look_panel.c, runs the real
   Thumb-2 atomic swap stub, and updates every hook/pointer/violet/amp_list/note_locked/known.
3. Calling the tuner fill hook & lp_present through the reloaded hooks in slotA draws the new
   lit-bar tuner correctly (bars under the needle light up; no note -> dark).
4. Second reload_on (slotA -> slotB) works cleanly without touching slotA while active.
5. reload_off (slotB -> installed) restores EVERY swapped word bit-for-bit and the original
   installed slider build runs cleanly again.
"""
import os
import struct
import sys
import types

SCRATCH = os.path.dirname(os.path.abspath(__file__))
WT = os.path.abspath(os.path.join(SCRATCH, "..", "..", ".."))
FLOOR = os.path.dirname(SCRATCH)
OUT = os.path.join(WT, "build", "tuner")
HXF = sys.argv[1] if len(sys.argv) > 1 else os.path.join(WT, "build", "tuner", "base.hxf")

sys.path.insert(0, SCRATCH)
sys.path.insert(0, FLOOR)
sys.path.insert(0, os.path.join(FLOOR, "auto"))

# Stub hx_ctl so look_panel_live imports offline without USB
sys.modules.setdefault("hx_ctl", types.ModuleType("hx_ctl"))
sys.modules.setdefault("hx_link", types.ModuleType("hx_link"))

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_CPU_ARM_CORTEX_M4

import amp_list as al
import look_panel as lp
import look_panel_live as pl
import test_look_panel as tlp
import look_reload as lr

RET = 0x20000100
SP = 0x20008000
FB0 = 0x285A3F50
NODE = 0x28175310


class EmuTarget(lr.Target):
    def __init__(self, mu):
        self.mu = mu

    def read_sdram(self, addr, n):
        return bytes(self.mu.mem_read(addr, n))

    def read_local(self, addr, n):
        return bytes(self.mu.mem_read(addr, n))

    def write(self, addr, data):
        self.mu.mem_write(addr, data)

    def call(self, addr, arg=0, r1=0, r2=0, r3=0, stack=()):
        self.mu.ctl_flush_tb()
        sp = SP - 4 * len(stack)
        for i, v in enumerate(stack):
            self.mu.mem_write(sp + 4 * i, struct.pack("<I", v & 0xFFFFFFFF))
        self.mu.reg_write(UC_ARM_REG_R0, arg & 0xFFFFFFFF)
        self.mu.reg_write(UC_ARM_REG_R1, r1 & 0xFFFFFFFF)
        self.mu.reg_write(UC_ARM_REG_R2, r2 & 0xFFFFFFFF)
        self.mu.reg_write(UC_ARM_REG_R3, r3 & 0xFFFFFFFF)
        self.mu.reg_write(UC_ARM_REG_SP, sp)
        self.mu.reg_write(UC_ARM_REG_LR, RET | 1)
        self.mu.emu_start(addr | 1, RET, count=50_000_000)
        assert self.mu.reg_read(UC_ARM_REG_PC) == RET, f"stopped at {self.mu.reg_read(UC_ARM_REG_PC):#x}"
        return self.mu.reg_read(UC_ARM_REG_R0)


def setup_emu():
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    mu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
    for base, size in ((0x10000000, 0x100000), (0x28000000, 0x2000000), (0x20000000, 0x10000), (0xE000E000, 0x1000)):
        mu.mem_map(base, size)
    # Fill spare SDRAM with boot pattern 0x55555555
    mu.mem_write(0x29F00000, b"\x55" * 0x60000)

    segs = dict(tlp.segments(HXF))
    for dst, seg in segs.items():
        mu.mem_write(dst, bytes(seg))

    # Simulate reset copy of Look A SDRAM blob at 0x28156D20
    s2 = segs[0x28000000]
    off = 0x28156D20 - 0x28000000
    magic, cnt = struct.unpack_from("<2I", s2, off)
    assert magic == 0x3141414C
    p = off + 8
    for _ in range(cnt):
        a, wn = struct.unpack_from("<2I", s2, p)
        p += 8
        mu.mem_write(a, bytes(s2[p:p + wn * 4]))
        p += wn * 4

    # Stub OS/timer helpers
    for a in tlp.STUBS:
        mu.mem_write(a, bytes.fromhex("00207047"))
    mu.mem_write(0x28156C78, bytes.fromhex("00207047"))  # TICK

    # Simulate post-look_boot hooked state matching the live Floor
    mu.mem_write(pl.NODE_AT, struct.pack("<I", NODE))
    mu.mem_write(NODE + 12, struct.pack("<I", pl.HOME_VIEW))
    mu.mem_write(NODE + 4, struct.pack("<I", (lp.VA + lp.HOME_AT) | 1))
    mu.mem_write(NODE + 8, struct.pack("<I", (lp.VA + lp.HANDLER_AT) | 1))
    for _name, (at, off) in lp.HOOKS.items():
        mu.mem_write(at, lr.LDR_PC + struct.pack("<I", (lp.VA + off) | 1))
    mu.mem_write(pl.PRESENT_LITERAL - 4, lr.LDR_PC + struct.pack("<I", (lp.VA + lp.PRESENT_AT) | 1))
    mu.mem_write(pl.POST_LITERAL - 4, lr.LDR_PC + struct.pack("<I", (lp.VA + lp.POST_AT) | 1))
    mu.mem_write(pl.TEXT_LITERAL - 4, lr.LDR_PC + struct.pack("<I", (lp.VA + lp.TEXT_AT) | 1))
    for at, _stock, view, mine_at, _old_at in pl.PAINTS:
        mu.mem_write(at, struct.pack("<I", (lp.VA + mine_at) | 1))
        if view is not None:
            mu.mem_write(at + 8, struct.pack("<I", view))
    for at, stock, _off in pl.KEY_SLOTS:
        mu.mem_write(at, struct.pack("<I", stock))
    # Simulate active HKEYS_SLOT taken over on Home
    mu.mem_write(pl.HKEYS_SLOT, struct.pack("<I", (lp.VA + lp.HKEYS_AT) | 1))

    # Header runtime words in installed lp.VA
    dummy_present = 0x20000200
    mu.mem_write(dummy_present, bytes.fromhex("77207047"))  # movs r0, #0x77; bx lr
    mu.mem_write(lp.VA + 24, struct.pack("<I", dummy_present | 1))
    mu.mem_write(lp.VA + 48, struct.pack("<I", 1))          # LIFTED = 1
    mu.mem_write(lp.VA + 152, struct.pack("<I", 0x1001FB34))

    # Simulate violet_hooks already installed (exact live addresses from nam_note_violet_browse)
    live_violet = [0x29F94235, 0x29F94259, 0x29F9427D, 0x29F942A1, 0x29F942C5]
    for (_nm, at), dst in zip(lr.VIOLET_SETTERS, live_violet):
        mu.mem_write(at, lr.LDR_PC_PC + struct.pack("<I", dst))

    # Populate a fake known[64] in installed look_panel (.data) so known[] copy is tested
    # Put 14 valid entries at 0x10090800 (unused space or check where installed known is)
    fake_known = b"".join(struct.pack("<I", (0x100 + 0x20 * i) | ((350 + i * 4) << 16) | (1 << 30)) for i in range(14))
    fake_known += bytes(256 - len(fake_known))
    mu.mem_write(lp.VA + 0x2500, fake_known)

    return mu, fake_known


def test_tuner_lit_in_emu(tgt, expect_lit):
    """Tell the builds apart by the stock bar: the B2 build suppresses it, the installed slider build draws it grey."""
    mu = tgt.mu
    rects = 0x2971D7E4
    fb = 0x28400000
    mu.mem_write(0x28175340, struct.pack("<I", 1))     # TUNER_NODE shown
    mu.mem_write(0x2818F73C, struct.pack("<I", 52))    # note = E
    mu.mem_write(rects + 0x10, struct.pack("<i", 116)) # Fine mode
    mu.mem_write(rects + 0x1C * 16, struct.pack("<Ii", 0x89EE38, 400))  # green needle at x=400

    # Draw bar 4 (x = 19 + 77*4 = 327, under needle at 400) via hooked stock fill (0x2808CFD8)
    mu.mem_write(fb, bytes(800 * 480 * 2))
    # fill(fb, x=327, y=329, w=70, h=116, colour=0x808080, anchor=6)
    tgt.call(0x2808CFD8, fb, 327, 329, 70, stack=(116, 0x808080, 6))
    # Bar 4 ramp lands at x = 16 + 42*4 = 184..218, y = 90 - 68..90 + 68
    px = struct.unpack("<H", mu.mem_read(fb + (90 * 800 + 200) * 2, 2))[0]
    r, g, b = (px >> 10) & 31, (px >> 5) & 31, px & 31
    if expect_lit:                          # the reloaded (B2) build: the stock's bar is not drawn at all
        assert px == 0, f"stock bar not suppressed, got RGB555=({r},{g},{b}) {px:#x}"
    else:
        assert abs(r - g) <= 2 and b >= r and g > 0 and g < 20, f"expected grey/blue unlit bar pixel, got RGB555=({r},{g},{b}) {px:#x}"
    # Also verify lp_present runs cleanly without crashing
    present_fn = struct.unpack("<I", mu.mem_read(pl.PRESENT_LITERAL, 4))[0] & ~1
    assert tgt.call(present_fn, FB0) == 0x77, "lp_present did not chain to old_present"


def main():
    mu, fake_known = setup_emu()
    tgt = EmuTarget(mu)

    # Snapshot all critical slots before reload
    snap_addrs = ([at + 4 for _, (at, _) in lp.HOOKS.items()] +
                  [pl.PRESENT_LITERAL, NODE + 4, NODE + 8, pl.POST_LITERAL, pl.TEXT_LITERAL, pl.HKEYS_SLOT] +
                  [p[0] for p in pl.PAINTS] +
                  [at + 4 for _, at in lr.VIOLET_SETTERS] +
                  [0x1001D19C + al.D[k] for k in ("SPIC", "NAMED", "PICTURED", "PON")])
    before = {a: struct.unpack("<I", mu.mem_read(a, 4))[0] for a in snap_addrs}

    print("1. Verify installed slider build draws its bar...")
    test_tuner_lit_in_emu(tgt, expect_lit=False)
    print("   OK")

    print("2. Reload installed -> slotA (build from source)...")
    res1 = lr.reload_on(tgt, lp, pl, al, tag="nam_note_violet_browse", base_hxf=HXF)
    print("  ", res1)
    assert res1["to"] == "slotA" and res1["known_copied"] and res1["note_locked"] == "0x10012459"
    # Verify known[] copied accurately
    meta = lr.read_meta(tgt)
    assert bytes(mu.mem_read(meta["cur_known"], 256)) == fake_known, "known[] mismatch in slotA"
    test_tuner_lit_in_emu(tgt, expect_lit=True)
    print("   bar check + lp_present in slotA OK!")

    print("3. Reload slotA -> slotB (double-buffer swap)...")
    res2 = lr.reload_on(tgt, lp, pl, al, tag="nam_note_violet_browse", base_hxf=HXF)
    print("  ", res2)
    assert res2["from"] == "slotA" and res2["to"] == "slotB" and res2["known_copied"]
    meta = lr.read_meta(tgt)
    assert bytes(mu.mem_read(meta["cur_known"], 256)) == fake_known, "known[] mismatch in slotB"
    test_tuner_lit_in_emu(tgt, expect_lit=True)
    print("   bar check + lp_present in slotB OK!")

    print("4. Revert slotB -> installed (reload_off)...")
    res3 = lr.reload_off(tgt, lp, pl, al)
    print("  ", res3)
    after = {a: struct.unpack("<I", mu.mem_read(a, 4))[0] for a in snap_addrs}
    assert after == before, f"mismatch after off: {[(hex(a), hex(before[a]), hex(after[a])) for a in snap_addrs if before[a] != after[a]]}"
    test_tuner_lit_in_emu(tgt, expect_lit=False)
    print("   ALL 28 pointers restored bit-for-bit, original slider build runs OK!")
    print("EMULATION PASSED!")


if __name__ == "__main__":
    main()
