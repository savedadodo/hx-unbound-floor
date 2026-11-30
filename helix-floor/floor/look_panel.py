"""Look A, stage 4: builds m4/look_panel.c (linked at VA) with its dial tables.

  python look_panel.py        writes m4/look_panel.bin, prints its size

look_dial.h (generated; the dial's table and the cards' face go to SDRAM): one quadrant of the dial, DIAL/2 square, indexed outward from
the centre, drawn narrower by ASPECT so that it is round on the screen: bits 0..3 the ring's
coverage, 4..7 the face's, 8..15 the angle from the vertical towards the side (0..64 of 256 a turn); and a quarter sine
(0..64 of 256 a turn, in 1/16384) for the pointer.
"""
import math
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "m4", "look_panel.c")
BIN = os.path.join(HERE, "m4", "look_panel.bin")
VA = 0x1008E500                 # after the header module, in the spare local SRAM stage 0 tested
CODE_LIMIT = 0x10091000 - 0x1008E500    # up to the reserve at the top of the spare local SRAM
FAR_VA = 0x29F90000             # the part in SDRAM: watched unchanged through use before it was taken (watch_range.py)
FAR_LIMIT = 0x10000
FAR_BIN = os.path.join(HERE, "m4", "look_panel_far.bin")
DIAL = 72
NAME_PX, NAME_SQUEEZE = 23, 0.76    # the model list's cards' names: small enough that none reaches its picture
ASPECT = 1.07                   # a screen pixel's width over its height (the dials looked stretched sideways on the unit)
OUTER, WIDTH, FACE = 36.0, 5.0, 28.0
FROM, LEN = 11, 25              # the pointer, from the centre
# the face from its top to its bottom: HX Edit Unbound's domed knob, as a colour per row
FACE_STOPS = ((0.0, (80, 84, 96)), (0.55, (42, 45, 53)), (1.0, (22, 23, 28)))
# the setters a hook covers: address, the hook's offset in the module
HOOKS = {"text": (0x2808E008, 0), "image": (0x2808E678, 4), "rect": (0x2808EAB4, 8), "size": (0x2808EB24, 12),
         "slider": (0x2808DB28, 16),
         "fill": (0x2808CFD8, 52), "picture": (0x2808E56C, 56)}
PRESETS_AT, OLD_PRESETS_AT = 60, 64                    # the preset list's paint and the old one
SETTINGS_AT, OLD_SETTINGS_AT = 68, 72                  # Global Settings' paint and the old one
MODELS_AT, OLD_MODELS_AT = 76, 80                      # the model list's paint and the old one
GS_AT, OLD_GS_AT, GS_ON_AT = 84, 88, 92                 # Global Settings' show / hide handler, the old one, shown
PL_AT, OLD_PL_AT, PL_ON_AT = 96, 100, 104               # the preset list's likewise
GRID_ID = 118                   # the spare Global Setting the module reads: 1 (its default), the model list as a picture grid; 0, a list
TEXT_AT, OLD_TEXT_AT = 108, 112                         # the value-text branch and the routine it goes on to
ML_AT, OLD_ML_AT, ML_ON_AT = 116, 120, 124              # the model list's show / hide handler, the old one, shown
KEYS_AT, PKEYS_AT = 128, 136                            # the model list's and the preset list's key routines
HOME_AT, OLD_HOME_AT, SETTINGS_BYTES_AT = 144, 148, 152  # the home view's paint, the old one, the meter's settings
GRID_VALUE = 0x284E80AC + 40 * GRID_ID + 0xC            # its value in the settings' store
PRESENT_AT = 20                 # lp_present's branch
HANDLER_AT, OLD_HANDLER_AT, LIFTED_AT = 40, 44, 48      # lp_handler's branch, the old handler, 1 while home is shown

LD = """ENTRY(entry)
SECTIONS {
  . = %#x;
  .text : { KEEP(*(.text.entry)) *(.text*) *(.rodata*) }
  .data : { *(.data*) *(.bss*) *(COMMON) }
  . = %#x;
  .far : { *(.far*) }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.note*) }
}
"""


def c555(r, g, b):
    return (r >> 3) << 10 | (g >> 3) << 5 | b >> 3


def quadrant():
    half = DIAL // 2
    rows = []
    for y in range(half):
        row = []
        for x in range(half):
            ring = face = 0
            for sj in range(4):
                for si in range(4):
                    d = math.hypot((x + (si + 0.5) / 4) * ASPECT, y + (sj + 0.5) / 4)
                    ring += OUTER - WIDTH <= d <= OUTER
                    face += d <= FACE
            angle = round(math.atan2((x + 0.5) * ASPECT, y + 0.5) / (2 * math.pi) * 256)
            rim = FACE - 1.4 <= math.hypot((x + 0.5) * ASPECT, y + 0.5) <= FACE + 0.5
            row.append(min(15, ring) | min(15, face) << 4 | angle << 8 | rim << 15)
        rows.append(row)
    return rows


def sines():
    return [round(math.sin(n / 256 * 2 * math.pi) * 16384) for n in range(65)]


def face_rows():
    out = []
    for j in range(DIAL):
        t = min(1.0, max(0.0, (j + 0.5 - DIAL / 2 + FACE) / (2 * FACE)))
        for (a, ca), (b, cb) in zip(FACE_STOPS, FACE_STOPS[1:]):
            if t <= b:
                break
        k = (t - a) / (b - a)
        grey = sum(u + (v - u) * k for u, v in zip(ca, cb)) / 3 * 31 / 255
        pair = []                       # one level for every channel (no colour stripes), blue one up; dithered
        for i in range(2):
            level = int(grey + ((0.125, 0.625), (0.875, 0.375))[j & 1][i])
            pair.append(level << 10 | level << 5 | min(31, level + 1))
        out.append(pair)
    return out


