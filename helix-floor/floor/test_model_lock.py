"""Emulator test of m4/model_lock.bin: the NAM Model lock (a pre-filter in front of dm_event). Run directly:

  python test_model_lock.py

The stock calls (SEL_BLOCK, PRESET_OBJ, BLOCK_DESC, memset) are stubs; every call must come at an 8-byte aligned sp.
"""
import os
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
                               UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R12, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC)

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = open(os.path.join(HERE, "m4", "model_lock.bin"), "rb").read()
BASE = 0x29F22000
TARGET = 0x1001F82F                        # the old dm_event (thumb)
RET = 0x20000101
SCREEN0, STATE60, STORED = 0x281737D8, 0x281852B4, 0x281EE64C
STUBS = {0x281043E8: "sel", 0x28155F34: "memset", 0x28114A1C: "obj", 0x28148CC8: "desc_unused", 0x28148CCC: "desc"}
DATA = BASE + 0x340
OLDPAINT = 0x20000200               # a stub of the old paint: movs r0, #0x77; bx lr
FB0, PAD_X, PAD_Y = 0x285A3F50, 101, 448
PAD = [0x07C, 0x0C6, 0x082, 0x082, 0x1FF, 0x1FF, 0x1EF, 0x1EF, 0x1FF, 0x1FF]


