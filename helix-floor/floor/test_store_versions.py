"""The version region (#76 part 3: one amp, one number): a second rJFS volume from VBASE_SEC (641 files: file 0 its NAMV
descriptor, then number n's place k at 1 + (n - LO) * VPLACES + k - 1) driven by the store's 0x13 ops. Unicorn, the
committed modules over the release image's rJFS (the harness of test_store_emmc / test_store_cmd).

One test per rule:
  - BEGIN with key 15 (the amp id) puts the file in the version region at number key 11, in the place of its kind word
    (A2 Lite 1, Lite 16 2, Lite 14 3, Pedal 4, Full 5); the header carries idx n and the amp id at 0x1C, inside its CRC;
  - another amp's readable version at the number: -69 (BEGIN); the same place again: -67, REPLACE writes over it;
  - LIST with key 16 = 1 (and key 11): file n (place 0) and the version slots, with 42 place and 43 amp; a damaged slot
    comes as {11, 42, 16} only;
  - SUMMARY (0x0A): one entry per used number {11 idx, 38 mask, 41 bad, 43 amp} and the total;
  - DELETE with key 17: by cid, or a damaged slot without one;
  - INFO 39 / 40: the region's mount (2 blank, 1 mounted) and its free slots;
  - writes stay inside the store or the version region; a version write never moves GEN or a dirty bit (no number of
    the name cache or of AFB); volume 0 is current after every op.
Needs HX_FLOOR_HXF (or HX_FN_IMAGE) as test_store_cmd.  usage: python test_store_versions.py [-k name]"""
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nam_store as NS  # noqa: E402
import test_store_emmc as T  # noqa: E402
from test_store_emmc import Skip, payload, cid_of, rec, slot_img  # noqa: E402
from test_store_cmd import booted, upload, RELEASE_ENV, LITE_RELEASE_ENV  # noqa: E402
from test_store_lite import lpay, K1, K2, K3  # noqa: E402
from test_store_foreign_lite import lite_cid  # noqa: E402

AMP_A, AMP_B = 0x0A11CE01, 0x0B0B0B02
PLACE = {(K2, 0): 1, (K2, 16): 2, (K2, 14): 3, (K3, 0): 4, (K1, 0): 5}


def vdata(kind, layer, seed):
    return payload(seed) if kind == K1 else lpay(seed, kind, layer)


def vcid(kind, layer, seed):
    return cid_of(seed) if kind == K1 else lite_cid(seed * 7 + layer + kind)


def vupload(fl, n, amp, kind=K2, layer=0, seed=1, replace=False, token=31, name=b"V", commit=True):
    """One version through BEGIN (key 15), PUTs and COMMIT, arming before the COMMIT."""
    d = vdata(kind, layer, seed)
    p = {1: 2, 2: token, 5: kind | layer << 8, 6: len(d), 7: zlib.crc32(d), 8: name, 9: vcid(kind, layer, seed),
         11: n, 15: amp}
    if kind == K1:
        p.update({10: NS.LAYOUT, 14: NS.VMAP})
    if replace:
        p[13] = 1
    if fl.sb("WGATE") != 1:
        assert fl.arm() == ("ok", {14: 1})
    r = fl.op(p)
    if r[0] != "ok":
        return r
    assert r[1][11] == n, r
    for off in range(0, len(d), NS.PUT_MAX):
        r = fl.op({1: 3, 2: token, 3: off, 4: d[off:off + NS.PUT_MAX]})
        assert r[0] == "ok", r
    if not commit:
        return r
    if fl.sb("WGATE") != 1:
        assert fl.arm() == ("ok", {14: 1})
    c = {1: 4, 2: token}
    if replace:
        c[13] = 1
    return fl.op(c)


def sup(fl, n, token=77):
    """A Full at file n (the store, as on v0.10.0), armed first."""
    if fl.sb("WGATE") != 1:
        assert fl.arm() == ("ok", {14: 1})
    return upload(fl, n, idx=n, token=token)


def vsec(n, place):
    return NS.vsector(n, place)


def vheader(fl, n, place):
    """The 128-byte header of the version file's copy that holds one (copy 0 or copy 1 of the slot)."""
    first = vsec(n, place)
    slot = b"".join(fl.card.get(first + k, bytes(512)) for k in range(NS.SPF))
    for at in (NS.DATA0, NS.DATA0 + NS.COPY_BYTES):
        if slot[at:at + 4] == b"NAMC":
            return slot[at:at + 128]
    raise AssertionError(f"no header at {n} place {place}")


def vcur(fl):
    return fl.rd(NS.VCUR, NS.VO_SIZE)