def name_face():
    """The cards' names' atlas as words, laid out like the header font's (look_header.py) with the pixels' places from
    its own start, and the row its capitals are centred on."""
    import look_header as lh
    a = lh.Atlas(NAME_PX, NAME_SQUEEZE)
    body = bytearray(struct.pack("<HH", a.h, 0) + bytes(8 * 95))
    for k in range(95):
        adv, w, alpha = a.g[chr(lh.FIRST + k)]
        ink = [i for i, v in enumerate(alpha) if v]
        top, rows = (ink[0] // w, ink[-1] // w + 1 - ink[0] // w) if ink else (0, 0)
        cut = max((i % w for i in ink), default=-1) + 1
        struct.pack_into("<BBBBI", body, 4 + 8 * k, adv, cut, top, rows, len(body))
        for j in range(top, top + rows):
            row = alpha[j * w:j * w + cut]
            for i in range(0, cut, 8):
                body += struct.pack("<I", sum(v << 4 * n for n, v in enumerate(row[i:i + 8])))
    return list(struct.unpack(f"<{len(body) // 4}I", body)), (a.ink("H")[1] + a.ink("H")[3]) // 2


def header():
    words, centre = name_face()
    t = [v for row in quadrant() for v in row]
    d = ", ".join(str(v) for v in sines())
    f = ", ".join("{ %d, %d }" % tuple(v) for v in face_rows())
    return (f"#define DIAL {DIAL}\n#define DIAL_LEN {LEN}\n#define DIAL_TRACK {c555(43, 46, 55)}\n"
            f"#define DIAL_FROM {FROM}\n#define DIAL_RING {int(WIDTH)}\n#define DIAL_RIM {c555(72, 76, 88) ^ 1}\n"
            f"#define DIAL_INK {c555(255, 255, 255) ^ 1}\n"
            f"static const unsigned short dial_face[{DIAL}][2] = {{ {f} }};\n"
            "#define XSTR_(x) #x\n#define XSTR(x) XSTR_(x)\n"
            f"#define DIAL_ASPECT {round(ASPECT * 256)}\n"
            f"static const unsigned short dial_q[{len(t)}] __attribute__((section(\".far.q\"))) = "
            f"{{ {', '.join(map(str, t))} }};\n"
            f"static const short dial_sin[65] = {{ {d} }};\n"
            f"#define NAME_CENTRE {centre}\n"
            f"static const unsigned int name_font[{len(words)}] __attribute__((section(\".far.font\"))) = "
            f"{{ {', '.join(map(str, words))} }};\n")


def parts(elf):
    """The loaded sections of the linked file as two images: the one from VA and the one from FAR_VA."""
    shoff, = struct.unpack_from("<I", elf, 32)
    size, num = struct.unpack_from("<2H", elf, 46)
    out = {VA: bytearray(), FAR_VA: bytearray()}
    for i in range(num):
        _, kind, flags, addr, offset, length = struct.unpack_from("<6I", elf, shoff + size * i)
        if not flags & 2 or not length:                 # not loaded
            continue
        base = FAR_VA if addr >= FAR_VA else VA
        assert addr >= base and kind in (1, 8), (hex(addr), kind)
        image, end = out[base], addr - base + length
        image.extend(bytes(max(0, end - len(image))))
        if kind == 1:                                   # else zeroed memory (.bss)
            image[addr - base:end] = elf[offset:offset + length]
    return bytes(out[VA]), bytes(out[FAR_VA])


def build():
    """Compile and link at VA -> the code bytes (also written to m4/look_panel.bin)."""
    with tempfile.TemporaryDirectory() as d:
        ld, elf = os.path.join(d, "m.ld"), os.path.join(d, "m.elf")
        open(ld, "w").write(LD % (VA, FAR_VA))
        open(os.path.join(d, "look_dial.h"), "w").write(header())
        zig = [sys.executable, "-m", "ziglang"]
        env = dict(os.environ, ZIG_LOCAL_CACHE_DIR=os.path.join(d, "l"), ZIG_GLOBAL_CACHE_DIR=os.path.join(d, "g"))
        subprocess.run(zig + ["cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4", "-Os", "-ffreestanding",
                              "-fno-builtin", "-fno-sanitize=undefined", "-fno-unwind-tables",
                              "-fno-asynchronous-unwind-tables", "-nostdlib", "-g0", f"-DVA={VA:#x}", "-Wall", "-Werror",
                              "-I", d, "-Wl,-T," + ld, "-Wl,-e,entry", SRC, "-o", elf], check=True, timeout=180, env=env)
        code, far = parts(open(elf, "rb").read())
    code += bytes(-len(code) % 4)
    far += bytes(-len(far) % 4)
    assert 0 < len(far) <= FAR_LIMIT, f"the SDRAM part is {len(far)} bytes"
    open(BIN, "wb").write(code)
    open(FAR_BIN, "wb").write(far)
    return code


if __name__ == "__main__":
    code = build()
    print(f"code {len(code)} bytes at {VA:#x} (limit {CODE_LIMIT}), "
          f"{os.path.getsize(FAR_BIN)} bytes at {FAR_VA:#x}")