def machine():
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for b, s in ((0x10000000, 0x100000), (0x28000000, 0x2000000), (0x20000000, 0x10000)):
        mu.mem_map(b, s)
    mu.mem_write(BASE, CODE)
    mu.mem_write(DATA, struct.pack("<I", TARGET | 1))
    mu.mem_write(DATA + 16, struct.pack("<I", OLDPAINT | 1))
    mu.mem_write(OLDPAINT, b"w pG")
    for a in list(STUBS) + [TARGET, RET - 1]:
        mu.mem_write(a, b"\x70\x47")
    st = {"calls": [], "sel": 5, "pids": {5: 380}, "ev": 0x20001000}

    def hook(mu, addr, size, _):
        name = STUBS.get(addr)
        if not name:
            return
        assert mu.reg_read(UC_ARM_REG_SP) % 8 == 0, f"{name}: sp not 8-byte aligned"
        st["calls"].append(name)
        if name == "sel":
            mu.reg_write(UC_ARM_REG_R0, st["sel"])
        elif name == "obj":
            mu.reg_write(UC_ARM_REG_R0, 0x20006000)
        elif name == "desc":
            bid, d = mu.reg_read(UC_ARM_REG_R1), mu.reg_read(UC_ARM_REG_R2)
            pid = st["pids"].get(bid)
            if pid is None:
                mu.reg_write(UC_ARM_REG_R0, 0xFFFFFFFF)
                return
            mu.mem_write(d, struct.pack("<I", (pid << 8) & 0xFFFFFFFF) + bytes([pid >> 24]))
            mu.reg_write(UC_ARM_REG_R0, 0)

    mu.hook_add(UC_HOOK_CODE, hook)
    mu.mem_write(SCREEN0, struct.pack("<I", 1))
    mu.mem_write(STATE60, b"\x00")
    mu.mem_write(STORED, struct.pack("<I", 9))

    def send(cls, code, value=0):
        """Post one event; returns "pass" (continued at the old target, r0 the event, lr the poster's) or "swallow"."""
        mu.mem_write(st["ev"], bytes([cls, code, 0, 0]) + struct.pack("<I", value))
        st["calls"].clear()
        regs = {UC_ARM_REG_R0: st["ev"], UC_ARM_REG_LR: RET, UC_ARM_REG_SP: 0x20008000, UC_ARM_REG_R4: 0x44, UC_ARM_REG_R5: 0x55,
                UC_ARM_REG_R6: 0x66}
        for r, v in regs.items():
            mu.reg_write(r, v)
        # run until the old target (a pass) or the poster's return address (a swallow)
        stop = {TARGET & ~1, RET & ~1}
        seen = {"hit": None}

        def stophook(mu, addr, size, _):
            if addr in stop and seen["hit"] is None:
                seen["hit"] = addr
                mu.emu_stop()
        h = mu.hook_add(UC_HOOK_CODE, stophook)
        mu.emu_start(BASE | 1, 0, count=100000)
        mu.hook_del(h)
        assert seen["hit"] is not None, "ran away"
        if seen["hit"] == TARGET & ~1:
            assert mu.reg_read(UC_ARM_REG_R0) == st["ev"], "a pass must keep r0 (the event)"
            assert mu.reg_read(UC_ARM_REG_LR) == RET, "a pass must keep the poster's lr"
            assert mu.reg_read(UC_ARM_REG_SP) == 0x20008000, "a pass must leave sp as it came"
            for r, v in ((UC_ARM_REG_R4, 0x44), (UC_ARM_REG_R5, 0x55), (UC_ARM_REG_R6, 0x66)):
                assert mu.reg_read(r) == v, "a pass must keep r4-r6"
            return "pass"
        assert mu.reg_read(UC_ARM_REG_SP) == 0x20008000
        for r, v in ((UC_ARM_REG_R4, 0x44), (UC_ARM_REG_R5, 0x55), (UC_ARM_REG_R6, 0x66)):
            assert mu.reg_read(r) == v, "a swallow must keep r4-r6"
        assert mu.reg_read(UC_ARM_REG_R0) == 0
        return "swallow"

    def bits():
        return struct.unpack("<3I", bytes(mu.mem_read(DATA + 4, 12)))

    def paint(fb):
        """The wrapped frame present: returns the old present's result; it must run once, after the drawing, with the frame."""
        st["calls"].clear()
        st["old"] = []
        for r, v in ((UC_ARM_REG_R0, fb), (UC_ARM_REG_R1, 0x2818C21C), (UC_ARM_REG_LR, RET), (UC_ARM_REG_SP, 0x20008000),
                     (UC_ARM_REG_R4, 0x44), (UC_ARM_REG_R5, 0x55), (UC_ARM_REG_R6, 0x66), (UC_ARM_REG_R7, 0x77), (UC_ARM_REG_R8, 0x88)):
            mu.reg_write(r, v)
        done = {"hit": False}

        def hk(mu, addr, size, _):
            if addr == OLDPAINT:
                st["old"].append((mu.reg_read(UC_ARM_REG_R0), mu.reg_read(UC_ARM_REG_R1)))
            if addr == RET & ~1 and not done["hit"]:
                done["hit"] = True
                mu.emu_stop()
        h = mu.hook_add(UC_HOOK_CODE, hk)
        mu.emu_start((BASE + 4) | 1, 0, count=20000)
        mu.hook_del(h)
        assert done["hit"], "ran away"
        assert [a for a, _ in st["old"]] == [fb], st["old"]
        assert mu.reg_read(UC_ARM_REG_SP) == 0x20008000
        for r, v in ((UC_ARM_REG_R4, 0x44), (UC_ARM_REG_R5, 0x55), (UC_ARM_REG_R6, 0x66), (UC_ARM_REG_R7, 0x77), (UC_ARM_REG_R8, 0x88)):
            assert mu.reg_read(r) == v, "the paint wrapper must keep r4-r8"
        return mu.reg_read(UC_ARM_REG_R0)

    return mu, st, send, bits, paint


def press(send, code=12):
    """One whole press of a knob: press, release before hold... as the firmware posts it (1 press, 2 release)."""
    return [send(1, code, 1), send(1, code, 2)]


mu, st, send, bits, paint = machine()
# nothing locked: a turn of knob 1 passes; unrelated events pass without stock calls
assert send(2, 0, 4) == "pass"
assert send(1, 2, 1) == "pass" and st["calls"] == []                  # Home key: untouched, no stock call
assert send(2, 3, 4) == "pass" and st["calls"] == []                  # knob 4 turn
assert send(1, 13, 1) == "pass" and st["calls"] == []                 # knob 2 press
assert send(0, 12, 1) == "pass" and send(3, 12, 1) == "pass"           # other classes

# a press of knob 1 on a NAM block locks it: both events swallowed, the bit set, no reset reaches the stock
assert press(send) == ["swallow", "swallow"]
assert bits()[0] == 1 << 5 and bits()[1:] == (0, 9), bits()
assert send(1, 12, 5) == "swallow"                                     # a hold of the press: swallowed too
assert send(1, 12, 3) == "swallow"
assert bits()[0] == 1 << 5                                            # ... and does not toggle
# locked: knob 1 turns swallowed, other knobs pass
assert send(2, 0, 4) == "swallow" and send(2, 0, -4 & 0x3F) == "swallow"
assert send(2, 1, 4) == "pass"
# the second press unlocks; turns pass again
assert press(send) == ["swallow", "swallow"] and bits()[0] == 0
assert send(2, 0, 4) == "pass"

