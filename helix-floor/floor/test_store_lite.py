"""The store's kinds (NAM_STORE_LITE): kind 2 (NAM Lite, layer byte 0 / 16 / 14) and
kind 3 (NAM Pedal) captures in the 1..128 number space beside the Fulls. Unicorn, the lite variant's committed modules
(m4/nam_store_{cmd,emmc}_lite.bin) over the release image's rJFS (the harness of test_store_emmc / test_store_cmd).

One test per rule of the lite store:
  - hdr_state by kind (KINDS): a kind 2 / 3 header with an allowed layer byte, its PLEN / file length and CRC is OK;
    any other kind, layer byte, fmt, length or CRC is FOREIGN; LAYOUT / VMAP (RESEND) for kind 1 only;
  - BEGIN: key 5 = kind | layer << 8 (1, 2, 0x1002, 0x0E02, 3; anything else -64), the kind's total, layout / vmap 0
    or absent for kinds 2 / 3, kind 1 still needs keys 10 and 14 (-3); COMMIT writes the header with the kind / layer;
  - the validator (PUT's last piece and COMMIT): signature, scale, word 4 per kind, Pedal words 6 / 7, word 7 vs the
    layer byte, every word finite and within FLOAT_BOUND;
  - occ_cmp: a REPLACE takes a number only for the same cid and the same kind;
  - ce_read_capture (AFB) and the staged read refuse kinds 2 / 3 before a byte is copied; store_read_lite reads them;
  - the name cache's state byte carries (kind - 1) << 2 and the layer class << 4 (a Full entry is the Full store's);
  - LDIRTY is set wherever DIRTY is and only the feed clears it;
  - a Full's every byte (card, header, replies, name cache) is the same on both variants.
Needs HX_FLOOR_HXF (or HX_FN_IMAGE) as test_store_cmd.  usage: python test_store_lite.py [-k name] [--mutants]"""
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nam_store as NS  # noqa: E402
import test_store_emmc as T  # noqa: E402
from test_store_emmc import Skip, store_card, put_slot, slot_img, rec, payload, cid_of  # noqa: E402
from test_store_cmd import booted, begin_p, cache, upload, RELEASE_ENV, LITE_RELEASE_ENV, LITE_DEBUG_ENV  # noqa: E402
from test_store_foreign_lite import lite_payload, lite_header, lite_cid  # noqa: E402

LITE_ENV = LITE_RELEASE_ENV                    # (the release profile in full: no debug ops)
OFF_ENV = dict(RELEASE_ENV, NAM_STORE_LITE="0")     # the Full-only bins whatever HX_STORE_LITE says (RELEASE_ENV is the fallback profile)
# LITE_DEBUG_ENV: the debug twin's profile in full (test_store_cmd: NAM_STORE_LITE and NAM_LITE_POOL with the debug ops)
K1, K2, K3 = NS.KIND_FULL, NS.KIND_LITE, NS.KIND_PEDAL
STAGING = NS.STAGING
DST = 0x20040000


def lpay(seed, kind=K2, layer=0, w7=None, **words):
    """A kind 2 / 3 payload whose word 7 mirrors `layer` (w7: its bits instead); words: {index: float bits}."""
    d = bytearray(lite_payload(seed, pedal=kind == K3))
    if kind == K2:
        struct.pack_into("<I", d, 28, NS.LITE_W7[layer][-1] if w7 is None else w7)
    for k, v in words.items():
        struct.pack_into("<I", d, 4 * int(k[1:]), v)
    return bytes(d)


VARIANTS = {"lite": (K2, 0), "lite23": (K2, 0), "lite16": (K2, 16), "lite14": (K2, 14), "pedal": (K3, 0)}


def vpay(name, seed):
    kind, layer = VARIANTS[name]
    return lpay(seed, kind, layer, w7=0 if name == "lite" else None)


def lite_file(card, f, d, kind, layer, cid=None, name=None, seq=1, hdr=None):
    body = (hdr or lite_header(f, d, cid or lite_cid(f), name if name is not None else f"lite {f}".encode(), kind,
                               layer)) + d
    put_slot(card, f, slot_img(rec("V", len(body), seq), rec("Z"), body))
    return body


# The mixed card: Fulls at 1 and 4, Lite 0 at 2, Pedal at 3, Lite 16 at 5, Lite 14 at 7
LITES = {2: (K2, 0), 3: (K3, 0), 5: (K2, 16), 7: (K2, 14)}


def mixed_card():
    card = store_card([1, 4])
    for f, (kind, layer) in LITES.items():
        lite_file(card, f, lpay(f, kind, layer), kind, layer)
    return card


def lbegin(seed=1, kind=K2, layer=0, d=None, **over):
    """BEGIN's params for a kind 2 / 3 payload (no keys 10 / 14); kN=value overrides key N (None drops it)."""
    d = d if d is not None else lpay(seed, kind, layer)
    p = {1: 2, 2: 9, 5: kind | layer << 8, 6: len(d), 7: zlib.crc32(d), 8: b"L", 9: lite_cid(seed), 11: -1}
    p.update({int(k[1:]): v for k, v in over.items()})
    return {k: v for k, v in p.items() if v is not None}


def lupload(fl, d, kind=K2, layer=0, idx=-1, cid=None, replace=False, token=9, commit=True, name=b"L"):
    p = {1: 2, 2: token, 5: kind | layer << 8, 6: len(d), 7: zlib.crc32(d), 8: name, 9: cid or lite_cid(1), 11: idx}
    if replace:
        p[13] = 1
    r = fl.op(p)
    if r[0] != "ok":
        return r
    for off in range(0, len(d), NS.PUT_MAX):
        r = fl.op({1: 3, 2: token, 3: off, 4: d[off:off + NS.PUT_MAX]})
        if r[0] != "ok":
            return r
    if not commit:
        return r
    if fl.sb("WGATE") != 1:
        assert fl.arm() == ("ok", {14: 1})
    c = {1: 4, 2: token}
    if replace:
        c[13] = 1
    return fl.op(c)


def read_lite(fl, idx, dst=DST):
    """store_read_lite through SB_FN_LITE, as the Lite feed calls it: (r0, r1, the bytes at dst when r0 > 0)."""
    fn = fl.sb("FN_LITE")
    assert fn == (T.CMD_VA + fl.csym["store_read_lite"]) | 1, hex(fn)
    r0, r1 = fl.call2(fn, idx, dst)
    return r0, r1 & 0xFFFF if r0 > 0 else None, fl.rd(dst, r0) if r0 > 0 else None


