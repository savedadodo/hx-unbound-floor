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


ICON = 28                       # an input's / output's icon, square, 16 levels
ART_W, ART_H = 128, 80          # a split's drawing, 4 levels, in two inks: the card's and a blue second one
ICONS = ("none", "multi", "guitar", "aux", "variax", "mags", "mic", "return", "digital", "usb", "path", "outs", "jack",
         "xlr", "send")


def _canvas(w, h, k=4):
    from PIL import Image, ImageDraw
    im = Image.new("L", (w * k, h * k), 0)
    return im, ImageDraw.Draw(im)


def _bezier(p0, p1, p2, p3, n=24):
    return [tuple((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c + t ** 3 * d
                  for a, b, c, d in zip(p0, p1, p2, p3)) for t in (i / n for i in range(n + 1))]


def icon_image(kind):
    """The icon `kind`, drawn on a 40-unit square centred on 0 and reduced to ICON pixels."""
    from PIL import Image
    k = 4
    im, d = _canvas(ICON, ICON, k)
    u = ICON * k / 40.0

    def at(x, y):
        return ((x + 20) * u, (y + 20) * u)

    def line(*pts, w=3.0):
        q = [at(*p) for p in pts]
        d.line(q, fill=255, width=int(w * u), joint="curve")
        r = w * u / 2
        for x, y in (q[0], q[-1]):
            d.ellipse([x - r, y - r, x + r, y + r], fill=255)

    def ring(x, y, r, w=3.0):
        a, b = at(x - r, y - r), at(x + r, y + r)
        d.ellipse([a[0], a[1], b[0], b[1]], outline=255, width=int(w * u))

    def dot(x, y, r):
        a, b = at(x - r, y - r), at(x + r, y + r)
        d.ellipse([a[0], a[1], b[0], b[1]], fill=255)

    def frame(x0, y0, x1, y1, r=3, w=3.0):
        a, b = at(x0, y0), at(x1, y1)
        d.rounded_rectangle([a[0], a[1], b[0], b[1]], r * u, outline=255, width=int(w * u))

    def guitar(dx=0.0, dy=0.0):
        def turn(x, y):
            c, s = math.cos(math.radians(38)), math.sin(math.radians(38))
            return (x * c - y * s + dx, x * s + y * c + dy)

        body = (_bezier((0, -2), (-7, -4), (-11, 3), (-7, 6)) + _bezier((-7, 6), (-14, 10), (-12, 19), (0, 19))
                + _bezier((0, 19), (12, 19), (14, 10), (7, 6)) + _bezier((7, 6), (11, 3), (7, -4), (0, -2)))
        line(*[turn(*p) for p in body], w=2.8)
        line(turn(0, -2), turn(0, -15), w=3)
        line(turn(-3.5, -19), turn(3.5, -19), turn(2.5, -15), turn(-2.5, -15), turn(-3.5, -19), w=2.4)
        dot(*turn(0, 10), 3)

    if kind == "none":
        line((-10, -10), (10, 10), w=3.4)
        line((10, -10), (-10, 10), w=3.4)
    elif kind == "multi":
        guitar(5, -4)
        a, b = at(-16, -9), at(9, 20)
        d.ellipse([a[0], a[1], b[0], b[1]], fill=0)
        guitar(-3, 2)
    elif kind == "guitar":
        guitar()
    elif kind == "aux":
        line((-18, 4), (-9, 4))
        frame(-9, -4, 9, 12)
        line((9, 4), (14, 4))
        dot(16, 4, 3)
        line((-3, -10), (3, -16), (3, -9), w=2.6)
    elif kind == "variax":
        line((-14, -10), (0, 12), (14, -10), w=4.4)
    elif kind == "mags":
        line((-14, -4), (0, 15), (14, -4), w=4)
        for i in range(5):
            dot(-12 + 6 * i, -13, 2.2)
    elif kind == "mic":
        frame(-7, -18, 7, 5, r=7)
        line(*_bezier((-13, -2), (-13, 14), (13, 14), (13, -2)))
        line((0, 11), (0, 17))
        line((-8, 17), (8, 17))
    elif kind == "return":
        line((14, -13), (-7, 8), w=3.4)
        line((-7, -4), (-7, 8), (5, 8), w=3.4)
        line((-14, 16), (14, 16), w=3)
    elif kind == "send":
        line((-13, 8), (8, -13), w=3.4)
        line((-4, -13), (8, -13), (8, -1), w=3.4)
        line((-14, 16), (14, 16), w=3)
    elif kind == "digital":
        frame(-17, -13, 17, 13, r=5)
        line((-9, 6), (-9, -5), (0, -5), (0, 6), (9, 6), (9, -5), w=2.8)
    elif kind == "usb":
        line((0, 14), (0, -14))
        line((-5, -10), (0, -17), (5, -10))
        line((0, 8), (-10, 1), (-10, -5), w=2.6)
        line((0, 3), (10, -3), (10, -8), w=2.6)
        dot(0, 15, 3.4)
        dot(-10, -7, 3)
        a, b = at(7, -14), at(13, -8)
        d.rectangle([a[0], a[1], b[0], b[1]], fill=255)
    elif kind == "path":
        line(*_bezier((-13, -13), (6, -13), (9, -4), (9, 13)), w=3.8)
        line((1, 6), (9, 15), (17, 6), w=3.8)
    elif kind == "outs":
        line((-8, 0), (13, 0), w=3.6)
        line((4, -10), (15, 0), (4, 10), w=3.6)
        line((-16, -8), (-9, -8), w=3.2)
        line((-16, 8), (-9, 8), w=3.2)
    elif kind == "jack":
        line((0, -17), (15, -8.5), (15, 8.5), (0, 17), (-15, 8.5), (-15, -8.5), (0, -17))
        ring(0, 0, 7.5)
    elif kind == "xlr":
        ring(0, 0, 17)
        for x, y in ((-7, -3), (7, -3), (0, 8)):
            dot(x, y, 3.2)
    else:
        raise ValueError(kind)
    return im.resize((ICON, ICON), Image.LANCZOS)


def split_image(kind):
    """Split `kind`'s drawing: what happens to the signal, as two layers (the card's ink, the blue one)."""
    from PIL import Image
    k = 4
    layers = [_canvas(ART_W, ART_H, k) for _ in range(2)]
    cx, cy, a, b = ART_W / 2, ART_H / 2, 3, ART_W - 3

    def line(layer, pts, w=4.0):
        d = layers[layer][1]
        q = [(x * k, y * k) for x, y in pts]
        d.line(q, fill=255, width=int(w * k), joint="curve")
        r = w * k / 2
        for x, y in (q[0], q[-1]):
            d.ellipse([x - r, y - r, x + r, y + r], fill=255)

    def dot(layer, x, y, r):
        layers[layer][1].ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=255)

    if kind == "y":
        fork = cx - 18
        for way in (-1, 1):
            line(0, [(a, cy)] + _bezier((fork, cy), (cx, cy), (cx, cy + 26 * way), (cx + 20, cy + 26 * way))
                 + [(b, cy + 26 * way)])
        dot(0, fork, cy, 6.5)
    elif kind == "ab":
        line(0, [(a, cy), (cx - 24, cy), (cx + 8, cy - 25), (b, cy - 27)])
        dot(0, cx - 24, cy, 6.5)
        dot(0, cx + 8, cy - 25, 5.5)
        line(1, [(cx + 8, cy + 27), (b, cy + 27)])
        dot(1, cx + 8, cy + 27, 5.5)
    elif kind == "xo":
        line(0, _bezier((a, cy - 20), (cx - 20, cy - 22), (cx - 4, cy - 10), (cx + 14, cy + 32)))
        line(1, _bezier((cx - 14, cy + 32), (cx + 4, cy - 10), (cx + 20, cy - 22), (b, cy - 20)))
    else:
        pts = [(a + i * 6, cy - math.sin(i * 1.3) * (30 if 6 <= i <= 13 else 10)) for i in range(int((b - a) / 6) + 1)]
        line(0, pts, 3.2)
        for x in range(a, b - 4, 11):
            line(1, [(x, cy - 19), (x + 5, cy - 19)], 2.2)
    return [im.resize((ART_W, ART_H), Image.LANCZOS) for im, _ in layers]


def _pack(im, bits):
    """Pixels `bits` each, the left one lowest, every row from a new word."""
    w, h = im.size
    data, top, per = im.tobytes(), (1 << bits) - 1, 32 // bits
    out = []
    for j in range(h):
        row = [(v * top + 127) // 255 for v in data[j * w:(j + 1) * w]]
        for i in range(0, w, per):
            out.append(sum(v << bits * n for n, v in enumerate(row[i:i + per])))
    return out


def drawings():
    icons = [v for name in ICONS for v in _pack(icon_image(name), 4)]
    art = [v for name in ("y", "ab", "xo", "dyn") for layer in split_image(name) for v in _pack(layer, 2)]
    return (f"#define ICON {ICON}\n#define ART_W {ART_W}\n#define ART_H {ART_H}\n"
            f"static const unsigned int picker_icons[{len(icons)}] __attribute__((section(\".far.icons\"))) = "
            f"{{ {', '.join(map(str, icons))} }};\n"
            f"static const unsigned int split_art[{len(art)}] __attribute__((section(\".far.art\"))) = "
            f"{{ {', '.join(map(str, art))} }};\n"
            + "".join(f"#define ICON_{name.upper()} {i}\n" for i, name in enumerate(ICONS)))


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
            + drawings() +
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