def assert_vol0(fl):
    assert vcur(fl) == fl.rd(NS.VTAB0, NS.VO_SIZE), "volume 0 is not current after the op"


def writes_inside(fl):
    return all(NS.BASE_SEC <= s < NS.END_SEC or NS.VBASE_SEC <= s < NS.VEND_SEC for s, _, _ in fl.writes)


def info(fl):
    r = fl.op({1: 0})
    assert r[0] == "ok", r
    return r[1]


def vlist(fl, n=None, **kw):
    p = {1: 1, 16: 1, 2: kw.get("start", 0), 3: kw.get("count", NS.PAGE)}
    if n is not None:
        p[11] = n
    r = fl.op(p)
    assert r[0] == "ok", r
    return r[1]


def summary(fl):
    r = fl.op({1: 0x0A})
    assert r[0] == "ok", r
    return r[1]


def lite_floor(card=None):
    return booted(card, env=LITE_RELEASE_ENV)


def test_layout_and_tables():
    fl = lite_floor()
    assert NS.vfile(1, 1) == 1 and NS.vfile(128, 5) == 640 and NS.vsector(1, 1) == NS.VBASE_SEC + NS.SPF
    t0, t1 = fl.rd(NS.VTAB0, NS.VO_SIZE), fl.rd(NS.VTAB1, NS.VO_SIZE)
    w0, w1 = struct.unpack("<12I", t0), struct.unpack("<12I", t1)
    o = {k: v // 4 for k, v in NS.VO.items()}
    assert w0[o["BASE"]] == NS.BASE_SEC and w0[o["NF"]] == NS.NF and w0[o["ID"]] == 0
    assert w1[o["BASE"]] == NS.VBASE_SEC and w1[o["NF"]] == NS.VNF and w1[o["ID"]] == 1
    assert w1[o["FS"]] == NS.VREGION["VFS"][0] and w1[o["LOCKS"]] == NS.VREGION["VLOCKS"][0]
    assert w1[o["LOCKSZ"]] == NS.VREGION["VLOCKS"][1] and w1[o["MOUNT"]] == NS.VMOUNT
    assert fl.rd(NS.VREGION["VLOCKS"][0], NS.VREGION["VLOCKS"][1]) == bytes(NS.VREGION["VLOCKS"][1])
    assert fl.word(NS.VMOUNT) == 0
    assert_vol0(fl)


def test_info_blank_then_mounted():
    fl = lite_floor()
    i = info(fl)
    assert i[39] == 2 and i[40] == NS.VNF - 1, i     # blank: the first armed version write formats it; 40 the room then
    assert fl.writes == []
    # blank, as #81 relies on: SUMMARY and LIST answer (empty of versions), and SUMMARY still shows file n
    assert sup(fl, 5)[0] == "ok"
    assert summary(fl) == {2: [{11: 5, 38: 1, 41: 0, 43: 0}], 1: 1}
    r = fl.op({1: 1, 16: 1})
    assert r[0] == "ok" and [(e[11], e[42]) for e in r[1][2]] == [(5, 0)], r
    assert not any(NS.VBASE_SEC <= s < NS.VEND_SEC for s, _, _ in fl.writes)
    assert info(fl)[39] == 2
    assert vupload(fl, 3, AMP_A) == ("ok", {11: 3, 7: zlib.crc32(vdata(K2, 0, 1))})
    i = info(fl)
    assert i[39] == 1 and i[40] == NS.VNF - 2, i
    assert writes_inside(fl) and any(NS.VBASE_SEC <= s < NS.VEND_SEC for s, _, _ in fl.writes)
    assert_vol0(fl)


def test_versions_go_to_their_places():
    fl = lite_floor()
    assert sup(fl, 3)[0] == "ok"                      # file n: a Full at number 3, as on v0.10.0
    gen = fl.sb("GEN")
    dirty = fl.rd(NS.SB + NS.SB_OFF["DIRTY"], 16)
    fl.wr(NS.SB + NS.SB_OFF["LDIRTY"], bytes(16))         # (as the feed leaves it: the mount set every bit)
    ldirty = bytes(16)                                     # (the name cache clears DIRTY again; only the feed clears LDIRTY)
    for (kind, layer), place in PLACE.items():
        r = vupload(fl, 3, AMP_A, kind, layer, seed=place)
        assert r == ("ok", {11: 3, 7: zlib.crc32(vdata(kind, layer, place))}), (kind, layer, r)
        first = vsec(3, place)
        assert any(first <= s < first + NS.SPF for s, _, _ in fl.writes), place
        assert_vol0(fl)
    assert fl.sb("GEN") == gen and fl.rd(NS.SB + NS.SB_OFF["DIRTY"], 16) == dirty, "a version moved the name cache"
    assert fl.rd(NS.SB + NS.SB_OFF["LDIRTY"], 16) == ldirty, "a version marked a number for the Lite feed"
    assert writes_inside(fl)
    # the header: idx 3, the amp id at 0x1C, the place's kind word, the CRC over it
    for (kind, layer), place in PLACE.items():
        h = vheader(fl, 3, place)
        assert struct.unpack_from("<I", h, 0x08)[0] == 3 and struct.unpack_from("<I", h, 0x1C)[0] == AMP_A
        assert struct.unpack_from("<H", h, 0x06)[0] == kind | layer << 8 or (kind == K1 and h[6] == 1)
        assert struct.unpack_from("<I", h, 0x7C)[0] == zlib.crc32(h[:0x7C])
    lst = vlist(fl, 3)
    ents = lst[2]
    assert lst[1] == 6 and [e[42] for e in ents] == [0, 1, 2, 3, 4, 5], lst
    assert 43 not in ents[0] and all(e[43] == AMP_A and e[11] == 3 and e[16] == 0 for e in ents[1:])
    assert [e[5] for e in ents[1:]] == [K2, K2 | 16 << 8, K2 | 14 << 8, K3, K1]
    s = summary(fl)
    assert s == {2: [{11: 3, 38: 0x3F, 41: 0, 43: AMP_A}], 1: 1}, s
    assert_vol0(fl)


def test_other_amp_and_replace():
    fl = lite_floor()
    assert vupload(fl, 9, AMP_A, K2, 16, seed=2)[0] == "ok"
    w = len(fl.writes)
    assert vupload(fl, 9, AMP_B, K3, 0, seed=4) == ("err", -69)          # another amp at 9, whatever the place
    assert vupload(fl, 9, AMP_A, K2, 16, seed=5, commit=False) == ("err", -67)   # the same place again: REPLACE only,
    assert vupload(fl, 9, AMP_A, K2, 16, seed=5) == ("err", -67)                 # refused at BEGIN
    assert len(fl.writes) == w and fl.sb("WGATE") == 0                  # (refused at BEGIN: nothing written)
    assert vupload(fl, 9, AMP_A, K2, 16, seed=5, replace=True)[0] == "ok"
    ents = vlist(fl, 9)[2]
    assert len(ents) == 1 and ents[0][42] == 2 and ents[0][9] == vcid(K2, 16, 5)
    assert vupload(fl, 10, AMP_B, K3, 0, seed=4)[0] == "ok"              # another number: any amp
    s = summary(fl)
    assert s == {2: [{11: 9, 38: 1 << 2, 41: 0, 43: AMP_A}, {11: 10, 38: 1 << 4, 41: 0, 43: AMP_B}], 1: 2}, s
    assert writes_inside(fl)


def test_begin_refusals():
    fl = lite_floor()
    d = lpay(1)
    base = {1: 2, 2: 5, 5: K2, 6: len(d), 7: zlib.crc32(d), 8: b"x", 9: lite_cid(1), 11: 4, 15: AMP_A}
    assert fl.op({**base, 15: 0}) == ("err", -3)                   # amp id 0
    assert fl.op({**base, 11: -1}) == ("err", -3)                  # a version needs its number
    assert fl.op({**base, 11: 129}) == ("err", -46)
    r = fl.op(base)
    assert r[0] == "ok" and r[1][11] == 4                                 # BEGIN is RAM only: allowed while locked


def test_delete_by_place():
    fl = lite_floor()
    assert vupload(fl, 5, AMP_A, K3, 0, seed=3)[0] == "ok"
    assert vupload(fl, 5, AMP_A, K2, 14, seed=6)[0] == "ok"
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 5, 17: 4}) == ("err", -3)                    # no cid: a damaged slot only
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 5, 17: 4, 9: bytes(16)}) == ("err", -46)     # another id
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 5, 17: 4, 9: vcid(K3, 0, 3)}) == ("ok", {11: 5})
    ents = vlist(fl, 5)[2]
    assert [e[42] for e in ents] == [3]
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 5, 17: 4, 9: vcid(K3, 0, 3)}) == ("err", -46)   # gone
    assert fl.op({1: 6, 11: 5, 17: 6, 9: bytes(16)}) == ("err", -3)       # place 1..5
    assert fl.op({1: 6, 11: 5, 17: 3, 9: vcid(K2, 14, 6)}) == ("err", -68)   # locked
    assert writes_inside(fl)


