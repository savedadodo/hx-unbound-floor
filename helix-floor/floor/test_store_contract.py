"""The Floor's store constants against the editor's contract (floor_store_contract of hx-edit-unbound, the table the
launcher's client is written to): the command number, the operations and the keys each needs, the arm word, the flags,
the file states, every error code, the sizes, and the 0x4f identify reply's numbers on the built image. A number that
differs fails the test; the contract module absent (env UNBOUND_CLIENT_SRC names the client's src) skips it with a
message. Also the replies' keys on the emulated Floor. The debug twin's CLEAR_OLD (0x4B) and POOL (0x4C, NAM_STORE_LITE) are the ops the contract
does not carry: the editor never sends them.
usage: python test_store_contract.py [-k name]   (run directly, not under pytest)"""
import os
import re
import sys
import zlib

import msgpack

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_store_cmd as C  # noqa: E402  (puts the client's src on sys.path)
import nam_store as NS  # noqa: E402
import test_store_emmc as T  # noqa: E402
from test_store_emmc import Skip, payload, cid_of, store_card  # noqa: E402

DEBUG_OPS_FW = {"STAGED_CRC": 0x40, "SELECT_STAGED": 0x41, "TORN": 0x42, "CRAFT": 0x43, "SLOW_COMMIT": 0x44,
                "PUSH_FLIPPED": 0x49, "COMMIT_MODE": 0x4A}
OPS_FW = dict(INFO=0, LIST=1, BEGIN=2, PUT=3, COMMIT=4, ABORT=5, DELETE=6, READ=7, SELECT=9, ARM_WRITES=0x48,
              **DEBUG_OPS_FW)
# the debug twin's ops the editor never sends, so not in its contract: CLEAR_OLD (0x4B, key 12 CLEAR_MAGIC) clears an
# FN6c store (a host tool outside the repository sends it)
TWIN_ONLY_FW = {"CLEAR_OLD": 0x4B, "POOL": 0x4C}     # POOL (NAM_STORE_LITE): the Lite feed's debug push (a host tool outside the repository)
FW_ONLY_INFO_LITE = {"pool_caps": 36, "feed": 37}
# #76 part 3, the version region: proposed with hx-edit-unbound#81 (floor_store_contract's last section). An editor
# without that section has none of these; one with it must name the same numbers.
VERSION_OPS_FW = {"SUMMARY": 0x0A}
VERSION_INFO_FW = {"vmounted": 39, "vfree": 40}   # NAM_STORE_LITE: the caps / highest entry ends, the feed's words
# the keys each operation requires (the validator's op_table masks), by the contract's request-key names
NEEDS = dict(INFO=(), LIST=(), BEGIN=("token", "kind", "total", "crc", "name", "cid", "layout", "idx", "vmap"),
             PUT=("token", "offset", "data"), COMMIT=("token",), ABORT=(), DELETE=("idx",),
             READ=("offset", "idx", "length"), SELECT=("idx",), STAGED_CRC=(), SELECT_STAGED=("flag",),
             TORN=("idx", "length"), CRAFT=("idx", "flag"), SLOW_COMMIT=("flag",), ARM_WRITES=("magic", "flag"),
             PUSH_FLIPPED=(), COMMIT_MODE=("flag",))
# the cmd module's error labels -> the contract's names (the store core's -65 / -66 are in the core's source)
CODES = dict(d_bad="BAD_PARAMS", d_busy="BUSY", d_range="BAD_INDEX", d_notmounted="NOT_MOUNTED", d_full="STORE_FULL",
             d_step="OUT_OF_STEP", d_crc="CRC_MISMATCH", d_refused="REFUSED", d_io="WRITE_FAILED",
             d_occupied="OCCUPIED", d_locked="LOCKED")


def contract():
    try:
        import floor_store_contract as K
    except ModuleNotFoundError as e:
        if e.name != "floor_store_contract":
            raise
        raise Skip(f"the editor's floor_store_contract is not importable ({e}); looked in {C.CLIENT} (env UNBOUND_CLIENT_SRC)")
    return K


def src(part):
    return open(NS.PARTS[part]["src"], encoding="ascii").read()


def op_table():
    """{op: (the FEAT_ names it needs, the request keys it requires)} from the cmd module's op_table."""
    text = src("cmd")
    body = text[text.index("\nop_table:"):]
    out = {}
    for m in re.finditer(r"\.byte (0x[0-9A-Fa-f]+), ([^\n]+)\n\s*\.hword ([^\n@]+)", body):
        op = int(m.group(1), 16)
        if op == 0xFF:
            break
        feats = tuple(sorted(f for f in re.findall(r"FEAT_\w+", m.group(2))))
        out[op] = (feats, frozenset(int(k) for k in re.findall(r"1 << (\d+)", m.group(3))))
    return out