# --- hdr_state by kind -----------------------------------------------------------------------------------------------
def test_classify_kinds():
    fl = booted(mixed_card(), env=LITE_ENV)
    for f in (1, 4, *LITES):
        assert fl.core("CLASSIFY", f, 1) == NS.ST_OK, f
    r = fl.op({1: 1})
    ents = {e[11]: e for e in r[1][2]}
    for f, (kind, layer) in LITES.items():                             # key 5 as BEGIN's: kind | layer << 8
        assert ents[f][5] == kind | layer << 8 and ents[f][16] == NS.ST_OK and ents[f][6] == NS.LITE_PLEN, ents[f]
    assert ents[1][5] == K1 and ents[4][5] == K1
    d = lpay(6)

    def one(hdr=None, body_d=d, kind=K2, layer=0, extra=b""):
        card = store_card([])
        lite_file(card, 6, body_d + extra, kind, layer, hdr=hdr)
        return booted(card, env=LITE_ENV).core("CLASSIFY", 6, 1)

    def h(**kw):
        keep = kw.pop("keep_crc", False)
        b = bytearray(lite_header(6, d, lite_cid(6), b"x", kw.pop("kind", K2), kw.pop("layer", 0)))
        for off, (fmt, v) in kw.items():
            struct.pack_into(fmt, b, int(off[1:], 16), v)
        if not keep:
            struct.pack_into("<I", b, 0x7C, zlib.crc32(bytes(b[:0x7C])))
        return bytes(b)

    assert one() == NS.ST_OK
    assert one(kind=K3, layer=0, body_d=lpay(6, K3)) == NS.ST_OK
    for kind, layer in ((K2, 16), (K2, 14)):
        assert one(kind=kind, layer=layer) == NS.ST_OK
    foreign = {
        "kind 2 layer 15": h(o4=("<I", NS.STORE_FMT | K2 << 16 | 15 << 24)),
        "kind 2 layer 23": h(o4=("<I", NS.STORE_FMT | K2 << 16 | 23 << 24)),
        "kind 2 layer 0x80": h(o4=("<I", NS.STORE_FMT | K2 << 16 | 0x80 << 24)),
        "kind 3 layer 16": h(o4=("<I", NS.STORE_FMT | K3 << 16 | 16 << 24)),
        "kind 3 layer 14": h(o4=("<I", NS.STORE_FMT | K3 << 16 | 14 << 24)),
        "kind 1 layer 16 (8,192 B)": h(o4=("<I", NS.STORE_FMT | K1 << 16 | 16 << 24)),
        "kind 4": h(o4=("<I", NS.STORE_FMT | 4 << 16)),
        "kind 0": h(o4=("<I", NS.STORE_FMT)),
        "kind 0x102": h(o4=("<I", NS.STORE_FMT | 0x102 << 16)),
        "fmt 1": h(o4=("<I", 1 | K2 << 16)),
        "fmt 3": h(o4=("<I", 3 | K2 << 16)),
        "fmt 0x10002": h(o4=("<I", (NS.STORE_FMT | 0x100) | K2 << 16)),
        "PLEN 8196": h(o14=("<I", 8196)),
        "PLEN Full's": h(o14=("<I", NS.PLEN)),
        "index": h(o8=("<I", 7)),
        "index pad": h(o8=("<I", 6 | 1 << 16)),
        "magic": h(o0=("<I", NS.NAMC ^ 1)),
        "header CRC": h(o30=("<B", 0x41), keep_crc=True),
    }
    for what, hdr in foreign.items():
        assert one(hdr=hdr) == NS.ST_FOREIGN, what
    assert one(extra=b"\0" * 4) == NS.ST_FOREIGN, "file length"
    assert one(body_d=d[:-4]) == NS.ST_FOREIGN, "file length short"
    assert one(hdr=h(), extra=b"\0" * 4) == NS.ST_FOREIGN, "file length (the header's PLEN right)"
    assert one(hdr=h(), extra=b"\0" * 512) == NS.ST_FOREIGN, "file length + a sector"
    # LAYOUT / VMAP: kind 1 only (a kind 2 / 3 file never needs a re-send)
    assert one(hdr=h(oC=("<I", NS.LAYOUT), o10=("<I", 1))) == NS.ST_OK
    # kind 1 is the Full store's: another layout is RESEND, a Full header on a Lite length is FOREIGN
    card = store_card([])
    full = payload(6)
    body = T.header(6, full, cid_of(6), b"f", layout=NS.LAYOUT ^ 1) + full
    put_slot(card, 6, slot_img(rec("V", len(body), 1), rec("Z"), body))
    assert booted(card, env=LITE_ENV).core("CLASSIFY", 6, 1) == NS.ST_RESEND
    body = T.header(6, d, cid_of(6), b"f") + d
    put_slot(card, 6, slot_img(rec("V", len(body), 1), rec("Z"), body))
    assert booted(card, env=LITE_ENV).core("CLASSIFY", 6, 1) == NS.ST_FOREIGN


# --- the reads: AFB's refuses kinds 2 / 3, store_read_lite reads only them ------------------------------------------
def test_read_capture_refuses_lites():
    fl = booted(mixed_card(), env=LITE_ENV)
    fl.op({1: 0})
    for f in LITES:
        fl.wr(DST, b"\xA5" * 64)
        r, _ = fl.read_capture(f, dst=DST)
        assert r == -61, (f, r)
        assert fl.rd(DST, 64) == b"\xA5" * 64, f                       # not a byte copied
    assert fl.read_capture(1) == (NS.PLEN, payload(1))
    assert fl.writes == [] and fl.repairs == 0
    # the staging: a Lite staged is not AFB's either (SELECT_STAGED plays the staging)
    fl = booted(store_card([]), env=LITE_DEBUG_ENV, armed=True)
    d = lpay(3)
    assert lupload(fl, d, commit=False) == ("ok", {3: len(d)})
    assert fl.sb("STAGED") == len(d)
    fl.wr(DST, b"\xA5" * 64)
    assert fl.read_capture(0xFF, dst=DST)[0] == -61 and fl.rd(DST, 64) == b"\xA5" * 64
    assert fl.op({1: 5, 2: 9}) == ("ok", {3: 0})
    assert fl.read_capture(0xFF)[0] == -60                              # nothing staged: empty, as the Full store
    full = payload(3)
    assert fl.op(begin_p(3, k7=zlib.crc32(full)))[0] == "ok"
    for off in range(0, len(full), 960):
        fl.op({1: 3, 2: 9, 3: off, 4: full[off:off + 960]})
    assert fl.read_capture(0xFF) == (NS.PLEN, full)