def test_damaged_slot():
    fl = lite_floor()
    assert vupload(fl, 7, AMP_A, K2, 0, seed=1)[0] == "ok"
    card = dict(fl.card)
    img = slot_img(rec("G"), rec("G"))
    base = vsec(7, 3)
    for k in range(NS.SPF):
        s = bytes(img[k * 512:(k + 1) * 512])
        if any(s):
            card[base + k] = s
    fl = lite_floor(card)
    ents = vlist(fl, 7)[2]
    assert ents[1] == {11: 7, 42: 3, 16: 1}, ents                       # damaged: idx, place and state only
    assert summary(fl) == {2: [{11: 7, 38: (1 << 1) | (1 << 3), 41: 1 << 3, 43: AMP_A}], 1: 1}
    assert vupload(fl, 7, AMP_B, K3, 0, seed=2) == ("err", -69)          # the readable place 1 is amp A's
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 7, 17: 3}) == ("ok", {11: 7})                # damaged: by number and place
    assert [e[42] for e in vlist(fl, 7)[2]] == [1]
    assert writes_inside(fl)


def test_list_paging_over_numbers():
    fl = lite_floor()
    for n in (1, 2, 128):
        assert sup(fl, n, token=40 + n)[0] == "ok"
        assert vupload(fl, n, AMP_A + n, K2, 0, seed=n)[0] == "ok"
        assert vupload(fl, n, AMP_A + n, K3, 0, seed=n)[0] == "ok"
    seen = []
    start = 0
    while True:
        r = vlist(fl, start=start, count=4)
        seen += [(e[11], e[42]) for e in r[2]]
        start += len(r[2])
        if len(r[2]) < 4:
            break
    assert r[1] == 9 and seen == [(n, p) for n in (1, 2, 128) for p in (0, 1, 4)], seen
    plain = fl.op({1: 1})
    assert plain[0] == "ok" and plain[1][1] == 3 and all(42 not in e for e in plain[1][2])   # v0.10.0's LIST unchanged
    s = summary(fl)
    assert s[1] == 3 and [e[11] for e in s[2]] == [1, 2, 128] and all(e[38] == 0b10011 for e in s[2])