def test_contract_command_and_ops():
    K = contract()
    assert K.COMMAND == NS.CMD == 0x13
    kop = {k: v for k, v in K.OP.items() if k not in VERSION_OPS_FW}
    assert kop == OPS_FW, {k: (kop.get(k), OPS_FW.get(k)) for k in set(kop) | set(OPS_FW) if kop.get(k) != OPS_FW.get(k)}
    assert all(K.OP[k] == v for k, v in VERSION_OPS_FW.items() if k in K.OP)
    table = op_table()
    want = set(OPS_FW.values()) | set(TWIN_ONLY_FW.values()) | set(VERSION_OPS_FW.values())
    assert set(table) == want, sorted(set(table) ^ want)
    assert not set(TWIN_ONLY_FW.values()) & set(K.OP.values()), "a twin-only op number is the contract's"
    debug = {op for op, (feats, _) in table.items() if "FEAT_DEBUG" in feats}
    assert debug == set(K.DEBUG_OPS) | {K.OP["SELECT"]} | set(TWIN_ONLY_FW.values()) and K.OP["ARM_WRITES"] not in debug         and table[0x48][0] == ()
    assert table[0x4B] == (("FEAT_DEBUG", "FEAT_EMMC"), {12}) and NS.CLEAR_MAGIC != K.ARM_MAGIC
    assert not K.DEBUG_OPS & {v for k, v in OPS_FW.items() if k in ("INFO", "LIST", "BEGIN", "PUT", "COMMIT", "ABORT",
                                                                   "DELETE", "READ", "ARM_WRITES")}
    assert K.ARM_MAGIC == NS.ARM_MAGIC == 0x57524954


def test_contract_keys():
    K = contract()
    for name, needs in NEEDS.items():
        got = op_table()[OPS_FW[name]][1]
        assert got == {K.P[k] for k in needs}, (name, sorted(got), needs)
        assert got <= set(K.P.values())
    # the optional request keys the module reads: BEGIN / COMMIT's REPLACE and DELETE's damaged flag (13), LIST's start /
    # count (2, 3), DELETE's id (9)
    assert K.P["flag"] == 13 and K.P["start"] == 2 and K.P["count"] == 3 and K.P["cid"] == 9
    assert K.FLAG_REPLACE == K.FLAG_DAMAGED == 1 and K.GATE_OPEN == 1 and K.GATE_LOCKED == 0
    assert K.KIND_FULL == NS.KIND_FULL == 1
    # the replies' keys, on the emulated Floor: INFO (and the debug twin's words), LIST, BEGIN, PUT, COMMIT, the arm
    R = K.R
    fl = C.booted(store_card([1]), env=C.DEBUG_ENV)
    info = fl.op({1: 0})[1]
    assert R["idle_st"] == 35 and R["idle_st"] in info          # INFO's idle-mount state: shared with the editor
    only = set(FW_ONLY_INFO_LITE.values()) if fl.lite else set()
    assert not only & set(R.values()) and only <= set(info)
    assert set(VERSION_INFO_FW.values()) <= set(info) and all(R[k] == v for k, v in VERSION_INFO_FW.items() if k in R)
    only |= set(VERSION_INFO_FW.values())
    assert set(info) - only <= set(R.values()), sorted(set(info) - set(R.values()))
    assert (info[R["fmt"]], info[R["n"]], info[R["file_max"]], info[R["put_max"]], info[R["mounted"]], info[R["free"]],
            info[R["layout"]], info[R["vmap"]], info[R["armed"]], info[R["staging"]]) == (
        NS.STORE_FMT, NS.NCAP, NS.FLEN, NS.PUT_MAX, 1, NS.NCAP - 1, NS.LAYOUT, NS.VMAP, 0, None)
    assert info[R["uptime_ok"]] in (0, 1)
    lst = fl.op({1: 1})[1]
    assert set(lst) == {R["total"], R["entries"]} and lst[R["total"]] == 1
    (ent,) = lst[R["entries"]]
    assert set(ent) == {R["idx"], R["kind"], R["name"], R["cid"], R["length"], R["crc"], R["layout"], R["state"]}, sorted(ent)
    assert (ent[R["idx"]], ent[R["kind"]], ent[R["cid"]], ent[R["length"]], ent[R["crc"]], ent[R["layout"]]) == (
        1, K.KIND_FULL, cid_of(1), NS.PLEN, zlib.crc32(payload(1)), NS.LAYOUT)
    assert fl.arm() == ("ok", {R["armed"]: K.GATE_OPEN})
    d = payload(9)
    p = C.begin_p(9, k11=-1)
    r = fl.op(p)
    assert set(r[1]) == {R["token"], R["idx"], R["put_max"]} and r[1][R["put_max"]] == NS.PUT_MAX <= K.PUT_MAX_LIMIT
    assert fl.op({1: 3, 2: 9, 3: 0, 4: d[:960]}) == ("ok", {R["next_offset"]: 960})
    for off in range(960, len(d), 960):
        fl.op({1: 3, 2: 9, 3: off, 4: d[off:off + 960]})
    assert fl.op({1: 4, 2: 9}) == ("ok", {R["idx"]: 2, R["crc"]: zlib.crc32(d)})
    assert fl.arm() == ("ok", {R["armed"]: K.GATE_OPEN}) and fl.op({1: 6, 11: 2, 9: cid_of(9)}) == ("ok", {R["idx"]: 2})
    assert fl.arm(False) == ("ok", {R["armed"]: K.GATE_LOCKED})