def test_read_lite():
    card = mixed_card()
    fl = booted(card, env=LITE_ENV)
    assert read_lite(fl, 2)[0] == -65                                   # nothing mounted yet
    fl.op({1: 0})
    fl.set_sb("LASTRD", 77)
    for f, (kind, layer) in LITES.items():
        assert read_lite(fl, f) == (NS.LITE_PLEN, kind | layer << 8, lpay(f, kind, layer)), f
    assert fl.sb("LASTRD") == 77                                        # AFB's word untouched
    fl.wr(DST, b"\xA5" * 64)
    for idx, want in ((1, -61), (4, -61), (6, -60), (128, -60), (0, -60), (129, -60), (0xFF, -60)):
        assert read_lite(fl, idx)[0] == want, idx
    assert fl.rd(DST, 64) == b"\xA5" * 64
    fl.ir_busy = True
    assert read_lite(fl, 2)[0] == -64
    fl.ir_busy = False
    fl.card_busy = True
    assert read_lite(fl, 2)[0] == -64
    fl.card_busy = False
    assert fl.writes == [] and fl.repairs == 0
    # the payload's CRC is checked
    bad = dict(card)
    sec = NS.BASE_SEC + 5 * NS.SPF + 3
    bad[sec] = bytes([bad[sec][0] ^ 1]) + bad[sec][1:]
    fl = booted(bad, env=LITE_ENV)
    fl.op({1: 0})
    assert read_lite(fl, 5)[0] == -61 and read_lite(fl, 7)[0] == NS.LITE_PLEN
    # a needs-fix Lite: refused (-62), never opened
    card = mixed_card()
    lite = lite_file({}, 6, lpay(6), K2, 0)
    put_slot(card, 6, slot_img(rec("G"), rec("V", len(lite), 2), b"", lite))
    fl = booted(card, env=LITE_ENV)
    fl.op({1: 0})
    assert fl.core("CLASSIFY", 6, 0) == NS.ST_FIX
    assert read_lite(fl, 6)[0] == -62 and fl.repairs == 0 and fl.writes == []
    # a split COMMIT holds the cache: busy
    fl = booted(mixed_card(), env=LITE_DEBUG_ENV, armed=True)
    assert fl.op({1: 0x4A, 13: 1}) == ("ok", {13: 1})
    assert lupload(fl, vpay("lite16", 9), K2, 16, idx=9) == ("ok", {11: 9, 30: 1})
    assert read_lite(fl, 2)[0] == -64
    while fl.op({1: 0})[1][30] == 1:
        pass
    assert read_lite(fl, 9) == (NS.LITE_PLEN, K2 | 16 << 8, vpay("lite16", 9))


# --- BEGIN and COMMIT per kind ---------------------------------------------------------------------------------------
def test_begin_kinds():
    fl = booted(mixed_card(), env=LITE_ENV)
    for kind, layer in ((K2, 0), (K2, 16), (K2, 14), (K3, 0)):
        r = fl.op(lbegin(1, kind, layer))
        assert r == ("ok", {2: 9, 11: 6, 4: NS.PUT_MAX}), (kind, layer, r)     # the lowest empty number
        assert fl.sess("S_KIND") == kind | layer << 8
        assert fl.op(lbegin(1, kind, layer, k10=0, k14=0))[0] == "ok"           # 0 is "absent"
    for k5 in (0, 4, 0xFF, 0x1001, 0x1003, 0x0E03, 0x0F02, 0x1702, 0x0002 | 1 << 16, 0x1002 | 1 << 16, -1, -2,
               0x0101, 0x0201):
        assert fl.op(lbegin(1, K2, 0, k5=k5)) == ("err", -64), hex(k5 & 0xFFFFFFFF)
    for over in (dict(k6=NS.PLEN), dict(k6=NS.LITE_PLEN - 4), dict(k6=NS.LITE_PLEN + 4), dict(k10=NS.LAYOUT),
                 dict(k14=NS.VMAP), dict(k10=1), dict(k14=1)):
        for kind in (K2, K3):
            assert fl.op(lbegin(1, kind, 0, **over)) == ("err", -64), (kind, over)
    # kind 1: The Full store's checks, keys 10 and 14 still needed (-3), the Full's total
    assert fl.op(begin_p(8))[0] == "ok"
    assert fl.op(begin_p(8, k10=None)) == ("err", -3) and fl.op(begin_p(8, k14=None)) == ("err", -3)
    assert fl.op(begin_p(8, k6=NS.LITE_PLEN)) == ("err", -64)
    assert fl.op(begin_p(8, k5=1 | 16 << 8)) == ("err", -64)
    # numbers: a Lite's number is occupied (no REPLACE), its cid elsewhere is -67
    assert fl.op(lbegin(1, k11=2)) == ("err", -67)
    assert fl.op(lbegin(1, k11=1)) == ("err", -67)
    assert fl.op(lbegin(1, k9=lite_cid(5))) == ("err", -67)
    assert fl.op(lbegin(1, k9=cid_of(1))) == ("err", -67)                     # a Full's cid: -67 whatever the kind
    assert fl.op(begin_p(8, k9=lite_cid(3))) == ("err", -67)