def test_full_only_build():
    fl = booted(env=RELEASE_ENV)
    assert vupload(fl, 2, AMP_A, K1, 0, seed=2) == ("ok", {11: 2, 7: zlib.crc32(payload(2))})
    assert [e[42] for e in vlist(fl, 2)[2]] == [5]
    assert summary(fl) == {2: [{11: 2, 38: 1 << 5, 41: 0, 43: AMP_A}], 1: 1}
    assert writes_inside(fl)


def vfile_img(n, place, kind, layer, seed, amp, idx=None, cid=None):
    """A version slot's image as COMMIT writes it (copy 0, one V record): header (idx, amp at 0x1C, CRC) + payload."""
    d = vdata(kind, layer, seed)
    h = bytearray(128)
    fmt_kind = NS.HW1 if kind == K1 else NS.STORE_FMT | (kind | layer << 8) << 16
    struct.pack_into("<IIHH", h, 0, NS.NAMC, fmt_kind, n if idx is None else idx, 0)
    if kind == K1:
        struct.pack_into("<II", h, 0x0C, NS.LAYOUT, NS.VMAP)
    struct.pack_into("<III", h, 0x14, len(d), zlib.crc32(d), amp)
    h[0x20:0x30] = cid or vcid(kind, layer, seed)
    h[0x30:0x32] = b"VV"
    struct.pack_into("<I", h, 0x7C, zlib.crc32(bytes(h[:0x7C])))
    body = bytes(h) + d
    return slot_img(rec("V", len(body), 1), rec("Z"), body)


def put_vslot(card, n, place, img):
    base = vsec(n, place)
    for k in range(NS.SPF):
        b = bytes(img[k * 512:(k + 1) * 512])
        if any(b):
            card[base + k] = b
        else:
            card.pop(base + k, None)


