"""Emulator test of m4/look_panel.bin against the stock widget code of a built Floor image (build it first:
python look_panel.py). Run directly:

  python test_look_panel.py BUILT.hxf [preview.png]

Needs the owner's own image (nothing of it is shipped). Stock setters and layout routines run as they are; only the
screen lock, unlock, dirty mark and widget registration are stubbed.
"""
import os
import struct
import sys

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5,
                               UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
                               UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC)

import look_panel as lp
from upstream import TOOLS

sys.path.insert(0, TOOLS)
import patch_amp as pa  # noqa: E402

CODE = open(lp.BIN, "rb").read()
FAR = open(lp.FAR_BIN, "rb").read()
FB0, FB1 = 0x285A3F50, 0x285A3F50 + 0xBB800
HOME_VIEW, SCREEN0, STATE60 = 0x2818C21C, 0x281737D8, 0x281852B4
SLIDERS, VALUES, NAMES = 0x281B9200, 0x281B8FF0, 0x281B8B5C
PANEL_LO, PANEL_HI = 0x281B8900, 0x281B97C0
LAYOUT = 0x280CE02C                     # the home knob panel's layout routine
OLD, RET, SP = 0x20000200, 0x20000100, 0x20008000
KEPT = [UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10,
        UC_ARM_REG_R11]
RAIL_PAINT = (0x2808E7BC, 0x2808E22C, 0x2808E810, 0x2808E27C)      # the stock's group draws the grid calls
STUBS = (0x2808EE38, 0x2808EE44, 0x2808EE28, 0x2808EE50, 0x28156C78) + RAIL_PAINT


def segments(path):
    data, _ = pa.load_l6ia_from_any(path)
    e0 = pa.get_entry_swapped(data, 0)
    off = 0x34
    for _ in range(struct.unpack_from("<5I", e0, 0)[4]):
        size, dst, nxt = struct.unpack_from("<3I", e0, off)
        yield dst, e0[off + 12:off + 12 + size]
        off = nxt


class Floor:
    def __init__(self, segs, hooked):
        mu = self.mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for b, s in ((0x10000000, 0x100000), (0x28000000, 0x2000000), (0x20000000, 0x10000)):
            mu.mem_map(b, s)
        for dst, seg in segs:
            mu.mem_write(dst, bytes(seg))
        for a in STUBS:
            mu.mem_write(a, bytes.fromhex("00207047"))          # movs r0, #0; bx lr
        mu.mem_write(0x284E80AC + 40 * lp.GRID_ID + 0xC, bytes(4))                  # the view switch: List
        mu.mem_write(lp.VA, CODE)
        mu.mem_write(lp.FAR_VA, FAR)
        mu.mem_write(lp.VA + 24, struct.pack("<I", OLD | 1))
        mu.mem_write(OLD, bytes.fromhex("77207047"))            # movs r0, #0x77; bx lr
        mu.mem_write(PANEL_LO, bytes(PANEL_HI - PANEL_LO))
        mu.mem_write(HOME_VIEW, bytes(0x1A00))
        if hooked:
            for at, off in lp.HOOKS.values():
                mu.mem_write(at, bytes.fromhex("5ff800f0") + struct.pack("<I", (lp.VA + off) | 1))

    def call(self, at, r0=0, r1=0, r2=0, r3=0, count=3_000_000):
        mu = self.mu
        for reg, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), (r0, r1, r2, r3)):
            mu.reg_write(reg, v & 0xFFFFFFFF)
        for k, reg in enumerate(KEPT):
            mu.reg_write(reg, 0x1111 * (k + 1))
        mu.reg_write(UC_ARM_REG_SP, SP)
        mu.reg_write(UC_ARM_REG_LR, RET | 1)
        mu.emu_start(at | 1, RET, count=count)
        assert mu.reg_read(UC_ARM_REG_PC) == RET, f"did not return from {at:#x}"
        assert mu.reg_read(UC_ARM_REG_SP) == SP, "stack not restored"
        assert [mu.reg_read(r) for r in KEPT] == [0x1111 * (k + 1) for k in range(8)], "saved registers changed"
        return mu.reg_read(UC_ARM_REG_R0)

    def word(self, a):
        return struct.unpack("<I", self.mu.mem_read(a, 4))[0]


def panel_layout(segs):
    stock, new = Floor(segs, False), Floor(segs, True)
    for f in (stock, new):
        f.call(LAYOUT)
    rows = []
    for what, base, stride, at, want_stock, want_new in (("name", NAMES, 0x30, 0xC, 457, 457),
                                                         ("slider", SLIDERS, 0x5C, 4, 425, 369),
                                                         ("value", VALUES, 0x30, 0xC, 398, 411)):
        for i in range(6):
            w = base + stride * i
            got = stock.word(w + at), new.word(w + at)
            assert got == (want_stock, want_new), f"{what} {i}: {got}"
        rows.append(f"{what} y {want_stock} -> {want_new}")
    a = bytes(stock.mu.mem_read(PANEL_LO, PANEL_HI - PANEL_LO))
    b = bytes(new.mu.mem_read(PANEL_LO, PANEL_HI - PANEL_LO))
    moved = []
    for o in range(0, len(a), 4):
        x, y = struct.unpack_from("<i", a, o)[0], struct.unpack_from("<i", b, o)[0]
        if x != y:
            assert 340 <= x <= 457 and (y in (x - 24, x - 30) or (x, y) in ((425, 369), (398, 411))), \
                f"unexpected change at {PANEL_LO + o:#x}: {x} -> {y}"
            moved.append(PANEL_LO + o)
    print("panel layout:", "; ".join(rows) + f"; {len(moved)} words moved, all as intended")


def colours(segs):
    """The rectangle routine through the hook: the greys change, everything else is drawn as the stock does."""
    plain, f = Floor(segs, False), Floor(segs, True)
    canvas = 0x28400000
    cases = ((800, 1, 0xB1B1B1, 0x262932), (4, 4, 0xB1B1B1, 0xB072E0), (1, 350, 0xB1B1B1, 0x262932),
             (800, 1, 0x979797, 0x262932), (60, 40, 0x979797, 0x979797), (91, 4, 0x6B6B6B, 0x6A4690),
             (800, 1, 0x6B6B6B, 0x262932), (118, 4, 0x4D4D4D, 0x2B2E37), (750, 2, 0x808080, 0x4A4E59),
             (400, 2, 0xFFFFFF, 0xB072E0), (4, 2, 0xFFFFFF, 0xFFFFFF), (128, 85, 0x000000, 0x000000),
             (800, 2, 0xEAD82F, 0xEAD82F))
    for w, h, colour, want in cases:
        for g, c in ((plain, want), (f, colour)):
            g.mu.mem_write(canvas, bytes(768000))
            g.mu.mem_write(SP, struct.pack("<3I", h, c, 0))
            g.call(lp.HOOKS["fill"][0], canvas, 0, 10, w)
        a, b = (bytes(g.mu.mem_read(canvas, 768000)) for g in (plain, f))
        assert a == b, f"{w}x{h} #{colour:06x}: not drawn as #{want:06x}"
        assert any(a) == bool(want), (w, h, colour)
    print(f"colours: {len(cases)} rectangles drawn as intended")


def cards(segs, shot=None):
    """The picture widget's drawing through the hook, its stock body skipped: a grey button becomes a card, once."""
    f = Floor(segs, True)
    mu = f.mu
    mu.mem_write(0x2808E574, bytes.fromhex("06b070bd"))        # add sp, #0x18; pop {r4, r5, r6, pc}
    canvas, w, surf = FB0, 0x281B8E28 + 0x24, 0x281B8F28
    mu.mem_write(w + 0xC, struct.pack("<4i", 199, 371, 128, 85))
    mu.mem_write(w + 0x1C, b"\x01\x01")
    mu.mem_write(w + 0x20, struct.pack("<I", surf))
    mu.mem_write(surf + 0x24, b"\x01")
    grey = lambda v: v << 10 | v << 5 | v
    for ground, level in ((9, 5), (4, 3)):
        mu.mem_write(canvas, bytes(768000))
        for y in range(371, 456):
            mu.mem_write(canvas + 2 * (y * 800 + 135), struct.pack("<H", grey(ground)) * 128)
        for i, v in enumerate((31, 20, 0)):                     # white lettering, its soft edge, black
            mu.mem_write(canvas + 2 * (400 * 800 + 160 + i), struct.pack("<H", grey(v)))
        f.call(lp.HOOKS["picture"][0], canvas, 0, w, count=20_000_000)
        once = bytes(mu.mem_read(canvas, 768000))
        px = lambda x, y: struct.unpack_from("<H", once, 2 * (y * 800 + x))[0]
        assert px(150, 390) == level << 10 | level << 5 | level + 2, hex(px(150, 390))
        assert px(135, 371) == 0 and px(199, 371) == 6 << 10 | 6 << 5 | 8 and px(135, 400) == px(199, 371)
        assert px(160, 400) == grey(31) and px(162, 400) == 2 and 5 < (px(161, 400) & 31) < 31
        assert px(134, 400) == 0 and px(263, 400) == 0 and px(150, 456) == 0, "drawn outside the button"
        mu.ctl_flush_tb()
        f.call(lp.HOOKS["picture"][0], canvas, 0, w, count=20_000_000)
        assert bytes(mu.mem_read(canvas, 768000)) == once, "a second drawing changed the card"
    mu.mem_write(surf + 0x24, b"\x00")                        # not to be drawn: untouched
    mu.mem_write(canvas + 2 * (390 * 800 + 150), struct.pack("<H", grey(9)))
    f.call(lp.HOOKS["picture"][0], canvas, 0, w)
    assert bytes(mu.mem_read(canvas + 2 * (390 * 800 + 150), 2)) == struct.pack("<H", grey(9))
    print("cards: grey buttons become rounded cards once; others untouched")


def corners(segs):
    """A path corner picture's greys take the lines' colour as it is drawn; other pictures stay; in move mode the line
    under a lifted block is drawn on."""
    f = Floor(segs, True)
    mu = f.mu
    mu.mem_write(0x2808E574, bytes.fromhex("06b070bd"))        # the stock body: add sp, #0x18; pop {r4, r5, r6, pc}
    grey = lambda v: v << 10 | v << 5 | v
    soft = 9 << 10 | 9 << 5 | 11
    w = HOME_VIEW + 0x11B4
    put = lambda x, y, v: mu.mem_write(FB0 + 2 * (y * 800 + x), struct.pack("<H", v))
    px = lambda x, y: struct.unpack("<H", mu.mem_read(FB0 + 2 * (y * 800 + x), 2))[0]
    for image, changed in ((567, True), (563, True), (568, True), (562, False), (569, False), (86, False)):
        mu.mem_write(w, struct.pack("<I", image))
        mu.mem_write(w + 0xC, struct.pack("<4i", 480, 91, 10, 8))
        mu.mem_write(w + 0x1C, b"\x02\x01")                   # anchored at its top right
        mu.mem_write(FB0, bytes(768000))
        for i, v in enumerate((16, 8, 31, 1)):
            put(470 + i, 91, grey(v))
        put(479, 98, grey(16))
        put(480, 91, grey(16))                                  # outside the picture
        put(469, 91, grey(16))
        put(475, 92, 0x7C00)                                    # a colour stays
        for _ in range(2):
            f.call(lp.HOOKS["picture"][0], FB0, 0, w)
        got = [px(470, 91), px(471, 91), px(472, 91), px(479, 98), px(480, 91), px(469, 91), px(475, 92)]
        want = [soft, 4 << 10 | 4 << 5 | 5, soft, soft] if changed else [grey(16), grey(8), grey(31), grey(16)]
        assert got == want + [grey(16), grey(16), 0x7C00], (image, [hex(v) for v in got])
    lifted = HOME_VIEW + 0x64 + 6 * 0x4C
    mu.mem_write(lifted + 0xC, struct.pack("<4i", 358, 88, 52, 68))
    mu.mem_write(lifted + 0x1C, b"\x04\x01")
    mu.mem_write(HOME_VIEW, struct.pack("<I", 1))
    for state, filled in ((1, True), (0, False)):
        mu.mem_write(STATE60, bytes([state]))
        mu.mem_write(FB0, bytes(768000))
        for y in (118, 119):
            put(331, y, soft)
            put(384, y, soft)
        put(340, 118, 0x7FFF)                                   # the picture's own pixel stays
        put(331, 117, soft)                                     # a line on one side only: left alone
        put(331, 100, soft)                                     # above the picture's foot: left alone
        put(384, 100, soft)
        put(332, 88 - 28, 0x7FFF)                               # the lifted outline's side under its corner
        put(332 + 10, 88, 0x1234)                               # the block's picture
        put(333, 87, soft)                                      # the path line run over the outline's side
        for y in (54, 57, 58):                                  # the title bar beside the picture's black corners
            put(331, y, 0x0A52)
            put(384, y, 0x0A53)
            put(332 + 3, y, 0x4210)                             # the outline's soft edge
            put(332 + 45, y, 0x4211)
        mu.ctl_flush_tb()
        assert f.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000) == 0x77
        row = [px(x, 119) for x in range(332, 384)]
        assert row == [soft if filled else 0] * 52, (state, row[:5])
        assert (px(340, 118), px(350, 118)) == (0x7FFF, soft if filled else 0)
        assert (px(350, 117), px(350, 100), px(330, 119), px(385, 119)) == (0, 0, 0, 0)
        side = 0x7FFF if filled else 0
        for y in (61, 80, 98, 99):
            got = [px(332 + i, y) for i in (-1, 0, 1, 2, 49, 50, 51, 52)]
            assert got == [0, side, side, 0, 0, side, side, 0], (state, y, got)
        grey = lambda v: (v << 10 | v << 5 | v) if filled else 0
        for y, (a, b, c, d) in zip(range(101, 108), ((25, 31, 31, 25), (17, 31, 31, 17), (12, 27, 27, 14), (4, 16, 16, 6),
                                                     (0, 15, 16, 0), (0, 12, 14, 0), (0, 3, 6, 0))):
            got = [px(332 + i, y) for i in (0, 1, 2, 49, 50, 51)]
            assert got == [grey(a), grey(b), 0, 0, grey(c), grey(d)], ("curve", state, y, got)
        assert (px(333, 108), px(342, 88)) == (0, 0x1234), "below the curve, or the picture"
        assert px(333, 87) == (0x7FFF if filled else soft), "the line over the side"
        for y, inside in ((54, filled), (57, filled), (58, False)):
            got = [px(332 + i, y) for i in (0, 2, 3, 4, 46, 47, 51)]
            want = [0x0A52, 0x0A52, 0x4210, 0] if inside else [0, 0, 0x4210, 0]
            want += [0x0A53, 0x0A53, 0x0A53] if inside else [0, 0, 0]
            assert got[:4] + got[4:] == want, (state, y, [hex(v) for v in got])
    print("corners take the lines' colour; the line under a lifted block is drawn on in move mode only")