def test_commit_kinds():
    for env in (LITE_ENV, LITE_DEBUG_ENV):
        fl = booted(mixed_card(), env=env, armed=True)
        for i, name in enumerate(VARIANTS):
            kind, layer = VARIANTS[name]
            d = vpay(name, 20 + i)
            cid = lite_cid(20 + i)
            r = lupload(fl, d, kind, layer, cid=cid, name=f"{name} x".encode())
            n = 6 + i + (i >= 1)                                       # 6, 8, 9, 10, 11 (7 holds a Lite)
            assert r == ("ok", {11: n, 7: zlib.crc32(d)}), (name, r)
            assert fl.core("CLASSIFY", n, 1) == NS.ST_OK, name
            h = fl.rd(NS.REGION["HDR"][0], NS.HDR_LEN)
            want = lite_header(n, d, cid, f"{name} x".encode(), kind, layer)
            assert h == want, (name, h.hex(), want.hex())
            assert struct.unpack_from("<I", h, 4)[0] == NS.kind_word(kind, layer)
            assert read_lite(fl, n) == (NS.LITE_PLEN, kind | layer << 8, d), name
            assert fl.op({1: 7, 11: n, 3: NS.LITE_PLEN - 100, 12: 960}) == ("ok", d[-100:])   # READ: the kind's PLEN
            assert fl.op({1: 7, 11: n, 3: NS.LITE_PLEN, 12: 1}) == ("err", -3)
            assert fl.sb("WGATE") == 0
            assert fl.arm() == ("ok", {14: 1})
        ents = {e[11]: e for e in fl.op({1: 1})[1][2]}
        assert {n: (e[5], e[16], e[6]) for n, e in ents.items() if n >= 6} == {
            6: (K2, 0, NS.LITE_PLEN), 7: (K2 | 14 << 8, 0, NS.LITE_PLEN), 8: (K2, 0, NS.LITE_PLEN),
            9: (K2 | 16 << 8, 0, NS.LITE_PLEN), 10: (K2 | 14 << 8, 0, NS.LITE_PLEN), 11: (K3, 0, NS.LITE_PLEN)}
        # a Full still commits beside them, as the Full store
        assert upload(fl, 30, idx=12) == ("ok", {11: 12, 7: zlib.crc32(payload(30))})
        assert fl.read_capture(12) == (NS.PLEN, payload(30))
        assert fl.repairs == 0
    # the split COMMIT (one step: 17 sectors) and its read-back failure
    fl = booted(store_card([]), env=LITE_DEBUG_ENV, armed=True)
    assert fl.op({1: 0x4A, 13: 1}) == ("ok", {13: 1})
    d = vpay("pedal", 3)
    assert lupload(fl, d, K3, 0, idx=3) == ("ok", {11: 3, 30: 1})
    info = fl.op({1: 0})[1]
    assert info[30] == 2 and info[31] == NS.LITE_PLEN and info[32] == 0, info
    assert read_lite(fl, 3)[0] == NS.LITE_PLEN
    assert fl.core("CLASSIFY", 3, 1) == NS.ST_OK
    copy = fl.word(NS.REGION["VARS"][0] + NS.VARS["COPY"])                 # the copy rJFS wrote a new file to
    assert fl.arm() == ("ok", {14: 1})
    fl.corrupt_write = (NS.BASE_SEC + 4 * NS.SPF + (NS.DATA0 + copy * NS.COPY_BYTES + 0x1000) // 512, 1)
    assert lupload(fl, vpay("lite14", 4), K2, 14, idx=4, cid=lite_cid(4)) == ("ok", {11: 4, 30: 1})
    info = fl.op({1: 0})[1]
    assert info[30] == 3 and info[32] == -66, info
    assert fl.core("CLASSIFY", 4, 1) == NS.ST_EMPTY


# --- the validator ---------------------------------------------------------------------------------------------------
F = NS._F
NAN, INF = 0x7FC00000, 0x7F800000


def test_validator():
    good = [("lite", K2, 0, {}), ("lite w7 0", K2, 0, dict(w7=0)), ("lite", K2, 0, dict(w7=F(23 / 32))), ("lite", K2, 0, dict(w7=0x80000000)),
            ("lite16", K2, 16, {}), ("lite14", K2, 14, {}), ("pedal", K3, 0, {}),
            ("scale 64", K2, 0, dict(w3=F(64.0))), ("scale 2", K3, 0, dict(w3=F(2.0))),
            ("bound", K2, 0, dict(w9=F(1e4), w2047=F(-1e4))), ("w5 any", K2, 0, dict(w5=F(-7.5))),
            ("pedal w5", K3, 0, dict(w5=F(0.25)))]
    bad = [("w0", K2, 0, dict(w0=F(0.25))), ("w1", K2, 0, dict(w1=F(0.5))), ("w2", K3, 0, dict(w2=F(2.0))),
           ("scale 1.5", K2, 0, dict(w3=F(1.5))), ("scale 0.5", K2, 0, dict(w3=F(0.5))),
           ("scale 128", K2, 0, dict(w3=F(128.0))), ("scale -1", K3, 0, dict(w3=F(-1.0))),
           ("scale 0", K2, 0, dict(w3=0)), ("scale inf", K2, 0, dict(w3=INF)),
           ("w4 pedal's on a Lite", K2, 0, dict(w4=NS.LITE_W4[K3])), ("w4 Lite's on a Pedal", K3, 0, dict(w4=NS.LITE_W4[K2])),
           ("w4 Full", K2, 0, dict(w4=F(1.0))), ("pedal w6", K3, 0, dict(w6=1)), ("pedal w7", K3, 0, dict(w7=F(23 / 32))),
           ("pedal w7 -0", K3, 0, dict(w7=0x80000000)),
           ("layer 0, w7 16/32", K2, 0, dict(w7=F(0.5))), ("layer 0, w7 14/32", K2, 0, dict(w7=F(14 / 32))),
           ("layer 0, w7 1", K2, 0, dict(w7=1)),
           ("layer 16, w7 0", K2, 16, dict(w7=0)), ("layer 16, w7 23/32", K2, 16, dict(w7=F(23 / 32))),
           ("layer 16, w7 14/32", K2, 16, dict(w7=F(14 / 32))), ("layer 14, w7 16/32", K2, 14, dict(w7=F(0.5))),
           ("layer 14, w7 0", K2, 14, dict(w7=0)),
           ("nan w9", K2, 0, dict(w9=NAN)), ("inf w2047", K3, 0, dict(w2047=INF)), ("-inf w8", K2, 16, dict(w8=INF | 1 << 31)),
           ("1e4+ w100", K2, 0, dict(w100=F(1e4) + 1)), ("-1e5 w2047", K2, 14, dict(w2047=F(-1e5))),
           ("w5 nan", K2, 0, dict(w5=NAN)), ("w6 inf (Lite)", K2, 0, dict(w6=INF))]
    for ok, cases in ((True, good), (False, bad)):
        for what, kind, layer, words in cases:
            d = bytearray(lpay(5, kind, layer))
            for k, v in words.items():
                struct.pack_into("<I", d, 4 * int(k[1:]), v)
            d = bytes(d)
            fl = booted(store_card([]), env=LITE_ENV, armed=True)
            n = len(fl.writes)
            r = lupload(fl, d, kind, layer, idx=5, commit=False)
            if ok:
                assert r == ("ok", {3: len(d)}) and fl.sb("STAGED") == len(d), (what, r)
                assert lupload(fl, d, kind, layer, idx=5) == ("ok", {11: 5, 7: zlib.crc32(d)}), what
            else:
                assert r == ("err", -64) and fl.sb("STAGED") == 0, (what, r)      # PUT: never staged
                assert fl.arm() == ("ok", {14: 1})
                assert fl.op({1: 4, 2: 9}) == ("err", -64), what                  # COMMIT checks again
                assert len(fl.writes) == n and fl.core("CLASSIFY", 5, 1) == NS.ST_EMPTY, what


# --- occ_cmp: same cid and same kind ---------------------------------------------------------------------------------
def test_replace_kind_equality():
    cid = lite_cid(40)

    def card_with(kind, layer, f=5):
        card = store_card([1])
        d = lpay(40, kind, layer) if kind != K1 else payload(40)
        if kind == K1:
            body = T.header(f, d, cid, b"full") + d
            put_slot(card, f, slot_img(rec("V", len(body), 1), rec("Z"), body))
        else:
            lite_file(card, f, d, kind, layer, cid=cid)
        return card

    # (occupant kind / layer, the REPLACE's kind / layer, allowed)
    cases = [((K2, 0), (K2, 0), True), ((K2, 0), (K2, 16), True), ((K2, 14), (K2, 0), True), ((K3, 0), (K3, 0), True),
             ((K2, 0), (K3, 0), False), ((K3, 0), (K2, 0), False), ((K1, 0), (K2, 0), False), ((K2, 16), (K1, 0), False),
             ((K3, 0), (K1, 0), False), ((K1, 0), (K1, 0), True)]
    for (ok_, ol), (nk, nl), allowed in cases:
        fl = booted(card_with(ok_, ol), env=LITE_ENV, armed=True)
        was = T.snapshot(fl.card)
        if nk == K1:
            d = payload(41)
            p = begin_p(41, k9=cid, k11=5, k13=1, k7=zlib.crc32(d))
            r = fl.op(p)
        else:
            d = lpay(41, nk, nl)
            r = fl.op(lbegin(41, nk, nl, d=d, k9=cid, k11=5, k13=1))
        assert r[0] == ("ok" if allowed else "err") and (allowed or r[1] == -67), ((ok_, ol), (nk, nl), r)
        if not allowed:
            assert T.changed(was, fl.card) == []
            continue
        for off in range(0, len(d), 960):
            fl.op({1: 3, 2: 9, 3: off, 4: d[off:off + 960]})
        assert fl.op({1: 4, 2: 9, 13: 1}) == ("ok", {11: 5, 7: zlib.crc32(d)}), ((ok_, ol), (nk, nl))
    # COMMIT checks the occupant again (occ_ok: META's kind against the header's)
    fl = booted(store_card([1]), env=LITE_ENV, armed=True)
    d = lpay(42)
    assert fl.op(lbegin(42, d=d, k9=cid, k11=5, k13=1))[0] == "ok"
    for off in range(0, len(d), 960):
        fl.op({1: 3, 2: 9, 3: off, 4: d[off:off + 960]})
    lite_file(fl.card, 5, lpay(40, K3), K3, 0, cid=cid)                      # a Pedal with that cid arrives
    assert fl.core("CLASSIFY", 5, 1) == NS.ST_OK
    was = T.snapshot(fl.card)
    assert fl.op({1: 4, 2: 9, 13: 1}) == ("err", -67)
    assert T.changed(was, fl.card) == []
    assert fl.arm() == ("ok", {14: 1})
    lite_file(fl.card, 5, lpay(40, K2, 14), K2, 14, cid=cid)                 # the same kind (another layer): taken
    assert fl.op({1: 4, 2: 9, 13: 1}) == ("ok", {11: 5, 7: zlib.crc32(d)})
    # damaged / needs-fix: free whatever the kind
    d = lpay(44)
    for cell in (("G", "G"), ("G", "V"), ("V", "G")):
        body = lite_file({}, 5, lpay(43, K3), K3, 0, cid=cid)
        img = slot_img(rec(cell[0], len(body), 1), rec(cell[1], len(body), 2), body, body)
        card = store_card([1])                                              # BEGIN (locked: no repair yet)
        put_slot(card, 5, img)
        fl = booted(card, env=LITE_ENV)
        assert fl.op(lbegin(44, d=d, k9=lite_cid(44), k11=5, k13=1))[0] == "ok", cell
        fl = booted(store_card([1]), env=LITE_ENV, armed=True)             # COMMIT: the number turns into that state
        assert lupload(fl, d, K2, 0, idx=5, cid=lite_cid(44), replace=True, commit=False)[0] == "ok", cell
        put_slot(fl.card, 5, img)
        assert fl.op({1: 4, 2: 9, 13: 1}) == ("ok", {11: 5, 7: zlib.crc32(d)}), cell


# --- the name cache's state byte -------------------------------------------------------------------------------------
def test_name_cache_kind_bits():
    card = mixed_card()
    lite_file(card, 9, lpay(9, K2, 16), K2, 16, name=b"\x01\x02")              # no printable byte: NONAME
    lite_file(card, 10, lpay(10, K3), K3, 0, hdr=b"\0" * 128)                  # not ours: EMPTY
    lite_file(card, 11, lpay(11), 4, 0, hdr=lite_header(11, lpay(11), lite_cid(11), b"k4", 4, 0))
    fl = booted(card, env=LITE_ENV)
    fl.op({1: 0})
    NAMED, NONAME, EMPTY = NS.TITLE_STATE["NAMED"], NS.TITLE_STATE["NONAME"], NS.TITLE_STATE["EMPTY"]
    want = {1: NAMED, 4: NAMED, 2: NAMED | 1 << 2, 3: NAMED | 2 << 2, 5: NAMED | 1 << 2 | 1 << 4,
            7: NAMED | 1 << 2 | 2 << 4, 9: NONAME | 1 << 2 | 1 << 4, 10: EMPTY, 11: EMPTY, 6: EMPTY, 128: EMPTY}
    got = {n: cache(fl, n)[0] for n in want}
    assert got == want, got
    for n in LITES:
        assert cache(fl, n)[2] == f"lite {n}".encode(), n
    assert cache(fl, 9)[2] == b""
    # the bits follow the file: a REPLACE of the Lite 16 at 5 by a Lite 14 (same cid), a DELETE
    assert fl.arm() == ("ok", {14: 1})
    assert lupload(fl, lpay(50, K2, 14), K2, 14, idx=5, cid=lite_cid(5), replace=True)[0] == "ok"
    assert cache(fl, 5)[0] == NAMED | 1 << 2 | 2 << 4
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 3, 9: lite_cid(3)}) == ("ok", {11: 3})
    assert cache(fl, 3)[0] == EMPTY