def test_contract_states_and_codes():
    K = contract()
    assert K.STATES == {NS.ST_OK: "ok", NS.ST_DAMAGED: "damaged", NS.ST_FOREIGN: "foreign", NS.ST_RESEND: "needs-resend",
                        NS.ST_FIX: "needs-fix"}
    text = src("cmd")
    found = {m.group(1): -1 - int(m.group(2)) for m in re.finditer(r"\n(d_\w+):\n\s+mvn r0, #(\d+)\n", text)}
    assert {k: v for k, v in found.items() if k in CODES} == {k: getattr(K, n) for k, n in CODES.items()}, found
    assert re.search(r"\n\s+mvn r0, #65\b", src("emmc")) and K.READBACK == -66 and K.WRITE_FAILED == -65
    every = {K.BAD_PARAMS, K.BUSY, K.BAD_INDEX, K.NOT_MOUNTED, K.STORE_FULL, K.OUT_OF_STEP, K.CRC_MISMATCH, K.REFUSED,
             K.WRITE_FAILED, K.READBACK, K.OCCUPIED, K.LOCKED}
    assert every == {-3, -32, -46} | set(range(-68, -59)) and set(K.ERROR_TEXT) == every
    assert [getattr(K, n) for n in ("NOT_MOUNTED", "STORE_FULL", "OUT_OF_STEP", "CRC_MISMATCH", "REFUSED", "WRITE_FAILED",
                                    "READBACK", "OCCUPIED", "LOCKED")] == list(range(-60, -69, -1))


def test_contract_sizes_and_identify():
    K = contract()
    assert K.PUT_MAX_LIMIT >= NS.PUT_MAX == 960
    assert K.STORE_FMT == NS.STORE_FMT == 2
    assert (K.SLOT_LO, K.SLOT_HI, K.SLOT_N) == (NS.LO, NS.HI, NS.NCAP) == (1, 128, 128)
    assert K.PAGE == NS.PAGE == 16
    # the built 0x4f reply (the release image's table): the identify format, ver 1 (the store is the `store` map, which
    # the editor reads; ver plays no part in it) and the store map
    import fn_release_image as RI
    try:
        table = bytes.fromhex(RI.arm()["table"])
    except RI.Missing as e:
        raise Skip(f"no release image: {e}")
    import unbound_info
    t = msgpack.unpackb(table + bytes(unbound_info.MANIFEST[1] * 512), raw=False)      # the reply: the manifest follows
    assert t["fmt"] == K.IDENTIFY_FMT == 1 and t["ver"] == unbound_info.VERSION == 1
    assert t["store"]["fmt"] == K.STORE_FMT and (t["store"]["lo"], t["store"]["hi"], t["store"]["n"]) == (
        K.SLOT_LO, K.SLOT_HI, K.SLOT_N) and t["store"]["put_max"] <= K.PUT_MAX_LIMIT
    lite = RI.lite()                            # the release profile's form, checked (fn_release_image.lite): lite
    assert t["store"] == NS.store_table(lite)   # (the lite store's table: with kinds)
    # the version region (#76 part 3): every store build has it; an editor with #81's section names the same key / format
    assert t["store"][NS.STORE_VERSIONS] == NS.VERSIONS_FMT == 1
    assert getattr(K, "STORE_VERSIONS", NS.STORE_VERSIONS) == NS.STORE_VERSIONS
    assert getattr(K, "VERSIONS_FMT", NS.VERSIONS_FMT) == NS.VERSIONS_FMT
    if lite:                                    # the editor's marker for a store that takes Lites: the kinds it lists
        assert t["store"][K.STORE_KINDS] == list(K.KINDS), t["store"]


TESTS = [v for k, v in list(globals().items()) if k.startswith("test_")]

if __name__ == "__main__":
    sys.exit(1 if T.run(TESTS, sys.argv) else 0)