def preset_cards(segs):
    """The preset list: clears inside a card take its colour, the paint puts cards round what the stock drew, once, and
    follows the selection."""
    f = Floor(segs, True)
    mu = f.mu
    node, sets, rows = 0x28175370, 0x2818B6F0, 0x2818BDB8
    card, picked, edge, rail = 2 << 10 | 3 << 5 | 4, 5 << 10 | 3 << 5 | 7, 22 << 10 | 14 << 5 | 28, 5 << 10 | 5 << 5 | 7
    mu.mem_write(node, struct.pack("<I", 1))
    for i in range(8):
        mu.mem_write(sets + 0x30 * i + 0x18, bytes([1 if i == 2 else 3]))
        mu.mem_write(rows + 0x30 * i + 0x18, bytes([1 if i == 0 else 3]))
    mu.mem_write(lp.VA + lp.OLD_PRESETS_AT, struct.pack("<I", OLD | 1))
    mu.mem_write(FB0, bytes(768000))
    px = lambda x, y: struct.unpack("<H", mu.mem_read(FB0 + 2 * (y * 800 + x), 2))[0]

    def clear(x, y, w, h, colour=0):
        mu.mem_write(SP, struct.pack("<3I", h, colour, 0))
        f.call(lp.HOOKS["fill"][0], FB0, x, y, w)

    bar = 2 << 10 | 2 << 5 | 3
    mu.mem_write(FB0 + 2 * (85 * 800 + 400), struct.pack("<H", 0x7FFF))       # lettering
    assert f.call(lp.VA + lp.PRESETS_AT, FB0, 0, 0, count=60_000_000) == 0x77, "the old paint's result"
    assert px(400, 85) == 0x7FFF, "the lettering was painted over"
    assert (px(500, 0), px(500, 39), px(500, 40)) == (bar, bar, 0), "the header"
    assert (px(238, 85), px(236, 85), px(235, 85), px(513, 85), px(515, 85)) == (picked, edge, 0, edge, 0)
    assert (px(238, 155), px(236, 155), px(520, 85), px(795, 85), px(796, 85)) == (card, card, card, card, 0)
    assert (px(300, 115), px(300, 118), px(300, 325), px(300, 327)) == (edge, 0, card, 0)
    assert (px(6, 140), px(7, 140), px(4, 140), px(150, 125), px(6, 68)) == (rail, edge, rail, rail, 0), "the setlist pill"
    once = bytes(mu.mem_read(FB0, 768000))
    f.call(lp.VA + lp.PRESETS_AT, FB0, 0, 0, count=60_000_000)
    assert bytes(mu.mem_read(FB0, 768000)) == once, "a second paint changed the cards"
    clear(250, 153, 120, 30)                                   # the stock clears a name before drawing it
    assert px(250, 153) == card and px(369, 182) == card and px(370, 153) == card
    clear(250, 83, 120, 30)
    assert px(250, 83) == picked
    clear(50, 5, 100, 30)                                      # the title's, in the header
    assert px(50, 5) == bar
    clear(232, 40, 1, 310)                                     # the upright line: not inside a card
    assert px(232, 100) == 0
    clear(0, 0, 800, 480)
    assert not any(bytes(mu.mem_read(FB0, 768000))), "the full clear is not black"
    mu.mem_write(FB0, once)
    for i, style in ((0, 3), (5, 1)):                          # the selection moves to the second column
        mu.mem_write(rows + 0x30 * i + 0x18, bytes([style]))
    f.call(lp.VA + lp.PRESETS_AT, FB0, 0, 0, count=60_000_000)
    assert (px(238, 85), px(236, 85), px(520, 155), px(518, 155), px(400, 85)) == (card, card, picked, edge, 0x7FFF)
    for x, y, want in ((300, 98, card), (600, 134, picked), (600, 238, card), (300, 12, bar), (60, 28, bar)):
        mu.mem_write(FB0 + 2 * (y * 800 + x), bytes(16))      # a letter's black box, drawn by a later change of text
        f.call(lp.VA + lp.PRESETS_AT, FB0, 0, 0, count=60_000_000)
        assert (px(x, y), px(x + 7, y)) == (want, want), ("black box left", x, y, px(x, y))
    arrow, surf = 0x2818B39C, 0x2818B4E0                      # a hidden picture: it erases only the corner pixel
    mu.mem_write(arrow + 0x20, struct.pack("<I", surf))
    mu.mem_write(surf, struct.pack("<8i", 12, 24, 307, 103, 12, 24, 307, 103))
    f.call(lp.VA + lp.PRESETS_AT, FB0, 0, 0, count=60_000_000)
    assert struct.unpack("<8i", mu.mem_read(surf, 32)) == (1, 1, 0, 479) * 2
    mu.mem_write(node, struct.pack("<I", 0))                   # another screen: clears stay black
    clear(250, 153, 120, 30)
    assert px(250, 153) == 0
    print("preset list: header, rail and two columns of cards, the selected one purple, clears inside keep the colour")


def preset_widgets(segs):
    """The list shown: its widgets go to the rail and cards and the knob title into the header; hidden: the title goes
    back. Folder pictures and the setlist arrow are drawn as hidden widgets, and keep their own flag."""
    f = Floor(segs, True)
    mu = f.mu
    title, picture = 0x281B8ACC, 0x281B899C
    lists = ((0x2818B0AC, 50), (0x2818B6F0, 77), (0x2818BA20, 350), (0x2818BDB8, 414))
    for first, x in lists:
        for i in range(8):
            w = first + 0x30 * i
            mu.mem_write(w + 8, struct.pack("<2i", x, 25 + 39 * i))
    line = 0x2818C0E0
    mu.mem_write(line + 4, struct.pack("<4i", 333, 0, 1, 350))
    mu.mem_write(lp.VA + lp.OLD_PL_AT, struct.pack("<I", OLD | 1))
    mu.mem_write(lp.VA + lp.LIFTED_AT, bytes(4))               # the home view is hidden under the list
    f.call(lp.HOOKS["text"][0], title, 50, 359)
    f.call(lp.HOOKS["image"][0], picture, 25, 359)

    def event(kind, shown):
        mu.ctl_flush_tb()
        assert f.call(lp.VA + lp.PL_AT, kind, shown, 0x2818AD84) == 0x77, "the old handler's result was lost"

    at = lambda w, o: (f.word(w + o), f.word(w + o + 4))
    event(1, 1)                                                # another event: nothing moves
    assert at(title, 8) == (50, 359) and at(0x2818BDB8, 8) == (414, 25)
    for turn in range(2):
        event(0, 1)
        assert at(title, 8) == (50, 5) and at(picture, 0xC) == (25, 5), (at(title, 8), at(picture, 0xC))
        assert at(0x2818B0AC, 8) == (206, 53) and at(0x2818B6F0 + 0x30 * 7, 8) == (16, 305)
        assert at(0x2818BA20, 8) == (250, 57) and at(0x2818BDB8, 8) == (250, 83)
        assert at(0x2818BDB8 + 0x30 * 7, 8) == (532, 54 + 210 + 29)
        assert at(line, 4) == (232, 40) and at(line, 0xC) == (1, 310)
        assert at(0x2818B3E4, 0xC) == (506, 41) and at(0x2818B408, 0xC) == (506, 330)
        f.call(lp.HOOKS["text"][0], title, 60, 359)             # the stock sets the title again while the list shows
        assert at(title, 8) == (60, 5)
        f.call(lp.HOOKS["text"][0], title, 50, 5)               # or copies a header y
        assert at(title, 8) == (50, 5)
        event(0, 0)
        assert at(title, 8) == (50, 359) and at(picture, 0xC) == (25, 359), "the title stayed up"
        f.call(lp.HOOKS["text"][0], title, 50, 5)
        assert at(title, 8) == (50, 359)
    # the stock body replaced by: copy the shown flag it sees to the byte after it
    mu.mem_write(0x2808E574, bytes.fromhex("637fa37706b070bd"))
    for w, seen in ((0x2818ADF4, 0), (0x2818ADF4 + 0x24 * 7, 0), (0x2818B39C, 0), (0x2818B3E4, 1)):
        mu.mem_write(w + 0x1D, bytes([1, 0]))
        mu.ctl_flush_tb()
        f.call(lp.HOOKS["picture"][0], FB0, 0, w)
        assert bytes(mu.mem_read(w + 0x1D, 2)) == bytes([1, seen]), (hex(w), bytes(mu.mem_read(w + 0x1D, 2)))
    print("preset list widgets: placed as it shows, the title into the header and back, folders and arrow not drawn")


def settings_screen(segs):
    """Global Settings: a bar with the mark, six wide cards each with a black box for its picture, the chosen one purple,
    text boxes filled again."""
    f = Floor(segs, True)
    mu = f.mu
    labels = 0x28188B10
    card, picked, edge, bar = 2 << 10 | 3 << 5 | 4, 5 << 10 | 3 << 5 | 7, 22 << 10 | 14 << 5 | 28, 2 << 10 | 2 << 5 | 3
    mu.mem_write(0x281753B8, struct.pack("<I", 1))
    for i in range(6):
        mu.mem_write(labels + 0x30 * i + 0x1C, struct.pack("<I", 0xFFFFFF if i == 1 else 0x666666))
    mu.mem_write(lp.VA + lp.OLD_SETTINGS_AT, struct.pack("<I", OLD | 1))
    mu.mem_write(FB0, bytes(768000))
    px = lambda x, y: struct.unpack("<H", mu.mem_read(FB0 + 2 * (y * 800 + x), 2))[0]
    run = lambda: f.call(lp.VA + lp.SETTINGS_AT, FB0, 0, 0, count=90_000_000)
    mu.mem_write(FB0 + 2 * (120 * 800 + 62), struct.pack("<H", 0x7FFF))       # a picture's pixel, a name's
    mu.mem_write(FB0 + 2 * (115 * 800 + 180), struct.pack("<H", 0x7FFF))
    assert run() == 0x77
    assert (px(62, 120), px(180, 115)) == (0x7FFF, 0x7FFF), "painted over the picture or the name"
    assert (px(360, 2), px(700, 54), px(700, 55)) == (bar, bar, 0), "the bar"
    assert (px(14, 17), px(31, 17)) == (21 << 10 | 14 << 5 | 28, 13 << 10 | 21 << 5 | 30), "the mark"
    assert (px(120, 80), px(16, 120), px(15, 120), px(20, 68 + 104)) == (card, card, 0, 0)
    assert (px(280, 120), px(276, 120), px(120, 196), px(660, 196)) == (picked, edge, card, card)
    assert (px(28, 92), px(95, 147), px(96, 100), px(40, 148)) == (0, 0, card, card), "the picture's box"
    once = bytes(mu.mem_read(FB0, 768000))
    run()
    assert bytes(mu.mem_read(FB0, 768000)) == once, "a second paint changed the cards"
    for x, y, want in ((130, 120, card), (400, 120, picked), (300, 28, bar)):
        mu.mem_write(FB0 + 2 * (y * 800 + x), bytes(16))       # a letter's black box, drawn by a later change
        run()
        assert (px(x, y), px(x + 7, y)) == (want, want), ("black box left", x, y)
    mu.mem_write(SP, struct.pack("<3I", 23, 0, 0))             # the stock clears a name, and a picture
    f.call(lp.HOOKS["fill"][0], FB0, 330, 108, 110)
    assert px(330, 108) == picked
    mu.mem_write(SP, struct.pack("<3I", 23, 0, 0))
    mu.ctl_flush_tb()
    f.call(lp.HOOKS["fill"][0], FB0, 32, 100, 40)
    assert px(32, 100) == 0
    mu.mem_write(labels + 0x30 + 0x1C, struct.pack("<I", 0x666666))
    mu.mem_write(labels + 0x1C, struct.pack("<I", 0xFFFFFF))
    run()
    assert (px(120, 80), px(380, 80), px(30, 100), px(290, 100)) == (picked, card, 0, 0)
    print("settings: a bar with the mark and a wide card for each category, the chosen one purple")


def settings_widgets(segs):
    """Settings shown: categories, title and version placed and resized; hidden: all as the stock has them. The page
    number beside the knobs' title."""
    import look_header as lh
    f = Floor(segs, True)
    mu = f.mu
    pictures, labels, title, version = 0x28188948, 0x28188B10, 0x281888F0, 0x28188870
    for i in range(6):
        x, y = 199 + 201 * (i % 3), 124 if i < 3 else 249
        mu.mem_write(pictures + 0x24 * i + 0xC, struct.pack("<2i", x, y))
        mu.mem_write(labels + 0x30 * i + 8, struct.pack("<2i", x, y + 34))
    mu.mem_write(title + 8, struct.pack("<2i", 4, 4) + struct.pack("<3I", 297, 50, 4))
    mu.mem_write(version + 8, struct.pack("<2i", 780, 20) + struct.pack("<3I", 374, 30, 3))
    mu.mem_write(lp.VA + lp.OLD_GS_AT, struct.pack("<I", OLD | 1))
    spans = ((pictures, 6 * 0x24), (labels, 6 * 0x30), (title, 0x30), (version, 0x30))
    stock = [bytes(mu.mem_read(*s)) for s in spans]
    at = lambda w, o: struct.unpack("<2i", mu.mem_read(w + o, 8))
    for turn in range(2):
        mu.ctl_flush_tb()
        assert f.call(lp.VA + lp.GS_AT, 0, 1, 0x2818884C, count=20_000_000) == 0x77
        assert at(pictures, 0xC) == (62, 120) and at(labels, 8) == (182, 108), (at(pictures, 0xC), at(labels, 8))
        assert at(pictures + 0x24 * 5, 0xC) == (582, 236) and at(labels + 0x30 * 5, 8) == (702, 224)
        assert at(title, 8) == (44, 12) and at(title, 0x14) == (30, 1) and at(version, 8) == (788, 16)
        assert at(version, 0x14) == (23, 0)
        mu.ctl_flush_tb()
        f.call(lp.VA + lp.GS_AT, 0, 0, 0x2818884C, count=20_000_000)
        assert [bytes(mu.mem_read(*s)) for s in spans] == stock, f"turn {turn}: not as the stock again"
    mu.mem_write(lh.FONT_VA, lh.font_blob())
    mu.mem_write(0x281753B8, struct.pack("<I", 1))
    mu.mem_write(lp.VA + lp.GS_ON_AT, struct.pack("<I", 1))
    marker = 0x281B8930
    seen = []
    for x, w, shown in ((0, 400, True), (400, 400, True), (200, 200, True), (0, 800, False)):
        mu.mem_write(marker + 4, struct.pack("<3i", x, 300, w))
        mu.mem_write(FB0, bytes(768000))
        f.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000)
        rows = bytes(b for y in range(306, 332) for b in mu.mem_read(FB0 + 2 * (y * 800 + 660), 260))
        assert any(rows) == shown, (x, w)
        seen.append(rows)
    assert seen[0] != seen[1] != seen[2], "the page number did not follow the marker"
    mu.mem_write(lp.VA + lp.GS_ON_AT, bytes(4))
    mu.mem_write(marker + 4, struct.pack("<3i", 0, 300, 400))
    mu.mem_write(FB0, bytes(768000))
    f.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000)
    assert not any(mu.mem_read(FB0 + 2 * (319 * 800 + 660), 260)), "a page number off the settings"
    print("settings widgets: placed while shown, stock after; the page number follows the marker")