# --- LDIRTY ------------------------------------------------------------------------------------------------------------
def ldirty(fl):
    words = struct.unpack("<4I", fl.rd(NS.SB + NS.SB_OFF["LDIRTY"], 16))
    return {NS.LO + i for i in range(NS.NCAP) if words[i // 32] >> (i % 32) & 1}


def clear_l(fl):
    fl.wr(NS.SB + NS.SB_OFF["LDIRTY"], bytes(16))


ALL = set(range(NS.LO, NS.HI + 1))


def test_ldirty():
    fl = booted(mixed_card(), env=LITE_DEBUG_ENV)
    assert ldirty(fl) == set()                                         # nc_init: nothing
    fl.op({1: 0})                                                      # the mount: every number (nc_moved)
    assert ldirty(fl) == ALL
    assert all(cache(fl, n)[0] is not None for n in ALL)                # the name cache took its own bits ...
    assert ldirty(fl) == ALL                                            # ... never LDIRTY's
    clear_l(fl)
    assert fl.arm() == ("ok", {14: 1})
    assert lupload(fl, lpay(60), idx=60, cid=lite_cid(60))[0] == "ok"   # COMMIT
    assert ldirty(fl) == {60}
    clear_l(fl)
    assert fl.arm() == ("ok", {14: 1})
    assert lupload(fl, lpay(61, K2, 16), K2, 16, idx=60, cid=lite_cid(60), replace=True)[0] == "ok"  # REPLACE
    assert ldirty(fl) == {60}
    clear_l(fl)
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 2, 9: lite_cid(2)}) == ("ok", {11: 2})       # DELETE
    assert ldirty(fl) == {2}
    clear_l(fl)
    assert fl.op({1: 0x42, 11: 70, 12: 40}) == ("err", -68)            # (locked: nothing)
    assert ldirty(fl) == set()
    # the idle path's lock-free test: LDIRTY alone is nothing to do for the name cache
    fl.wr(NS.SB + NS.SB_OFF["DIRTY"], bytes(16))
    fl.wr(NS.SB + NS.SB_OFF["LDIRTY"], b"\xFF" * 16)
    r0 = fl.reads
    assert fl.idle(1) == 0 and fl.reads == r0
    # the arm's fix of a needs-fix file (fx_view) and a mount from nothing
    card = mixed_card()
    body = lite_file({}, 9, lpay(9), K2, 0)
    put_slot(card, 9, slot_img(rec("V", len(body), 1), rec("G"), body))
    fl = booted(card, env=LITE_ENV)
    fl.op({1: 0})
    clear_l(fl)
    assert fl.arm() == ("ok", {14: 1})                                  # the armed rescan fixes 9
    assert 9 in ldirty(fl) and fl.core("CLASSIFY", 9, 0) == NS.ST_OK
    # off variant: the state block past 0x78 stays untouched (Full store)
    fl = booted(mixed_card(), env=OFF_ENV)
    fl.op({1: 0})
    assert fl.rd(NS.SB + 0x78, 0x88) == bytes(0x88)