# the NAM Pedal block (768), another block id (path B slot 2: id 22 and 40: the second bit word)
st["pids"] = {5: 380, 22: 768, 40: 380, 7: 1}
st["sel"] = 22
assert press(send) == ["swallow", "swallow"] and bits()[0] == 1 << 22
st["sel"] = 40
assert press(send) == ["swallow", "swallow"] and bits() == (1 << 22, 1 << 8, 9), bits()
assert send(2, 0, 4) == "swallow"
st["sel"] = 22
assert send(2, 0, 4) == "swallow"
# a block that is not a NAM block: everything passes, nothing set
st["sel"] = 7
assert send(1, 12, 1) == "pass" and send(2, 0, 4) == "pass" and bits() == (1 << 22, 1 << 8, 9)
# no block at the selected id: pass
st["sel"] = 30
assert send(1, 12, 1) == "pass"
# a block id past the bit range: pass
st["sel"] = 70
assert send(1, 12, 1) == "pass"

# guards: not the home screen (the Menu button screen), in the Action menu / move mode: pass, locked or not
st["sel"] = 22
mu.mem_write(SCREEN0, struct.pack("<I", 0))
assert send(1, 12, 1) == "pass" and send(2, 0, 4) == "pass"
mu.mem_write(SCREEN0, struct.pack("<I", 3))                            # bit 0 set with other bits: the home screen
assert send(2, 0, 4) == "swallow"
mu.mem_write(STATE60, b"\x01")
assert send(1, 12, 1) == "pass" and send(2, 0, 4) == "pass"
assert bits() == (1 << 22, 1 << 8, 9)                                  # the menu press did not toggle
mu.mem_write(STATE60, b"\x00")
assert send(2, 0, 4) == "swallow"

# another stored preset clears every lock
mu.mem_write(STORED, struct.pack("<I", 10))
assert send(2, 0, 4) == "pass" and bits() == (0, 0, 10), bits()
assert press(send) == ["swallow", "swallow"] and bits() == (1 << 22, 0, 10)
print("model lock: knob 1 press toggles on NAM / Pedal blocks, turns swallowed when locked, guards (screen, menu, block kind), "
      "bit words, clears on a preset change, registers kept: OK")

# ---- the padlock: drawn by the press itself in both frame buffers, kept up by the paint wrapper
FB1 = FB0 + 0xBB800
BLACK = [bytes(36)] * 20


def region(fb):
    return [bytes(mu.mem_read(fb + ((PAD_Y + y) * 800 + PAD_X) * 2, 18 * 2)) for y in range(20)]


def pad_pixels(on):
    rows = []
    for y in range(20):
        r = b""
        for x in range(18):
            c, rr = x // 2, y // 2
            bit = (PAD[rr] >> (8 - c)) & 1 if on else 0
            r += struct.pack("<H", 0x7FFF if bit else 0)
        rows.append(r)
    return rows


def plain(v):
    return [struct.pack("<H", v) * 18] * 20


LIT = [(33, 447), (34, 463), (48, 447), (49, 463), (77, 446), (78, 455), (95, 446), (96, 462)]
DARK = [(40, 446), (65, 447), (86, 446), (50, 468)]


def label(fb, on=True, lit=0x7FFF):
    """The "Model" label's sampled pixels into a frame (or, off, dark where it was)."""
    for x, y in LIT:
        mu.mem_write(fb + (y * 800 + x) * 2, struct.pack("<H", lit if on else 0))
    for x, y in DARK:
        mu.mem_write(fb + (y * 800 + x) * 2, bytes(2))


def fill(fb, v, labelled=True):
    """The padlock's rectangle (and a margin) painted v, as a stock repaint would, with or without the label beside it."""
    for y in range(-2, 22):
        mu.mem_write(fb + ((PAD_Y + y) * 800 + PAD_X - 2) * 2, struct.pack("<H", v) * 24)
    label(fb, labelled)