def model_cards(segs):
    """The model list: pills and cards by the widgets' style and colour, following the selection; the rows marked to be
    drawn again just after it opens, not later."""
    f = Floor(segs, True)
    mu = f.mu
    cats, types, models = 0x281897CC, 0x28189C14, 0x28189FF4
    card, rail = 2 << 10 | 3 << 5 | 4, 5 << 10 | 5 << 5 | 7
    yellow, orange = 0xEAD82F, 0xF5911E
    tint = lambda c: ((c >> 19) // 6 + 1) << 10 | ((c >> 11 & 31) // 6 + 1) << 5 | (c >> 3 & 31) // 6 + 2
    full = lambda c: ((c >> 19) << 10 | (c >> 11 & 31) << 5 | (c >> 3 & 31)) ^ 1
    mu.mem_write(0x28175358, struct.pack("<I", 1))
    surfaces = []
    for i in range(8):
        for n, base in enumerate((cats, types, models)):
            w = base + 0x30 * i
            shown = n != 1 or i < 3
            style = 1 if (n, i) in ((0, 3), (1, 0), (2, 2)) else 3
            colour = orange if (n, i) == (0, 2) else yellow if (n, i) == (0, 3) else 0xFFFFFF
            surf = 0x28500000 + 0x40 * (3 * i + n)
            surfaces.append((surf, shown))
            mu.mem_write(w + 0x18, bytes([style]))
            mu.mem_write(w + 0x1C, struct.pack("<I", colour))
            mu.mem_write(w + 0x2A, bytes([shown]))
            mu.mem_write(w + 0x2C, struct.pack("<I", surf))
    mu.mem_write(lp.VA + lp.OLD_MODELS_AT, struct.pack("<I", OLD | 1))
    mu.mem_write(0x28780000, b"A model" + bytes(1))                 # every model row has a name
    for i in range(8):
        mu.mem_write(models + 0x30 * i, struct.pack("<I", 0x28780000))

    def run():
        assert f.call(lp.VA + lp.MODELS_AT, FB0, 0, 0, count=60_000_000) == 0x77

    mu.mem_write(FB0, bytes(768000))
    px = lambda x, y: struct.unpack("<H", mu.mem_read(FB0 + 2 * (y * 800 + x), 2))[0]
    mu.mem_write(FB0 + 2 * (150 * 800 + 100), struct.pack("<H", full(yellow) ^ 1))    # the category's name, its own colour
    run()
    assert (px(8, 160), px(4, 160), px(100, 150)) == (tint(yellow), full(yellow), full(yellow) ^ 1), "category pill"
    assert (px(8, 121), px(4, 121)) == (0, 0), "an unchosen category got a pill"
    assert (px(262, 43), px(255, 43), px(262, 82)) == (rail, 22 << 10 | 14 << 5 | 28, 0), "type pill"
    assert (px(476, 43), px(472, 43), px(476, 121), px(472, 121)) == (card, card, tint(yellow), full(yellow))
    once = bytes(mu.mem_read(FB0, 768000))
    run()
    assert bytes(mu.mem_read(FB0, 768000)) == once
    mu.mem_write(FB0 + 2 * (143 * 800 + 222), bytes(2 * 12))   # the arrow drawn again on black
    run()
    assert px(223, 143) == tint(yellow)
    for i, style in ((3, 3), (2, 1)):                          # the category moves up to Distortion
        mu.mem_write(cats + 0x30 * i + 0x18, bytes([style]))
    run()
    assert (px(8, 160), px(4, 160), px(8, 121), px(4, 121)) == (0, 0, tint(orange), full(orange)), "pill did not move"
    assert (px(476, 121), px(472, 121)) == (tint(orange), full(orange)), "the chosen model kept the old colour"
    mu.mem_write(SP, struct.pack("<3I", 30, 0, 0))             # the stock clears a name before drawing it
    f.call(lp.HOOKS["fill"][0], FB0, 483, 103, 150)
    assert px(483, 103) == tint(orange)
    row = FB0 + 2 * (310 * 800 + 50)
    for y, h, kept in ((303, 86, True), (295, 30, False)):    # the title's clear over the lowest rows; a row's own clear
        mu.mem_write(row, struct.pack("<H", 0x7FFF) * 100)
        mu.mem_write(SP, struct.pack("<3I", h, 0, 0))
        f.call(lp.HOOKS["fill"][0], FB0, 50, y, 100)
        assert (px(60, 310) == 0x7FFF) == kept, (y, h, hex(px(60, 310)))
    mu.mem_write(models + 0x30 * 4, bytes(4))                       # the joystick left of the models: the stock takes
    run()                                                       # their names away
    assert (px(476, 177), px(600, 180)) == (0, 0) or px(476, 22 + 39 * 4 + 20) == 0, "a card for an emptied row"
    print("model list: category pill and model cards in the category's colour; the title's clear spares the rows")


def settings_knobs(segs):
    """Global Settings shown: the panel lifted there too, purple dials; hidden: all back."""
    f = Floor(segs, True)
    mu = f.mu
    gs = 0x2818884C
    mu.mem_write(HOME_VIEW, struct.pack("<I", 1))
    f.call(LAYOUT)
    for k in (lp.OLD_HANDLER_AT, lp.OLD_GS_AT):
        mu.mem_write(lp.VA + k, struct.pack("<I", OLD | 1))

    def event(at, shown, home):
        mu.mem_write(HOME_VIEW, struct.pack("<I", home))
        mu.ctl_flush_tb()
        assert f.call(lp.VA + at, 0, shown, HOME_VIEW) == 0x77

    value = VALUES + 0xC
    assert f.word(value) == 411
    event(lp.HANDLER_AT, 0, 0)                                  # home hidden, then Settings shown
    assert f.word(value) == 398
    event(lp.GS_AT, 1, 0)
    assert f.word(value) == 411 and f.word(lp.VA + lp.GS_ON_AT) == 1, "not lifted on Settings"
    mu.mem_write(0x281753B8, struct.pack("<I", 1))
    purple_dial = (22 << 10 | 14 << 5 | 28) ^ 1
    for i in range(6):
        s = SLIDERS + 0x5C * i
        mu.mem_write(s + 0x1C, struct.pack("<I", 0xB1B1B1))
        mu.mem_write(s + 0x30, struct.pack("<f", 0.7))
        mu.mem_write(s + 0x3D, b"\x01")
    mu.mem_write(SCREEN0, b"\x00")
    mu.mem_write(FB0, bytes(768000))
    f.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000)
    purple = (22 << 10 | 14 << 5 | 28) ^ 1
    frame = struct.unpack("<384000H", mu.mem_read(FB0, 768000))
    assert sum(p == purple for p in frame) > 500, "no purple dials on Settings"
    event(lp.GS_AT, 0, 0)
    assert f.word(value) == 398 and not f.word(lp.VA + lp.GS_ON_AT), "still lifted after Settings"
    mu.mem_write(0x281753B8, bytes(4))                          # Bypass / Controller Assign: the home view, a title shown
    mu.mem_write(HOME_VIEW, struct.pack("<I", 1))
    for title, drawn in ((0x174A, True), (0x177A, True), (None, False)):
        for at in (0x174A, 0x177A):
            mu.mem_write(HOME_VIEW + at, bytes([at == title]))
        mu.mem_write(FB0, bytes(768000))
        mu.mem_write(lp.VA + 28, bytes(4))
        mu.ctl_flush_tb()
        f.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000)
        frame = struct.unpack("<384000H", mu.mem_read(FB0, 768000))
        assert (sum(p == purple_dial for p in frame) > 500) == drawn, ("assign", title)
    mu.mem_write(HOME_VIEW, bytes(4))
    mu.mem_write(0x281753B8, struct.pack("<I", 1))
    f.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000)
    event(lp.GS_AT, 1, 0)                                       # and the other order: Settings shown before home hides
    event(lp.HANDLER_AT, 0, 0)
    assert f.word(value) == 411, "the home view's hide lowered Settings' panel"
    event(lp.GS_AT, 0, 0)
    event(lp.HANDLER_AT, 1, 1)
    assert f.word(value) == 411
    print("settings knobs: lifted panel and purple dials while shown, stock after")


def thumbnails(segs):
    """The selected block's picture over the title's icon on the home screen; gone, with the icon asked for again, for a
    block without one."""
    f = Floor(segs, True)
    mu = f.mu
    icons, widget, surf = 0x29A00000, 0x281B899C, 0x281B8A2C
    mu.mem_write(icons, struct.pack("<I2H", 0x49505848, 36, 800))
    mu.mem_write(icons + 12, struct.pack("<2H", 4, 6))                      # four pictures of six sectors
    mu.mem_write(icons + 144, b"\xff\xff" * 800)
    mu.mem_write(icons + 144 + 2 * 12, struct.pack("<H", 2))
    mu.mem_write(icons + 1912, struct.pack("<H", 380))
    art = [(i * 7 + j * 131) & 0x7FFF for j in range(36) for i in range(36)]
    mu.mem_write(icons + 5120 + 2 * 6 * 512, struct.pack("<1296H", *art))
    mu.mem_write(widget + 0x1D, b"\x01")
    mu.mem_write(widget + 0x20, struct.pack("<I", surf))
    block = {"pid": 12}
    marked = []

    def stock(m, address, size, _):
        if address == 0x28148CCC:
            d = m.reg_read(UC_ARM_REG_R2)
            m.mem_write(d, struct.pack("<I", block["pid"] << 8) + b"\x00")
        if address == 0x2808EE28:
            marked.append(m.reg_read(UC_ARM_REG_R0))
        m.reg_write(UC_ARM_REG_R0, 0 if address != 0x2808EE28 else m.reg_read(UC_ARM_REG_R0))

    for a in (0x281043E8, 0x28114A1C, 0x28148CCC):
        mu.mem_write(a, bytes.fromhex("7047"))
    for a in (0x281043E8, 0x28114A1C, 0x28148CCC, 0x2808EE28):
        mu.hook_add(UC_HOOK_CODE, stock, begin=a, end=a + 1)
    mu.mem_write(SCREEN0, b"\x01")
    mu.mem_write(HOME_VIEW, struct.pack("<I", 1))
    mu.mem_write(FB0, bytes(768000))

    def run():
        mu.ctl_flush_tb()
        f.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000)
        return [struct.unpack("<36H", mu.mem_read(FB0 + 2 * ((303 + j) * 800 + 8), 72)) for j in range(36)]

    got = run()
    assert [v for row in got for v in row] == art, "the picture is not drawn"
    mu.mem_write(FB0 + 2 * (312 * 800 + 17), bytes(2 * 20))     # the stock draws its icon over it
    assert [v for row in run() for v in row] == art, "not drawn again over the stock icon"
    block["pid"] = 380                                          # a NAM block keeps the icon
    assert not any(v for row in run() for v in row) and marked == [surf], (marked,)
    marked.clear()
    assert not any(v for row in run() for v in row) and not marked
    block["pid"] = 12
    run()
    for k in range(6):                                          # an empty preset: the stock's hand icon, drawn before we
        mu.mem_write(FB0 + 2 * ((305 + k) * 800 + 12), struct.pack("<20H", *[0x4210] * 20))     # go, stays
    block["pid"] = 380
    got = [v for row in run() for v in row]
    assert got.count(0x4210) == 120 and sum(v != 0 for v in got) == 120, ("the stock icon was blacked", got.count(0x4210))
    marked.clear()
    mu.mem_write(FB0, bytes(768000))
    block["pid"] = 12
    run()
    mu.mem_write(SCREEN0, b"\x00")                             # a menu: ours goes, the stock's pixel stays, icon asked for
    mu.mem_write(FB0 + 2 * (305 * 800 + 10), struct.pack("<H", 0x7FFF))
    marked.clear()
    got = [v for row in run() for v in row]
    assert got.count(0x7FFF) == 1 and sum(v != 0 for v in got) == 1 and marked == [surf], (sum(v != 0 for v in got), marked)
    mu.mem_write(SCREEN0, b"\x01")                             # another screen drawn over ours: pixels like ours stay
    run()
    other = [v if k % 11 == 0 else 0x18C6 for k, v in enumerate(art)]
    for j in range(36):
        mu.mem_write(FB0 + 2 * ((303 + j) * 800 + 8), struct.pack("<36H", *other[36 * j:36 * j + 36]))
    mu.mem_write(SCREEN0, b"\x00")
    assert [v for row in run() for v in row] == other, "erased dots of another screen"
    mu.mem_write(HOME_VIEW, struct.pack("<I", 0))
    mu.mem_write(FB0, bytes(768000))
    assert not any(v for row in run() for v in row), "drawn on another screen"
    print("thumbnail: the block's picture beside its name, only on the home screen")