# --- a Full is the same on both variants -----------------------------------------------------------------------------
def test_full_identical_on_both_variants():
    def run(env):
        fl = booted(store_card([1, 3]), env=env, armed=True)
        out = [upload(fl, 2, idx=2), fl.op({1: 1})]
        assert fl.arm() == ("ok", {14: 1})
        out += [upload(fl, 9, idx=3, replace=True), upload(fl, 2, idx=5)]
        assert fl.arm() == ("ok", {14: 1})
        out += [upload(fl, 7, idx=3, replace=True), upload(fl, 7, idx=-1, token=5)]
        assert fl.arm() == ("ok", {14: 1})
        out += [fl.op({1: 6, 11: 1, 9: cid_of(1)}), fl.op({1: 1}), fl.op({1: 7, 11: 2, 3: 100, 12: 960}),
                fl.read_capture(2), fl.read_capture(0xFF), fl.op({1: 0})]
        sb = bytearray(fl.rd(NS.SB, 0x78))
        for k in ("FN_READ", "FN_IDLE"):                                # (the modules' own addresses)
            sb[NS.SB_OFF[k]:NS.SB_OFF[k] + 4] = bytes(4)
        state = bytes(sb) + fl.rd(NS.REGION["SESS"][0], 0x3C) + fl.rd(NS.TITLE, NS.TITLE_LEN) + \
            fl.rd(NS.REGION["META"][0], 0x80) + fl.rd(NS.REGION["HDR"][0], 0x80)
        return out, dict(fl.card), [(s, d) for s, _, d in fl.writes], state

    a, b = run(OFF_ENV), run(LITE_ENV)
    info = b[0][-1][1]                                                  # INFO: the lite variant adds 36 / 37 (the Lite feed:
    assert set(info) - set(a[0][-1][1]) == {36, 37}                     # the caps, the Lite feed's words), only them
    b[0][-1] = ("ok", {k: v for k, v in info.items() if k not in (36, 37)})
    assert a[0] == b[0], (a[0], b[0])
    assert a[1] == b[1] and a[2] == b[2] and a[3] == b[3]