mu, st, send, bits, paint = machine()
st["pids"] = {5: 380, 22: 768, 7: 1}
st["sel"] = 5


def screen(v=0x4321):
    """Both buffers as the stock paints a NAM panel: the label, v where the padlock goes."""
    fill(FB0, v)
    fill(FB1, v)


def pads():
    return region(FB0) == pad_pixels(True), region(FB1) == pad_pixels(True)


screen()
# nothing locked: the present runs the old one, draws nothing, makes no stock call
assert paint(FB0) == 0x77 and region(FB0) == plain(0x4321) and st["calls"] == []
# a press locks: both buffers get the padlock at once; the pixels around it are untouched
press(send)
assert pads() == (True, True)
assert bytes(mu.mem_read(FB0 + (PAD_Y * 800 + PAD_X - 1) * 2, 2)) == struct.pack("<H", 0x4321)
assert bytes(mu.mem_read(FB1 + ((PAD_Y + 20) * 800 + PAD_X) * 2, 2)) == struct.pack("<H", 0x4321)
# the stock repaints the panel: the next present of that buffer puts it back
screen(0)
assert paint(FB0) == 0x77 and pads() == (True, False)
assert paint(FB1) == 0x77 and pads() == (True, True)
# the second press unlocks: both wiped at once
press(send)
assert region(FB0) == pad_pixels(False) and region(FB1) == pad_pixels(False)
press(send)
LEAVE = (("menu screen", lambda: mu.mem_write(SCREEN0, struct.pack("<I", 0))),
         ("action menu", lambda: mu.mem_write(STATE60, bytes([1]))),
         ("empty slot", lambda: st.update(sel=30)),
         ("non-NAM block", lambda: st.update(sel=7)),
         ("unlocked pedal", lambda: st.update(sel=22)))
for name, leave in LEAVE:
    for labelled in (True, False):
        mu.mem_write(SCREEN0, struct.pack("<I", 1))
        mu.mem_write(STATE60, bytes([0]))
        st["sel"] = 5
        screen()
        paint(FB0), paint(FB1)
        assert pads() == (True, True), name
        leave()
        label(FB0, labelled)
        # a whole padlock left in a presented frame goes, with the label still there or not; the other buffer on its present
        assert paint(FB0) == 0x77 and region(FB0) == pad_pixels(False) and region(FB1) == pad_pixels(True), (name, labelled)
        assert paint(FB1) == 0x77 and region(FB1) == pad_pixels(False), (name, labelled)
        # what the stock paints on the spot is left alone
        for v in (0x7FFF, 0x4321):
            fill(FB0, v, labelled)
            assert paint(FB0) == 0x77 and region(FB0) == plain(v), (name, labelled, v)
mu.mem_write(SCREEN0, struct.pack("<I", 1))
mu.mem_write(STATE60, bytes([0]))
st["sel"] = 5
# the panel not drawn yet (no label in the frame): no padlock ahead of it; a greyed label counts; other text there does not
screen()
label(FB0, False)
assert paint(FB0) == 0x77 and region(FB0) == plain(0x4321)
label(FB0, lit=16 << 5)
assert paint(FB0) == 0x77 and region(FB0) == pad_pixels(True)
fill(FB0, 0x4321)
mu.mem_write(FB0 + (446 * 800 + 40) * 2, struct.pack("<H", 0x7FFF))
assert paint(FB0) == 0x77 and region(FB0) == plain(0x4321)
# another stored preset clears the locks: the present wipes the padlock
screen()
paint(FB0)
mu.mem_write(STORED, struct.pack("<I", 77))
assert paint(FB0) == 0x77 and region(FB0) == pad_pixels(False) and bits()[:2] == (0, 0)
# events other than a toggle never draw: other keys' releases (they come before the screen has changed), a hold, a release
press(send)
screen()
for e in ((1, 2, 2), (1, 14, 2), (1, 12, 2), (1, 12, 5), (2, 0, 4)):
    send(*e)
    assert region(FB0) == plain(0x4321) and region(FB1) == plain(0x4321), e
assert send(1, 2, 2) == "pass" and st["calls"] == []
print("model lock present: a toggle draws / wipes the padlock in both buffers, each presented frame gets it with its label or loses a leftover, guards, results and registers kept: OK")