def titled_screens(segs):
    """Command Center, Global EQ, Rename and Assign: the title placed once from the stock's place, a bar with the mark;
    the Command Center a card behind each picture, the chosen one purple; no bar elsewhere."""
    f = Floor(segs, True)
    mu = f.mu
    card, picked, edge, bar = 2 << 10 | 3 << 5 | 4, 5 << 10 | 3 << 5 | 7, 22 << 10 | 14 << 5 | 28, 2 << 10 | 2 << 5 | 3
    command, geq, rename = 0x28175388, 0x281753A0, 0x28175328
    titles = (0x2819737C, 0x28188778, 0x2818A3DC, HOME_VIEW + 0x1720, HOME_VIEW + 0x1750)
    mu.mem_write(0x28194000, bytes(0x5000))
    for w in titles:
        mu.mem_write(w + 8, struct.pack("<2i", 4, 4) + struct.pack("<3I", 300, 50, 4))
    odd = titles[1]                                             # one the stock has set otherwise: left alone
    mu.mem_write(odd + 8, struct.pack("<2i", 100, 4))
    icons = 0x281973AC
    places = [(43 + 88 * i, 124, 28, 40, 4, 347) for i in range(6)]
    places += [(43 + 88 * (i % 6), 217 + 92 * (i // 6), 36, 40, 4, 355) for i in range(12)]
    places += [(571, 124, 36, 40, 4, 355), (571, 193, 58, 140, 1, 349), (660, 193, 56, 135, 1, 351),
               (748, 193, 56, 135, 1, 351), (660, 124, 30, 34, 4, 354), (748, 124, 30, 34, 4, 353)]
    places[0] = (43, 124, 28, 40, 4, 348)                       # chosen
    for i, (x, y, w, h, anchor, pic) in enumerate(places):
        mu.mem_write(icons + 0x24 * i, struct.pack("<I", pic) + bytes(8) + struct.pack("<4i2B", x, y, w, h, anchor, 1))
    px = lambda x, y: struct.unpack("<H", mu.mem_read(FB0 + 2 * (y * 800 + x), 2))[0]

    def run():
        mu.ctl_flush_tb()
        assert f.call(lp.VA + lp.PRESENT_AT, FB0, count=90_000_000) == 0x77

    for node in (command, geq, rename, None):
        for n in (command, geq, rename):
            mu.mem_write(n, struct.pack("<I", n == node))
        mu.mem_write(FB0, bytes(768000))
        mu.mem_write(FB0 + 2 * (124 * 800 + 43), struct.pack("<H", 0x7FFF))       # an icon's pixel, a title's
        mu.mem_write(FB0 + 2 * (25 * 800 + 60), struct.pack("<H", 0x7FFF))
        run()
        want = bar if node else 0
        assert (px(360, 2), px(700, 54), px(700, 55), px(60, 25)) == (want, want, 0, 0x7FFF), ("bar", node)
        assert px(14, 17) == (21 << 10 | 14 << 5 | 28 if node else 0), ("mark", node)
        if node != command:
            assert node == geq or px(20, 100) == 0, "cards off the Command Center"     # Global EQ has its curve
            continue
        assert (px(43, 124), px(20, 100), px(3, 124), px(2, 124)) == (0x7FFF, picked, edge, 0), "the chosen card"
        assert (px(108, 100), px(91, 124)) == (card, card)
        assert (px(540, 330), px(540, 348), px(540, 349), px(720, 200), px(20, 340)) == (card, card, 0, card, card)
        once = bytes(mu.mem_read(FB0, 768000))
        run()
        assert bytes(mu.mem_read(FB0, 768000)) == once, "a second frame changed the cards"
        mu.mem_write(icons, struct.pack("<I", 347))             # the selection moves: the stock draws both anew
        mu.mem_write(icons + 0x24, struct.pack("<I", 348))
        for x in (30, 118):
            for j in range(104, 144):
                mu.mem_write(FB0 + 2 * (j * 800 + x), bytes(2 * 26))
        run()
        assert (px(43, 120), px(3, 124), px(131, 120), px(91, 124)) == (card, card, picked, edge), "selection"
    at = lambda w: struct.unpack("<2i3I", mu.mem_read(w + 8, 20))
    assert all(at(w) == (44, 12, 300, 30, 1) for w in titles if w != odd), [at(w) for w in titles]
    assert at(odd) == (100, 4, 300, 50, 4)
    mu.mem_write(HOME_VIEW, struct.pack("<I", 1))
    for flag in (0x174A, 0x177A, None):
        for a in (0x174A, 0x177A):
            mu.mem_write(HOME_VIEW + a, bytes([a == flag]))
        mu.mem_write(FB0, bytes(768000))
        run()
        assert (px(360, 2) == bar) == (flag is not None), ("assign", flag)
    print("titled screens: titles placed once, a bar with the mark; Command Center cards follow the selection")


def tuner_screen(segs):
    """The tuner: a freshly painted bar gets rounded corners (a grey one bluish, a lit one its colour), once; the note's
    card; nothing when the tuner is not shown."""
    f = Floor(segs, True)
    mu = f.mu
    rects, card = 0x2971D7E4, 2 << 10 | 3 << 5 | 4
    bars = [(19 + 77 * i, 329, 70, 155, 6, 0x808080) for i in range(10)]
    bars += [(173 + 77 * i, 196, 70, 22, 6, 0x5A5A5A) for i in range(6)]
    bars += [(250 + 231 * i, 329, 28, 155, 7, 0xFF0000) for i in range(3)] + [(158, 196, 28, 22, 7, 0xEAD82F)]
    bars[19] = (900, 196, 28, 22, 7, 0xEAD82F)                 # off the screen: left alone
    for i, (x, y, w, h, anchor, c) in enumerate(bars):
        mu.mem_write(rects + 0x1C * i, struct.pack("<I4i2I", c, x, y, w, h, anchor | 0x100, 0))
    five = lambda c: (c >> 19 & 31) << 10 | (c >> 11 & 31) << 5 | (c >> 3 & 31)
    px = lambda x, y: struct.unpack("<H", mu.mem_read(FB0 + 2 * (y * 800 + x), 2))[0]

    def paint(x, y, w, h, c):
        for j in range(h):
            mu.mem_write(FB0 + 2 * ((y + j) * 800 + x), struct.pack("<H", five(c)) * w)

    def run():
        mu.ctl_flush_tb()
        assert f.call(lp.VA + lp.PRESENT_AT, FB0, count=90_000_000) == 0x77

    mu.mem_write(FB0, bytes(768000))
    run()
    assert not any(mu.mem_read(FB0, 768000)), "drawn off the tuner"
    mu.mem_write(0x28175340, struct.pack("<I", 1))
    paint(19, 174, 70, 155, 0x4A4E59)                          # 0x808080 as the rectangle hook draws it
    paint(236, 174, 28, 155, 0xFF0000)
    paint(380, 50, 40, 60, 0xFFFFFF)                            # the note
    run()
    grey = 10 << 10 | 10 << 5 | 13
    assert (px(19, 174), px(88, 328), px(54, 174), px(19, 250), px(54, 250)) == (0, 0, grey, grey, grey), "grey bar"
    assert (px(236, 174), px(250, 174), px(263, 328), px(250, 250)) == (0, five(0xFF0000), 0, five(0xFF0000)), "lit bar"
    assert (px(400, 80), px(330, 80), px(400, 14), px(316, 12), px(499, 167)) == (five(0xFFFFFF), card, card, 0, 0)
    once = bytes(mu.mem_read(FB0, 768000))
    run()
    assert bytes(mu.mem_read(FB0, 768000)) == once, "a second frame changed the tuner"
    paint(19, 174, 70, 155, 0x4A4E59)                           # the stock paints again, the note's box cleared
    for j in range(50, 150):
        mu.mem_write(FB0 + 2 * (j * 800 + 353), bytes(2 * 95))
    run()
    assert bytes(mu.mem_read(FB0 + 2 * (250 * 800), 1600)) == once[2 * 250 * 800:2 * 251 * 800]
    assert (px(400, 80), px(19, 174)) == (card, 0)
    print("tuner: rounded segments once per paint, a card behind the note")


def list_pictures(segs):
    """The model list: each row's picture found by its name in the stock's own model table, on the row's card colour; an
    unknown name and the NAM block get none; the names moved right once."""
    f = Floor(segs, True)
    mu = f.mu
    models, icons, card = 0x28189FF4, 0x29A00000, 2 << 10 | 3 << 5 | 4
    mu.mem_write(icons, struct.pack("<I2H", 0x49505848, 36, 833))
    mu.mem_write(icons + 12, struct.pack("<2H", 4, 6))
    mu.mem_write(icons + 144, bytes([255]) * (2 * 833))
    art = [(i * 7 + j * 131) & 0x7FFF if i % 5 else 0 for j in range(36) for i in range(36)]
    for slot, pid in ((1, 476), (2, 119), (3, 809)):                      # Xotic SP Comp, Deluxe Comp
        mu.mem_write(icons + 144 + 2 * pid, struct.pack("<H", slot))
    mu.mem_write(icons + 5120 + 1 * 6 * 512, struct.pack("<1296H", *art))
    mu.mem_write(icons + 5120 + 2 * 6 * 512, struct.pack("<1296H", *art[::-1]))
    art3 = [v ^ 0x1234 for v in art]                            # an amp: its list is in local memory
    mu.mem_write(icons + 5120 + 3 * 6 * 512, struct.pack("<1296H", *art3))
    mu.mem_write(icons + 1912, struct.pack("<H", 380))
    names = [b"Xotic SP Comp", b"Deluxe Comp", b"No Such Model", b"NAM A2 Lite", b"Xotic SP Com", b"Hiwatt DR103"]
    mu.mem_write(0x28175358, struct.pack("<I", 1))
    for i in range(8):
        w = models + 0x30 * i
        buf = 0x28700000 + 32 * i
        name = names[i] if i < len(names) else b""
        mu.mem_write(buf, name + bytes(32 - len(name)))
        mu.mem_write(w, struct.pack("<I", buf))
        mu.mem_write(w + 8, struct.pack("<2i", 483, 25 + 39 * i))
        mu.mem_write(w + 0x18, bytes([3]))
        mu.mem_write(w + 0x2A, bytes([i < 6]))
        mu.mem_write(w + 0x2C, bytes(4))
    for k in range(8):
        for base in (0x281897CC, 0x28189C14):
            mu.mem_write(base + 0x30 * k + 0x2A, bytes(1))
    mu.mem_write(lp.VA + lp.OLD_MODELS_AT, struct.pack("<I", OLD | 1))
    mu.mem_write(FB0, bytes(768000))

    def shot(i):
        return [struct.unpack("<36H", mu.mem_read(FB0 + 2 * ((24 + 39 * i + j) * 800 + 484), 72)) for j in range(32)]

    def want(src):
        return [tuple(v or card for v in src[36 * j:36 * j + 36]) for j in range(2, 34)]

    def paint():
        mu.ctl_flush_tb()
        assert f.call(lp.VA + lp.MODELS_AT, FB0, 0, 0, count=200_000_000) == 0x77

    mu.mem_write(FB0 + 2 * (30 * 800 + 521), struct.pack("<H", 0x7FFF))      # a name's leftover beside the picture
    mu.mem_write(FB0 + 2 * (30 * 800 + 524), struct.pack("<H", 0x7FFF))      # the name itself
    paint()
    edge = [struct.unpack("<H", mu.mem_read(FB0 + 2 * (30 * 800 + x), 2))[0] for x in (480, 521, 524)]
    assert edge == [card, card, 0x7FFF], edge

    assert shot(0) == want(art), "first row's picture"
    assert shot(1) == want(art[::-1]), "second row's picture"
    blank = want([0] * 1296)
    assert shot(2) == blank and shot(3) == blank and shot(4) == blank, "pictures for unknown names or the NAM block"
    assert shot(5) == want(art3), "an amp"
    assert not any(v for row in shot(6) for v in row), "a picture on a hidden row"
    mu.mem_write(0x28700000, b"Deluxe Comp" + bytes(3))         # the list scrolls
    paint()
    assert shot(0) == want(art[::-1]), "the picture did not follow the name"
    mu.mem_write(models + 8, struct.pack("<2i", 483, 25))      # the stock builds a row again: moved before it draws
    paint()
    at = [struct.unpack("<2i", mu.mem_read(models + 0x30 * i + 8, 8)) for i in range(8)]
    assert at == [(524, 25 + 39 * i) for i in range(8)], at
    print("model list pictures: found by name, follow scrolling, names moved right of them")


def model_grid(segs, shot=None):
    """The model list as a grid: a title bar with the type pills, the categories in a rail, eight cards column after column
    with the picture at twice its size and the name; a second paint changes nothing; what the stock draws over a card is
    painted away; the list layout puts the widgets back."""
    import look_header as lh
    f = Floor(segs, True)
    mu = f.mu
    cats, types, models, cat_icons = 0x281897CC, 0x28189C14, 0x28189FF4, 0x28189164
    icons = 0x29A00000
    card, rail, bar = 2 << 10 | 3 << 5 | 4, 5 << 10 | 5 << 5 | 7, 2 << 10 | 2 << 5 | 3
    yellow = 0xEAD82F
    tint = ((yellow >> 19) // 6 + 1) << 10 | ((yellow >> 11 & 31) // 6 + 1) << 5 | (yellow >> 3 & 31) // 6 + 2
    full = ((yellow >> 19) << 10 | (yellow >> 11 & 31) << 5 | (yellow >> 3 & 31)) ^ 1
    mu.mem_write(lh.FONT_VA, lh.font_blob())
    mu.mem_write(icons, struct.pack("<I2H", 0x49505848, 36, 833))
    mu.mem_write(icons + 12, struct.pack("<2H", 4, 6))
    mu.mem_write(icons + 144, bytes([255]) * (2 * 833))
    art = [0x7C00 if 8 <= i < 28 and 4 <= j < 32 else 0 for j in range(36) for i in range(36)]
    mu.mem_write(icons + 144 + 2 * 476, struct.pack("<H", 1))
    mu.mem_write(icons + 5120 + 6 * 512, struct.pack("<1296H", *art))
    mu.mem_write(icons + 1912, struct.pack("<H", 380))
    names = [b"Deluxe Comp", b"Dyna Comp (new)", b"Xotic SP Comp", b"Ampeg Octo Comp", b"Ashly CLX-52", b"LA-2A (new)",
             b"3-Band Comp"]
    type_names = [b"Mono", b"Stereo", b"Legacy"]
    mu.mem_write(0x28175358, struct.pack("<I", 1))
    for i in range(8):
        for n, base in enumerate((cats, types, models)):
            w = base + 0x30 * i
            buf = 0x28700000 + 0x400 * n + 32 * i
            text = names[i] if n == 2 and i < len(names) else type_names[i] if n == 1 and i < 3 else b""
            shown = n == 0 or bool(text)
            mu.mem_write(buf, text + bytes(32 - len(text)))
            mu.mem_write(w, struct.pack("<I", buf))
            mu.mem_write(w + 8, struct.pack("<2i", (50, 265, 483)[n], 25 + 39 * i))
            mu.mem_write(w + 0x18, bytes([1 if (n, i) in ((0, 3), (1, 0), (2, 2)) else 3]))
            mu.mem_write(w + 0x1C, struct.pack("<I", yellow if (n, i) == (0, 3) else 0xFFFFFF))
            mu.mem_write(w + 0x2A, bytes([shown]))
            mu.mem_write(w + 0x2C, bytes(4))
        mu.mem_write(cat_icons + 0x24 * i, struct.pack("<I", 470))
        mu.mem_write(cat_icons + 0x24 * i + 0xC, struct.pack("<2i", 25, 25 + 39 * i))
        mu.mem_write(cat_icons + 0x24 * i + 0x20, bytes(4))
    mu.mem_write(lp.VA + lp.OLD_MODELS_AT, struct.pack("<I", OLD | 1))
    mu.mem_write(lp.GRID_VALUE, struct.pack("<I", 1))
    mu.mem_write(0x28188EB8 + 0x43, bytes([2]))                  # the joystick in the models
    mu.mem_write(0x281043E8, bytes.fromhex("7047"))             # the selected block: DSP 0
    px = lambda x, y: struct.unpack("<H", mu.mem_read(FB0 + 2 * (y * 800 + x), 2))[0]
    xy = lambda w, o: struct.unpack("<2i", mu.mem_read(w + o, 8))

    def paint():
        mu.ctl_flush_tb()
        assert f.call(lp.VA + lp.MODELS_AT, FB0, 0, 0, count=400_000_000) == 0x77

    mu.mem_write(FB0, bytes(768000))
    paint()
    assert xy(models + 0x30 * 3, 8) == (524, 181) and xy(cats + 0x30 * 3, 8) == (39, 156)
    assert xy(types + 0x30, 8) == (516, 12) and xy(cat_icons + 0x24 * 7, 0xC) == (20, 288)
    assert (px(360, 2), px(700, 53)) == (bar, bar), "the bar"
    white = 0x7FFF
    assert any(px(x, y) == white for y in range(14, 42) for x in range(44, 240)), "no title"
    button, outline = 5 << 10 | 5 << 5 | 7, 12 << 10 | 12 << 5 | 15
    assert (px(200 + 20, 13), px(349 + 20, 13), px(498 + 20, 13)) == (tint, button, button), "the types' buttons"
    assert (px(349 + 20, 11), px(349, 27), px(647 + 20, 13)) == (outline, outline, bar), "their outlines, no fourth"
    assert (px(20, 157), px(2, 170)) == (tint, full), "the category's pill in the rail"
    cell = lambda i: (198 + 150 * (i & 3), 58 + 138 * (i >> 2))
    for i in range(7):
        x, y = cell(i)
        ground = tint if i == 2 else card
        assert (px(x + 20, y + 4), px(x, y + 60)) == (ground, full if i == 2 else card), ("card", i)
        assert any(px(x + k, y + j) == white for j in range(82, 132) for k in range(4, 142)), ("no name", i)
        assert not any(px(x + k, y + j) == 0 for j in range(12, 130, 7) for k in range(4, 142)), ("a black pixel", i)
    x, y = cell(2)
    assert (px(x + 37 + 36, y + 8 + 36), px(x + 37 + 4, y + 8 + 4)) == (0x7C00, tint), "the picture, twice as large"
    rows = lambda i: [j for j in range(82, 134) if any(px(cell(i)[0] + k, cell(i)[1] + j) == white for k in range(4, 142))]
    tops = {rows(i)[0] for i in range(7)}
    assert max(tops) - min(tops) <= 3, ("names start on different rows", [rows(i)[:1] for i in range(7)])
    assert min(tops) >= 84 and max(rows(i)[-1] for i in range(7)) <= 130, "a name outside its place"
    x, y = cell(7)
    assert px(x + 20, y + 20) == 0, "a card for a hidden row"
    for k in range(40, 120):                                    # a stock line down through the hidden card
        mu.mem_write(FB0 + 2 * ((y + k) * 800 + x + 20), struct.pack("<H", 0x2108))
    paint()
    assert not any(px(x + 20, y + k) for k in range(40, 120)), "a stock line stayed through a hidden card"
    mu.mem_write(0x28700800 + 32 * 5, bytes(1))                 # an emptied row: no card
    paint()
    x, y = cell(5)
    assert px(x + 20, y + 20) == 0, "a card for an emptied row"
    mu.mem_write(0x28700800 + 32 * 5, b"L")
    mu.mem_write(FB0 + 2 * (170 * 800 + 20), struct.pack("<H", 0x7FFF))       # an old pill left in a frame shown
    for yy in range(155, 187):
        mu.mem_write(FB0 + 2 * (yy * 800 + 7), struct.pack("<H", tint))
    mu.mem_write(cats + 0x30 * 3 + 0x18, bytes([3]))
    mu.mem_write(cats + 0x30 * 4 + 0x18, bytes([1]))
    mu.mem_write(lp.VA + 24, struct.pack("<I", OLD | 1))
    mu.ctl_flush_tb()
    f.call(lp.VA + lp.PRESENT_AT, FB0, count=400_000_000)
    assert px(7, 170) == 0, "the old pill stayed in a frame shown"
    for xx in range(100, 190):                                  # the stock's text box took the pill's left part only
        for yy in range(156, 186):
            mu.mem_write(FB0 + 2 * (yy * 800 + xx), struct.pack("<H", tint))
    mu.ctl_flush_tb()
    f.call(lp.VA + lp.PRESENT_AT, FB0, count=400_000_000)
    assert not any(px(xx, yy) for xx in range(100, 190) for yy in range(156, 186)), "the rest of the old pill stayed"
    mu.mem_write(cats + 0x30 * 3 + 0x18, bytes([1]))
    mu.mem_write(cats + 0x30 * 4 + 0x18, bytes([3]))
    paint()
    x, y = cell(7)
    mu.mem_write(FB0 + 2 * (343 * 800), struct.pack("<H", 0x1234) * 800)    # the panel's top line under the grid
    mu.mem_write(0x28700800 + 32 * 1, b"Red Squeeze" + bytes(5))
    paint()
    assert all(px(x, 343) == 0x1234 for x in range(0, 800, 7)), "the grid painted over the panel's top line"
    mu.mem_write(0x28700800 + 32 * 1, b"Dyna Comp (new)" + bytes(1))
    mu.mem_write(FB0 + 2 * (343 * 800), bytes(1600))
    paint()
    mu.mem_write(FB0 + 2 * (25 * 800 + 700), struct.pack("<H", white) * 4)  # a name the stock left on the bar (past the three pills)
    paint()
    assert px(701, 25) == bar, "a leftover on the bar"
    assert any(px(x, y) == white for y in range(14, 42) for x in range(200, 345)), "no type name"
    edge = 22 << 10 | 14 << 5 | 28
    for column, at_ in ((0, (2, 170)), (1, (200, 26)), (2, None)):
        mu.mem_write(0x28188EB8 + 0x43, bytes([column]))
        paint()
        assert (px(2, 170) == edge, px(200, 26) == edge) == (column == 0, column == 1), ("focus", column, px(2, 170), px(200, 26))
    once = bytes(mu.mem_read(FB0, 768000))
    if shot:
        from PIL import Image
        im = Image.new("RGB", (800, 480))
        im.putdata([((v >> 10 & 31) * 8, (v >> 5 & 31) * 8, (v & 31) * 8)
                    for v in struct.unpack("<384000H", once)])
        im.save(shot)
    paint()
    assert bytes(mu.mem_read(FB0, 768000)) == once, "a second paint changed the grid"
    for j in range(150, 180):                                   # the stock draws a name over the third card
        mu.mem_write(FB0 + 2 * (j * 800 + 524), bytes(2 * 200))
        mu.mem_write(FB0 + 2 * (j * 800 + 540), struct.pack("<H", white))
    paint()
    assert bytes(mu.mem_read(FB0, 768000)) == once, "the stock's drawing stayed"
    grey_ink = 12 << 10 | 12 << 5 | 13
    x, y = cell(2)
    name_pixels = lambda frame_: sum(px(x + k, y + j) == frame_ for j in range(82, 132) for k in range(4, 142))
    assert name_pixels(white) and not name_pixels(grey_ink)
    mu.mem_write(models + 0x30 * 2 + 0x1C, struct.pack("<I", 0x666666))      # no room for it on the DSP
    paint()
    assert name_pixels(grey_ink) and not name_pixels(white), "an unavailable model not greyed"
    mid = px(x + 37 + 36, y + 8 + 36)
    assert mid not in (0x7C00, tint) and 0 < mid >> 10 < 31, ("its picture not faded", hex(mid))
    mu.mem_write(models + 0x30 * 2 + 0x1C, struct.pack("<I", 0xFFFFFF))
    paint()
    assert px(x + 37 + 36, y + 8 + 36) == 0x7C00 and name_pixels(white), "not back"
    mu.mem_write(0x28700800 + 32 * 0, b"Noise Gate" + bytes(6))      # the list scrolls
    paint()
    assert bytes(mu.mem_read(FB0, 768000)) != once
    mu.mem_write(lp.GRID_VALUE, bytes(4))
    paint()
    assert xy(models + 0x30 * 3, 8) == (524, 142) and xy(cats + 0x30 * 3, 8) == (50, 142)
    assert xy(types + 0x30, 8) == (265, 64) and xy(cat_icons + 0x24 * 7, 0xC) == (25, 298)
    # the joystick in the categories: the stock empties the rows; the category's first models and its types stay, dim
    table, counts = f.word(0x28134220 + 4 * 4 * 3), f.word(0x28134350 + 4 * 4 * 3)
    assert counts >= 8
    mu.mem_write(lp.GRID_VALUE, struct.pack("<I", 1))
    mu.mem_write(0x281043E8, bytes.fromhex("7047"))
    mu.mem_write(0x28188EB8 + 0x4F, bytes([3, 0, 0, 0]))
    mu.mem_write(0x28188EB8 + 0x43, bytes([2]))
    paint()
    mu.mem_write(0x28188EB8 + 0x43, bytes([0]))
    for i in range(8):
        mu.mem_write(models + 0x30 * i, bytes(4))
        mu.mem_write(types + 0x30 * i, bytes(4))
        mu.mem_write(table + 48 * i + 0x28, bytes([i != 2]))    # the DSP has room for all but the third
    mu.mem_write(0x284E6660 + 4 * 3, struct.pack("<I", 0b011))  # and for the first two types
    assert [bytes(mu.mem_read(0x281344CC + 0x68 * 3 + 26 * i, 7)).split(bytes(1))[0] for i in range(3)] == \
        [b"Mono", b"Stereo", b"Legacy"] and f.word(0x28134480 + 4 * 3) == 3, "the stock's type table"
    mu.mem_write(0x281043E8, bytes.fromhex("00207047"))         # the selected block: the first, on DSP 0
    paint()
    for i in range(8):
        x, y = cell(i)
        assert px(x + 20, y + 4) == card, ("no preview card", i)
        seen = {px(x + k, y + j) for j in range(82, 132) for k in range(4, 142)}
        # white text's soft edges pass through the grey: only the white tells
        assert (white not in seen and grey_ink in seen) if i == 2 else white in seen, ("not greyed by the room", i)
    bar_ink = lambda t: {px(xx, yy) for yy in range(14, 42) for xx in range(200 + 149 * t, 345 + 149 * t)}
    assert [white in bar_ink(t) for t in range(3)] == [True, True, False] and grey_ink in bar_ink(2),         ("the types by their room", [(white in bar_ink(t), grey_ink in bar_ink(t)) for t in range(3)])
    for cat, shown in ((4, [True, True, False]), (12, [True, True, True]), (0, [False] * 3)):
        mu.mem_write(0x28188EB8 + 0x4F, bytes([cat, 0, 0, 0]))
        mu.mem_write(0x284E6660 + 4 * cat, struct.pack("<I", 15))
        paint()
        assert [white in bar_ink(t) for t in range(3)] == shown, ("types never seen", cat,
                                                                   [white in bar_ink(t) for t in range(3)])
    mu.mem_write(0x28188EB8 + 0x4F, bytes([3, 0, 0, 0]))
    paint()
    mu.mem_write(0x28188EB8 + 0x43, bytes([1]))                  # the joystick on the filters: the same, not all grey
    paint()
    assert white in {px(cell(0)[0] + k, cell(0)[1] + j) for j in range(82, 132) for k in range(4, 142)}, "filters grey"
    mu.mem_write(0x28188EB8 + 0x43, bytes([0]))
    paint()
    def pixels(i):
        x, y = cell(i)
        return [bytes(mu.mem_read(FB0 + 2 * ((y + k) * 800 + x), 2 * 146)) for k in range(134)]

    was = pixels(1)                                              # old pixels copied over a card, none of them black
    x, y = cell(1)
    for k in range(20, 130):
        mu.mem_write(FB0 + 2 * ((y + k) * 800 + x + 90), struct.pack("<H", white))
    paint()
    assert pixels(1) == was, "old pixels left on a card"
    obj = 0x28701800                                             # the favorites: their own names, the first one empty
    for i in range(8):
        mu.mem_write(obj + 0x150 * i + 1, (b"Weeper" if i else b"") + bytes(8))
    saved = [(a, bytes(mu.mem_read(a, 8))) for a in (0x280B2DD8, 0x280B21D0, 0x280B20F0)]
    mu.mem_write(0x280B2DD8, bytes.fromhex("00487047") + struct.pack("<I", obj))
    mu.mem_write(0x280B21D0, bytes.fromhex("1161032313737047"))  # row i: the compressors' model i
    mu.mem_write(0x280B20F0, bytes.fromhex("08207047"))
    mu.mem_write(0x28188EB8 + 0x4F, bytes([1, 0, 0, 0]))
    paint()
    inked = lambda i: any(px(cell(i)[0] + k, cell(i)[1] + j) in (white, grey_ink) for j in range(82, 132)
                          for k in range(4, 142))
    assert inked(1) and not inked(0), "the favorites' preview not by their own names"
    for a, code in saved:
        mu.mem_write(a, code)
    mu.mem_write(0x28188EB8 + 0x4F, bytes([3, 0, 0, 0]))
    mu.mem_write(0x28188EB8 + 0x43, bytes([2]))                  # back in the models, five of them: no leftovers
    for i in range(5):
        mu.mem_write(models + 0x30 * i, struct.pack("<I", 0x28700800 + 32 * i))
    for i in range(5, 8):
        mu.mem_write(models + 0x30 * i + 0x2A, bytes(1))
    x, y = cell(7)
    for k in range(20, 40):
        mu.mem_write(FB0 + 2 * ((y + k) * 800 + x + 90), struct.pack("<H", white))
    paint()
    assert not any(px(x + k, y + j) for j in range(0, 134, 3) for k in range(0, 146, 3)), "a name left in an empty place"
    assert not any(px(x + 90, y + k) for k in range(20, 40)), "a name left in an empty place"
    # out of the category column the stock does not paint it: its pending rows are painted for it
    drawn = []
    hooks = [mu.hook_add(UC_HOOK_CODE, lambda m, a, *r: drawn.append((a, m.reg_read(UC_ARM_REG_R2) - 0x28188EB8)),
                         begin=a, end=a + 1) for a in RAIL_PAINT]
    want = [(0x2808E7BC, 0x50C), (0x2808E22C, 0xBD4), (0x2808E810, 0x50C), (0x2808E27C, 0xBD4)]
    mu.mem_write(0x28175358, struct.pack("<I", 1))
    mu.mem_write(lp.GRID_VALUE, struct.pack("<I", 1))
    for column, expected in ((0, []), (1, want), (2, want)):
        mu.mem_write(0x28188EB8 + 0x43, bytes([column]))
        drawn.clear()
        paint()
        assert drawn == expected, ("the rail's paint", column, drawn)
    mu.mem_write(lp.GRID_VALUE, bytes(4))
    drawn.clear()
    paint()
    assert not drawn, ("the list's rail", drawn)
    for h in hooks:
        mu.hook_del(h)

    # the outputs: all twelve in three columns, the chosen one edged purple, those the stock greyed in grey
    mu.mem_write(0x28175358, struct.pack("<I", 1))
    mu.mem_write(lp.GRID_VALUE, struct.pack("<I", 1))
    mu.mem_write(0x281043E8, bytes.fromhex("00207047"))
    mu.mem_write(lh.FONT_VA, lh.font_blob())
    view = 0x28188EB8
    chosen_ground, purple = 5 << 10 | 3 << 5 | 7, 22 << 10 | 14 << 5 | 28
    for i in range(8):
        mu.mem_write(cats + 0x30 * i + 0x2A, bytes([1]))
        mu.mem_write(cats + 0x30 * i + 0x1C, struct.pack("<I", 0x666666 if i in (2, 3) else 0xFFFFFF))
    mu.mem_write(view + 0x43, bytes([5]))
    mu.mem_write(view + 0x47, bytes([1]))
    mu.mem_write(view + 0x4F, bytes([6]))
    mu.mem_write(FB0, bytes(768000))
    paint()
    at = lambda c, r: (10 + 263 * c, 80 + 35 * r)
    cells = [(c, r) for c in range(3) for r in range(4)]
    for k, (c, r) in enumerate(cells):
        x, y = at(c, r)
        on = k + 1 == 6
        assert (px(x + 200, y + 16), px(x, y + 16)) == ((chosen_ground, purple) if on else (card, card)), ("output", k + 1)
        seen = {px(x + i, y + j) for j in range(8, 26) for i in range(52, 150)}
        if not on:
            assert (white in seen) == (k + 1 not in (3, 4)), ("an output's name by what is offered", k + 1)
        assert any(px(x + i, y + j) not in (card, chosen_ground) for j in range(2, 30) for i in range(12, 40)), ("icon", k + 1)
    assert px(*at(0, 4)) == 0 and px(at(0, 4)[0] + 200, at(0, 4)[1] + 16) == 0, "a fifth output row"
    was = bytes(mu.mem_read(FB0, 800 * 2 * 330))
    for yy in range(86, 104):                                    # the stock draws a name over a row
        mu.mem_write(FB0 + 2 * (yy * 800 + 100), struct.pack("<H", white) * 60)
    mu.ctl_flush_tb()
    f.call(lp.VA + lp.PRESENT_AT, FB0, count=400_000_000)
    assert bytes(mu.mem_read(FB0, 800 * 2 * 330)) == was, "a row not drawn again with a frame shown"
    mu.mem_write(view + 0x43, bytes([4]))                        # the inputs: sixteen, "None" only where the list has it
    mu.mem_write(view + 0x4F, bytes([2]))
    for i in range(8):
        mu.mem_write(cats + 0x30 * i + 0x1C, struct.pack("<I", 0xFFFFFF))
    paint()
    for k in range(16):
        c = 2 if k >= 12 else k // 6
        x, y = at(c, k - 6 * c)
        assert px(x + 200, y + 16) == (chosen_ground if k + 1 == 2 else card), ("input", k + 1)
    assert px(at(2, 4)[0] + 200, at(2, 4)[1] + 16) == 0, "None where the list has none"
    mu.mem_write(view + 0x47, bytes([0]))
    paint()
    assert px(at(2, 4)[0] + 200, at(2, 4)[1] + 16) == card, "no None"
    mu.mem_write(view + 0x43, bytes([3]))                        # the splits: four cards, each with its drawing and name
    split_names = [b"Split Y", b"Split A/B", b"Split Crossover", b"Split Dynamic"]
    for i in range(8):
        mu.mem_write(0x28700800 + 32 * i, (split_names[i] if i < 4 else b"") + bytes(32 - (len(split_names[i]) if i < 4 else 0)))
        mu.mem_write(models + 0x30 * i, struct.pack("<I", 0x28700800 + 32 * i))
        mu.mem_write(models + 0x30 * i + 0x18, bytes([1 if i == 1 else 3]))
        mu.mem_write(models + 0x30 * i + 0x2A, bytes([i < 4]))
    paint()
    drawings = []
    for k in range(4):
        x = 10 + 197 * k
        assert (px(x + 20, 70), px(x, 170)) == ((chosen_ground, purple) if k == 1 else (card, card)), ("split card", k)
        art = bytes(mu.mem_read(FB0 + 2 * (150 * 800 + x + 30), 256))
        art = tuple(px(x + 30 + i, 108 + j) for j in range(80) for i in range(128))
        assert sum(v not in (card, chosen_ground) for v in art) > 150, ("no drawing", k)
        drawings.append(art)
        assert white in {px(x + i, y) for y in range(238, 268) for i in range(10, 180)}, ("no split name", k)
    assert len(set(drawings)) == 4, "splits drawn alike"
    if shot:
        from PIL import Image

        def save(name):
            pix = struct.unpack("<384000H", bytes(mu.mem_read(FB0, 768000)))
            im = Image.new("RGB", (800, 480))
            im.putdata([((v >> 10 & 31) * 8, (v >> 5 & 31) * 8, (v & 31) * 8) for v in pix])
            im.save(shot.replace(".png", name + ".png"))

        save("_split")
        mu.mem_write(view + 0x43, bytes([5]))
        mu.mem_write(view + 0x4F, bytes([6]))
        mu.mem_write(view + 0x47, bytes([1]))
        for i in range(8):
            mu.mem_write(cats + 0x30 * i + 0x1C, struct.pack("<I", 0x666666 if i in (2, 3) else 0xFFFFFF))
        paint()
        save("_out")
        mu.mem_write(view + 0x43, bytes([4]))
        mu.mem_write(view + 0x4F, bytes([2]))
        for i in range(8):
            mu.mem_write(cats + 0x30 * i + 0x1C, struct.pack("<I", 0xFFFFFF))
        paint()
        save("_in")
    mu.mem_write(view + 0x47, bytes([0]))
    track, thumb = 4 << 10 | 4 << 5 | 6, 15 << 10 | 15 << 5 | 19
    mu.mem_write(0x28188EB8 + 0x43, bytes([2]))                  # the models: both columns' places, the page
    mu.mem_write(0x28188EB8 + 0x47, bytes([0]))
    mu.mem_write(0x28188EB8 + 0x4F, bytes([3, 0, 0, 0]))
    mu.mem_write(0x28188EB8 + 0x49, bytes([0]))
    mu.mem_write(0x281B8930 + 4, struct.pack("<i", 400))
    mu.mem_write(0x281B8930 + 0xC, struct.pack("<i", 400))       # the page marker: the second of two
    paint()
    assert (px(196, 58), px(196, 315)) == (thumb, track), "the categories' place"
    assert (px(797, 61), px(797, 330)) == (thumb, track), "the models' place"
    assert any(px(xx, yy) for yy in range(319, 334) for xx in range(30, 132)), "no page number"
    mu.mem_write(0x281B8930 + 0xC, struct.pack("<i", 800))       # one page: gone
    paint()
    assert not any(px(xx, yy) for yy in range(318, 335) for xx in range(2, 132)), "a page number with one page"
    # Focus View reads off while the paint of an empty block runs, and only then
    settings, seen_ = 0x28701F00, []
    mu.mem_write(lp.VA + lp.SETTINGS_BYTES_AT, struct.pack("<I", settings))
    mu.mem_write(lp.VA + lp.OLD_HOME_AT, struct.pack("<I", OLD | 1))
    hook = mu.hook_add(UC_HOOK_CODE, lambda m, *a: seen_.append(m.mem_read(settings + 2, 1)[0]), begin=OLD, end=OLD + 1)
    mu.mem_write(0x28114A1C, bytes.fromhex("7047"))
    mu.mem_write(0x28148CCC, bytes.fromhex("00207047"))          # the block's description: found; filled by the hook
    for pid, focus, during in ((0xFFFFFFFF, 1, 0), (12, 1, 1), (0xFFFFFFFF, 0, 0)):
        raw = struct.pack("<I", pid)                              # the preset id: bytes 1..4 of it
        h2 = mu.hook_add(UC_HOOK_CODE, lambda m, *a, raw=raw: m.mem_write(m.reg_read(UC_ARM_REG_R2), bytes(1) + raw + bytes(3)),
                         begin=0x28148CCC, end=0x28148CCC)
        mu.mem_write(settings + 2, bytes([focus]))
        seen_.clear()
        mu.ctl_flush_tb()
        assert f.call(lp.VA + lp.HOME_AT, FB0, 0, 0, count=1_000_000) == 0x77
        mu.hook_del(h2)
        assert (seen_, mu.mem_read(settings + 2, 1)[0]) == ([during], focus), ("Focus View", pid, focus, seen_)
    mu.hook_del(hook)
    print("pickers, places, page number, Focus View on an empty block")
    print("model grid: bar, rail and eight cards; unchanged by a second paint, repaired after the stock; list restores")


def global_eq(segs, shot=None):
    """Global EQ: a card with the curve of the twelve values, redrawn only where it changes or the stock drew over it."""
    f = Floor(segs, True)
    mu = f.mu
    values, card = 0x284E6998, 2 << 10 | 3 << 5 | 4
    purple, grey = 22 << 10 | 14 << 5 | 28, 14 << 10 | 14 << 5 | 17
    for at in (0x28175328, 0x28175388, 0x28175340):
        mu.mem_write(at, bytes(4))
    mu.mem_write(0x281753A0, struct.pack("<I", 1))
    flat = [110.0, .707, 0.0, 2000.0, .707, 0.0, 8000.0, .707, 0.0, 19.9, 20100.0, 0.0]

    def put(v, on):
        for k, x in enumerate(v):
            mu.mem_write(values + 0x2C * k, struct.pack("<f", x))
        mu.mem_write(values + 0x2C * 13, struct.pack("<I", on))

    def run():
        mu.ctl_flush_tb()
        assert f.call(lp.VA + lp.PRESENT_AT, FB0, count=200_000_000) == 0x77
        return struct.unpack("<384000H", mu.mem_read(FB0, 768000))

    def rows(frame, x, colour):
        return [y for y in range(72, 333) if frame[y * 800 + x] == colour]

    mu.mem_write(FB0, bytes(768000))
    put(flat, 0)
    got = run()
    for x in (30, 300, 400, 600, 770):           # clear of the three dots
        line = rows(got, x, grey)
        assert line and all(201 <= y <= 203 for y in line), ("flat", x, line)
    assert got[70 * 800 + 30] == card and got[345 * 800 + 400] == 0
    put(flat, 1)
    got = run()
    assert rows(got, 400, purple) and not rows(got, 400, grey), "on"
    shaped = [110.0, .707, 6.0, 2000.0, .707, -9.0, 8000.0, 2.0, 3.0, 60.0, 12000.0, 0.0]
    put(shaped, 1)
    got = run()
    import math
    at = lambda hz: 18 + int(round(math.log10(hz / 20) / 3 * 764))
    def wanted(hz):                                             # the same estimate, in floats
        total = sum(g / (1 + (math.log2(hz / f0) * q * 1.5) ** 2) for f0, q, g in zip(*[iter(shaped[:9])] * 3))
        for o in (math.log2(shaped[9] / hz), math.log2(hz / shaped[10])):
            total -= 0 if o <= -1 else 12 * o if o >= 1 else 3 * (o + 1) ** 2
        return 202 - total * 8.5
    for hz in (30, 70, 110, 400, 1000, 2400, 5000, 8000, 10000, 15000):
        line = rows(got, at(hz), purple)
        assert line, ("no curve", hz)
        assert min(line) - 8 <= max(72, min(331, wanted(hz))) <= max(line) + 8, ("height", hz, line, wanted(hz))
    assert min(rows(got, 20, purple)) > 230, "the low cut"
    assert min(rows(got, 778, purple)) > 215, "the high cut"
    if shot:
        from PIL import Image
        im = Image.new("RGB", (800, 480))
        im.putdata([((v >> 10 & 31) * 8, (v >> 5 & 31) * 8, (v & 31) * 8) for v in got])
        im.save(shot)
    once = bytes(mu.mem_read(FB0, 768000))
    run()
    assert bytes(mu.mem_read(FB0, 768000)) == once, "a second frame changed the curve"
    for j in range(134, 258):                                   # the stock clears the rack's place
        mu.mem_write(FB0 + 2 * (j * 800 + 190), bytes(840))
    run()
    assert bytes(mu.mem_read(FB0, 768000)) == once, "the cleared place stayed"
    put(flat, 1)
    got = run()
    put(flat, 1)
    mu.mem_write(FB0, bytes(768000))
    fresh = run()
    assert got[64 * 800:345 * 800] == fresh[64 * 800:345 * 800], "redrawn in parts, unlike redrawn whole"
    mu.mem_write(0x281753A0, bytes(4))
    mu.mem_write(FB0, bytes(768000))
    assert not any(run()), "drawn off Global EQ"
    print("global EQ: the curve follows the values, redrawn in parts, only on its screen")


def list_dials(segs):
    """The model list shown: the knobs lifted and drawn as dials in their colour, the top line over them, the title's
    place black; hidden: all as the stock has it."""
    f = Floor(segs, True)
    mu = f.mu
    models, line = 0x28175358, 0x281B8914
    mu.mem_write(HOME_VIEW, bytes(4))
    mu.mem_write(lp.VA + lp.LIFTED_AT, bytes(4))
    f.call(LAYOUT)
    f.call(lp.HOOKS["rect"][0], line, 0, 350)                   # the top line, as the stock places it
    value, slider = VALUES + 0xC, SLIDERS + 4
    stock = (f.word(value), f.word(slider), f.word(line + 8))
    assert stock == (398, 425, 350), stock
    mu.mem_write(lp.VA + lp.OLD_ML_AT, struct.pack("<I", OLD | 1))

    def event(shown):
        mu.ctl_flush_tb()
        assert f.call(lp.VA + lp.ML_AT, 0, shown, 0x28188EB8, count=20_000_000) == 0x77

    for turn in range(2):
        event(1)
        assert (f.word(value), f.word(slider), f.word(line + 8)) == (411, 369, 336), "not lifted"
        f.call(LAYOUT)                                          # the stock lays the panel out again meanwhile
        assert (f.word(value), f.word(slider)) == (411, 369)
        mu.mem_write(models, struct.pack("<I", 1))
        yellow = 0xEAD82F
        for i in range(6):
            s = SLIDERS + 0x5C * i
            mu.mem_write(s + 0x1C, struct.pack("<I", yellow))
            mu.mem_write(s + 0x30, struct.pack("<f", 0.7))
            mu.mem_write(s + 0x3D, bytes([i < 5]))
        mu.mem_write(SCREEN0, bytes(1))
        mu.mem_write(FB0, bytes(768000))
        for x, y in ((10, 362), (130, 370), (740, 360), (734, 400)):         # the title and the meter
            mu.mem_write(FB0 + 2 * (y * 800 + x), struct.pack("<H", 0x7FFF))
        mu.mem_write(FB0 + 2 * (343 * 800 + 300), struct.pack("<H", 0x7FFF))      # the line, and a name
        mu.mem_write(FB0 + 2 * (460 * 800 + 60), struct.pack("<H", 0x7FFF))
        mu.mem_write(lp.VA + 28, bytes(4))
        mu.ctl_flush_tb()
        assert f.call(lp.VA + lp.PRESENT_AT, FB0, count=40_000_000) == 0x77
        frame = struct.unpack("<384000H", mu.mem_read(FB0, 768000))
        dial = ((yellow >> 19 & 31) << 10 | (yellow >> 11 & 31) << 5 | (yellow >> 3 & 31)) ^ 1
        assert sum(p == dial for p in frame) > 500, "no dials in the knobs' colour"
        assert not any(frame[y * 800 + x] == 0x7FFF for x, y in ((10, 362), (130, 370), (740, 360), (734, 400)))
        assert frame[343 * 800 + 300] == 0x7FFF and frame[460 * 800 + 60] == 0x7FFF
        event(0)
        mu.mem_write(models, bytes(4))
        assert (f.word(value), f.word(slider), f.word(line + 8)) == stock, f"turn {turn}: not as the stock again"
    event(1)
    reached = []
    mu.hook_add(UC_HOOK_CODE, lambda *a: reached.append(1), begin=0x2808E574, end=0x2808E575)
    mu.mem_write(0x2808E574, bytes.fromhex("06b070bd"))        # the stock body: its frame popped, nothing drawn
    for ml, widget, drawn in ((1, 0x281B9518, False), (1, 0x281B953C, True), (0, 0x281B9518, True)):
        mu.mem_write(lp.VA + lp.ML_ON_AT, struct.pack("<I", ml))
        reached.clear()
        mu.ctl_flush_tb()
        f.call(lp.VA + lp.HOOKS["picture"][1], FB0, 0, widget, count=100_000)
        assert bool(reached) == drawn, ("the meter's scale", ml, hex(widget), reached)
    event(1)
    mu.mem_write(0x28175358, struct.pack("<I", 1))               # the list shown
    mu.mem_write(lp.GRID_VALUE, bytes(4))
    paint_once = lambda: (mu.ctl_flush_tb(), f.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000))
    mu.mem_write(FB0, bytes(768000))
    paint_once()
    paint_once()
    box = lambda: bytes(b for yy in range(345, 377) for b in mu.mem_read(FB0 + 2 * (yy * 800 + 564), 144))
    clean = box()
    assert any(clean), "no dial on the list"
    for yy in range(355, 373):                              # the meter's bar over the fifth dial, black round a line
        mu.mem_write(FB0 + 2 * (yy * 800 + 564), struct.pack("<H", 0x2108 if yy in (369, 370) else 0) * 72)
    paint_once()
    assert box() == clean, "the meter's bar left on a dial"
    mu.mem_write(0x28175358, bytes(4))
    event(0)
    print("model list knobs: lifted and drawn as dials while shown, stock after")


def joystick(segs):
    """The grid's and the preset list's keys: what the stock routine is given, and the choice it is given it with."""
    f = Floor(segs, True)
    mu = f.mu
    view, event, count = 0x28188EB8, 0x28700000, 0x2814781C
    got = []
    keys_at = {0x280CB230: lp.KEYS_AT, 0x280D0F8C: lp.PKEYS_AT}
    state = lambda: (mu.mem_read(view + 0x43, 1)[0], f.word(view + 0x54), mu.mem_read(view + 0x49, 1)[0])

    blocked = set()

    def stock(m, address, size, _):
        e = bytes(m.mem_read(m.reg_read(UC_ARM_REG_R0), 8))
        got.append((e[1], f.word(m.reg_read(UC_ARM_REG_R0) + 4), state()[1], state()[2]))
        if address == 0x280CB230 and e[1] in (8, 9) and e[1] not in blocked:
            col, chosen = state()[0], state()[1]
            step = -1 if e[1] == 8 else 1
            if col == 1:
                m.mem_write(view + 0x51, bytes([(m.mem_read(view + 0x51, 1)[0] + step) & 255]))
            elif col in (2, 6) and chosen + step >= 0:
                m.mem_write(view + 0x54, struct.pack("<I", chosen + step))
            elif col in (4, 5):
                m.mem_write(view + 0x4F, bytes([(m.mem_read(view + 0x4F, 1)[0] + step) & 255]))

    for at in keys_at:                                          # the stock routines: only watched here
        mu.mem_write(at, bytes.fromhex("7047"))
        mu.hook_add(UC_HOOK_CODE, stock, begin=at, end=at + 1)
    mu.mem_write(0x281043E8, bytes.fromhex("7047"))             # the selected block: DSP 0
    mu.mem_write(count, bytes.fromhex("14207047"))              # twenty models
    # a frame shown while a list is up takes its keys over, only from the stock's routine
    mu.mem_write(lp.VA + 24, struct.pack("<I", OLD | 1))
    for node, slot, routine, mine in ((0x28175358, 0x28188EDC, 0x280CB231, lp.KEYS_AT),
                                      (0x28175370, 0x2818ADAC, 0x280D0F8D, lp.PKEYS_AT)):
        for shown, before, after in ((0, routine, routine), (1, 0, 0), (1, 0x12345, 0x12345),
                                     (1, routine, (lp.VA + mine) | 1)):
            mu.mem_write(node, struct.pack("<I", shown))
            mu.mem_write(slot, struct.pack("<I", before))
            mu.mem_write(FB0, bytes(768000))
            mu.ctl_flush_tb()
            f.call(lp.VA + lp.PRESENT_AT, FB0, count=400_000_000)
            assert f.word(slot) == after, (hex(slot), shown, hex(before), hex(f.word(slot)))
        mu.mem_write(node, bytes(4))
    grid = lambda on: mu.mem_write(lp.GRID_VALUE, struct.pack("<I", on))

    def press(key, col, chosen=0, top=0, cat=3, type_=0, value=1, at=lp.KEYS_AT):
        got.clear()
        mu.mem_write(view + 0x43, bytes([col]))
        mu.mem_write(view + 0x49, bytes([top]))
        mu.mem_write(view + 0x4F, bytes([cat]))
        mu.mem_write(view + 0x51, bytes([type_]))
        mu.mem_write(view + 0x54, struct.pack("<I", chosen))
        mu.mem_write(event, struct.pack("<4BI", 1, key, 0, 0, value))
        mu.ctl_flush_tb()
        f.call(lp.VA + at, event, view, count=2_000_000)
        assert bytes(mu.mem_read(event, 8)) == struct.pack("<4BI", 1, key, 0, 0, value), "the event was changed"
        return [g[0] for g in got]

    up, down, left, right = 8, 9, 10, 11
    grid(0)
    for key in (up, down, left, right, 19):
        assert press(key, 2, 5) == [key] and got[0][2] == 5, "the list's keys changed"
    grid(1)
    assert press(19, 2, 5) == [19] and press(down, 3) == [down] and press(left, 2, 5, value=2) == [left]
    assert press(right, 0) == [right, right] and press(right, 0, cat=1) == [right] and press(down, 0) == [down]
    assert press(down, 1) == [right] and press(up, 1) == []
    assert press(left, 1, type_=1) == [up] and press(left, 1) == [left] and press(right, 1) == [down]
    assert press(left, 2, 5) == [up] and press(left, 2, 4) == [left, left] and press(left, 2, 6, top=2) == [left, left]
    assert press(right, 2, 5) == [down] and press(right, 2, 7) == []
    assert press(up, 2, 2) == [left], "over the first line: the types"
    assert press(up, 2, 6) == [up] and got[0][2:] == (3, 0), got            # the stock steps from 3 to 2
    assert press(up, 2, 13, top=12) == [up] and got[0][2:] == (10, 8), got
    assert press(down, 2, 1) == [down] and got[0][2:] == (4, 0), got        # to 5
    assert press(down, 2, 5) == [down] and got[0][2:] == (8, 4), got        # from the lower line the grid scrolls a line
    assert press(down, 2, 17, top=14) == [down] and got[0][2:] == (18, 14), got   # a short line below: its last model
    assert press(down, 2, 19, top=12) == [] and press(down, 2, 16, top=12) == []
    mu.mem_write(0x280B2DD8, bytes.fromhex("00207047"))        # the favorites: ten of them
    mu.mem_write(0x280B20F0, bytes.fromhex("0a207047"))
    assert press(left, 3) == [up] and press(right, 3) == [down] and press(down, 3) == [down], "the split's cards"
    assert press(up, 5) == [up] and press(down, 4) == [down], "up and down in the inputs and outputs are the stock's"
    index = lambda: bytes(mu.mem_read(view + 0x4F, 1))[0]
    across = lambda key, column, at_: (mu.mem_write(view + 0x4F, bytes([at_])), press(key, column, cat=at_), index())[1:]
    for column, at_, key, want in ((5, 2, right, 6), (5, 6, right, 10), (5, 10, left, 6), (4, 3, right, 9),
                                   (4, 12, right, 16), (4, 8, left, 2)):
        got_keys, now = across(key, column, at_)
        assert got_keys == [down] and now == want, ("across", column, at_, key, got_keys, now, want)
    for column, at_, key in ((5, 2, left), (5, 10, right), (4, 14, right), (4, 0, left)):
        got_keys, now = across(key, column, at_)
        assert got_keys == [] and now == at_, ("across the edge", column, at_, key, got_keys, now)
    assert press(left, 6, 3) == [up] and press(left, 6, 4) == [left] and press(up, 6, 2) == []
    assert press(down, 6, 1) == [down] and got[0][2:] == (4, 0), got
    assert press(up, 6, 6) == [up] and got[0][2:] == (3, 0), got
    assert press(down, 6, 6) == [down] and got[0][2:] == (8, 4), got
    assert press(down, 6, 9, top=4) == []
    final = lambda: (state()[1], state()[2])
    blocked.add(8)                                              # nothing offered before: left still gets out
    assert press(left, 1, type_=2) == [up, left], "stuck in the types"
    assert press(left, 2, 5) == [up, left, left], "stuck in the models"
    assert press(left, 6, 5) == [up, left]
    assert press(up, 2, 13, top=12) == [up, left] and final() == (13, 12), (got, final())     # put back, then types
    assert press(up, 6, 6) == [up] and final() == (6, 0), final()
    blocked.clear()
    blocked.add(9)
    assert press(down, 2, 5) == [down] and final() == (5, 0), final()       # nothing below: nothing moves
    blocked.clear()
    pv = 0x2818AD84
    rows = 0x2818BDB8

    def preset(key, row, number, mode=1):
        got.clear()
        for i in range(8):
            mu.mem_write(rows + 0x30 * i + 0x18, bytes([1 if i == row else 3]))
        mu.mem_write(pv + 0x59, bytes([number]))
        mu.mem_write(pv + 0x6C, bytes([mode]))
        mu.mem_write(event, struct.pack("<4BI", 1, key, 0, 0, 1))
        mu.ctl_flush_tb()
        f.call(lp.VA + lp.PKEYS_AT, event, pv, count=2_000_000)
        return [g[0] for g in got], mu.mem_read(pv + 0x59, 1)[0]

    assert preset(right, 1, 17) == ([down], 20) and preset(left, 5, 21) == ([up], 18)
    assert preset(left, 1, 17) == ([left], 17) and preset(right, 5, 21) == ([right], 21)
    assert preset(right, 1, 125) == ([right], 125) and preset(down, 1, 17) == ([down], 17)
    assert preset(right, 0, 0, mode=0) == ([right], 0) and preset(right, 1, 17, mode=2) == ([right], 17)
    print("joystick: grid and preset keys go to the neighbour on screen; the list's are the stock's")


def screens(segs):
    """The home view hidden: every panel widget back where the stock puts it; shown: lifted again."""
    stock, f = Floor(segs, False), Floor(segs, True)
    stock.call(LAYOUT)
    f.mu.mem_write(HOME_VIEW, struct.pack("<I", 1))
    f.mu.mem_write(lp.VA + lp.OLD_HANDLER_AT, struct.pack("<I", OLD | 1))
    f.call(LAYOUT)

    def places(g):
        b = bytes(g.mu.mem_read(PANEL_LO, PANEL_HI - PANEL_LO))
        return list(struct.unpack(f"<{len(b) // 4}i", b))

    at_stock, lifted = places(stock), places(f)
    moved = [i for i, (a, b) in enumerate(zip(at_stock, lifted)) if a != b]
    assert moved
    slider, surf = SLIDERS + 0x5C, 0x281B9450                 # its surface, grown over two places
    f.mu.mem_write(slider + 0x58, struct.pack("<I", surf))
    f.mu.mem_write(surf, struct.pack("<8i", 118, 80, 6, 360, 118, 4, 6, 378))

    def event(kind, shown):
        f.mu.mem_write(HOME_VIEW, struct.pack("<I", shown))
        f.mu.ctl_flush_tb()
        assert f.call(lp.VA + lp.HANDLER_AT, kind, shown, HOME_VIEW) == 0x77, "the old handler's result was lost"

    event(1, 0)                                                 # another event: nothing moves
    assert all(places(f)[i] == lifted[i] for i in moved)
    for turn in range(3):
        event(0, 0)
        now = places(f)
        assert [now[i] for i in moved] == [at_stock[i] for i in moved], f"turn {turn}: not back to stock"
        assert bytes(f.mu.mem_read(surf, 16)) == bytes(f.mu.mem_read(surf + 16, 16)), "surface not settled"
        f.call(LAYOUT)                                          # a view built meanwhile gets the stock layout
        assert [places(f)[i] for i in moved] == [at_stock[i] for i in moved], "lifted while home is hidden"
        event(0, 1)
        now = places(f)
        assert [now[i] for i in moved] == [lifted[i] for i in moved], f"turn {turn}: not lifted again"
    print(f"screens: {len(moved)} positions go back to stock when home is hidden and lift again when shown")


def setters(segs):
    """Each hooked setter on a widget inside and outside the ranges."""
    f = Floor(segs, True)
    blocks = HOME_VIEW + 0x64
    for y, want in ((90, 88), (162, 149), (234, 211), (306, 272), (198, 180), (30, 30), (400, 400)):
        f.call(lp.HOOKS["image"][0], blocks, 103, y)
        assert (f.word(blocks + 0xC), f.word(blocks + 0x10)) == (103, want), (y, f.word(blocks + 0x10))
    line = HOME_VIEW + 0xD74
    for top, high in ((90, 72), (162, 72), (234, 36), (90, 2)):
        f.call(lp.HOOKS["rect"][0], line, 60, top)
        f.call(lp.HOOKS["size"][0], line, 3, high)
        y, h = f.word(line + 8), f.word(line + 0x10)
        end = 88 + (top + high - 90) * 23 / 27
        assert f.word(line + 4) == 60 and f.word(line + 0xC) == 3
        assert (h == high) if high <= 6 else abs(y + h - end) <= 1, (top, high, y, h)
    arrow = HOME_VIEW + 0x1908
    f.call(lp.HOOKS["image"][0], arrow, 25, 186)
    assert f.word(arrow + 0x10) == 163, f.word(arrow + 0x10)
    other = 0x28300000
    for name, at in (("text", 8), ("image", 0xC), ("rect", 4), ("size", 0xC), ("slider", 0)):
        f.mu.mem_write(other, bytes(0x80))
        f.call(lp.HOOKS[name][0], other, 5, 400)
        assert (f.word(other + at), f.word(other + at + 4)) == (5, 400), name
    # the stock copies the title row's y to the picture beside it: moved once, not twice
    title, picture = 0x281B8AFC, 0x281B89E4
    f.call(lp.HOOKS["text"][0], title, 25, 359)
    f.mu.mem_write(0x281B8913, b"\x00")
    f.call(0x280CCE6C)
    assert (f.word(title + 0xC), f.word(picture + 0x10)) == (303, 303), (f.word(title + 0xC), f.word(picture + 0x10))
    # and the top line's y to the page marker: the marker still goes back to stock off the home view
    marker = 0x281B8930
    f.call(lp.HOOKS["rect"][0], marker, 0, 300)
    assert f.word(marker + 8) == 300, f.word(marker + 8)
    f.mu.mem_write(HOME_VIEW, struct.pack("<I", 0))
    f.mu.mem_write(lp.VA + lp.OLD_HANDLER_AT, struct.pack("<I", OLD | 1))
    f.mu.ctl_flush_tb()
    f.call(lp.VA + lp.HANDLER_AT, 0, 0, HOME_VIEW)
    assert f.word(marker + 8) == 350, f"the page marker stayed at {f.word(marker + 8)}"
    print("setters: home rows mapped, line ends follow, other widgets untouched, a copied title row moved once")


def dials(segs, preview):
    f = Floor(segs, True)
    mu = f.mu
    f.call(LAYOUT)
    values = (0.25, 0.78, 0.45, 0.57, 0.0, 1.0)
    for i, v in enumerate(values):
        s = SLIDERS + 0x5C * i
        mu.mem_write(s + 0x1C, struct.pack("<I", 0xFF9C18))
        mu.mem_write(s + 0x30, struct.pack("<f", v))
        mu.mem_write(s + 0x3D, b"\x01")
    mu.mem_write(SCREEN0, b"\x01")
    mu.mem_write(HOME_VIEW, struct.pack("<I", 1))
    mu.mem_write(STATE60, b"\x00")
    fill = struct.pack("<H", 0x1234) * (800 * 480)

    def frame():
        return list(struct.unpack("<384000H", mu.mem_read(FB0, 768000)))

    mu.mem_write(FB0, fill)
    assert f.call(lp.VA + lp.PRESENT_AT, FB0) == 0x77, "the old present did not run"
    pix = frame()
    boxes = [(64 + 134 * i - 36, 345) for i in range(6)]
    for n, p in enumerate(pix):
        if p != 0x1234:
            x, y = n % 800, n // 800
            assert any(bx <= x < bx + 72 and by <= y < by + 65 or bx - 26 <= x < bx + 98 and 366 <= y < 377
                       for bx, by in boxes), f"drawn outside a dial at {x},{y}"
    orange = ((31 << 10) | (19 << 5) | 3) ^ 1               # one step off the stock's colour
    lit = [sum(pix[(by + j) * 800 + bx + i] == orange for j in range(72) for i in range(72)) for bx, by in boxes]
    assert lit[4] < 20 < lit[0] < lit[2] < lit[3] < lit[1] < lit[5], lit
    if preview:
        from PIL import Image
        im = Image.new("RGB", (800, 480))
        im.putdata([((p >> 10 & 31) * 255 // 31, (p >> 5 & 31) * 255 // 31, (p & 31) * 255 // 31) if p != 0x1234
                    else (0, 0, 0) for p in pix])
        im.crop((0, 348, 800, 431)).resize((1600, 166), Image.NEAREST).save(preview)
    again = [0]
    h = mu.hook_add(UC_HOOK_CODE, lambda *_: again.__setitem__(0, again[0] + 1), begin=lp.VA, end=lp.VA + len(CODE))
    mu.ctl_flush_tb()
    f.call(lp.VA + lp.PRESENT_AT, FB0)                      # nothing changed: only looked at
    mu.hook_del(h)
    assert 0 < again[0] < 2000 and frame() == pix, f"redrawn when nothing changed ({again[0]} instructions)"
    mid = (345 + 36) * 800 + boxes[1][0]
    mu.mem_write(FB0 + 2 * mid, struct.pack("<H", 0x2108) * 72)     # the stock slider painted over one: drawn again
    f.call(lp.VA + lp.PRESENT_AT, FB0)
    assert frame() == pix, "not redrawn after the stock painted over it"
    for rows in ((374,), (367, 368, 373, 374)):             # it clears two rows each side of its track, which showed
        for row in rows:                                    # on the Floor as a black line across the dials
            mu.mem_write(FB0 + 2 * (row * 800 + boxes[1][0] - 23), bytes(2 * 118))
        f.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000)
        assert frame() == pix, f"rows {rows} cleared by the stock and not drawn again"
    # a changed value redraws only some rows: the result must equal a dial drawn whole, for small and large steps
    import random
    rng = random.Random(1)
    fresh = Floor(segs, True)
    for at, size in ((PANEL_LO, PANEL_HI - PANEL_LO), (SCREEN0, 1), (HOME_VIEW, 4), (STATE60, 1)):
        fresh.mu.mem_write(at, bytes(mu.mem_read(at, size)))
    now = 0.5
    steps = [0.0, 0.004, 0.0, 1.0, 0.996, 1.0] + [None] * 150
    for k, target in enumerate(steps):
        if target is None:
            target = min(1.0, max(0.0, now + rng.choice((-1, 1)) * rng.choice((0.004, 0.01, 0.04, 0.2, 0.7))))
        now = target
        for g in (f, fresh):
            g.mu.mem_write(SLIDERS + 0x30, struct.pack("<f", now))
        if k % 2:                                           # half of them with the stock slider repainting its track
            for row in range(369, 373):
                mu.mem_write(FB0 + 2 * (row * 800 + 6), struct.pack("<H", 0x39E7) * 119)
        f.call(lp.VA + lp.PRESENT_AT, FB0)
        fresh.mu.mem_write(FB0, fill)
        fresh.mu.mem_write(lp.VA + 28, bytes(4))
        fresh.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000)
        bx, by = boxes[0]
        for row in range(by, by + 72):
            a = bytes(mu.mem_read(FB0 + 2 * (row * 800 + bx), 144))
            b = bytes(fresh.mu.mem_read(FB0 + 2 * (row * 800 + bx), 144))
            assert a == b, f"step {k} to {now}: row {row} differs from a whole drawing"
    cost = [0]
    mu.mem_write(SLIDERS + 0x30, struct.pack("<f", values[0]))
    f.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000)
    h = mu.hook_add(UC_HOOK_CODE, lambda *_: cost.__setitem__(0, cost[0] + 1))
    mu.ctl_flush_tb()
    mu.mem_write(SLIDERS + 0x30, struct.pack("<f", values[0] + 0.01))
    f.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000)
    mu.hook_del(h)
    print(f"partial redraw equals a whole one over {len(steps)} steps; one small knob step: {cost[0]} instructions")
    mu.mem_write(SLIDERS + 0x30, struct.pack("<f", values[0]))
    f.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000)
    pix = frame()
    bx, by = boxes[2]                                       # a slider goes, the stock having painted over part of its
    band, text = 0x39E7, bx + 5 + 800 * (by + 60)           # dial: all that is left of ours goes, the stock's stays
    for row in range(369, 391):
        mu.mem_write(FB0 + 2 * (row * 800 + bx), struct.pack("<H", band) * 72)
    mu.mem_write(FB0 + 2 * text, struct.pack("<H", 0x7FFF))
    mu.mem_write(SLIDERS + 0x5C * 2 + 0x3D, b"\x00")
    f.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000)
    after = frame()
    for j in range(72):
        for i in range(72):
            at = (by + j) * 800 + bx + i
            want = 0x7FFF if at == text else band if 369 <= by + j < 391 else 0 if j < 65 else 0x1234
            assert after[at] == want, f"stale dial not wiped at {i},{j}: {after[at]:#x}"
    mu.mem_write(SLIDERS + 0x5C * 2 + 0x3D, b"\x01")
    for addr, value, band in ((SCREEN0, b"\x00", 0x39E7), (STATE60, b"\x01", 0x39E7), (SCREEN0, b"\x00", 0x7FFF),
                              (SCREEN0, b"\x00", orange ^ 1)):  # also the stock's white and the dial's category colour
        mu.mem_write(FB0, fill)                             # a menu paints over part of the panel only: no scrap of a
        mu.mem_write(lp.VA + 28, bytes(4))                  # dial stays above its buttons
        f.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000)
        for row in range(372, 440):
            mu.mem_write(FB0 + 2 * (row * 800), struct.pack("<H", band) * 800)
        mu.mem_write(addr, value)
        f.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000)
        after = frame()
        left = {after[(by + j) * 800 + bx + i] for bx, by in boxes for j in range(65) for i in range(72)}
        assert left <= {0, band, 0x1234}, f"scraps of a dial on another screen: {sorted(left)[:6]}"
        assert all(after[row * 800 + x] == band for row in range(372, 440) for x in range(800)), \
            f"erased what the stock drew in {band:#x}"
        mu.mem_write(addr, b"\x01" if addr == SCREEN0 else b"\x00")
    for addr, value in ((SCREEN0, b"\x00"), (STATE60, b"\x01")):
        mu.mem_write(addr, value)
        mu.mem_write(FB0, fill)
        f.call(lp.VA + lp.PRESENT_AT, FB0)
        assert bytes(mu.mem_read(FB0, 768000)) == fill, "drawn on another screen"
        mu.mem_write(addr, b"\x01" if addr == SCREEN0 else b"\x00")
    count = [0]
    g = Floor(segs, True)                       # a fresh machine: a hook added after code ran misses translated blocks
    for at, size in ((PANEL_LO, PANEL_HI - PANEL_LO), (SCREEN0, 1), (HOME_VIEW, 4), (STATE60, 1)):
        g.mu.mem_write(at, bytes(mu.mem_read(at, size)))
    for i in range(6):
        g.mu.mem_write(SLIDERS + 0x5C * i + 0x3D, b"\x01")
    g.mu.hook_add(UC_HOOK_CODE, lambda *_: count.__setitem__(0, count[0] + 1))
    g.call(lp.VA + lp.PRESENT_AT, FB0, count=20_000_000)
    assert count[0] > 6 * 72 * 65, count[0]
    print(f"dials: drawn only in their boxes, wiped when gone, none on other screens; "
          f"{count[0]} instructions for six (time on the Floor not measured)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    segs = list(segments(sys.argv[1]))
    panel_layout(segs)
    setters(segs)
    screens(segs)
    colours(segs)
    cards(segs)
    corners(segs)
    preset_cards(segs)
    preset_widgets(segs)
    settings_screen(segs)
    settings_widgets(segs)
    model_cards(segs)
    settings_knobs(segs)
    thumbnails(segs)
    titled_screens(segs)
    tuner_screen(segs)
    list_pictures(segs)
    model_grid(segs, os.environ.get("GRID_SHOT"))
    global_eq(segs, os.environ.get("GEQ_SHOT"))
    list_dials(segs)
    joystick(segs)
    dials(segs, sys.argv[2] if len(sys.argv) > 2 else None)
    print("OK")
