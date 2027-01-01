"""Offline Unicorn Cortex-M4 emulator + visual renderer for B2 tuner in look_panel.c.
Compiles look_panel.c for Slot A, verifies sizes & hooks via look_reload, renders 4 pitch states
(-20c, -6c, 0c, +15c) into a stretched 2x2 contact sheet PNG before touching the live Floor!"""
import os
import struct
import sys
import types
from PIL import Image

SCRATCH = os.path.dirname(os.path.abspath(__file__))
WT = os.path.abspath(os.path.join(SCRATCH, "..", "..", ".."))
FLOOR = os.path.dirname(SCRATCH)
OUT = os.path.join(WT, "build", "tuner")
HXF = sys.argv[1] if len(sys.argv) > 1 else os.path.join(WT, "build", "tuner", "base.hxf")

sys.path.insert(0, SCRATCH)
sys.path.insert(0, FLOOR)
sys.path.insert(0, os.path.join(FLOOR, "auto"))


sys.modules.setdefault("hx_ctl", types.ModuleType("hx_ctl"))
sys.modules.setdefault("hx_link", types.ModuleType("hx_link"))

import amp_list as al

import look_panel as lp
import look_panel_live as pl
import look_reload as lr
import test_look_reload_emu as emu_mod

FB0 = 0x285A3F50


def fb_to_png(raw_bytes, out_path):
    """Convert 800x480 RGB555 framebuffer to RGB PNG."""
    im = Image.new("RGB", (800, 480))
    px = im.load()
    vals = struct.unpack("<384000H", raw_bytes)
    for y in range(480):
        row = y * 800
        for x in range(800):
            v = vals[row + x]
            px[x, y] = (((v >> 10) & 31) << 3, ((v >> 5) & 31) << 3, (v & 31) << 3)
    im.save(out_path)


def main():
    mu, _ = emu_mod.setup_emu()
    tgt = emu_mod.EmuTarget(mu)

    res = lr.reload_on(tgt, lp, pl, al, tag="nam_note_violet_browse", base_hxf=HXF)
    print("reload_on in Unicorn:", res)
    assert res["near_len"] <= lp.CODE_LIMIT, f"near {res['near_len']} > {lp.CODE_LIMIT}!"
    assert res["far_len"] <= lr.FAR_LIMIT, f"far {res['far_len']} > {lr.FAR_LIMIT}!"

    # Set up tuner state: TUNER_NODE shown, Knob 2 text = "Mute"
    mu.mem_write(0x28175340, struct.pack("<I", 1))
    mute_str = 0x28400100
    mu.mem_write(mute_str, b"Mute\x00")
    mu.mem_write(0x281B8FF0 + 0x30, struct.pack("<I", mute_str))

    present_fn = struct.unpack("<I", mu.mem_read(pl.PRESENT_LITERAL, 4))[0] & ~1
    shots = []
    for idx, (label, note, off_tenths) in enumerate([
        ("flat20", 52, -200),
        ("flat6",  52, -60),
        ("intune", 52, 0),
        ("sharp15", 52, 150),
    ]):
        mu.mem_write(FB0, bytes(800 * 480 * 2))
        # Draw a dummy crisp white "E" inside the note card (y=96..176, x=376..424) as stock note_img does
        for y in range(96, 176):
            for x in range(376, 424):
                if x < 388 or y < 108 or y >= 164 or (130 <= y < 142 and x < 416):
                    mu.mem_write(FB0 + (y * 800 + x) * 2, struct.pack("<H", 0x7FFF))
        mu.mem_write(0x2971D7E4 + 0x10, struct.pack("<i", 116 if idx % 2 else 155))   # Fine / Coarse by turns
        mu.mem_write(0x2818F73C, struct.pack("<Ii", note, off_tenths))
        mu.mem_write(0x281B9F84, struct.pack("<f", float(off_tenths)))
        # Verify fill suppression does not crash or touch note card
        tgt.call(0x2808CFD8, FB0, 19, 329, 70, stack=(116, 0x808080, 6))
        tgt.call(0x2808CFD8, FB0, 173, 196, 56, stack=(22, 0x808080, 6))
        assert tgt.call(present_fn, FB0) == 0x77
        p = os.path.join(OUT, f"emu_b2_{idx}_{label}.png")
        fb_to_png(bytes(mu.mem_read(FB0, 800 * 480 * 2)), p)
        shots.append(p)
        print(f"rendered {label} ({off_tenths/10:+.1f}c) -> {p}")

    out_sheet = os.path.join(OUT, "emu_b2_sheet_seen.png")
    ims = [Image.open(x).convert('RGB') for x in shots]
    ims = [i.resize((round(i.width * 1.07), i.height)) for i in ims]
    sheet = Image.new('RGB', (ims[0].width, sum(i.height + 8 for i in ims)), (60, 60, 66))
    for k, i in enumerate(ims):
        sheet.paste(i, (0, k * (ims[0].height + 8)))
    sheet.save(out_sheet)
    print("wrote stretched preview sheet:", out_sheet)

    # Profile instruction counts: frame 1 (cold), frame 2 (steady), frame 3 (small pitch change)
    from unicorn import UC_HOOK_CODE
    cnt = [0]
    mu.hook_add(UC_HOOK_CODE, lambda u, a, s, d: cnt.__setitem__(0, cnt[0] + 1))
    mu.mem_write(FB0, bytes(800 * 480 * 2))
    mu.mem_write(0x2818F73C, struct.pack("<Ii", 52, -60))
    mu.mem_write(0x281B9F84, struct.pack("<f", -60.0))
    cnt[0] = 0; assert tgt.call(present_fn, FB0) == 0x77; c_cold = cnt[0]
    cnt[0] = 0; assert tgt.call(present_fn, FB0) == 0x77; c_steady = cnt[0]
    mu.mem_write(0x2818F73C, struct.pack("<Ii", 52, -40))
    mu.mem_write(0x281B9F84, struct.pack("<f", -40.0))
    cnt[0] = 0; assert tgt.call(present_fn, FB0) == 0x77; c_move = cnt[0]
    print(f"instructions: cold={c_cold:,}  steady={c_steady:,}  move={c_move:,}")
    assert c_steady < 25_000, f"steady frame too slow: {c_steady}"
    assert c_move < 150_000, f"move frame too slow: {c_move}"


if __name__ == "__main__":
    main()