# --- mutants ---------------------------------------------------------------------------------------------------------
MUTANTS = [  # (part, old, new, what) in the LITE blocks
    # hdr_state by kind
    ("emmc", "    cmp r0, #STORE_FMT\n    bne hs_foreign", "    cmp r0, #STORE_FMT\n    nop", "hdr: fmt not checked"),
    ("emmc", "    cmp r2, #KIND_PEDAL\n    beq hs_l0", "    cmp r2, #KIND_PEDAL\n    beq hs_lidx", "hdr: Pedal's layer not checked"),
    ("emmc", "    cmpne r3, #14\n    beq hs_lidx\nhs_l0:", "    cmpne r3, #14\n    beq hs_lidx\n    b hs_foreign\nhs_l0:",
     "hdr: Lite layer 0 refused"),
    ("emmc", "    cmp r3, #16\n    it ne\n    cmpne r3, #14", "    cmp r3, #16\n    it ne\n    cmpne r3, #15", "hdr: layer 15 for 14"),
    ("emmc", "    cmp r3, #16\n    it ne", "    cmp r3, #23\n    it ne", "hdr: layer 23 for 16"),
    ("emmc", "hs_l0:\n    cmp r3, #0\n    bne hs_foreign", "hs_l0:\n    cmp r3, #0\n    nop", "hdr: any layer on kind 1 / 3 shapes"),
    ("emmc", "    cmp r2, #KIND_LITE\n    bne hs_foreign", "    cmp r2, #KIND_LITE\n    nop", "hdr: any kind taken as a Lite"),
    ("emmc", "    cmp r0, #LITE_PLEN\n    bne hs_foreign", "    cmp r0, #LITE_PLEN\n    nop", "hdr: the Lite PLEN not checked"),
    ("emmc", "    ldr r2, =LITE_FLEN\n    cmp r0, r2\n    bne hs_foreign", "    ldr r2, =LITE_FLEN\n    cmp r0, r2\n    nop",
     "hdr: the Lite file length not checked"),
    ("emmc", "hs_lidx:\n    bl hdr_vol\n    cmp r0, #0\n    bne hs_foreign",
     "hs_lidx:\n    bl hdr_vol\n    cmp r0, #0\n    nop",
     "hdr: the Lite index not checked"),
    ("emmc", "    ldr r2, [r1, #H_HCRC]\n    cmp r0, r2\n    bne hs_foreign\n    movs r0, #ST_OK\n    pop {r4, pc}\n.endif",
     "    ldr r2, [r1, #H_HCRC]\n    cmp r0, r0\n    bne hs_foreign\n    movs r0, #ST_OK\n    pop {r4, pc}\n.endif",
     "hdr: the Lite header CRC not checked"),
    # the reads
    ("emmc", "    cmp r0, #KIND_FULL\n    bne rc_damaged", "    cmp r0, #KIND_FULL\n    nop", "AFB's read takes a Lite"),
    ("cmd", "    cmp r1, #KIND_FULL\n    bne rc_damaged", "    cmp r1, #KIND_FULL\n    nop", "AFB's staged read takes a Lite"),
    ("emmc", "    cmp r0, #KIND_FULL\n    beq rl_damaged", "    cmp r0, #KIND_FULL\n    nop", "read_lite takes a Full"),
    ("emmc", "    ldr r1, [r6, #H_PCRC]\n    cmp r0, r1\n    bne rl_damaged", "    ldr r1, [r6, #H_PCRC]\n    cmp r0, r0\n    bne rl_damaged",
     "read_lite: the payload CRC not checked"),
    ("emmc", "    cmp r0, #ST_FIX\n    beq rl_fix", "    cmp r0, #ST_FIX\n    nop", "read_lite: a needs-fix file read"),
    ("emmc", "    cmp r0, #1\n    beq rl_busy", "    cmp r0, #1\n    nop", "read_lite: during a split COMMIT"),
    ("emmc", "    ldr r0, [r3, #SB_MOUNT]\n    cbz r0, rl_nomount", "    ldr r0, [r3, #SB_MOUNT]\n    nop", "read_lite: not mounted"),
    ("emmc", "    ldrh r1, [r6, #H_KIND]", "    ldrb r1, [r6, #H_KIND]", "read_lite: the layer byte not answered"),
    ("cmd", "    cmp r0, #0\n    bne sl_card_busy", "    cmp r0, #0\n    nop", "read_lite: card mutex try-lock"),
    ("cmd", "    cmp r0, #0\n    bne sl_busy", "    cmp r0, #0\n    nop", "read_lite: IR mutex try-lock"),
    # (store_read_lite's number range in the command module is not a mutant: the core's own bound answers 129 the same)
    ("cmd", "    str r0, [r4, #SB_FN_LITE]", "    nop", "FN_LITE not written"),
    ("cmd", "    ldrh r2, [r6, #H_KIND]          @ kind | layer << 8, as BEGIN's key 5 (a Full: 1)", "    ldrb r2, [r6, #H_KIND]", "LIST: the layer byte not listed"),
    ("emmc", "1:  ldr r0, =HDR\n    ldr r0, [r0, #H_PLEN]", "1:  ldr r0, =PLEN\n    nop", "READ: the Full's PLEN on a Lite"),
    # BEGIN / COMMIT
    ("cmd", "    cmp r0, #KIND_PEDAL\n    beq ko_lite", "    cmp r0, #KIND_PEDAL\n    nop", "BEGIN: the Pedal refused"),
    ("cmd", "    movw r1, #(KIND_LITE | 16 << 8)", "    movw r1, #(KIND_LITE | 15 << 8)", "BEGIN: layer 15 for 16"),
    ("cmd", "    movw r1, #(KIND_LITE | 14 << 8)", "    movw r1, #(KIND_LITE | 13 << 8)", "BEGIN: layer 13 for 14"),
    ("cmd", "    cmp r0, #KIND_LITE\n    beq ko_lite\n    movw", "    cmp r0, #KIND_LITE\n    nop\n    movw", "BEGIN: Lite 0 refused"),
    ("cmd", "ko_lite:\n    mov.w r1, #LITE_PLEN", "ko_lite:\n    ldr r1, =PLEN", "BEGIN: a Lite with the Full's total"),
    ("cmd", "    VAL r0, 6\n    cmp r0, r1\n    bne d_refused", "    VAL r0, 6\n    cmp r0, r0\n    bne d_refused", "BEGIN: total not checked"),
    ("cmd", "    VAL r0, 10\n    cmp r0, r2\n    bne d_refused", "    VAL r0, 10\n    cmp r0, r0\n    bne d_refused", "BEGIN: layout not checked"),
    ("cmd", "    VAL r0, 14\n    cmp r0, r3\n    bne d_refused", "    VAL r0, 14\n    cmp r0, r0\n    bne d_refused", "BEGIN: vmap not checked"),
    ("cmd", "    cmp r0, #((1 << 10) | (1 << 14))\n    bne vr_bad", "    cmp r0, #((1 << 10) | (1 << 14))\n    nop",
     "BEGIN: kind 1 without layout / vmap keys"),
    ("cmd", "    VAL r0, 5\n    str r0, [r4, #S_KIND]", "    movs r0, #KIND_FULL\n    str r0, [r4, #S_KIND]", "BEGIN: the session's kind"),
    ("cmd", "    VAL r0, 5\n    lsls r0, r0, #16", "    movs r0, #KIND_FULL\n    lsls r0, r0, #16", "COMMIT: META's kind / layer"),
    ("cmd", "    VAL r0, 6\n.else\n    ldr r0, =PLEN", "    ldr r0, =PLEN\n.else\n    ldr r0, =PLEN", "COMMIT: META's PLEN"),
    ("emmc", "    ldr r1, [r4, #S_TOTAL]          @ the kind's PLEN (BEGIN checked it)", "    ldr r1, =PLEN",
     "COMMIT: the read-back's length"),
    # the validator
    ("cmd", "    cmp r0, #KIND_FULL\n    bne lite_check", "    cmp r0, #KIND_FULL\n    nop", "validator: Lites through finite_check"),
    ("cmd", "    ldr r2, =W_SIG0\n    cmp r1, r2\n    bne lc_bad", "    ldr r2, =W_SIG0\n    cmp r1, r2\n    nop", "validator: word 0"),
    ("cmd", "    ldr r2, =W_SIG1\n    cmp r1, r2\n    bne lc_bad", "    ldr r2, =W_SIG1\n    cmp r1, r2\n    nop", "validator: word 1"),
    ("cmd", "    ldr r2, =W_SIG2\n    cmp r1, r2\n    bne lc_bad", "    ldr r2, =W_SIG2\n    cmp r1, r2\n    nop", "validator: word 2"),
    ("cmd", "    ubfx r2, r1, #0, #23\n    cmp r2, #0\n    bne lc_bad", "    ubfx r2, r1, #0, #22\n    cmp r2, #0\n    bne lc_bad",
     "validator: scale mantissa bit 22"),
    ("cmd", "    ldr r2, =W_SCALE_LO\n    cmp r1, r2\n    blo lc_bad", "    ldr r2, =W_SCALE_LO\n    cmp r1, r2\n    nop", "validator: scale below 1"),
    ("cmd", "    ldr r2, =W_SCALE_HI\n    cmp r1, r2\n    bhi lc_bad", "    ldr r2, =W_SCALE_HI\n    cmp r1, r2\n    nop", "validator: scale above 64"),
    ("cmd", "    ldr r2, =W4_PEDAL", "    ldr r2, =W4_LITE", "validator: Pedal's word 4"),
    ("cmd", "2:  ldr r2, =W4_LITE", "2:  ldr r2, =W4_PEDAL", "validator: Lite's word 4"),
    ("cmd", "    cmp r1, r2\n    bne lc_bad                       @ word 4", "    cmp r1, r2\n    nop", "validator: word 4 not compared"),
    ("cmd", "    orrs r2, r3\n    bne lc_bad", "    orrs r2, r3\n    nop", "validator: Pedal words 6 / 7"),
    ("cmd", "    orrs r2, r3\n    bne lc_bad", "    orrs r2, r2\n    bne lc_bad", "validator: Pedal word 7"),
    ("cmd", "    lsls r2, r3, #1\n    beq 2f", "    lsls r2, r3, #1\n    nop", "validator: layer 0 with w7 zero"),
    ("cmd", "    ldr r2, =W7_23\n    b 3f", "    ldr r2, =W7_16\n    b 3f", "validator: layer 0 with w7 23/32"),
    ("cmd", "    cmp r12, #16\n    beq 3f", "    cmp r12, #16\n    nop", "validator: layer 16 mapped to 14/32"),
    ("cmd", "3:  cmp r3, r2\n    bne lc_bad", "3:  cmp r3, r2\n    nop", "validator: word 7 not compared"),
    ("cmd", "    cmp r12, #0\n    bne 1f", "    cmp r12, #0\n    nop", "validator: any layer as 0"),
    ("cmd", "    bic r3, r3, #0x80000000\n    cmp r3, r12", "    nop\n    cmp r3, r12", "validator: bound sign"),
    ("cmd", "    cmp r3, r12\n    bhi lc_bad", "    cmp r3, r12\n    nop", "validator: the bound"),
    ("cmd", "    movw r1, #LITE_NW", "    movw r1, #(LITE_NW - 1)", "validator: the last word"),
    # occ_cmp: kind equality
    ("cmd", "    cmp r3, r2\n    bne oc_kind", "    cmp r3, r2\n    nop", "REPLACE: another kind taken"),
    ("cmd", "    VAL r2, 5\n.endif\n    bl occ_cmp", "    movs r2, #KIND_FULL\n.endif\n    bl occ_cmp", "REPLACE: BEGIN's kind not passed"),
    ("cmd", "    ldrb r2, [r1, #(H_KIND - H_CID)]", "    movs r2, #KIND_FULL", "REPLACE: COMMIT's kind not passed"),
    ("cmd", "    uxtb r2, r2", "    nop", "REPLACE: the layer compared too"),
    # the name cache
    ("cmd", "    orr r0, r0, r2, lsl #T_KSHIFT", "    nop", "names: no kind bits"),
    ("cmd", "    orreq r0, r0, #(1 << T_CSHIFT)", "    orreq r0, r0, #(2 << T_CSHIFT)", "names: class 16 as 14"),
    ("cmd", "    orreq r0, r0, #(2 << T_CSHIFT)", "    orreq r0, r0, #(1 << T_CSHIFT)", "names: class 14 as 16"),
    ("cmd", "    tst r0, #1\n    beq 1f                           @ EMPTY: the state alone", "    tst r0, #1\n    nop",
     "names: kind bits on EMPTY"),
    # LDIRTY
    ("cmd", "    ldr r0, [r1, #SB_LDIRTY]\n    orrs r0, r3\n    str r0, [r1, #SB_LDIRTY]", "    nop\n    nop\n    nop",
     "LDIRTY: not set by gen_if_sel"),
    ("cmd", "    str r1, [r12, #(SB_LDIRTY + 8)]", "    nop", "LDIRTY: a mount marks 65..96 not"),
    ("emmc", "    ldr r1, [r2, #SB_LDIRTY]\n    orr r1, r1, r12\n    str r1, [r2, #SB_LDIRTY]", "    nop\n    nop\n    nop",
     "LDIRTY: not set by fx_view"),
]