def test_header_checks():
    """A version header that does not fit its slot is not ours (FOREIGN, listed short, SUMMARY bad): amp id 0, a kind
    that is not the place's, an idx that is not the number. The one that fits reads OK with its amp id."""
    fl = lite_floor()
    assert vupload(fl, 20, AMP_A, K2, 0, seed=1)[0] == "ok"            # formats the region
    card = dict(fl.card)
    put_vslot(card, 8, 1, vfile_img(8, 1, K2, 0, 3, AMP_B))             # fits
    put_vslot(card, 8, 2, vfile_img(8, 2, K2, 16, 4, 0))                # amp id 0
    put_vslot(card, 8, 3, vfile_img(8, 3, K2, 16, 5, AMP_B))            # Lite 16 in Lite 14's place
    put_vslot(card, 8, 4, vfile_img(8, 4, K3, 0, 6, AMP_B, idx=9))      # number 9's header at 8
    fl = lite_floor(card)
    ents = vlist(fl, 8)[2]
    assert ents[0][42] == 1 and ents[0][16] == 0 and ents[0][43] == AMP_B, ents
    assert ents[1:] == [{11: 8, 42: p, 16: 2} for p in (2, 3, 4)], ents
    assert summary(fl)[2][0] == {11: 8, 38: 0b11110, 41: 0b11100, 43: AMP_B}
    assert vupload(fl, 8, AMP_A, K1, 0, seed=7) == ("err", -69)
    assert vupload(fl, 8, AMP_B, K1, 0, seed=7)[0] == "ok"


VMUTANTS = [  # (part, old, new, what): each must fail a test of this file
    ("cmd", "    it eq\n    movweq r5, #(VNF - 1)", "    nop\n    nop", "INFO: no room said for a blank region"),
    ("cmd", "    VAL r2, 15\n    cmp r1, r2\n    bne d_amp", "    VAL r2, 15\n    cmp r1, r2\n    nop", "BEGIN: another amp"),
    ("cmd", "    VAL r0, 15\n    cmp r0, #0\n    beq vr_bad", "    VAL r0, 15\n    cmp r0, #0\n    nop", "BEGIN: amp id 0"),
    ("cmd", "    VAL r0, 11\n    cmp r0, #-1\n    beq vr_bad\nvb_noamp:", "    VAL r0, 11\n    cmp r0, #-1\n    nop\nvb_noamp:",
     "BEGIN: a version without its number"),
    ("cmd", "    cmp r0, #(VPLACES - 1)\n    bhi vr_bad", "    cmp r0, #VPLACES\n    bhi vr_bad", "DELETE: place bound"),
    ("cmd", "    bne d_range                     @ not the version listed at that place", "    nop", "DELETE: the cid"),
    ("cmd", "    bl vsel0                        @ volume 0 again after a version op (keeps r0..r3)", "    nop",
     "volume 0 after the op"),
    ("cmd", "    cbnz r1, 1f\n    adds r0, #(LO - 1)\n    bl gen_if_sel", "    nop\n    adds r0, #(LO - 1)\n    bl gen_if_sel",
     "a version moves the name cache"),
    ("cmd", "    bne bg_vsess\n    cmp r0, #ST_FIX", "    b bg_vsess\n    cmp r0, #ST_FIX", "BEGIN: the place taken"),
    ("emmc", "    cbz r0, 3f\n    adr.w r2, vplace_kind", "    nop\n    adr.w r2, vplace_kind", "header: amp id 0"),
    ("emmc", "    ldrh r0, [r1, #(H_FMTKIND + 2)]\n    subs r0, r0, r2", "    ldrh r0, [r1, #(H_FMTKIND + 2)]\n    movs r0, #0",
     "header: the place's kind"),
    ("emmc", "    add r12, r12, #LO               @ the number\n    subs r0, r0, r12\n    bne 2f",
     "    add r12, r12, #LO               @ the number\n    subs r0, r0, r12\n    nop", "header: the number"),
]


def test_mutants():
    T.segments()
    src = {p: open(NS.PARTS[p]["src"], encoding="ascii").read() for p in NS.PARTS}
    quick = [v for k, v in sorted(globals().items()) if k.startswith("test_") and k != "test_mutants" and callable(v)]
    survived = []
    try:
        for part, old, new, what in VMUTANTS:
            assert src[part].count(old) == 1, (what, src[part].count(old))
            T.MOD.clear()
            T.MOD[part] = NS.assemble(part, source=src[part].replace(old, new), lite=True)
            T.MOD["lite"] = True
            by = None
            for t in quick:
                try:
                    t()
                except Skip:
                    raise
                except Exception:  # noqa: BLE001
                    by = t.__name__
                    break
            print(f"    {'killed' if by else 'SURVIVED'}: {what}" + (f" by {by}" if by else ""))
            if not by:
                survived.append(what)
    finally:
        T.MOD.clear()
    assert not survived, survived


def run(names=None):
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    bad = 0
    for name, fn in tests:
        if names and not any(n in name for n in names):
            continue
        try:
            fn()
            print("ok  ", name)
        except Skip as e:
            print("SKIP", name, e)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL", name, type(e).__name__, e)
    return bad


if __name__ == "__main__":
    args = sys.argv[1:]
    sys.exit(1 if run([a for a in args if not a.startswith("-")] or None) else 0)