def run_mutants():
    T.segments()
    src = {p: open(NS.PARTS[p]["src"], encoding="ascii").read() for p in NS.PARTS}
    quick = [t for t in TESTS if t is not test_mutants]
    killed, survived = [], []
    for part, old, new, what in MUTANTS:
        assert src[part].count(old) == 1, (what, src[part].count(old))
        code = NS.assemble(part, source=src[part].replace(old, new), lite=True)
        T.MOD.clear()
        T.MOD[part] = code
        T.MOD["lite"] = True
        by = None
        for t in quick:
            try:
                t()
            except Skip:
                T.MOD.clear()
                raise
            except Exception as e:                          # noqa: BLE001
                by = f"{t.__name__} ({type(e).__name__})"
                break
        (killed if by else survived).append((what, by))
        print(f"    {'killed' if by else 'SURVIVED'}: {what}" + (f" by {by}" if by else ""))
    T.MOD.clear()
    return killed, survived


def test_mutants():
    killed, survived = run_mutants()
    print(f"    {len(killed)} of {len(MUTANTS)} mutants killed")
    assert not survived, survived


TESTS = [v for k, v in list(globals().items()) if k.startswith("test_")]

if __name__ == "__main__":
    tests = TESTS if "--mutants" in sys.argv else [t for t in TESTS if t is not test_mutants]
    sys.exit(1 if T.run(tests, sys.argv) else 0)
