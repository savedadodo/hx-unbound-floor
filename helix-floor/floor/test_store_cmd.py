"""Unicorn (Cortex-M4) tests of editor command 0x13 (m4/nam_store_cmd.bin with the store core m4/nam_store_emmc.bin)
over the release image's real rJFS and a fake card (the harness is test_store_emmc.Floor). Requests run through the
module's validator and sync handler as the dispatcher runs them; the hx-edit-unbound client (floor_capture_store.py,
read only) drives the uploads through a transport over the emulator, so every reply is checked against the client's
own key table. Also: every op and error code, MessagePack in every accepted form and malformed, the arm token and
continuation pieces, PUT resends, GEN, the switches, the gate locking itself (C3: decision 7's events and the arm's
time limit), REPLACE's check of the occupant's id (-67), the damaged file's delete by number, -68 on every gated
op, CLEAR_OLD (0x4B: the debug twin clears an FN6c store, file 0 last), the idle mount and the shared view (store_idle:
read-only, the arm's time limit without a request, retries, GEN / dirty / LASTRD), the property tests (no write
outside the store; no write at all while the gate is locked; every write between an arm and the next relock event; no
write by an idle call) and the mutation run (each mutant of the safety code must fail a test).
Needs unicorn, msgpack, the release image (test_store_emmc.segments: HX_FN_IMAGE, or HX_FLOOR_HXF to build it) and
the hx-edit-unbound client for the client tests (env UNBOUND_CLIENT_SRC); each missing resource skips the tests
that need it, with a message.
usage: python test_store_cmd.py [-k name] [--mutants]   (run directly, not under pytest)"""
import os
import random
import struct
import sys
import time
import zlib

import msgpack

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# the hx-edit-unbound client (floor_capture_store, floor_firmware): env UNBOUND_CLIENT_SRC names its src folder (a checkout
# of the editor with NAM store support, as the other store tests need it). Unset: the tests that drive the client skip,
# and say why.
CLIENT = os.environ.get("UNBOUND_CLIENT_SRC") or ""
if CLIENT:
    sys.path.insert(0, CLIENT)
import nam_store as NS  # noqa: E402
import fn_profile  # noqa: E402
import test_store_emmc as T  # noqa: E402
from test_store_emmc import Floor, Crash, Skip, payload, header, cid_of, store_card, put_slot, slot_img, rec  # noqa: E402
from test_store_emmc import fmt1_card, FN6C_DESC as OLD_DESC, OLD_SECS, old_file0_cases, not_old_file0_cases, card_with_file0  # noqa: E402
OP = dict(BEGIN=2, PUT=3, COMMIT=4)          # the request ops upload() sends (key 1), as the other tests write them
CLIENT_MODULES = ("floor_capture_store", "floor_firmware")
_CLIENT = {}


def client_mods():
    """(floor_capture_store, floor_firmware) of the hx-edit-unbound client, imported on first use; Skip when the
    client is not there (the tests that drive it skip, the others run)."""
    if not _CLIENT:
        try:
            import floor_capture_store as fcs
            import floor_firmware as ff
        except ModuleNotFoundError as e:
            if e.name not in CLIENT_MODULES:
                raise
            raise Skip(f"the hx-edit-unbound client is not importable ({e}); "
                       + (f"looked in {CLIENT} (env UNBOUND_CLIENT_SRC)" if CLIENT else
                          "env UNBOUND_CLIENT_SRC (the editor's src folder) is not set"))
        assert {k: fcs.OP[k] for k in OP} == OP, "the client's op numbers differ from these tests'"
        assert ff.STORE_FMT == NS.STORE_FMT, (f"the client in {CLIENT} speaks store format {ff.STORE_FMT}, the firmware "
                                              f"{NS.STORE_FMT}: set UNBOUND_CLIENT_SRC to a format-{NS.STORE_FMT} client")
        _CLIENT.update(FCS=fcs, store=ff._store_from(NS.store_table()))
    return _CLIENT["FCS"], _CLIENT["store"]


class Transport:
    """The client's transport over the emulated Floor. gate: the gate log, one entry per ARM_WRITES request: the reply's
    key 14 (None for an error). pre_lock: the firmware's WGATE just before each lock request the client sends (0: the
    firmware had locked it already). hook(params) -> params: a fault injected on the way (None: unchanged)."""

    def __init__(self, fl, fcs):
        self.fl, self.fcs = fl, fcs
        self.sent = []
        self.gate, self.pre_lock = [], []
        self.hook = None

    def request(self, cmd, params, timeout=None):
        assert cmd == self.fcs.COMMAND
        self.sent.append(params)
        if self.hook:
            params = self.hook(dict(params)) or params
        if params.get(1) == 0x48 and params.get(13) == 0:
            self.pre_lock.append(self.fl.sb("WGATE"))
        kind, val = self.fl.op(params)
        if params.get(1) == 0x48:
            self.gate.append(val.get(14) if kind == "ok" else None)
        if kind == "err":
            raise self.fcs.TransportError(code=val)
        return val


def client(fl, token=None):
    fcs, store = client_mods()
    return fcs.StoreClient(Transport(fl, fcs), store, time_cap=None, token=token)


def meta(seed, name=None):
    d = payload(seed)
    return d, {"layout": NS.LAYOUT, "vmap": NS.VMAP, "crc32": zlib.crc32(d), "cid": cid_of(seed),
               "name": name if name is not None else f"capture {seed}"}


def booted(card=None, armed=False, env=None):
    fl = Floor(card=card, env=env)
    fl.boot()
    if armed:
        assert fl.arm() == ("ok", {14: 1})
    return fl


def idled(card=None, env=None):
    """booted, then the first idle call, as on the unit: a store build's tick mounts the store (or finds the range blank)
    within a second of start-up, long before the 2 minutes a host waits for. The client answers busy while the mount is
    pending, and a host INFO mounts a stored card itself but leaves a blank range pending."""
    fl = booted(card, env=env)
    fl.idle(0)
    assert fl.sb("IDLE_ST") & 0xFF != NS.IDLE["PENDING"], "the idle mount did not run"
    return fl


def upload(fl, seed, idx=-1, replace=False, token=77, put_max=NS.PUT_MAX, commit=True, name=b"n", flag_commit=None):
    d = payload(seed)
    p = {1: OP["BEGIN"], 2: token, 5: 1, 6: len(d), 7: zlib.crc32(d), 8: name, 9: cid_of(seed), 10: NS.LAYOUT,
         14: NS.VMAP, 11: idx}
    if replace:
        p[13] = 1
    r = fl.op(p)
    if r[0] != "ok":
        return r
    for off in range(0, len(d), put_max):
        r = fl.op({1: OP["PUT"], 2: token, 3: off, 4: d[off:off + put_max]})
        assert r == ("ok", {3: min(len(d), off + put_max)}), r
    if not commit:
        return r
    c = {1: OP["COMMIT"], 2: token}
    if replace if flag_commit is None else flag_commit:
        c[13] = 1
    return fl.op(c)


INFO_KEYS = {1, 2, 3, 4, 5, 6, 7, 8, 10, 14, 15} | set(range(16, 36)) | {39, 40}     # 39 / 40: the version region (#76 part 3)


# --- the client's flows ---------------------------------------------------------------------------------------------
STORE_OPS = {0, 1, 2, 3, 4, 5, 6, 7, 0x48}         # what the launcher's client sends: the store's ops and the write gate


def test_client_flow():
    """The hx-edit-unbound client (store format 2, numbers 1..128) against the release profile: it arms the write gate
    for each write and locks it after; uploads take the lowest free numbers from 1; a capture already there is found,
    not written again; LIST, READ, a REPLACE at the same number, a DELETE by id and of a damaged file by number; the gate
    is locked after every call; SELECT is refused (a debug op). The firmware locks the gate itself after each COMMIT /
    DELETE / error (C3): one arm per write, the gate log [1, 0] per write, every client lock finds the gate locked
    already, lock_unconfirmed 0. The debug twin's SELECT plays a stored number."""
    fl = idled(env=RELEASE_ENV)
    c = client(fl)
    r = c.info()
    assert r.ok and r.status == "ok" and r.data["armed"] == 0 and r.data["mounted"] == 0 and r.data["fmt"] is None
    got = [c.upload(*meta(s)) for s in (1, 2, 3)]
    assert [g.idx for g in got] == [1, 2, 3] and all(g.ok for g in got), got
    assert c.arms == 3 and c.lock_unconfirmed == 0 and fl.sb("WGATE") == 0
    assert c.transport.gate == [1, 0] * 3 and c.transport.pre_lock == [0] * 3, (c.transport.gate, c.transport.pre_lock)
    r = c.info()
    assert r.data["layout"] == NS.LAYOUT and r.data["vmap"] == NS.VMAP and r.data["file_max"] == NS.FLEN
    assert (r.data["fmt"], r.data["n"], r.data["mounted"], r.data["free"], r.data["armed"]) == (2, 128, 1, 125, 0)
    assert r.data["uptime_ok"] == 1 and r.data["staging"] is None
    n = len(fl.writes)
    assert c.upload(*meta(2)).ok and len(fl.writes) == n     # already there: found by LIST, nothing written
    lst = c.list()
    assert [(e.idx, e.cid, e.state, e.name, e.length, e.crc, e.layout) for e in lst.data] == [
        (1 + i, cid_of(s), "ok", f"capture {s}", NS.PLEN, zlib.crc32(payload(s)), NS.LAYOUT)
        for i, s in enumerate((1, 2, 3))]
    rd = c.read(2)
    assert rd.ok and rd.data == payload(2)
    assert c.read(20).status == "absent"
    assert fl.read_capture(2) == (NS.PLEN, payload(2))
    # a re-send to the same number (value-map change): REPLACE at BEGIN and COMMIT
    d, m = meta(2, name="new name")
    r = c.upload(d, m, replace_idx=2)
    assert r.ok and r.idx == 2
    assert [e.name for e in c.list().data if e.idx == 2] == ["new name"]
    assert c.delete(cid_of(1)).ok and c.delete(cid_of(1)).status == "absent"
    assert [e.idx for e in c.list().data] == [2, 3]
    # a damaged file (both records broken) is listed and cleared by number
    sec = NS.BASE_SEC + (3 - (NS.LO - 1)) * NS.SPF
    fl.card[sec] = T.rec("G") + T.rec("G") + fl.card[sec][24:]
    ent = [e for e in c.list().data if e.idx == 3][0]
    assert ent.state == "damaged"
    assert c.delete(ent).ok and [e.idx for e in c.list().data] == [2]
    assert c.select(2).status == "unsupported" and fl.sb("SEL") == 0
    assert {p[1] for p in c.transport.sent} - {OP_SELECT} <= STORE_OPS, {p[1] for p in c.transport.sent}
    assert fl.sb("WGATE") == 0 and fl.op({1: 0})[1][14] == 0 and c.lock_unconfirmed == 0 and not c.locked
    # every write of the session (uploads, the found one, the REPLACE, the deletes): one arm, then the firmware's own lock
    assert c.arms == 7 and c.transport.gate == [1, 0] * c.arms, (c.arms, c.transport.gate)   # 3 + found + REPLACE + 2 deletes
    assert c.transport.pre_lock == [0] * c.arms, c.transport.pre_lock
    assert all(NS.BASE_SEC <= s < NS.END_SEC for s, _, _ in fl.writes) and fl.repairs == 0
    # the debug twin: SELECT plays a stored number, 0 the blank table
    fl = idled(env=DEBUG_ENV)
    c = client(fl)
    assert c.upload(*meta(4)).idx == 1
    sel = c.select(1)
    assert sel.ok and fl.sb("SEL") == 1 and c.select(0).ok and fl.sb("SEL") == 0
    assert c.select(NS.HI + 1).status == "failed" and fl.sb("SEL") == 0


OP_SELECT = 9


def test_client_list_paging_and_full():
    """LIST pages of 16 (20 files; then all 128 in exactly 8 pages); a full store (128 captures) refuses the 129th
    (-61), and a number already taken is -67."""
    files = list(range(1, 21))
    fl = booted(store_card(files), env=RELEASE_ENV)
    c = client(fl)
    lst = c.list()
    assert [e.idx for e in lst.data] == [f + NS.LO - 1 for f in files]
    assert fl.op({1: 1, 2: 0, 3: 16})[1][1] == 20 and len(fl.op({1: 1, 2: 0, 3: 16})[1][2]) == 16
    assert len(fl.op({1: 1, 2: 16, 3: 16})[1][2]) == 4
    assert fl.op({1: 1})[1] == {2: fl.op({1: 1, 2: 0, 3: 16})[1][2], 1: 20}
    assert fl.op({1: 1, 2: 200, 3: 16}) == ("ok", {2: [], 1: 20})
    fl = booted(store_card(range(1, NS.NF)), env=RELEASE_ENV)
    c = client(fl)
    lst = c.list()
    assert [e.idx for e in lst.data] == list(range(1, 129)) and all(e.state == "ok" for e in lst.data)
    assert sum(1 for p in c.transport.sent if p[1] == 1) == 8, "128 files: 8 LIST pages of 16"
    r = c.upload(*meta(500))
    assert r.status == "full" and r.code == -61, r
    assert fl.arm() == ("ok", {14: 1}) and upload(fl, 500, idx=1) == ("err", -67)
    assert upload(fl, 500, idx=NS.HI) == ("err", -67) and fl.op({1: 0})[1][6] == 0


def test_client_mismatch_busy_and_locked():
    """The first 2 minutes after power-on: busy, nothing armed or written; then the upload goes; a micros wrap keeps
    the uptime latch. Another layout: mismatch, nothing sent to the store. A Floor that refuses the arm: the client is
    locked and sends no write."""
    fl = idled(env=RELEASE_ENV)
    fl.us = 5_000_000
    c = client(fl)
    r = c.upload(*meta(1))
    assert r.status == "busy" and c.arms == 0 and fl.writes == []
    fl.us = NS.UPTIME_US
    assert client(fl).upload(*meta(1)).ok
    fl.us = 5                                               # micros wrapped: the latch keeps uptime_ok
    assert fl.op({1: 0})[1][8] == 1
    c = client(fl)
    d, m = meta(2)
    m["layout"] = NS.LAYOUT ^ 1
    n = len(c.transport.sent)
    assert c.upload(d, m).status == "mismatch" and len(c.transport.sent) == n
    refuse = idled(env=RELEASE_ENV)
    c = client(refuse)
    real = refuse.op
    refuse.op = lambda p, **kw: ("err", -3) if p.get(1) == 0x48 and p.get(13) == 1 else real(p, **kw)
    r = c.upload(*meta(3))
    assert not r.ok and c.locked and refuse.writes == [] and refuse.sb("WGATE") == 0
    assert c.upload(*meta(4)).status == "locked"


def test_client_rearms_after_the_firmware_locks():
    """The firmware locks the gate in the middle of a write; the 5b client's one re-arm per write finishes it.
    A PUT the firmware refuses (a fault on the way: the offset one byte off, -62): the error locks the gate, the client
    ABORTs, arms again and the second attempt stores the capture. The arm's time limit passing during the PUTs: the
    next request finds the gate locked, COMMIT -68, ABORT, one re-arm, stored. The limit passing in both attempts: the
    second -68 leaves the client locked, nothing written. Every lock the client sends finds the gate locked already."""
    fl = idled(env=RELEASE_ENV)
    c = client(fl)
    puts = []

    def bad_put(p):
        if p.get(1) == OP["PUT"]:
            puts.append(p[3])
            if len(puts) == 10:
                p[3] += 1                                   # the firmware answers -62 (out of step)
        return p
    c.transport.hook = bad_put
    r = c.upload(*meta(1))
    assert r.ok and r.idx == 1 and r.attempts == 2, r
    assert c.arms == 2 and c.transport.gate == [1, 1, 0] and c.transport.pre_lock == [0], c.transport.gate
    assert c.lock_unconfirmed == 0 and not c.locked and fl.sb("WGATE") == 0
    assert fl.read_capture(1) == (NS.PLEN, payload(1))
    # the time limit passes during the PUTs (the Floor's clock jumps ARM_TTL_US)
    c, puts[:] = client(fl), []

    def slow(p, every=False):
        if p.get(1) == OP["PUT"]:
            puts.append(p[3])
            if len(puts) == 20 or (every and len(puts) % 51 == 20):
                fl.us += NS.ARM_TTL_US
        return p
    c.transport.hook = slow
    w0 = len(fl.writes)
    r = c.upload(*meta(2))
    assert r.ok and r.idx == 2 and r.attempts == 2, r
    assert c.arms == 2 and c.transport.gate == [1, 1, 0] and c.transport.pre_lock == [0], c.transport.gate
    assert c.lock_unconfirmed == 0 and not c.locked and fl.read_capture(2) == (NS.PLEN, payload(2))
    assert {T.slot_of(s) for s, _, _ in fl.writes[w0:]} == {2}
    # ... in both attempts: the client is locked after the second -68, nothing written
    c, puts[:] = client(fl), []
    c.transport.hook = lambda p: slow(p, every=True)
    w0 = len(fl.writes)
    r = c.upload(*meta(3))
    assert not r.ok and r.code == -68 and c.locked and c.arms == 2, r
    assert c.transport.gate == [1, 1, 0] and c.transport.pre_lock == [0] and c.lock_unconfirmed == 0
    assert fl.writes[w0:] == [] and fl.sb("WGATE") == 0 and c.upload(*meta(4)).status == "locked"


def test_store_numbers_1_to_128():
    """INFO says n 128 (uint8 0xcc 0x80); BEGIN idx -1 on an empty store takes number 1; 0 and 129 are -46; the last
    number 128 commits, reads back, lists and deletes through the release profile."""
    fl = booted(env=RELEASE_ENV)
    assert fl.arm() == ("ok", {14: 1})
    info = fl.op({1: 0})[1]
    assert (info[1], info[2], info[5], info[6]) == (2, 128, 2, 128)
    assert b"\x02\xcc\x80" in fl.replies[-1][3]
    assert fl.op(begin_p(k11=0)) == ("err", -46) and fl.op(begin_p(k11=NS.HI + 1)) == ("err", -46)
    assert fl.op(begin_p())[1][11] == 1
    assert fl.op({1: 5}) == ("ok", {3: 0}) and fl.sb("WGATE") == 0       # the ABORT locks: armed again for the write
    assert fl.arm() == ("ok", {14: 1})
    assert upload(fl, 9, idx=NS.HI) == ("ok", {11: 128, 7: zlib.crc32(payload(9))})
    assert fl.op({1: 1})[1] == {2: [{11: 128, 5: 1, 8: b"n", 9: cid_of(9), 6: NS.PLEN, 7: zlib.crc32(payload(9)),
                                     10: NS.LAYOUT, 16: 0}], 1: 1}
    assert fl.read_capture(128) == (NS.PLEN, payload(9))
    assert fl.op({1: 7, 11: 128, 3: 0, 12: 8}) == ("ok", payload(9)[:8])
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 128, 9: cid_of(9)}) == ("ok", {11: 128})
    assert fl.read_capture(128)[0] == -60 and fl.op({1: 0})[1][6] == 128
    assert all(NS.BASE_SEC <= s < NS.END_SEC for s, _, _ in fl.writes) and fl.repairs == 0


def test_list_reads_bounded():
    """One LIST page over a full store (128 files) reads at most 2 x 129 sectors (every file's first sector once, the
    page's 16 headers once more); the emulated time per page is printed."""
    fl = booted(store_card(range(1, NS.NF)), env=RELEASE_ENV)
    fl.op({1: 0})                                           # the mount
    for start in (0, 64, 112):
        r0, t0 = fl.reads, time.time()
        r = fl.op({1: 1, 2: start, 3: 16})
        n, dt = fl.reads - r0, time.time() - t0
        assert r[0] == "ok" and len(r[1][2]) == 16 and r[1][1] == 128, r[1][1]
        assert n <= 2 * NS.NF, n
        print(f"    LIST page at {start}: {n} card reads, {dt:.3f} s emulated")


def test_fmt1_store_is_foreign():
    """An FN6c (fmt-1) store is not ours: locked and armed, INFO says mounted 0 and fmt nil, LIST is empty, READ answers
    -60, DELETE -68 locked and -60 armed, COMMIT -60, BEGIN works on
    RAM only; not one card write, armed included; store_read_capture -65."""
    assert len(OLD_DESC) == 32 and OLD_DESC[-4:] == struct.pack("<I", zlib.crc32(OLD_DESC[:28]))
    assert OLD_DESC[4:28] == struct.pack("<HHIIIHHI", 1, 0, 65, 0x100, 0x3C0000, 8, 71, 0) and OLD_DESC != NS.DESC
    card = fmt1_card()
    for env in (RELEASE_ENV, DEBUG_ENV):
        fl = booted(card, env=env)
        for armed in (False, True):
            if armed:
                assert fl.arm() == ("ok", {14: 1})
            info = fl.op({1: 0})[1]
            assert info[5] == 0 and info[1] is None and info[6] == 0 and info[14] == int(armed), info
            assert fl.op({1: 1}) == ("ok", {2: [], 1: 0})
            assert fl.op({1: 7, 11: 1, 3: 0, 12: 1}) == ("err", -60)
            if armed:                                       # (the READ's error locked the gate: armed again)
                assert fl.arm() == ("ok", {14: 1})
            assert fl.op({1: 6, 11: 1, 9: cid_of(1)}) == ("err", -60 if armed else -68)
            assert fl.read_capture(1)[0] == -65 and fl.read_capture(8)[0] == -65
        assert upload(fl, 70, commit=False)[0] == "ok" and fl.sb("STAGED") == NS.PLEN
        assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 4, 2: 77}) == ("err", -60)
        assert fl.write_calls == 0 and fl.writes == [] and fl.repairs == 0 and fl.card == card, env


CLEAR = {1: 0x4B, 12: NS.CLEAR_MAGIC}                  # CLEAR_OLD as a host tool sends it


def test_clear_old():
    """The debug twin's CLEAR_OLD on an FN6c store (59 captures): armed, INFO says mounted 0; {1: 0x4B, 12:
    CLEAR_MAGIC} -> {11: 65}: 65 writes, 512 zero bytes over the first sector of files 64 .. 1 and then file 0, MOUNT
    0, the gate still armed (not a relock event); the INFO after it formats: mounted 2, fmt 2, free 128, LIST empty;
    an upload takes number 1. No sector outside 0x3C0000..0x3C4100 (FN6c's 65 files) is ever written; no repair."""
    card = fmt1_card(59)
    fl = booted(card, env=DEBUG_ENV, armed=True)
    info = fl.op({1: 0})[1]
    assert info[5] == 0 and info[1] is None and info[14] == 1 and fl.writes == []
    assert fl.op(CLEAR) == ("ok", {11: 65}) and fl.replies[-1][3] == bytes.fromhex("810b41")
    assert [s for s, _, _ in fl.writes] == OLD_SECS and all(d == bytes(512) for _, _, d in fl.writes)
    assert fl.sb("MOUNT") == 0 and fl.sb("WGATE") == 1
    info = fl.op({1: 0})[1]
    assert (info[5], info[1], info[2], info[6], info[14]) == (2, NS.STORE_FMT, 128, 128, 1), info
    assert fl.op({1: 1}) == ("ok", {2: [], 1: 0})
    assert upload(fl, 3) == ("ok", {11: 1, 7: zlib.crc32(payload(3))}) and fl.read_capture(1) == (NS.PLEN, payload(3))
    assert all(0x3C0000 <= s < 0x3C4100 for s, _, _ in fl.writes) and fl.repairs == 0
    assert all(0x3C0000 <= s < 0x3C4100 for s in T.changed(card, fl.card))
    assert fl.op(CLEAR) == ("err", -68)                       # (the COMMIT locked it)
    assert fl.arm() == ("ok", {14: 1}) and fl.op(CLEAR) == ("err", -3) and fl.sb("WGATE") == 0   # ours now: refused


def test_clear_old_refusals():
    """CLEAR_OLD is refused, with no card write, unless every condition holds (each case keeps the others true):
    the release profile (nc_feat 5) -3 from the validator on an armed FN6c store with the exact magic (the gate stays
    armed: nothing ran); locked -68 (both a fresh boot and after a relock); key 12 missing or not CLEAR_MAGIC (the
    arm's word too) -3; a store mounted (SB_MOUNT 1 or 2 on the FN6c card) -3; armed on our fmt-2 store, a blank range
    (gate set without the arm's format), a foreign descriptor, and every file 0 not_old_file0_cases names -3. A sync
    refusal relocks the gate (decision 7: an error)."""
    card = fmt1_card(59)
    fl = booted(card, env=RELEASE_ENV, armed=True)
    assert fl.op(CLEAR) == ("err", -3) and fl.sb("WGATE") == 1
    ref = booted(card, env=DEBUG_ENV, armed=True)
    assert ref.op(CLEAR) == ("ok", {11: 65})                 # the same request on the twin
    for p in ({1: 0x4B}, {1: 0x4B, 12: NS.CLEAR_MAGIC ^ 1}, {1: 0x4B, 12: NS.ARM_MAGIC}, {1: 0x4B, 12: 0},
              {1: 0x4B, 12: -1}, {1: 0x4B, 12: b"CLRO"}):
        for env in (RELEASE_ENV, DEBUG_ENV):
            fl = booted(card, env=env, armed=True)
            assert fl.op(p) == ("err", -3) and fl.sb("WGATE") == 1, p      # the validator: nothing ran
    fl = booted(card, env=DEBUG_ENV)
    assert fl.op(CLEAR) == ("err", -68) and fl.sb("WGATE") == 0
    fl = booted(card, env=DEBUG_ENV, armed=True)
    assert fl.arm(False) == ("ok", {14: 0}) and fl.op(CLEAR) == ("err", -68)
    for mount in (1, 2):
        fl = booted(card, env=DEBUG_ENV, armed=True)
        fl.set_sb("MOUNT", mount)
        assert fl.op(CLEAR) == ("err", -3) and fl.sb("WGATE") == 0, mount
    fl = booted(store_card([1, 2]), env=DEBUG_ENV, armed=True)
    assert fl.sb("MOUNT") == 2 and fl.op(CLEAR) == ("err", -3) and fl.sb("WGATE") == 0
    cases = {"blank": {}, "ours, MOUNT 0": store_card([1, 2])}
    cases.update({name: card_with_file0(card, img) for name, img in not_old_file0_cases().items()})
    for name, c in cases.items():
        fl = booted(c, env=DEBUG_ENV)
        fl.set_sb("WGATE", 1)                                     # armed without the arm's rescan (no format, MOUNT 0)
        fl.wr(NS.REGION["VARS"][0] + NS.VARS["ARMT"], struct.pack("<I", fl.us))      # (and its time limit not over)
        assert fl.sb("MOUNT") == 0
        assert fl.op(CLEAR) == ("err", -3) and fl.sb("WGATE") == 0, name
        assert fl.write_calls == 0 and fl.card == c and fl.repairs == 0, name
    for name, img in old_file0_cases().items():                    # (and the accepted file 0 forms, through the op)
        fl = booted(card_with_file0(card, img), env=DEBUG_ENV, armed=True)
        assert fl.op(CLEAR) == ("ok", {11: 65}), name


# --- replies --------------------------------------------------------------------------------------------------------
def test_reply_maps():
    fl = booted(armed=True)
    k, info = fl.op({1: 0})
    keys = INFO_KEYS | ({36, 37} if fl.lite else set())        # NAM_STORE_LITE: the caps and the Lite feed's words
    assert k == "ok" and set(info) == keys, set(info) ^ keys
    assert info[1] == NS.STORE_FMT == 2 and info[2] == 128 and info[3] == NS.FLEN and info[4] == NS.PUT_MAX
    assert info[5] == 2 and info[6] == 128                  # a fresh format: every number free
    assert b"\x02\xcc\x80" in fl.replies[-1][3] and b"\x06\xcc\x80" in fl.replies[-1][3]   # n, free: uint8 128
    assert info[7] is None and info[10] == NS.LAYOUT and info[14] == 1 and info[15] == NS.VMAP
    d = payload(1)
    b = fl.op({1: 2, 2: 5, 5: 1, 6: len(d), 7: zlib.crc32(d), 8: b"x", 9: cid_of(1), 10: NS.LAYOUT, 14: NS.VMAP,
               11: -1})
    assert b == ("ok", {2: 5, 11: 1, 4: NS.PUT_MAX})       # idx -1: the lowest free number
    assert fl.op({1: 0})[1][7] == {2: 5, 3: 0, 6: len(d)}
    assert fl.op({1: 3, 2: 5, 3: 0, 4: d[:960]}) == ("ok", {3: 960})
    assert fl.op({1: 0x40}) == ("ok", {7: zlib.crc32(d[:960]), 3: 960, 6: len(d)})
    assert fl.op({1: 5, 2: 5}) == ("ok", {3: 0}) and fl.sb("WGATE") == 0     # the ABORT locks
    assert fl.arm() == ("ok", {14: 1})
    assert upload(fl, 1) == ("ok", {11: 1, 7: zlib.crc32(d)})
    lst = fl.op({1: 1, 2: 0, 3: 16})
    assert lst == ("ok", {2: [{11: 1, 5: 1, 8: b"n", 9: cid_of(1), 6: len(d), 7: zlib.crc32(d), 10: NS.LAYOUT,
                               16: 0}], 1: 1})
    assert fl.op({1: 7, 11: 1, 3: 100, 12: 960}) == ("ok", d[100:1060])
    assert fl.op({1: 7, 11: 1, 3: len(d) - 10, 12: 960}) == ("ok", d[-10:])
    assert fl.op({1: 9, 11: 1}) == ("ok", {11: 1})
    assert fl.op({1: 0x41, 13: 1}) == ("ok", {13: 1})
    assert fl.op({1: 0x49}) == ("ok", {13: 1}) and fl.sb("FLIP") == 1
    assert fl.op({1: 0x49, 13: 0}) == ("ok", {13: 0}) and fl.sb("FLIP") == 0
    assert fl.op({1: 0x4A, 13: 0}) == ("ok", {13: 0})
    assert fl.arm() == ("ok", {14: 1})                     # (the COMMIT locked it)
    assert fl.op({1: 0x44, 13: 0}) == ("ok", {13: 0})
    assert fl.op({1: 0x43, 11: 2, 13: 4}) == ("ok", {11: 2, 13: 4})
    assert fl.op({1: 0x42, 11: 3, 12: 1000}) == ("ok", {11: 3})
    assert fl.op({1: 6, 11: 1, 9: cid_of(1)}) == ("ok", {11: 1})
    assert fl.op({1: 0x48, 12: NS.ARM_MAGIC, 13: 0}) == ("ok", {14: 0})
    assert fl.op({1: 0})[1][5] == 1                         # locked: mounted read-only
    # INFO before any store: fmt nil, nothing mounted
    fl = booted()
    info = fl.op({1: 0})[1]
    assert info[1] is None and info[5] == 0 and info[6] == 0
    assert fl.op({1: 1, 2: 0, 3: 16}) == ("ok", {2: [], 1: 0})
    # LIST names are bin (invalid UTF-8 is safe) and stop at the first NUL
    fl = booted(armed=True)
    assert upload(fl, 3, name=b"\xff\xfe" + b"a" * 61)[0] == "ok"
    assert fl.op({1: 1})[1][2][0][8] == b"\xff\xfe" + b"a" * 61


def test_info_reports_state_words():
    fl = booted()
    names = ("SEL", "SELST", "STAGED", "FLIP", "CMODE", "AFB_STATE", "AFB_REASON", "CAP", "TEMPLATE_OK", "HAVE",
             "PUSH_US", "PUSHES", "PUSH_FAILS", "REPAIRS")
    for i, n in enumerate(names):
        fl.set_sb(n, 0x10000 * (i + 1) + 7)
    fl.set_sb("GEN", 0xFFFFFFF0)
    fl.set_sb("AFB_REASON", -5)
    fl.set_sb("IDLE_ST", 0x0603)
    info = fl.op({1: 0})[1]
    for i, n in enumerate(names):
        assert info[16 + i] == (-5 if n == "AFB_REASON" else 0x10000 * (i + 1) + 7), n
    assert info[34] == 0xFFFFFFF0 and info[35] == 0x0603


# --- error codes ----------------------------------------------------------------------------------------------------
def begin_p(seed=1, **over):
    """BEGIN's params for payload(seed); kN=value overrides key N (None drops it)."""
    d = payload(seed)
    p = {1: 2, 2: 9, 5: 1, 6: len(d), 7: zlib.crc32(d), 8: b"x", 9: cid_of(seed), 10: NS.LAYOUT, 14: NS.VMAP, 11: -1}
    p.update({int(k[1:]): v for k, v in over.items()})
    return {k: v for k, v in p.items() if v is not None}


def test_error_bad_params():
    fl = booted(armed=True)
    bad = [{1: 8}, {1: 0x3F}, {1: 0x4B}, {1: -1}, {2: 0}, {1: 2}, {1: 3, 2: 1, 3: 0}, {1: 3, 2: 1, 3: 0, 4: 5},
           {1: 3, 2: 1, 3: 0, 4: b""}, {1: 3, 2: 1, 3: 0, 4: bytes(961)}, {1: 1, 3: 0}, {1: 1, 3: 17},
           {1: 7, 11: 1, 3: 0, 12: 0}, {1: 7, 11: 1, 3: 0, 12: 961}, {1: 7, 11: 1, 3: 0}, {1: 6},
           {1: 6, 11: 1}, {1: 6, 11: 1, 9: bytes(15)}, {1: 6, 11: 1, 13: 2}, {1: 0x43, 11: 1, 13: 9},
           {1: 0x48, 12: NS.ARM_MAGIC + 1, 13: 1}, {1: 0x48, 13: 1}, {1: 0x48, 12: NS.ARM_MAGIC, 13: 2},
           {1: 0x41, 13: 2}, {1: 0x4A, 13: 3}, {1: 0x42, 11: 1, 12: NS.FLEN + 1}, {1: 9, 11: b"1"},
           {1: 0, 8: 5}, {1: 0, 9: 1}, {1: 0, 2: b"t"},
           begin_p(k8=b"x" * 64), begin_p(k9=bytes(17)), begin_p(k9=bytes(15)), begin_p(k9=None),
           begin_p(k11=-1, k13=1), begin_p(k13=2)]
    for p in bad:
        assert fl.op(p) == ("err", -3), p
    for raw in (b"", b"\x90", b"\x81\x01", b"\x81\x01\xcf" + bytes(8), b"\x81\x01\xca" + bytes(4), b"\x81\x01\xc0",
                b"\x81\x01\x90", b"\x81\xa1o\x00", b"\x82\x01\x00\x01\x00", b"\xdf\x00\x00\x00\x01\x01\x00",
                b"\x91\x01", b"\x81\x01\xcd\x00", b"\x81\x02\xc4\x05ab", b"\x81\xcc", b"\xde\x00",
                b"\x84\x01\x03\x02\x01\x03\x00\x04\xc4\x05ab",        # data declared longer than the message
                b"\x84\x01\x03\x02\x01\x03\x00\x04\xda\x00\x09abc", b"\x84\x01\x03\x02\x01\x03\x00\x04\xa3ab"):
        assert fl.raw_request(raw) == ("err", -3), raw
    assert fl.op({1: 0x4A, 13: 1, 20: 7, 99: b"x"}) == ("ok", {13: 1})     # keys 24 and up: ignored; 16 to 23 parsed, unused
    assert fl.op({1: 0x4A, 13: 1, 30: 7, 99: b"x"}) == ("ok", {13: 1})
    assert fl.arm() == ("ok", {14: 1})                     # (a -3 of the sync handler above locked the gate)
    assert fl.op({1: 6, 11: 1, 13: 1}) == ("err", -3)                     # flag 13 on a file that is not damaged
    assert {T.slot_of(x) for x, _, _ in fl.writes} <= {0}      # only arming's format of the blank range


def test_error_switches():
    for env, refused in (({"NAM_STORE_CMD": "1", "NAM_STORE_EMMC": "1"}, (0x09, 0x40, 0x41, 0x42, 0x43, 0x44, 0x49,
                                                                         0x4A)),
                         ({"NAM_STORE_CMD": "1", "NAM_STORE_EMMC": "1", "NAM_STORE_DEBUG": "1"}, (0x41, 0x49)),
                         ({"NAM_STORE_CMD": "1", "NAM_STORE_DEBUG": "1", "NAM_AFB": "1"}, (0x42, 0x43, 0x44))):
        fl = booted(env=env)
        full = {0x09: {11: 0}, 0x40: {}, 0x41: {13: 1}, 0x42: {11: 1, 12: 10}, 0x43: {11: 1, 13: 0}, 0x44: {13: 1},
                0x48: {12: NS.ARM_MAGIC, 13: 1}, 0x49: {}, 0x4A: {13: 1}}
        for op, p in full.items():
            r = fl.op({1: op, **p})
            assert (r == ("err", -3)) == (op in refused), (env, op, r)


# --- the two profiles (fn_profile): the release's ops and the debug twin's --------------------------------------------
# The Full store modules in each profile (fn_profile with NAM_FN_FULL_ONLY: the fallback image's; the profiles have NAM_STORE_LITE
# in both builds), and the lite release (the release profile in full). The lite store's tests: test_store_lite.
_STORE_SW = {"NAM_STORE_CMD": "1", "NAM_STORE_EMMC": "1", "NAM_AFB": "1"}
RELEASE_ENV = dict(_STORE_SW, **fn_profile.switches({fn_profile.FULL_ONLY_ENV: "1"}))
DEBUG_ENV = dict(_STORE_SW, **fn_profile.switches({fn_profile.fn_overlay.ENV: "x", fn_profile.FULL_ONLY_ENV: "1"}))
LITE_RELEASE_ENV = dict(_STORE_SW, **fn_profile.switches({}))
LITE_DEBUG_ENV = dict(_STORE_SW, **fn_profile.switches({fn_profile.fn_overlay.ENV: "x"}))
# a valid request of every op the debug twin answers (key 1 added below); a REPLACE-free BEGIN, a PUT / COMMIT / ABORT
# out of step (they answer a store code, never -3)
EVERY_OP = {0x00: {}, 0x01: {}, 0x02: None, 0x03: {2: 9, 3: 0, 4: b"x"}, 0x04: {2: 9}, 0x05: {}, 0x06: {11: 1, 9: bytes(16)},
            0x07: {11: 1, 3: 0, 12: 1}, 0x09: {11: 0}, 0x40: {}, 0x41: {13: 0}, 0x42: {11: 1, 12: 10},
            0x43: {11: 1, 13: 0}, 0x44: {13: 0}, 0x48: {12: NS.ARM_MAGIC, 13: 1}, 0x49: {13: 0}, 0x4A: {13: 0},
            0x4B: {12: NS.CLEAR_MAGIC}}
DEBUG_OPS = (0x09, 0x40, 0x41, 0x42, 0x43, 0x44, 0x49, 0x4A, 0x4B)  # every op but these and 0x48 is not a debug op


def every_op(fl, ops=None):
    """{op: its reply} for EVERY_OP (or ops) on fl, each from the same state (armed, nothing staged: one arm covers one
    op)."""
    out = {}
    for op, p in (EVERY_OP if ops is None else ops).items():
        fl.arm()
        out[op] = fl.op(begin_p() if p is None else {1: op, **p})
        fl.op({1: 5})                                       # (ABORT: no session left for the next op)
    return out


def test_release_ops():
    """The release profile (nc_feat FEAT_EMMC | FEAT_AFB = 5): ARM_WRITES (0x48) arms and locks with the "WRIT" magic
    and refuses a missing or wrong magic and a missing or wrong key 13 (2, -1, 0xFFFFFFFF) with -3; every debug op 0x40..0x44, 0x49, 0x4A, 0x4B and SELECT (9) answers -3; every
    other op answers as in the debug twin. (CLEAR_OLD on an FN6c store: test_clear_old_refusals.)"""
    assert NS.features(RELEASE_ENV) == NS.FEAT_EMMC | NS.FEAT_AFB == 5
    fl = booted(env=RELEASE_ENV)
    assert fl.op({1: 0x48, 12: 0x57524954, 13: 1}) == ("ok", {14: 1}) and fl.replies[-1][3] == bytes.fromhex("810e01")
    assert fl.op({1: 0})[1][14] == 1
    assert fl.op({1: 0x48, 12: 0x57524954, 13: 0}) == ("ok", {14: 0}) and fl.replies[-1][3] == bytes.fromhex("810e00")
    assert fl.op({1: 0})[1][14] == 0
    for p in ({1: 0x48, 13: 1}, {1: 0x48, 12: 0x57524954 + 1, 13: 1}, {1: 0x48, 12: 0x54495257, 13: 1}, {1: 0x48, 13: 0},
              {1: 0x48, 12: 0x57524954 ^ 0x100, 13: 0}, {1: 0x48, 12: 0x57524954},
              {1: 0x48, 12: 0x57524954, 13: 2}, {1: 0x48, 12: 0x57524954, 13: -1},
              {1: 0x48, 12: 0x57524954, 13: 0xFFFFFFFF}):
        assert fl.op(p) == ("err", -3), p
    assert fl.op({1: 0})[1][14] == 0
    assert fl.arm() == ("ok", {14: 1})                     # arm, write, lock: what Unbound sends for one Send
    assert upload(fl, 1)[0] == "ok" and fl.op({1: 0x48, 12: NS.ARM_MAGIC, 13: 0}) == ("ok", {14: 0})
    assert [e[11] for e in fl.op({1: 1})[1][2]] == [1] and fl.op({1: 9, 11: 1}) == ("err", -3)
    got = every_op(booted(env=RELEASE_ENV, armed=True))
    for op in DEBUG_OPS:
        assert got[op] == ("err", -3), (hex(op), got[op])
    ref = every_op(booted(env=DEBUG_ENV, armed=True))
    for op in set(EVERY_OP) - set(DEBUG_OPS):
        assert got[op] == ref[op] and got[op] != ("err", -3), (hex(op), got[op], ref[op])


def test_debug_ops():
    """The debug twin (nc_feat 7): every op answers as FN6c's (none refused by its switch), 0x48 and SELECT included.
    CLEAR_OLD's -3 here is its own check (the arm formatted the blank card: a store of ours is mounted), not the switch:
    the validator passed it (one reply, from the sync handler, which relocked the gate)."""
    assert NS.features(DEBUG_ENV) == NS.FEAT_EMMC | NS.FEAT_DEBUG | NS.FEAT_AFB == 7
    fl = booted(env=DEBUG_ENV, armed=True)
    got = every_op(fl)
    assert got.pop(0x4B) == ("err", -3)
    assert all(r != ("err", -3) for r in got.values()), {hex(k): v for k, v in got.items() if v == ("err", -3)}
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 0x4B, 12: NS.CLEAR_MAGIC}) == ("err", -3) and fl.sb("WGATE") == 0
    assert fl.op({1: 9, 11: 1}) == ("ok", {11: 1}) and fl.sb("SEL") == 1
    assert fl.op({1: 0x48, 12: NS.ARM_MAGIC, 13: 0}) == ("ok", {14: 0})


LITE_OPS = {**EVERY_OP, 0x4C: {11: 9, 15: 3, 3: 0}}      # + the lite store's POOL (a push of the staging: none)


def test_lite_release_ops():
    """The lite release (the release profile in full, fn_profile.RELEASE: the lite store modules, nc_feat
    FEAT_EMMC | FEAT_AFB = 5): every debug op test_release_ops names and the Lite pool push (0x4C POOL, a debug op:
    FEAT_DEBUG | FEAT_AFB) answers -3; INFO carries the lite keys 36 (the capacity words and highest entry ends, read
    lock-free) and 37 (the feed's words; LREQ / LRES 0: no POOL request can reach a release); every other op answers as in
    the lite debug twin (where 0x4C answers, here -62: nothing staged)."""
    assert NS.switches(LITE_RELEASE_ENV)["lite"] and not NS.switches(LITE_RELEASE_ENV)["debug"]
    assert NS.features(LITE_RELEASE_ENV) == NS.FEAT_EMMC | NS.FEAT_AFB == 5
    assert NS.features(LITE_DEBUG_ENV) == 7 and NS.switches(LITE_DEBUG_ENV)["lite"]
    got = every_op(booted(env=LITE_RELEASE_ENV, armed=True), LITE_OPS)
    for op in DEBUG_OPS + (0x4C,):
        assert got[op] == ("err", -3), (hex(op), got[op])
    ref = every_op(booted(env=LITE_DEBUG_ENV, armed=True), LITE_OPS)
    assert ref[0x4C] == ("err", -62), ref[0x4C]
    for op in set(LITE_OPS) - set(DEBUG_OPS) - {0x4C}:
        assert got[op] == ref[op] and got[op] != ("err", -3), (hex(op), got[op], ref[op])
    fl = booted(env=LITE_RELEASE_ENV)
    info = fl.op({1: 0})[1]
    assert len(info[36]) == 4 and len(info[37]) == 6 and info[37][4:] == [0, 0], (info.get(36), info.get(37))
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 0x4C, 11: 1, 15: 1, 3: 2}) == ("err", -3)   # (cap only: -3 too)
    assert fl.sb("LREQ") == 0


def test_error_busy_and_index():
    fl = Floor()
    assert fl.op({1: 0}) == ("err", -32)                    # nc_init not run: the state block is not ours
    fl = booted(armed=True)
    fl.us = 1000
    assert fl.op(begin_p()) == ("err", -32)
    fl.us = NS.UPTIME_US + 1
    assert upload(fl, 1, commit=False)[0] == "ok"
    fl2 = booted()
    fl2.us = 3
    assert fl2.arm() == ("ok", {14: 1})
    assert fl2.op({1: 4, 2: 77}) == ("err", -62)            # COMMIT's uptime check: no session can pass BEGIN early
    assert fl2.op(begin_p()) == ("err", -32) and fl2.op({1: 0})[1][8] == 0
    for p in ({1: 7, 11: 0, 3: 0, 12: 1}, {1: 7, 11: 129, 3: 0, 12: 1}, {1: 6, 11: 0, 9: bytes(16)},
              {1: 9, 11: 129}, {1: 9, 11: 0x100}, {1: 9, 11: -1}, begin_p(k11=0), begin_p(k11=129),
              begin_p(k11=0xFF), {1: 0x43, 11: 129, 13: 0}, {1: 0x42, 11: 0, 12: 1}):
        assert fl.arm() == ("ok", {14: 1})                  # armed (one arm per op: an error locks the gate)
        assert fl.op(p) == ("err", -46), p
    assert fl.arm() == ("ok", {14: 1}) and upload(fl, 2)[0] == "ok"
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 1, 9: bytes(16)}) == ("err", -46)   # not the capture there
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 13, 9: cid_of(2)}) == ("err", -46)  # empty
    assert fl.op({1: 7, 11: 13, 3: 0, 12: 1}) == ("err", -46)


def test_error_store_codes():
    # -60: armed but the range is not a store; READ when nothing mounted
    fl = booted({NS.BASE_SEC + 3 * NS.SPF: b"\x01" * 512}, armed=True)
    assert upload(fl, 1) == ("err", -60) and fl.writes == []
    assert fl.op({1: 7, 11: 1, 3: 0, 12: 1}) == ("err", -60)
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 1, 9: bytes(16)}) == ("err", -60)   # (armed again: one arm per write)
    # -62: out of step
    fl = booted(armed=True)
    assert fl.op({1: 3, 2: 1, 3: 0, 4: b"x"}) == ("err", -62)            # no session
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 4, 2: 1}) == ("err", -62)
    assert fl.op(begin_p()) [0] == "ok"
    d = payload(1)
    assert fl.op({1: 3, 2: 10, 3: 0, 4: d[:960]}) == ("err", -62)       # wrong token
    assert fl.op({1: 3, 2: 9, 3: 960, 4: d[:960]}) == ("err", -62)      # ahead
    assert fl.op({1: 3, 2: 9, 3: 0, 4: d[:960]}) == ("ok", {3: 960})
    assert fl.op({1: 3, 2: 9, 3: 0, 4: d[:959]}) == ("err", -62)        # resend of another length
    assert fl.op({1: 3, 2: 9, 3: 1, 4: d[1:961]}) == ("err", -62)
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 4, 2: 9}) == ("err", -62)    # not all received
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 4, 2: 8}) == ("err", -62)
    off = 960
    while off < len(d) - 100:
        assert fl.op({1: 3, 2: 9, 3: off, 4: d[off:off + 960]})[0] == "ok"
        off += 960
    assert fl.op({1: 3, 2: 9, 3: off, 4: d[off:] + b"xx"}) == ("err", -62)   # past the total
    # -63: the data's CRC is not the declared one
    fl = booted(armed=True)
    assert fl.op(begin_p(k7=123))[0] == "ok"
    for off in range(0, len(d), 960):
        fl.op({1: 3, 2: 9, 3: off, 4: d[off:off + 960]})
    assert fl.sb("STAGED") == 0
    n = len(fl.writes)                                      # arming formatted the blank range
    assert fl.op({1: 4, 2: 9}) == ("err", -63) and len(fl.writes) == n
    # -64: refused content
    fl = booted(armed=True)
    for p in (begin_p(k5=2), begin_p(k6=100), begin_p(k10=1), begin_p(k14=1)):
        assert fl.op(p) == ("err", -64), p
    bad = payload(1, bad_float=True)
    fl.op(begin_p(k7=zlib.crc32(bad)))
    for off in range(0, len(bad), 960):
        fl.op({1: 3, 2: 9, 3: off, 4: bad[off:off + 960]})
    n = len(fl.writes)
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 4, 2: 9}) == ("err", -64) and len(fl.writes) == n
    card, _, _ = T.cell_card("G", "V")
    fl = booted(card)
    assert fl.op({1: 7, 11: 3, 3: 0, 12: 1}) == ("err", -64)
    # -65: the card refuses the write; -66: what was written does not read back
    fl = booted(armed=True)
    fl.write_fail = True
    assert upload(fl, 1) == ("err", -65)
    fl.write_fail = False
    fl = booted(armed=True)
    fl.corrupt_write = (NS.BASE_SEC + NS.SPF + 0x90, 3)
    assert upload(fl, 1) == ("err", -66)
    assert fl.op({1: 1}) == ("ok", {2: [], 1: 0})
    fl.corrupt_write = None
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 4, 2: 77}) == ("ok", {11: 1, 7: zlib.crc32(payload(1))})   # the staging is still there
    # -67: occupied, a duplicate cid at BEGIN and at COMMIT
    assert upload(fl, 2, idx=1) == ("err", -67)
    assert upload(fl, 1, idx=2) == ("err", -67)
    assert upload(fl, 3, idx=2, commit=False)[0] == "ok"
    fl.wr(NS.REGION["META"][0] + 0x20, cid_of(1))            # the same id as number 1: caught again at COMMIT
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 4, 2: 77}) == ("err", -67)
    assert fl.repairs == 0


def test_error_locked():
    fl = booted(store_card([1, 2]))
    d = payload(5)
    assert fl.op(begin_p(5, k11=2)) == ("err", -67)          # occupied (read-only mount)
    assert fl.op(begin_p(1, k11=3)) == ("err", -67)          # that capture is stored at 1
    assert fl.op(begin_p(5, k11=3))[0] == "ok"               # RAM only: allowed while locked
    assert fl.op({1: 4, 2: 9}) == ("err", -68)              # locked comes before every other check
    assert fl.op({1: 4, 2: 12345}) == ("err", -68)
    for off in range(0, len(d), 960):
        fl.op({1: 3, 2: 9, 3: off, 4: d[off:off + 960]})
    assert fl.sb("STAGED") == len(d)
    assert fl.op({1: 4, 2: 9}) == ("err", -68)
    for p in ({1: 6, 11: 1, 9: cid_of(1)}, {1: 6, 11: 23, 13: 1}, {1: 0x42, 11: 13, 12: 10},
              {1: 0x43, 11: 1, 13: 8}, {1: 0x43, 11: 1, 13: 0}, {1: 0x44, 13: 1}):
        assert fl.op(p) == ("err", -68), p
    assert fl.op({1: 0x43, 11: 1, 13: 9}) == ("err", -3)    # the validator's bound comes first
    fl.set_sb("WGATE", 2)
    assert fl.op({1: 0})[1][14] == 2
    assert fl.op({1: 4, 2: 9}) == ("err", -68) and fl.op({1: 0})[1][14] == 0     # the error locks: a junk gate is 0 again
    assert fl.writes == [] and fl.repairs == 0


def test_failed_writes_release_the_writer():
    """-65 many times on one Floor (every write failing, and only the close's record write failing): the writer slot
    and stream are released each time (rJFS has 5 writer slots), so clean uploads then succeed, also at the number
    whose close failed, and nothing outside that slot changed."""
    fl = booted(store_card([1]), armed=True)
    slot = NS.BASE_SEC + 2 * NS.SPF
    before = T.snapshot(fl.card)
    for i in range(6):          # six files (rJFS keys its 5 writer slots by file), nothing else in between
        first = NS.BASE_SEC + (2 + i) * NS.SPF
        fl.write_fail = lambda sec, cnt, first=first: (fl.sess("C_PHASE") == 1 and fl.sess("C_DONE") == NS.PLEN
                                                         and sec <= first < sec + cnt)     # the close only
        assert fl.arm() == ("ok", {14: 1})                  # one arm per write
        assert upload(fl, 10 + i, idx=2 + i) == ("err", -65), i
        assert fl.rd(NS.REGION["HANDLE"][0] + 0x42, 1) == b"\0", "a writer handle was left open"
        fl.write_fail = False
        assert fl.op({1: 5, 2: 77}) == ("ok", {3: 0})
    assert {T.slot_of(x) for x in T.changed(before, fl.card)} <= set(range(2, 8))
    assert fl.arm() == ("ok", {14: 1})
    assert upload(fl, 30, idx=2) == ("ok", {11: 2, 7: zlib.crc32(payload(30))}), "the number whose close failed"
    for i in range(6):
        fl.write_fail = True
        assert fl.arm() == ("ok", {14: 1})
        assert upload(fl, 40 + i, idx=3) == ("err", -65), i
        fl.write_fail = False
        fl.op({1: 5, 2: 77})
    for s_ in (31, 32, 33, 34, 35, 36):
        assert fl.arm() == ("ok", {14: 1}) and upload(fl, s_)[0] == "ok", s_
    assert fl.read_capture(2) == (NS.PLEN, payload(30)) and fl.repairs == 0


def test_commit_time():
    """A sync COMMIT (48,556 bytes) in the emulator: wall time and card calls (the 3.5 s budget; C2 measures
    the unit)."""
    fl = booted(armed=True)
    assert upload(fl, 1, commit=False)[0] == "ok"
    w0, r0 = fl.write_calls, fl.reads
    t0 = time.time()
    assert fl.op({1: 4, 2: 77})[0] == "ok"
    dt = time.time() - t0
    print(f"    COMMIT: {dt:.3f} s emulated, {fl.write_calls - w0} write calls, {fl.reads - r0} read calls")
    assert dt < 3.5


def test_abort_token():
    fl = booted()
    assert fl.op({1: 5, 2: 1}) == ("ok", {3: 0}) and fl.op({1: 5}) == ("ok", {3: 0})     # no session
    assert fl.op(begin_p())[0] == "ok"
    assert fl.op({1: 5, 2: 10}) == ("err", -62)             # not the session's token: nothing dropped
    assert fl.op({1: 0})[1][7] == {2: 9, 3: 0, 6: NS.PLEN}
    assert fl.op({1: 5, 2: 9}) == ("ok", {3: 0}) and fl.op({1: 0})[1][7] is None
    assert fl.op(begin_p())[0] == "ok"
    assert fl.op({1: 5}) == ("ok", {3: 0}) and fl.op({1: 0})[1][7] is None    # no token: any session


def test_begin_needs_fix_number():
    """A number left needs-fix (an interrupted write while armed) answers -62 at BEGIN, not -67; REPLACE clears it.
    (An arm's rescan fixes every needs-fix file, so each case is crafted inside the arm that checks it.)"""
    fl = booted(store_card([1]), armed=True)
    for idx, cell in ((2, 2), (3, 7), (4, 6)):                               # V/G, G/Z, G/V (cell = 3 A + B)
        assert fl.op({1: 0x43, 11: idx, 13: cell}) == ("ok", {11: idx, 13: cell})
        assert fl.core("CLASSIFY", idx - (NS.LO - 1), 0) == NS.ST_FIX
    assert fl.op({1: 0x43, 11: 5, 13: 8}) == ("ok", {11: 5, 13: 8})          # G/G: damaged, not needs-fix
    for idx in (2, 3, 4):
        assert fl.op(begin_p(5, k11=idx)) == ("err", -62), idx               # (RAM only: the error locks the gate)
    assert fl.op(begin_p(5, k11=5)) == ("err", -67)
    assert fl.op(begin_p(5, k11=1)) == ("err", -67)                           # occupied stays -67
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 0x43, 11: 3, 13: 7}) == ("ok", {11: 3, 13: 7}) and fl.core("CLASSIFY", 3, 0) == NS.ST_FIX
    assert upload(fl, 5, idx=3, replace=True) == ("ok", {11: 3, 7: zlib.crc32(payload(5))})
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 0x43, 11: 2, 13: 2}) == ("ok", {11: 2, 13: 2})
    fl.arm(False)
    assert fl.op(begin_p(6, k11=2)) == ("err", -62)                           # also read-only (locked)
    assert fl.arm() == ("ok", {14: 1})                                       # the re-arm fixes it
    assert fl.core("CLASSIFY", 2, 0) != NS.ST_FIX
    assert fl.op(begin_p(6, k11=2))[0] == "ok"


# --- REPLACE checks the occupant's id (-67) -------------------------------------------------------------------------
OCC_KINDS = {"ok": NS.ST_OK, "foreign": NS.ST_FOREIGN, "resend": NS.ST_RESEND, "damaged": NS.ST_DAMAGED,
             "fix_VG": NS.ST_FIX, "fix_GV": NS.ST_FIX, "fix_GZ": NS.ST_FIX}
OCC_FREE = ("damaged", "fix_VG", "fix_GV", "fix_GZ")        # replaceable whatever id they hold (a damaged file has none)


def occ_img(f, kind, seed, cid=None):
    """The slot image of number f holding capture `seed` in the given state: a healthy file; a file whose header is not
    ours (the id bytes stay); one made for another layout; both records bad (damaged); a record pair the stock repair
    would fix (V/G, G/V with the file in copy 1, G/Z); or nothing. cid: the id its header holds (default the seed's)."""
    d = payload(seed)
    h = bytearray(header(f, d, cid or cid_of(seed), f"capture {seed}".encode(), layout=NS.LAYOUT ^ (kind == "resend")))
    if kind == "foreign":
        h[0] ^= 1
    body = bytes(h) + d
    n = len(body)
    return {"ok": (rec("V", n, 1), rec("Z"), body, b""), "foreign": (rec("V", n, 1), rec("Z"), body, b""),
            "resend": (rec("V", n, 1), rec("Z"), body, b""), "damaged": (rec("G"), rec("G"), body, b""),
            "fix_VG": (rec("V", n, 1), rec("G"), body, b""), "fix_GV": (rec("G"), rec("V", n, 1), b"", body),
            "fix_GZ": (rec("G"), rec("Z"), body, b""), "empty": (bytes(12), bytes(12), b"", b"")}[kind]


def occ_card(f, kind, seed):
    card = store_card()
    put_slot(card, f, slot_img(*occ_img(f, kind, seed)))
    return card


def file_sectors(fl, f):
    base = NS.BASE_SEC + f * NS.SPF
    return [fl.card.get(base + k) for k in range(NS.SPF)]


def stage_upload(fl, seed, idx, replace=True, token=9):
    """BEGIN (REPLACE) and every PUT of payload(seed) at number idx; BEGIN's reply."""
    r = fl.op(begin_p(seed, k2=token, k11=idx, **({"k13": 1} if replace else {})))
    d = payload(seed)
    for off in range(0, len(d) * (r[0] == "ok"), 960):
        assert fl.op({1: 3, 2: token, 3: off, 4: d[off:off + 960]})[0] == "ok"
    return r


def test_replace_other_cid_refused():
    """REPLACE onto a number that holds another capture is -67, at BEGIN and at COMMIT (the number may have changed
    since the client's LIST): nothing staged, nothing written, the other capture's bytes untouched, the gate relocked."""
    for armed in (False, True):                                             # BEGIN is RAM only: both gate states
        fl = booted(store_card([5]), armed=armed)
        w, was = len(fl.writes), file_sectors(fl, 5)
        assert fl.op(begin_p(9, k11=5, k13=1)) == ("err", -67)
        assert fl.sess("S_ACTIVE") == 0 and fl.sb("STAGED") == 0 and fl.op({1: 0})[1][7] is None
        assert fl.sb("WGATE") == 0 and len(fl.writes) == w and file_sectors(fl, 5) == was
        assert fl.op(begin_p(5, k11=5, k13=1))[0] == "ok"                    # its own capture: allowed
        assert fl.op(begin_p(9, k11=5)) == ("err", -67)                      # no REPLACE: -67 as before
    # the LIST / COMMIT window: BEGIN with the occupant's id, then another capture takes the number
    fl = booted(store_card([5]), armed=True)
    assert stage_upload(fl, 5, 5)[0] == "ok"
    put_slot(fl.card, 5, slot_img(*occ_img(5, "ok", 7)))
    w, was = len(fl.writes), file_sectors(fl, 5)
    assert fl.op({1: 4, 2: 9, 13: 1}) == ("err", -67)
    assert fl.sb("WGATE") == 0 and len(fl.writes) == w and file_sectors(fl, 5) == was    # B untouched, gate relocked
    assert fl.read_capture(5)[1] == payload(7) and fl.repairs == 0
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 4, 2: 9, 13: 1}) == ("err", -67)    # the staging stays; still refused
    # ids that differ from BEGIN's in one byte only (the first, the last) are other captures
    mine = cid_of(9)
    for bad in (bytes([mine[0] ^ 1]) + mine[1:], mine[:15] + bytes([mine[15] ^ 0x80])):
        fl = booted(occ_card(5, "ok", 9), armed=True)
        assert stage_upload(fl, 9, 5)[0] == "ok"
        put_slot(fl.card, 5, slot_img(*occ_img(5, "ok", 9, cid=bad)))
        was = file_sectors(fl, 5)
        assert fl.op({1: 4, 2: 9, 13: 1}) == ("err", -67) and file_sectors(fl, 5) == was
        fl = booted(occ_card(5, "ok", 9))
        put_slot(fl.card, 5, slot_img(*occ_img(5, "ok", 9, cid=bad)))
        assert fl.op(begin_p(9, k11=5, k13=1)) == ("err", -67)
    # a REPLACE only at COMMIT does not count (BEGIN's flag rules): the number is another capture's, so BEGIN -67 first
    fl = booted(store_card([5]), armed=True)
    assert stage_upload(fl, 9, 6, replace=False)[0] == "ok"
    put_slot(fl.card, 6, slot_img(*occ_img(6, "ok", 7)))
    assert fl.op({1: 4, 2: 9, 13: 1}) == ("err", -67) and fl.read_capture(6)[1] == payload(7)


class FailNth:
    """fl.read_fail that fails the n-th card read from its creation on (1-based)."""

    def __init__(self, n):
        self.n, self.count = n, 0

    def __bool__(self):
        self.count += 1
        return self.count == self.n


def test_replace_card_read_error():
    """A card read that fails anywhere in a REPLACE's COMMIT (the id search, the occupant's classify, the start) never
    writes over the occupant: an error answer, the file's sectors unchanged, the gate relocked."""
    outcomes = set()
    for n in range(1, 9):
        fl = booted(occ_card(5, "ok", 9), armed=True)
        assert stage_upload(fl, 9, 5)[0] == "ok"
        put_slot(fl.card, 5, slot_img(*occ_img(5, "ok", 7)))            # the number now holds another capture
        was, w = file_sectors(fl, 5), len(fl.writes)
        fl.read_fail = FailNth(n)
        r = fl.op({1: 4, 2: 9, 13: 1})
        fl.read_fail = False
        outcomes.add(r)
        assert r[0] == "err" and file_sectors(fl, 5) == was and len(fl.writes) == w and fl.sb("WGATE") == 0, (n, r)
    assert ("err", -67) in outcomes or ("err", -65) in outcomes, outcomes


def test_replace_occupant_states():
    """Which occupants a REPLACE may take: its own capture (healthy, foreign header, made for another layout), a damaged
    or needs-fix file whatever id it holds, and an empty number. Another capture's number in any healthy state is -67.
    At BEGIN (locked: the repair has not run) and at COMMIT (the number turns into that state after BEGIN, armed: a
    needs-fix file is judged by its state before the fix)."""
    new = 9
    for kind, state in list(OCC_KINDS.items()) + [("empty", NS.ST_EMPTY)]:
        for own in (True, False):
            seed = new if own else 7
            want_ok = own or kind in OCC_FREE or kind == "empty"
            fl = booted(occ_card(5, kind, seed))
            assert fl.core("CLASSIFY", 5, 1) == state, kind
            r = fl.op(begin_p(new, k11=5, k13=1))
            assert r[0] == ("ok" if want_ok else "err") and (want_ok or r[1] == -67), (kind, own, r)
            assert fl.sess("S_ACTIVE") == want_ok and fl.read_capture(5)[1] in (None, payload(seed)) and fl.writes == []
            # COMMIT: BEGIN found its own capture there; then the number holds this occupant
            fl = booted(occ_card(5, "ok", new), armed=True)
            assert stage_upload(fl, new, 5)[0] == "ok"
            put_slot(fl.card, 5, slot_img(*occ_img(5, kind, seed)))
            assert fl.core("CLASSIFY", 5, 1) == state, kind
            was = file_sectors(fl, 5)
            r = fl.op({1: 4, 2: 9, 13: 1})
            assert fl.sb("WGATE") == 0, (kind, own)
            if want_ok:
                assert r == ("ok", {11: 5, 7: zlib.crc32(payload(new))}), (kind, own, r)
                assert fl.read_capture(5)[1] == payload(new) and fl.core("CLASSIFY", 5, 1) == NS.ST_OK
            else:
                assert r == ("err", -67) and file_sectors(fl, 5) == was and (state != NS.ST_OK or fl.read_capture(5)[1] == payload(seed)), (kind, own, r)
    # an empty number is written by a REPLACE; the other captures stay
    fl = booted(store_card([1]), armed=True)
    assert upload(fl, 9, idx=4, replace=True) == ("ok", {11: 4, 7: zlib.crc32(payload(9))})
    assert fl.read_capture(4)[1] == payload(9) and fl.read_capture(1)[1] == payload(1)


def test_client_replace_checks_the_occupant():
    """The 5b client's REPLACE scenarios (ReplaceChecksTheOccupantTests) against the firmware: a REPLACE onto another
    capture or an empty number is 'stale' before any BEGIN (the client's LIST check, after the arm's rescan); its own
    capture, a damaged file and the client's own needs-fix file are replaced; a needs-fix file of another capture is
    repaired by the arm first and so is stale too (the 5b fake keeps it needs-fix): the firmware's occ_cmp lets a REPLACE
    take a needs-fix file whatever its id, but the client's arm rescan repairs the file before the client's LIST check,
    so the client never gets that far. The firmware's own -67 backs the check up (test_replace_other_cid_refused)."""
    fcs, _ = client_mods()
    d, m = meta(9)
    for kind, own, ok in (("ok", False, False), ("foreign", False, False), ("resend", False, False),
                          ("ok", True, True), ("resend", True, True), ("foreign", True, True), ("damaged", False, True),
                          ("damaged", True, True), ("fix_VG", True, True), ("fix_GV", True, True),
                          ("fix_VG", False, False), ("fix_GV", False, False), ("empty", False, False)):
        fl = booted(occ_card(7, kind, 9 if own else 5))
        was = file_sectors(fl, 7)
        c = client(fl)
        r = c.upload(d, m, replace_idx=7)
        ops = [p[1] for p in c.transport.sent]
        if ok:
            assert (r.ok, r.idx) == (True, 7), (kind, own, r)
            assert fl.read_capture(7)[1] == d and ops.count(OP["BEGIN"]) == 1, (kind, own)
            assert c.transport.gate == [1, 0] and c.transport.pre_lock == [0]            # one arm; the firmware relocked
        else:
            assert (r.ok, r.status, r.message, r.keep_queued) == (False, "stale", fcs.STALE_MESSAGE, True), (kind, own, r)
            assert not {OP["BEGIN"], OP["PUT"], OP["COMMIT"]} & set(ops), (kind, own, ops)
            assert c.transport.gate == [1, 0] and c.transport.pre_lock == [1]            # armed for the check, locked again
            if kind != "fix_VG" and kind != "fix_GV":
                assert file_sectors(fl, 7) == was and fl.repairs == 0, (kind, own)
            assert fl.sb("WGATE") == 0 and not c.locked


# --- the editor's store contract: the damaged delete, -68 -------------------------------------------------------------
def test_damaged_delete_by_number():
    """A damaged (G/G) file is listed with its number (state 1, an id of 16 zero bytes), and only a DELETE by number
    with flag 13 = 1 clears it: locked -68, armed it empties the number and the gate relocks; the flag on a healthy file
    and no flag on a damaged one are -3 (a damaged file has no id to give), another capture's id is -46."""
    card = occ_card(37, "damaged", 5)
    put_slot(card, 3, slot_img(*occ_img(3, "ok", 3)))
    fl = booted(card)
    lst = fl.op({1: 1})
    assert lst[0] == "ok" and lst[1][1] == 2
    (ent,) = [e for e in lst[1][2] if e[11] == 37]
    assert (ent[11], ent[16], ent[9]) == (37, 1, bytes(16)), ent
    was = file_sectors(fl, 37)
    assert fl.op({1: 6, 11: 37, 13: 1}) == ("err", -68) and file_sectors(fl, 37) == was and fl.writes == []
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 3, 13: 1}) == ("err", -3) and fl.sb("WGATE") == 0           # the flag on a healthy file
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 37, 9: bytes(16)}) == ("err", -3) and file_sectors(fl, 37) == was    # no flag, a damaged file
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 37, 9: cid_of(5)}) == ("err", -3) and file_sectors(fl, 37) == was    # (damaged: -3 first)
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 3, 9: cid_of(5)}) == ("err", -46) and file_sectors(fl, 3) == file_sectors(booted(card), 3)
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 37, 13: 1}) == ("ok", {11: 37})
    assert fl.sb("WGATE") == 0 and fl.core("CLASSIFY", 37, 0) == NS.ST_EMPTY
    assert [e[11] for e in fl.op({1: 1})[1][2]] == [3] and fl.read_capture(3)[1] == payload(3)
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 37, 13: 1}) == ("err", -3)    # now empty: nothing damaged there


def test_client_removes_a_damaged_file():
    """The 5b client's RemoveOfADamagedFileTests against the firmware: a foreign or needs-fix file goes by its id (no
    flag), a damaged file with no id by its number with the flag, a number that now holds another capture is left alone
    (absent, no DELETE sent), and the firmware refuses what the 5b fake refuses."""
    fcs, _ = client_mods()
    P_DEL = lambda c: [p for p in c.transport.sent if p[1] == 6]       # noqa: E731
    for kind in ("foreign", "fix_VG", "fix_GV"):
        fl = booted(occ_card(9, kind, 4))
        c = client(fl)
        r = c.delete(cid_of(4))
        assert (r.ok, r.status) == (True, "ok"), (kind, r)
        assert fl.core("CLASSIFY", 9, 0) == NS.ST_EMPTY, kind
        (p,) = P_DEL(c)
        assert (p[11], p[9], 13 in p) == (9, cid_of(4), False), p
        assert c.transport.gate == [1, 0] and c.transport.pre_lock == [0]
    fl = booted(occ_card(9, "damaged", 4))
    c = client(fl)
    r = c.delete(None, 9)                                              # no id: the catalog only knows the number
    assert (r.ok, r.status) == (True, "ok") and fl.core("CLASSIFY", 9, 0) == NS.ST_EMPTY
    (p,) = P_DEL(c)
    assert (p[11], p[13], 9 in p) == (9, 1, False), p
    fl = booted(occ_card(9, "ok", 7))                                  # the catalog's damaged number now holds another capture
    c = client(fl)
    was = file_sectors(fl, 9)
    r = c.delete(None, 9)
    assert (r.ok, r.status) == (True, "absent") and P_DEL(c) == [] and file_sectors(fl, 9) == was
    # the 5b fake's three refusals, from the firmware itself (one arm each: every error relocks)
    card = occ_card(10, "damaged", 4)
    put_slot(card, 9, slot_img(*occ_img(9, "ok", 7)))
    fl = booted(card)
    for p, code in (({11: 9, 13: 1}, -3), ({11: 10, 9: bytes(16)}, -3), ({11: 9, 9: cid_of(4)}, -46)):
        assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, **p}) == ("err", code), (p, code)
        assert fl.sb("WGATE") == 0


def test_locked_answers_68():
    """Every gated op answers exactly -68 (one REPLY_ERR, with -68) while the gate is locked, and writes nothing:
    COMMIT and DELETE in both profiles, TORN, CRAFT and SLOW_COMMIT on the debug twin (release answers them -3).
    Each request is one that would otherwise be accepted: a complete staged capture, a stored capture's own id.
    CLEAR_OLD likewise on the twin's FN6c store (release -3)."""
    gated = {4: {2: 9}, 6: {11: 1, 9: cid_of(1)}, 0x42: {11: 1, 12: 10}, 0x43: {11: 2, 13: 8}, 0x44: {13: 1}}
    for env in (RELEASE_ENV, DEBUG_ENV):
        for op, p in gated.items():
            fl = booted(store_card([1, 2]), armed=True, env=env)
            assert stage_upload(fl, 9, 5, replace=False)[0] == "ok"
            fl.arm(False)
            n, w = len(fl.replies), len(fl.writes)
            r = fl.op({1: op, **p})
            if env is RELEASE_ENV and op >= 0x40:
                assert r == ("err", -3), (hex(op), r)
                continue
            assert r == ("err", -68), (env is DEBUG_ENV, hex(op), r)
            assert len(fl.replies) == n + 1 and fl.replies[-1][0] == "err" and fl.replies[-1][2] == -68
            assert len(fl.writes) == w and fl.sb("WGATE") == 0 and fl.repairs == 0
            assert fl.read_capture(1)[1] == payload(1) and fl.read_capture(2)[1] == payload(2)
            assert fl.op({1: 0})[1][7] is not None                   # the staging is still there: only the gate refused
            assert fl.arm() == ("ok", {14: 1})                       # and the next arm lets the same request through
            if op == 4:
                assert fl.op({1: 4, 2: 9}) == ("ok", {11: 5, 7: zlib.crc32(payload(9))})
        fl = booted(fmt1_card(), armed=True, env=env)
        fl.arm(False)
        n, card, reads = len(fl.replies), dict(fl.card), fl.reads
        r = fl.op(CLEAR)
        if env is RELEASE_ENV:
            assert r == ("err", -3)
            continue
        assert r == ("err", -68) and len(fl.replies) == n + 1 and fl.replies[-1][2] == -68
        assert fl.write_calls == 0 and fl.card == card and fl.sb("WGATE") == 0 and fl.reads == reads   # nor a read
        assert fl.arm() == ("ok", {14: 1}) and fl.op(CLEAR) == ("ok", {11: 65})


FLOAT_BITS = {"nan": 0x7FC00000, "+inf": 0x7F800000, "-inf": 0xFF800000, "1e38": 0x7E967699, "-1e38": 0xFE967699,
              "max": 0x7F7FFFFF, "1e5": 0x47C35000, "-1e5": 0xC7C35000, "1e4+": 0x461C4001, "-1e4-": 0xC61C4001,
              "1e4": 0x461C4000, "-1e4": 0xC61C4000, "-0": 0x80000000, "denormal": 0x00000001}


def bad_floats(kind, seed=1, at=1234):
    d = bytearray(payload(seed))
    struct.pack_into("<I", d, 4 * at, FLOAT_BITS[kind])
    return bytes(d)


def capture_raw():
    """A capture's raw values v1: the generator's table for seeded weights of a capture's size (uniform in +-0.5),
    packed as the converter packs it (floats, then integers)."""
    import nam_full_raw as R
    vm = R.value_map()
    rng = random.Random(8)
    t = R._table([rng.uniform(-.5, .5) for _ in range(R.N_WEIGHTS)])
    raw = struct.pack("<%dI" % R.RAW_WORDS, *([t[i] for i in vm.floats] + [t[i] for i in vm.ints]))
    assert len(raw) == NS.PLEN and R.N_FLOATS == NS.NFLOAT
    return raw


def stage(fl, d, token=9):
    assert fl.op(begin_p(k7=zlib.crc32(d), k2=token))[0] == "ok"
    last = None
    for off in range(0, len(d), 960):
        last = fl.op({1: 3, 2: token, 3: off, 4: d[off:off + 960]})
    return last


def test_float_bound_at_put_and_commit():
    """|w| <= FLOAT_BOUND (1e4) and finite. Out of bound (NaN, +-inf, FLT_MAX, +-1e38, +-1e5, the next float past
    +-1e4; at the first and the last float position): refused when the staging completes (PUT -64, STAGED_LEN stays 0,
    store_read_capture(0xFF) -60), on a resend of the last piece, and at COMMIT (-64, no write). +-1e4 exactly, -0 and
    a denormal pass; a capture's raw values (capture_raw) upload, commit and read back."""
    assert NS.FLOAT_BOUND == 1e4 and NS.FLOAT_BOUND_BITS == 0x461C4000
    refused = ("nan", "+inf", "-inf", "max", "1e38", "-1e38", "1e5", "-1e5", "1e4+", "-1e4-")
    for i, kind in enumerate(refused):
        at = (0, NS.NFLOAT - 1, 1234)[i % 3]
        d = bad_floats(kind, at=at)
        fl = booted(armed=True)
        assert stage(fl, d) == ("err", -64), kind
        assert fl.sb("STAGED") == 0 and fl.read_capture(0xFF)[0] == -60, kind
        n = len(fl.writes)
        assert fl.arm() == ("ok", {14: 1})                  # (the PUT's -64 locked the gate)
        assert fl.op({1: 4, 2: 9}) == ("err", -64) and len(fl.writes) == n, kind
        assert fl.op({1: 3, 2: 9, 3: 48000, 4: d[48000:]}) == ("err", -64), kind     # the resend too
    for kind in ("1e4", "-1e4", "-0", "denormal"):
        fl = booted(armed=True)
        d = bad_floats(kind, at=NS.NFLOAT - 1)
        assert stage(fl, d) == ("ok", {3: NS.PLEN}) and fl.sb("STAGED") == NS.PLEN, kind
        assert fl.op({1: 4, 2: 9}) == ("ok", {11: 1, 7: zlib.crc32(d)}), kind
    raw = capture_raw()
    fl = booted(armed=True)
    assert stage(fl, raw) == ("ok", {3: NS.PLEN}) and fl.sb("STAGED") == NS.PLEN
    assert fl.read_capture(0xFF) == (NS.PLEN, raw)
    assert fl.op({1: 4, 2: 9}) == ("ok", {11: 1, 7: zlib.crc32(raw)})
    assert fl.read_capture(1) == (NS.PLEN, raw)


# --- MessagePack forms ----------------------------------------------------------------------------------------------
def enc_int(v, rnd):
    forms = []
    if 0 <= v < 128 or -32 <= v < 0:
        forms.append(bytes([v & 0xFF]))
    if 0 <= v < 256:
        forms.append(b"\xcc" + bytes([v]))
    if 0 <= v < 65536:
        forms.append(b"\xcd" + struct.pack(">H", v))
    if 0 <= v < 1 << 32:
        forms.append(b"\xce" + struct.pack(">I", v))
    if -128 <= v < 128:
        forms.append(b"\xd0" + struct.pack(">b", v))
    if -32768 <= v < 32768:
        forms.append(b"\xd1" + struct.pack(">h", v))
    if -(1 << 31) <= v < 1 << 31:
        forms.append(b"\xd2" + struct.pack(">i", v))
    if v in (0, 1):
        forms.append(b"\xc3" if v else b"\xc2")
    return rnd.choice(forms)


def enc_bytes(b, rnd):
    forms = [b"\xc4" + bytes([len(b)]) + b if len(b) < 256 else None, b"\xc5" + struct.pack(">H", len(b)) + b,
             b"\xd9" + bytes([len(b)]) + b if len(b) < 256 else None, b"\xda" + struct.pack(">H", len(b)) + b,
             bytes([0xA0 | len(b)]) + b if len(b) < 32 else None]
    return rnd.choice([f for f in forms if f])


def enc_map(params, rnd):
    items = list(params.items())
    rnd.shuffle(items)
    head = bytes([0x80 | len(items)]) if len(items) < 16 and rnd.random() < 0.5 else b"\xde" + struct.pack(">H", len(items))
    body = b"".join(enc_int(k, rnd) + (enc_bytes(v, rnd) if isinstance(v, bytes) else enc_int(v, rnd))
                    for k, v in items)
    return head + body


def test_msgpack_forms():
    rnd = random.Random(1)
    fl = booted(armed=True)
    base = fl.op(begin_p())
    assert base[0] == "ok"
    n = 0
    for _ in range(40 if T.FAST["on"] else 300):
        assert fl.raw_request(enc_map(begin_p(), rnd)) == base
        n += 1
    d = payload(1)
    fl.op(begin_p())
    for _ in range(20 if T.FAST["on"] else 150):
        assert fl.raw_request(enc_map({1: 3, 2: 9, 3: 0, 4: d[:960]}, rnd)) == ("ok", {3: 960})
        n += 1
    assert fl.rd(NS.STAGING, 960) == d[:960]
    for off in range(960, len(d), 960):
        piece = d[off:off + 960]
        assert fl.raw_request(enc_map({1: 3, 2: 9, 3: off, 4: piece}, rnd)) == ("ok", {3: off + len(piece)})
    assert fl.raw_request(enc_map({1: 4, 2: 9}, rnd)) == ("ok", {11: 1, 7: zlib.crc32(d)})
    for _ in range(20 if T.FAST["on"] else 100):
        assert fl.raw_request(enc_map({1: 7, 11: 1, 3: 5, 12: 31}, rnd)) == ("ok", d[5:36])
        assert fl.raw_request(enc_map({1: 1, 2: 0, 3: 16}, rnd))[1][1] == 1
        n += 2
    print(f"    {n} encodings")


def test_msgpack_malformed():
    rnd = random.Random(2)
    fl = booted(store_card([1, 2]))
    seeds = [msgpack.packb(p, use_bin_type=True) for p in
             (begin_p(), {1: 3, 2: 9, 3: 0, 4: payload(1)[:960]}, {1: 1, 2: 0, 3: 16}, {1: 7, 11: 1, 3: 0, 12: 50},
              {1: 6, 11: 1, 9: cid_of(1)}, {1: 0x43, 11: 1, 13: 5}, {1: 0x48, 12: 1, 13: 1})]
    outcomes = {"ok": 0, "err": 0}
    for i in range(300 if T.FAST["on"] else 3000):
        b = bytearray(rnd.choice(seeds))
        for _ in range(rnd.randrange(1, 4)):
            m = rnd.randrange(4)
            if m == 0 and b:
                b[rnd.randrange(len(b))] = rnd.randrange(256)
            elif m == 1 and b:
                del b[rnd.randrange(len(b)):]
            elif m == 2:
                b.insert(rnd.randrange(len(b) + 1), rnd.randrange(256))
            else:
                b = bytearray(rnd.randrange(256) for _ in range(rnd.randrange(12)))
        kind, _ = fl.raw_request(bytes(b))
        outcomes[kind] += 1
    assert fl.writes == [] and fl.repairs == 0 and fl.sb("WGATE") == 0
    print(f"    outcomes {outcomes}")


# --- the arm token and continuation pieces --------------------------------------------------------------------------
def test_token_and_continuation():
    fl = booted()
    fl.wr(T.CTX, bytes(0x170))
    sync = fl.cmd_fn("nc_sync")
    assert fl.call(sync, T.STREAM, 0) == 0 and fl.replies == []               # ctx 0 with the token clear
    assert fl.call(sync, T.STREAM, T.CTX) == 0 and fl.replies == []           # never validated
    req = msgpack.packb({1: 0x4A, 13: 1})
    fl.wr(T.REQ, req)
    fl.wr(T.CTX, struct.pack("<III", T.REQ, len(req), 0))
    assert fl.call(fl.cmd_fn("nc_valid"), T.STREAM, T.CTX) == 0
    assert fl.call(sync, T.STREAM, T.CTX + 0x200) == 0 and fl.replies == []   # another ctx
    assert fl.call(sync, T.STREAM, T.CTX) == 0 and len(fl.replies) == 1
    for _ in range(3):                                                          # continuation pieces: nothing
        assert fl.call(sync, T.STREAM, T.CTX) == 0 and len(fl.replies) == 1
    assert fl.call(fl.cmd_fn("nc_valid"), T.STREAM, T.CTX) == 0                # validated, then a refused one
    bad = msgpack.packb({1: 0x4A, 13: 7})
    fl.wr(T.REQ, bad)
    fl.wr(T.CTX, struct.pack("<III", T.REQ, len(bad), 0))
    assert fl.call(fl.cmd_fn("nc_valid"), T.STREAM, T.CTX) == -3
    assert fl.call(sync, T.STREAM, T.CTX) == 0 and len(fl.replies) == 1
    assert fl.sb("CMODE") == 1


def test_two_ports():
    """0x13 on both editor ports (HX Edit's and the Live look bridge port, 0x03F1: one command table). Every reply goes
    to the stream its request came on. The write gate and the staging are the store's, not a port's: an arm on one
    port opens writes for both, and an upload begun on one can be finished on the other. The arm token is one word: the
    two ports have their own session tasks, so if a second port's request is validated between a request's nc_valid
    and its nc_sync, the first gets no reply and does nothing (no write, no other port's reply). The ops themselves
    never overlap: nc_sync holds IR mutex A for the whole op."""
    B = T.BRIDGE
    fl = booted()
    assert fl.op({1: 0x48, 12: NS.ARM_MAGIC, 13: 1}, port=B) == ("ok", {14: 1})        # armed from the bridge
    assert fl.reply_streams == [B[0]]
    d = payload(3)
    assert fl.op(begin_p(3, k11=-1))[0] == "ok" and fl.reply_streams[-1] == T.STREAM    # begun on HX Edit's port
    for off in range(0, len(d), NS.PUT_MAX):                                            # sent and committed on the bridge
        piece = d[off:off + NS.PUT_MAX]
        assert fl.op({1: OP["PUT"], 2: 9, 3: off, 4: piece}, port=B) == ("ok", {3: off + len(piece)})
    assert fl.op({1: OP["COMMIT"], 2: 9}, port=B) == ("ok", {11: 1, 7: zlib.crc32(d)})
    assert fl.op({1: 0})[1][14] == 0                                                    # the commit locked the gate
    assert fl.op({1: 1})[1][1] == 1 and fl.reply_streams[-1] == T.STREAM                # listed on HX Edit's port
    assert fl.op({1: 6, 11: 1, 9: cid_of(3)}, port=B) == ("err", -68)                  # locked for both ports
    # one token: validated on HX Edit's port, then on the bridge's before the first one's sync
    n = len(fl.replies)
    assert fl.validate(msgpack.packb({1: 0})) == 0
    assert fl.validate(msgpack.packb({1: 1}), port=B) == 0
    assert fl.call(fl.cmd_fn("nc_sync"), T.STREAM, T.CTX) == 0 and len(fl.replies) == n          # the first: nothing
    assert fl.call(fl.cmd_fn("nc_sync"), B[0], B[1]) == 0 and len(fl.replies) == n + 1           # the second: answered
    assert fl.reply_streams[-1] == B[0] and fl.replies[-1][0] == "ok"
    assert fl.call(fl.cmd_fn("nc_sync"), T.STREAM, T.CTX) == 0 and len(fl.replies) == n + 1      # and never later
    assert not fl.writes or all(NS.BASE_SEC <= s < NS.END_SEC for s, _, _ in fl.writes)


def test_put_resend_idempotent():
    fl = booted(armed=True)
    d = payload(4)
    fl.op(begin_p(4))
    off = 0
    rnd = random.Random(4)
    while off < len(d):
        piece = d[off:off + 960]
        for _ in range(rnd.randrange(1, 4)):
            assert fl.op({1: 3, 2: 9, 3: off, 4: piece}) == ("ok", {3: off + len(piece)})
        if off and rnd.random() < 0.3:                                          # the previous piece again: refused
            assert fl.op({1: 3, 2: 9, 3: off - 960, 4: d[off - 960:off]}) == ("err", -62)
        off += len(piece)
    assert fl.op({1: 3, 2: 9, 3: off - len(piece), 4: piece}) == ("ok", {3: len(d)})
    assert fl.sb("STAGED") == len(d)
    assert fl.read_capture(0xFF) == (len(d), d)
    assert fl.arm() == ("ok", {14: 1})                     # (a refused resend's -62 locked the gate)
    assert fl.op({1: 4, 2: 9}) == ("ok", {11: 1, 7: zlib.crc32(d)})
    assert fl.read_capture(1) == (len(d), d) and fl.sb("STAGED") == 0
    # a piece that changes data already received: copied again, the CRC then decides
    fl.op(begin_p(5))
    d5 = payload(5)
    fl.op({1: 3, 2: 9, 3: 0, 4: b"\x00" * 960})
    assert fl.op({1: 3, 2: 9, 3: 0, 4: d5[:960]}) == ("ok", {3: 960})
    for off in range(960, len(d5), 960):
        fl.op({1: 3, 2: 9, 3: off, 4: d5[off:off + 960]})
    assert fl.sb("STAGED") == len(d5)


# --- debug ops ------------------------------------------------------------------------------------------------------
def test_split_and_slow_commit():
    fl = booted(store_card([1]), armed=True)
    fl.op({1: 9, 11: 2})
    assert fl.op({1: 0x4A, 13: 1}) == ("ok", {13: 1})
    assert upload(fl, 2, idx=2) == ("ok", {11: 2, 30: 1})
    assert fl.sess("C_PHASE") == 1
    g0 = fl.sb("GEN")
    blocked = [{1: 1}, {1: 7, 11: 1, 3: 0, 12: 1}, begin_p(3), {1: 3, 2: 77, 3: 0, 4: b"x"}, {1: 5, 2: 77},
               {1: 6, 11: 1, 9: cid_of(1)}, {1: 0x43, 11: 3, 13: 0}, {1: 0x42, 11: 3, 12: 5},
               {1: 0x48, 12: NS.ARM_MAGIC, 13: 0}, {1: 4, 2: 77}]
    for p in blocked:
        assert fl.op(p) == ("err", -32), p
    assert fl.read_capture(1)[0] == -64
    steps, last = 0, 0
    while True:
        info = fl.op({1: 0})[1]
        steps += 1
        assert info[31] >= last
        last = info[31]
        if info[30] != 1:
            break
    assert info[30] == 2 and info[32] == 0 and info[33] == 2 and info[31] == NS.PLEN and info[7] is None
    assert fl.sb("GEN") == g0 + 1
    assert fl.read_capture(2) == (NS.PLEN, payload(2))
    assert steps == -(-NS.PLEN // (NS.STEP_SECTORS * 512))
    # SLOW: one sector per INFO; COMMIT_MODE back to sync
    fl.op({1: 0x4A, 13: 0})
    assert fl.arm() == ("ok", {14: 1})                     # (the split COMMIT's end locked the gate)
    assert fl.op({1: 0x44, 13: 1}) == ("ok", {13: 1})
    r = upload(fl, 3, idx=3)
    assert r == ("ok", {11: 3, 30: 1})
    info = fl.op({1: 0})[1]
    assert info[31] == 512
    while fl.op({1: 0})[1][30] == 1:
        pass
    assert fl.read_capture(3) == (NS.PLEN, payload(3))
    assert fl.arm() == ("ok", {14: 1})
    assert upload(fl, 4, idx=4) == ("ok", {11: 4, 7: zlib.crc32(payload(4))})    # SLOW was for one COMMIT
    # a split COMMIT that fails read-back: phase 3 and the code; the file is gone
    fl.op({1: 0x4A, 13: 1})
    fl.corrupt_write = (NS.BASE_SEC + 5 * NS.SPF + 0xA0, 1)
    assert fl.arm() == ("ok", {14: 1})
    assert upload(fl, 5, idx=5) == ("ok", {11: 5, 30: 1})
    while fl.op({1: 0})[1][30] == 1:
        pass
    info = fl.op({1: 0})[1]
    assert info[30] == 3 and info[32] == -66
    assert fl.read_capture(5)[0] == -60 and fl.repairs == 0


def test_staged_ops():
    fl = booted(env={"NAM_STORE_CMD": "1", "NAM_STORE_DEBUG": "1", "NAM_AFB": "1"})
    info = fl.op({1: 0})[1]
    assert info[1] is None and info[5] == 0
    d = payload(6)
    assert fl.op(begin_p(6, k11=13))[1][11] == 13
    for off in range(0, len(d), 960):
        fl.op({1: 3, 2: 9, 3: off, 4: d[off:off + 960]})
    assert fl.op({1: 0x40}) == ("ok", {7: zlib.crc32(d), 3: len(d), 6: len(d)})
    assert fl.read_capture(0xFF) == (len(d), d) and fl.read_capture(1)[0] == -65
    assert fl.read_capture(0xFF, mx=100)[0] == -61
    assert fl.op({1: 0x41, 13: 1}) == ("ok", {13: 1}) and fl.sb("SELST") == 1
    assert fl.op({1: 4, 2: 9}) == ("err", -68)
    fl.arm()
    assert fl.op({1: 4, 2: 9}) == ("err", -60)              # no store module
    assert fl.op({1: 5, 2: 9}) == ("ok", {3: 0})
    assert fl.sb("STAGED") == 0 and fl.read_capture(0xFF)[0] == -60
    assert fl.op({1: 1}) == ("ok", {2: [], 1: 0}) and fl.writes == [] and fl.reads == 0


def test_gen():
    """GEN: + 1 on every SELECT, SELECT_STAGED, PUSH_FLIPPED, and on a COMMIT / REPLACE / DELETE at the number SEL
    names; nothing else moves it."""
    fl = booted(store_card([1, 2]), armed=True)
    g = fl.sb("GEN")

    def expect(n, what):
        nonlocal g
        assert fl.sb("GEN") == g + n, (what, fl.sb("GEN"), g)
        g = fl.sb("GEN")
    fl.op({1: 9, 11: 1})
    expect(1, "select")
    fl.op({1: 9, 11: 1})
    expect(1, "select again")
    fl.op({1: 9, 11: 0})
    expect(1, "select 0")
    fl.op({1: 0x41, 13: 0})
    expect(1, "select_staged")
    fl.op({1: 0x49})
    expect(1, "push_flipped")
    fl.op({1: 9, 11: 3})
    expect(1, "select 3")
    for p in ({1: 0}, {1: 1}, {1: 7, 11: 1, 3: 0, 12: 5}, {1: 0x40}, {1: 0x4A, 13: 0}, {1: 0x44, 13: 0},
              {1: 0x48, 12: NS.ARM_MAGIC, 13: 1}, {1: 0x43, 11: 5, 13: 0}, {1: 0x42, 11: 6, 12: 100}):
        fl.op(p)
        expect(0, p)
    assert upload(fl, 5, idx=4)[0] == "ok"
    expect(0, "commit elsewhere")
    assert fl.arm() == ("ok", {14: 1}) and upload(fl, 6, idx=3)[0] == "ok"           # one arm per write
    expect(1, "commit at SEL")
    assert fl.arm() == ("ok", {14: 1}) and upload(fl, 6, idx=3, replace=True)[0] == "ok"
    expect(1, "replace at SEL")
    assert fl.arm() == ("ok", {14: 1}) and upload(fl, 7, idx=3)[0] == "err"
    expect(0, "occupied at SEL: nothing written")
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 4, 9: cid_of(5)})[0] == "ok"
    expect(0, "delete elsewhere")
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 3, 9: cid_of(6)})[0] == "ok"
    expect(1, "delete at SEL")
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 3, 9: cid_of(6)}) == ("err", -46)
    expect(0, "delete of nothing")
    fl.op({1: 0x4A, 13: 1})
    expect(0, "commit mode")
    assert fl.arm() == ("ok", {14: 1}) and upload(fl, 8, idx=3) == ("ok", {11: 3, 30: 1})
    expect(1, "split commit starts")
    while fl.op({1: 0})[1][30] == 1:
        pass
    expect(1, "split commit ends")
    assert fl.op({1: 0})[1][34] == g


# --- the write gate locks itself (C3, decision 7) and the arm's time limit -------------------------------------------
def stage_new(fl, seed, token=55, crc=None, data=None):
    """BEGIN (idx -1) and every PUT of payload(seed) (or data): RAM only, allowed locked."""
    d = payload(seed) if data is None else data
    assert fl.op(begin_p(seed, k2=token, k7=zlib.crc32(d) if crc is None else crc))[0] == "ok"
    for off in range(0, len(d), 960):
        r = fl.op({1: 3, 2: token, 3: off, 4: d[off:off + 960]})
    return r


def relock_cases():
    """Decision 7's rows: (what, event(fl) -> its reply, relocks). Each runs on a fresh Floor with numbers 1 and 2
    stored and the gate armed; the reply is checked too, so every row is the case it names."""
    def commit_ok(fl):
        return upload(fl, 5)

    def commit_crc(fl):
        stage_new(fl, 5, crc=123)
        return fl.op({1: 4, 2: 55})

    def commit_cid(fl):
        assert upload(fl, 5, idx=3, commit=False)[0] == "ok"
        fl.wr(NS.REGION["META"][0] + 0x20, cid_of(1))      # number 1's id: COMMIT finds it stored
        return fl.op({1: 4, 2: 77})

    def commit_float(fl):
        assert stage_new(fl, 5, data=payload(1, bad_float=True)) == ("err", -64)
        assert fl.arm() == ("ok", {14: 1})                  # (the PUT's -64 locked it: armed again for the COMMIT)
        return fl.op({1: 4, 2: 55})
    return [
        ("COMMIT ok", commit_ok, ("ok", {11: 3, 7: zlib.crc32(payload(5))}), True),
        ("COMMIT -63", commit_crc, ("err", -63), True),
        ("COMMIT -67", commit_cid, ("err", -67), True),
        ("COMMIT -64", commit_float, ("err", -64), True),
        ("COMMIT -62", lambda fl: fl.op({1: 4, 2: 9}), ("err", -62), True),
        ("DELETE ok", lambda fl: fl.op({1: 6, 11: 1, 9: cid_of(1)}), ("ok", {11: 1}), True),
        ("DELETE -46", lambda fl: fl.op({1: 6, 11: 7, 9: cid_of(1)}), ("err", -46), True),
        ("DELETE -3 (sync)", lambda fl: fl.op({1: 6, 11: 1, 13: 1}), ("err", -3), True),
        ("ABORT", lambda fl: fl.op({1: 5}), ("ok", {3: 0}), True),
        ("BEGIN -67", lambda fl: fl.op(begin_p(1, k11=3)), ("err", -67), True),
        ("PUT -62", lambda fl: fl.op({1: 3, 2: 9, 3: 0, 4: b"x"}), ("err", -62), True),
        ("READ -46", lambda fl: fl.op({1: 7, 11: 7, 3: 0, 12: 1}), ("err", -46), True),
        ("lock", lambda fl: fl.arm(False), ("ok", {14: 0}), True),
        ("LIST", lambda fl: fl.op({1: 1})[0], "ok", False),
        ("INFO", lambda fl: fl.op({1: 0})[0], "ok", False),
        ("READ ok", lambda fl: fl.op({1: 7, 11: 1, 3: 0, 12: 16}), ("ok", payload(1)[:16]), False),
        ("BEGIN ok", lambda fl: fl.op(begin_p(6, k2=56))[0], "ok", False),
        ("arm again", lambda fl: fl.arm(), ("ok", {14: 1}), False),
        ("DELETE -3 (validator)", lambda fl: fl.op({1: 6, 11: 1}), ("err", -3), False),
        ("COMMIT -3 (validator)", lambda fl: fl.op({1: 4}), ("err", -3), False),
    ]


def test_relock_events():
    """Decision 7, row by row (both profiles): arm, then the event. A relock event (COMMIT ok / -63 / -67 / -64 / -62,
    DELETE ok / -46 / the sync handler's -3, ABORT, BEGIN -67, PUT -62, READ -46, a lock): INFO key 14 is 0, the mount
    read-only (MOUNT 1), and the next COMMIT of a staged capture -68, nothing written. Not one (LIST, INFO, READ ok,
    BEGIN ok, an arm, a validator's -3 even of a write op): key 14 stays 1 and the next COMMIT writes."""
    for env in (RELEASE_ENV, DEBUG_ENV):
        for what, event, want, relocks in relock_cases():
            fl = booted(store_card([1, 2]), env=env, armed=True)
            assert fl.sb("MOUNT") == 2
            n0 = len(fl.replies)
            got = event(fl)
            assert got == want, (what, got)
            if "(validator)" in what or "(sync)" in what:          # which of the two answered the -3
                assert len(fl.replies) == n0 + ("(sync)" in what), what
            info = fl.op({1: 0})[1]
            assert info[14] == (0 if relocks else 1) and fl.sb("WGATE") == info[14], (what, info[14])
            assert info[5] == (1 if relocks else 2), (what, info[5])
            stage_new(fl, 8, token=58)
            w0 = len(fl.writes)
            r = fl.op({1: 4, 2: 58})
            if relocks:
                assert r == ("err", -68) and fl.writes[w0:] == [], (what, r)
            else:
                assert r[0] == "ok" and r[1][7] == zlib.crc32(payload(8)), (what, r)
            assert fl.sb("WGATE") == 0 and fl.repairs == 0, what


def test_relock_ttl():
    """The arm's time limit, ARM_TTL_US = 20 s since the arm (micros, unsigned), checked at the head of every request
    after IR mutex A: a COMMIT 19.9 s after the arm writes, one at 20.0 s answers -68 with key 14 0. At t + 20 s every
    op finds the gate locked before it runs (INFO says 0; COMMIT and DELETE -68 where armed they would answer -62 / -46;
    an arm opens it again from then). A validator's refusal at t + 20 s does not reach the sync handler: the gate stays
    open until the next valid request. A re-arm restarts the time; across the micros wrap the same. The idle hook
    nc_ttl (store_idle calls it) does the same check on its own; nc_relock keeps r0..r3."""
    ttl = NS.ARM_TTL_US
    assert ttl == 20_000_000
    for env in (RELEASE_ENV, DEBUG_ENV):
        for t in (300_000_000, (1 << 32) - 5_000_000):              # the second wraps micros during the 20 s
            fl = booted(store_card([1]), env=env)
            fl.us = t
            assert fl.arm() == ("ok", {14: 1}) and fl.word(NS.REGION["VARS"][0] + NS.VARS["ARMT"]) == t
            stage_new(fl, 5)
            fl.us = (t + ttl - 100_000) & 0xFFFFFFFF
            assert fl.op({1: 4, 2: 55}) == ("ok", {11: 2, 7: zlib.crc32(payload(5))}), hex(t)
            fl.us = t
            assert fl.arm() == ("ok", {14: 1})
            stage_new(fl, 6)
            fl.us = (t + ttl) & 0xFFFFFFFF
            w0 = len(fl.writes)
            assert fl.op({1: 4, 2: 55}) == ("err", -68) and fl.writes[w0:] == [], hex(t)
            assert fl.sb("WGATE") == 0 and fl.sb("MOUNT") == 1 and fl.op({1: 0})[1][14] == 0
            # a re-arm 15 s in restarts the time: 30 s after the first arm the COMMIT still writes
            fl.us = t
            assert fl.arm() == ("ok", {14: 1})
            fl.us = (t + 15_000_000) & 0xFFFFFFFF
            assert fl.arm() == ("ok", {14: 1})
            fl.us = (t + 30_000_000) & 0xFFFFFFFF
            assert fl.op({1: 4, 2: 55}) == ("ok", {11: 3, 7: zlib.crc32(payload(6))})
    # every op at t + 20 s: locked before it runs
    before = {0x00: None, 0x01: "ok", 0x04: ("err", -68), 0x06: ("err", -68), 0x07: "ok", 0x05: "ok", 0x02: "ok",
              0x03: ("err", -62), 0x48: ("ok", {14: 1}), 0x09: "ok", 0x40: "ok", 0x41: "ok", 0x42: ("err", -68),
              0x43: ("err", -68), 0x44: ("err", -68), 0x49: "ok", 0x4A: "ok"}
    reqs = {**EVERY_OP, 0x04: {2: 9}, 0x06: {11: 7, 9: cid_of(1)}, 0x07: {11: 1, 3: 0, 12: 1}}
    for op, want in before.items():
        fl = booted(store_card([1]), env=DEBUG_ENV, armed=True)
        fl.us += NS.ARM_TTL_US
        r = fl.op(begin_p(7) if reqs[op] is None else {1: op, **reqs[op]})
        if op == 0x00:
            assert r[0] == "ok" and r[1][14] == 0, r
        else:
            assert (r[0] if isinstance(want, str) else r) == want, (hex(op), r)
        assert fl.sb("WGATE") == (1 if op == 0x48 else 0), hex(op)
    # a validator's refusal at t + 20 s: the sync handler never runs, the gate stays; the next valid request locks it
    fl = booted(store_card([1]), env=RELEASE_ENV, armed=True)
    fl.us += NS.ARM_TTL_US
    assert fl.op({1: 6, 11: 1}) == ("err", -3) and fl.sb("WGATE") == 1
    assert fl.op({1: 1})[0] == "ok" and fl.sb("WGATE") == 0
    # the idle hook (nc_ttl, called with IR mutex A held) and nc_relock, called directly
    fl = booted(store_card([1]), env=RELEASE_ENV, armed=True)
    fl.us += NS.ARM_TTL_US - 1
    fl.call(fl.cmd_fn("nc_ttl"))
    assert fl.sb("WGATE") == 1 and fl.sb("MOUNT") == 2
    fl.us += 1
    fl.call(fl.cmd_fn("nc_ttl"))
    assert fl.sb("WGATE") == 0 and fl.sb("MOUNT") == 1
    fl.us += 3600_000_000
    fl.call(fl.cmd_fn("nc_ttl"))                                # locked: nothing to do
    assert fl.sb("WGATE") == 0 and fl.sb("MOUNT") == 1
    assert fl.arm() == ("ok", {14: 1})
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3
    regs = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
    fl.call(fl.cmd_fn("nc_relock"), 0x11111111, 0x22222222, 0x33333333, 0x44444444)
    assert [fl.uc.reg_read(x) for x in regs] == [0x11111111, 0x22222222, 0x33333333, 0x44444444]
    assert fl.sb("WGATE") == 0 and fl.sb("MOUNT") == 1


def rjfs_calls(fl, va):
    """A counter of the calls of the stock rJFS function at va (its first instruction)."""
    from unicorn import UC_HOOK_CODE
    n = [0]

    def hook(uc, addr, size, _):
        n[0] += 1
    fl.uc.hook_add(UC_HOOK_CODE, hook, begin=va, end=va)
    return n


def test_split_commit_not_stranded():
    """The debug twin's split COMMIT (COMMIT_MODE 1): while it runs (C_PHASE 1) nothing locks the gate, because its
    writer (the steps, the close, w_abort) is gate-checked: the arm's time passes, LIST answers -32 and a lock request
    -32, and the gate stays open; the INFO steps run to the end, the file reads back, and that last INFO locks the gate
    (its own reply says 14: 0). A split COMMIT whose write fails after the time passed: its w_abort runs (rjfs_abort
    called, the writer slot released), C_RESULT is the card's -65 (not -68), and the number takes a clean upload."""
    t = 300_000_000
    fl = booted(store_card([1]), env=DEBUG_ENV)
    fl.us = t
    aborts = rjfs_calls(fl, NS.FW["RJFS_ABORT"] & ~1)
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 0x4A, 13: 1}) == ("ok", {13: 1})
    assert upload(fl, 2, idx=2) == ("ok", {11: 2, 30: 1}) and fl.sess("C_PHASE") == 1
    assert fl.sb("WGATE") == 1
    fl.us = t + NS.ARM_TTL_US + 5_000_000
    info = fl.op({1: 0})[1]
    assert info[30] == 1 and info[14] == 1 and fl.sb("WGATE") == 1
    assert fl.op({1: 1}) == ("err", -32) and fl.sb("WGATE") == 1
    assert fl.arm(False) == ("err", -32) and fl.sb("WGATE") == 1
    while True:
        info = fl.op({1: 0})[1]
        if info[30] != 1:
            break
        assert info[14] == 1
    assert info[30] == 2 and info[32] == 0 and info[14] == 0 and fl.sb("WGATE") == 0 and fl.sb("MOUNT") == 1
    assert fl.read_capture(2) == (NS.PLEN, payload(2)) and aborts[0] == 0
    # a split COMMIT whose write fails once the time has passed: w_abort is not refused
    fl.us = t
    assert fl.arm() == ("ok", {14: 1})
    assert upload(fl, 3, idx=3) == ("ok", {11: 3, 30: 1})
    fl.us = t + NS.ARM_TTL_US + 1
    fl.write_fail = True
    info = fl.op({1: 0})[1]
    fl.write_fail = False
    assert info[30] == 3 and info[32] == -65 and info[14] == 0 and aborts[0] == 1, info
    assert fl.rd(NS.REGION["HANDLE"][0] + 0x42, 1) == b"\0", "the writer handle was left open"
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 0x4A, 13: 0}) == ("ok", {13: 0})
    assert upload(fl, 4, idx=3) == ("ok", {11: 3, 7: zlib.crc32(payload(4))})
    assert fl.read_capture(3) == (NS.PLEN, payload(4)) and fl.repairs == 0


class GateModel:
    """Decision 7's gate, computed apart from the firmware: armed by an accepted arm (its time = the clock then),
    locked by nc_init, by a lock, and after the sync handler's reply when that is an error or the op is COMMIT / DELETE /
    ABORT, at the head of a request ARM_TTL_US after the arm, and by the INFO that ends a split COMMIT; nothing locks
    while a split COMMIT runs (C_PHASE 1). A validator's refusal never reaches the sync handler: no change.
    Made on fl, it wraps fl.raw_request: every request is checked against the model (WGATE equal after it; a card
    write only while the model is armed, or by an accepted arm's own rescan)."""

    def __init__(self, fl):
        self.fl, self.armed, self.armt = fl, False, 0
        self.writes = self.armed_ops = self.relocks = self.ttl = self.ttl_idle = 0
        self._raw = fl.raw_request
        fl.raw_request = self.request

    def boot(self):
        self.fl.call(self.fl.cmd_fn("nc_init"))
        self.armed = False

    def tick(self, allow_flush, busy=False):
        """One idle call (AFB's tick): never a card write; IR mutex A free, it locks an armed gate at or past
        the arm's time limit (not while a split COMMIT runs), as the head of a request does."""
        fl = self.fl
        w0, phase = fl.write_calls, fl.sess("C_PHASE")
        fl.ir_busy = busy
        fl.idle(allow_flush)
        fl.ir_busy = False
        assert fl.write_calls == w0, "an idle call wrote"
        if self.armed and not busy and phase != 1 and (fl.us - self.armt) & 0xFFFFFFFF >= NS.ARM_TTL_US:
            self.armed = False
            self.ttl_idle += 1
        assert fl.sb("WGATE") == int(self.armed), ("idle", fl.sb("WGATE"), self.armed)

    def request(self, params, **kw):
        fl = self.fl
        phase0, w0, n0 = fl.sess("C_PHASE"), len(fl.writes), len(fl.replies)
        r = self._raw(params, **kw)
        if len(fl.replies) == n0:                                       # refused by the validator: nothing happened
            assert fl.writes[w0:] == [] and fl.sb("WGATE") == int(self.armed), (params[:24], fl.sb("WGATE"))
            return r
        op = fl.word(T.CTX + NS.PR_OP)
        a = self.armed
        if a and phase0 != 1 and (fl.us - self.armt) & 0xFFFFFFFF >= NS.ARM_TTL_US:
            a = False
            self.ttl += 1
        new = fl.writes[w0:]
        arm = op == 0x48 and r[0] == "ok" and r[1].get(14) == 1
        assert not new or a or arm, (hex(op), params[:24], r, "a card write while the gate is locked")
        self.writes += len(new)
        self.armed_ops += a
        if op == 0x48 and r[0] == "ok":
            a = arm
            if arm:
                self.armt = fl.us
        phase1 = fl.sess("C_PHASE")
        if (r[0] == "err" or op in (4, 5, 6) or (op == 0 and phase0 == 1)) and phase1 != 1 and a:
            a = False
            self.relocks += 1
        self.armed = a
        assert fl.sb("WGATE") == int(a), (hex(op), params[:24], r if op != 7 else r[0], fl.sb("WGATE"), a)
        return r


def test_gate_relock_no_write():
    """Property (both profiles, blank / valid / needs-fix / FN6c stores): 2,000 random request sequences, each a boot and up to
    12 steps, the "WRIT" arm and lock among them (and before half the steps), uploads, split / slow commits, damaged
    and needs-fix files, the clock moving by nothing, a little, just under / at / past the arm's time limit, or across
    the micros wrap: every card write falls between an arm and the next relock event of decision 7's table (GateModel),
    and the firmware's WGATE equals the model's gate after every request. Idle calls (AFB's tick, IR mutex A sometimes
    busy) are interleaved from a second random stream: none writes, and each locks as the model says."""
    rnd = random.Random(43)
    rt = random.Random(4347)
    seqs = 120 if T.FAST["on"] else 2000
    cards = [{}, store_card(range(1, 9)), needs_fix_card(), fmt1_card(8)]
    tot = dict(seqs=0, steps=0, writes=0, armed_ops=0, relocks=0, ttl=0, ttl_idle=0, cleared=0)
    per_floor = 50
    pairs = set()
    for k in range(-(-seqs // per_floor)):
        env = (RELEASE_ENV, DEBUG_ENV)[(k + k // len(cards)) % 2]       # every card meets both profiles
        pairs.add((k % len(cards), env is DEBUG_ENV))
        fl = Floor(card=cards[k % len(cards)], env=env)
        fl.call(fl.cmd_fn("nc_register"))
        m = GateModel(fl)
        for _ in range(per_floor):
            m.boot()
            fl.us = rnd.choice((NS.UPTIME_US + 1, 300_000_000, (1 << 32) - rnd.randrange(1, 30_000_000)))
            for _ in range(rnd.randrange(1, 13)):
                j = rnd.random()
                if j < 0.5:
                    fl.us = (fl.us + rnd.randrange(0, 2_000_000)) & 0xFFFFFFFF
                elif j < 0.65:                                  # near the arm's time limit (the clock never goes back)
                    to = (m.armt + NS.ARM_TTL_US + rnd.choice((-1, 0, 1, -100_000, 2_000_000))) & 0xFFFFFFFF
                    if (to - fl.us) & 0xFFFFFFFF < 1 << 31:
                        fl.us = to
                if rnd.random() < 0.5:
                    fl.arm()
                if rt.random() < 0.4:
                    m.tick(rt.randrange(2), busy=rt.random() < 0.15)
                p = random_op(rnd, fl, armed_ok=True)
                if p == "upload":
                    upload(fl, rnd.randrange(12), idx=rnd.choice((-1, 1, 2, 8, NS.HI)), replace=rnd.random() < 0.3,
                           token=rnd.randrange(1, 100))
                elif p == "init":
                    m.boot()
                elif p == "read":
                    w0 = len(fl.writes)
                    fl.read_capture(rnd.choice((0xFF, 1, 2, 3, 8, NS.HI)))
                    assert len(fl.writes) == w0, "AFB's read wrote"
                elif isinstance(p, bytes):
                    fl.raw_request(p)
                else:
                    r = fl.op(p)
                    tot["cleared"] += isinstance(p, dict) and p.get(1) == 0x4B and r[0] == "ok"
                tot["steps"] += 1
            while fl.sess("C_PHASE") == 1:                      # a split COMMIT ends; its last INFO locks
                fl.op({1: 0})
            assert fl.sb("WGATE") == int(m.armed)
            tot["seqs"] += 1
        assert fl.repairs == 0 and all(NS.BASE_SEC <= s < NS.END_SEC for s, _, _ in fl.writes)
        for key in ("writes", "armed_ops", "relocks", "ttl", "ttl_idle"):
            tot[key] += getattr(m, key)
    assert tot["writes"] and tot["relocks"] and tot["ttl"], tot
    assert T.FAST["on"] or (len(pairs) == 2 * len(cards) and tot["cleared"] and tot["ttl_idle"]), (pairs, tot)
    print(f"    {tot}")


# --- the idle mount and the shared view ---------------------------------------------------------------------------------
IDLE = NS.IDLE
FILE0 = NS.BASE_SEC                                     # file 0's first sector
ALL = set(range(NS.LO, NS.HI + 1))


def idle_state(fl):
    """(IDLE_ST's state, its count of not-ours answers)."""
    st = fl.sb("IDLE_ST")
    return st & 0xFF, (st >> 8) & 0xFF


def dirty(fl):
    """The numbers whose dirty bit is set."""
    words = struct.unpack("<4I", fl.rd(NS.SB + NS.SB_OFF["DIRTY"], 16))
    return {NS.LO + i for i in range(NS.NCAP) if words[i >> 5] >> (i & 31) & 1}


def clear_dirty(fl):
    fl.wr(NS.SB + NS.SB_OFF["DIRTY"], bytes(16))


def tick(fl, allow_flush=0):
    """One idle call (AFB's tick): (its answer, the sectors it read). It never writes and never runs the repair block."""
    n, w, rp = len(fl.read_secs), fl.write_calls, fl.repairs
    r = fl.idle(allow_flush)
    assert fl.write_calls == w and fl.repairs == rp, "the idle path wrote"
    return r, fl.read_secs[n:]


def replace_new(fl, n, seed, token=31):
    """A REPLACE at number n with the occupant's id (store_card's cid_of(n)) and payload(seed): COMMIT's answer."""
    d = payload(seed)
    assert fl.op(begin_p(seed, k2=token, k11=n, k13=1, k9=cid_of(n)))[0] == "ok"
    for off in range(0, len(d), 960):
        assert fl.op({1: 3, 2: token, 3: off, 4: d[off:off + 960]})[0] == "ok"
    return fl.op({1: 4, 2: token, 13: 1})


def armed_unmounted(card, env=None):
    """The gate open with nothing mounted (as after a CLEAR_OLD, or an arm whose rescan could not mount): WGATE and the
    arm's time set directly."""
    fl = booted(card, env=env or DEBUG_ENV)
    fl.set_sb("WGATE", 1)
    fl.wr(NS.REGION["VARS"][0] + NS.VARS["ARMT"], struct.pack("<I", fl.us))
    return fl


def test_idle_boot_mount():
    """No host at all (the unit standalone): nc_init writes SB_FN_IDLE = store_idle | 1; the first idle call mounts the
    store read-only (3 reads, all of file 0's first sector: the pre-check, then desc_check's classify and its
    descriptor read) and answers 1; every later call with allow_flush 0 answers 0 with no card access (allow_flush 1
    reads the names: test_names_from_the_idle_path). The mount from 0 bumps GEN once,
    marks all 128 numbers dirty and sets IDLE_ST MOUNTED; no write, the gate stays locked, no reply sent. AFB's reads
    then play the store (5 and 128 their captures, an empty number -60) and LASTRD follows each read. A host's INFO
    later: mounted 1 (its lazy mount reads nothing more), key 35 MOUNTED, GEN unchanged."""
    for env in (RELEASE_ENV, DEBUG_ENV):
        fl = booted(store_card([1, 5, 128]), env=env)
        assert fl.sb("FN_IDLE") == (T.CMD_VA + fl.csym["store_idle"]) | 1
        assert fl.sb("MOUNT") == 0 and idle_state(fl) == (IDLE["PENDING"], 0) and fl.sb("GEN") == 0
        assert fl.read_capture(5)[0] == -65                 # nothing mounted yet
        assert tick(fl) == (1, [FILE0] * 3)
        assert fl.sb("MOUNT") == 1 and idle_state(fl) == (IDLE["MOUNTED"], 0) and fl.sb("GEN") == 1
        assert dirty(fl) == ALL and fl.sb("WGATE") == 0 and fl.writes == [] and fl.replies == []
        for _ in range(3):
            fl.us += 1_000_000
            assert tick(fl) == (0, [])
        for n in (5, 128):
            r, d = fl.read_capture(n)
            assert r == NS.PLEN and d == payload(n) and fl.sb("LASTRD") == n
        assert fl.read_capture(2)[0] == -60 and fl.sb("LASTRD") == 2
        n0 = len(fl.read_secs)
        info = fl.op({1: 0})[1]
        assert info[5] == 1 and info[35] == IDLE["MOUNTED"] and info[34] == 1
        assert FILE0 not in fl.read_secs[n0:], "INFO mounted again"
        assert fl.writes == [] and fl.repairs == 0 and fl.sb("GEN") == 1


def test_idle_and_host_share_one_mount():
    """One mount for the idle path and every host op. (a) IR mutex A busy at the first idle calls: no card access;
    while the mount is pending the call answers 1 (AFB waits for it) for IDLE_GATE busy calls, then 0; with
    allow_flush 1 it answers 0 and counts nothing. The host's INFO then mounts (IDLE_ST HOST, GEN + 1, all dirty) and
    the idle calls do nothing (INFO read every name). The card mutex busy alone: the same wait, then the mount. (b) The idle path first:
    INFO's lazy mount reads nothing of file 0 and moves nothing. (c) A blank range armed by the host before any idle
    call: the arm's rescan formats (its mount from 0: GEN + 1 once, HOST); the idle calls read nothing; the lock (2 ->
    1) changes nothing of the view."""
    fl = booted(store_card([1]))
    fl.ir_busy = True
    for k in range(NS.IDLE_GATE):
        assert tick(fl) == (1, []) and tick(fl, 1) == (0, []), k
    assert tick(fl) == (0, []) and fl.sb("IDLE_N") == NS.IDLE_GATE + 1 and fl.sb("MOUNT") == 0
    fl.ir_busy = False
    info = fl.op({1: 0})[1]
    assert info[5] == 1 and info[35] == IDLE["HOST"] and fl.sb("GEN") == 1
    assert dirty(fl) == set() and fl.sb("TREADY") == 1                  # (INFO read the names after its reply)
    assert tick(fl) == (0, []) and tick(fl, 1) == (0, [])
    fl = booted(store_card([1]))
    fl.card_busy = True
    assert [tick(fl) for _ in range(3)] == [(1, [])] * 3 and tick(fl, 1) == (0, [])
    fl.card_busy = False
    assert tick(fl) == (1, [FILE0] * 3) and fl.sb("MOUNT") == 1 and fl.sb("IDLE_N") == 3
    # (b)
    fl = booted(store_card([1]))
    assert tick(fl)[0] == 1 and fl.sb("GEN") == 1
    n0 = len(fl.read_secs)
    info = fl.op({1: 0})[1]
    assert info[5] == 1 and info[35] == IDLE["MOUNTED"] and fl.sb("GEN") == 1 and FILE0 not in fl.read_secs[n0:]
    assert fl.op({1: 1})[0] == "ok" and fl.sb("GEN") == 1 and fl.sb("MOUNT") == 1
    # (c)
    fl = booted({})
    assert fl.arm() == ("ok", {14: 1}) and fl.sb("MOUNT") == 2 and fl.sb("GEN") == 1
    assert idle_state(fl) == (IDLE["HOST"], 0) and dirty(fl) == set() and fl.sb("TREADY") == 1
    assert tick(fl) == (0, []) and tick(fl, 1) == (0, [])
    assert fl.arm(False) == ("ok", {14: 0}) and fl.sb("MOUNT") == 1 and fl.sb("GEN") == 1 and dirty(fl) == set()


def test_idle_read_only():
    """The idle path never writes: no format, no fix, nothing. While the gate is armed and nothing is mounted it
    touches no card at all where an armed mount would write (a blank range: format; a cut-short format; a needs-fix
    descriptor; the store's needs-fix files), answers 0 (an armed pending mount never makes AFB wait) and changes
    nothing; once the arm's time limit passes (its own nc_ttl locks the gate) it mounts read-only: still no write.
    On the twin, an FN6c store given up, CLEAR_OLD (IDLE_ST pending again, GEN + 1, all dirty) with
    the gate left armed: no idle card access until the time limit locks it, then BLANK after one read; only the host's
    next armed op formats."""
    part = slot_img(rec("V", 16, 1), rec("Z"), NS.DESC[:16])          # a format cut short: 16 of the 32 bytes
    fix0 = slot_img(rec("V", 32, 1), rec("G"), NS.DESC)               # the descriptor needs the stale-record fix
    cases = {"blank": ({}, IDLE["BLANK"], 0), "cut-short format": (T.card_with_file0({}, part), IDLE["FOREIGN"], 0),
             "needs-fix descriptor": (T.card_with_file0(store_card([1]), fix0), IDLE["MOUNTED"], 1),
             "needs-fix files": (needs_fix_card(), IDLE["MOUNTED"], 1)}
    for name, (card, final, mounted) in cases.items():
        fl = armed_unmounted(card)
        t0 = fl.us
        for k in range(31):
            fl.us = t0 + k * 650_000                                    # up to 19.5 s after the arm
            assert tick(fl, k % 2) == (0, []), (name, k)
        assert fl.sb("WGATE") == 1 and fl.sb("MOUNT") == 0 and fl.sb("IDLE_ST") == IDLE["PENDING"], name
        fl.us = t0 + NS.ARM_TTL_US
        r, secs = tick(fl)
        assert r == 1 and secs and fl.sb("WGATE") == 0, name
        assert idle_state(fl)[0] == final and fl.sb("MOUNT") == mounted and fl.writes == [], name
        if name == "blank":                                             # only an armed host op formats
            assert fl.arm() == ("ok", {14: 1}) and fl.sb("MOUNT") == 2 and fl.writes
            assert idle_state(fl)[0] == IDLE["HOST"]
    fl = booted(fmt1_card(8), env=DEBUG_ENV)
    for k in range(NS.IDLE_RETRIES + 1):
        assert tick(fl) == (1, [FILE0] * 3), k
        fl.us += NS.IDLE_RETRY_US
    assert idle_state(fl) == (IDLE["GIVEN_UP"], NS.IDLE_RETRIES + 1) and fl.sb("MOUNT") == 0
    g = fl.sb("GEN")
    assert fl.arm() == ("ok", {14: 1}) and fl.sb("MOUNT") == 0 and fl.sb("GEN") == g
    assert fl.op(CLEAR) == ("ok", {11: 65}) and fl.sb("WGATE") == 1
    assert fl.sb("GEN") == g + 1 and fl.sb("IDLE_ST") == IDLE["PENDING"] and dirty(fl) == ALL
    t0 = fl.word(NS.REGION["VARS"][0] + NS.VARS["ARMT"])
    for k in range(40):
        fl.us = t0 + k * 500_000                                        # up to 19.5 s after the arm
        assert tick(fl, k % 2) == (0, []), k
    fl.us = t0 + NS.ARM_TTL_US
    assert tick(fl) == (1, [FILE0]) and fl.sb("WGATE") == 0 and idle_state(fl)[0] == IDLE["BLANK"]
    assert fl.sb("MOUNT") == 0 and [tick(fl, k % 2) for k in range(4)] == [(0, [])] * 4
    w0 = len(fl.writes)
    assert fl.arm() == ("ok", {14: 1}) and fl.sb("MOUNT") == 2 and fl.writes[w0:]    # the host's armed op formats
    assert idle_state(fl)[0] == IDLE["HOST"] and fl.sb("GEN") == g + 2


def test_idle_ttl():
    """The arm's time limit with no request at all (the host gone): every idle call while the gate is armed takes IR
    mutex A and runs nc_ttl, also where its lock-free path would answer at once (the store mounted). The gate locks at
    the first call 20 s after the arm, not at 19.999999 s, also across the micros wrap (without the idle check an hour
    later the wrap would make the gate look fresh to a request); IR mutex A busy: the next call; never while a split
    COMMIT runs (twin: no relock, no card read; nor with C_PHASE 1 forced beside a locked gate). Each such call answers 0
    and touches no card."""
    for env in (RELEASE_ENV, DEBUG_ENV):
        for t in (300_000_000, (1 << 32) - 5_000_000):
            fl = booted(store_card([1]), env=env)
            fl.us = t
            assert fl.arm() == ("ok", {14: 1}) and fl.sb("MOUNT") == 2 and idle_state(fl)[0] == IDLE["HOST"]
            for dt in (0, 1, 10_000_000, NS.ARM_TTL_US - 1):
                fl.us = (t + dt) & 0xFFFFFFFF
                assert tick(fl, dt & 1) == (0, []) and fl.sb("WGATE") == 1, dt
            fl.us = (t + NS.ARM_TTL_US) & 0xFFFFFFFF
            fl.ir_busy = True
            assert tick(fl) == (0, []) and fl.sb("WGATE") == 1
            fl.ir_busy = False
            assert tick(fl, 1) == (0, []) and fl.sb("WGATE") == 0 and fl.sb("MOUNT") == 1
            assert fl.op({1: 4, 2: 9}) == ("err", -68)
    fl = booted(store_card([1]), env=DEBUG_ENV, armed=True)
    assert fl.op({1: 0x4A, 13: 1}) == ("ok", {13: 1})
    assert upload(fl, 8, idx=3) == ("ok", {11: 3, 30: 1}) and fl.sess("C_PHASE") == 1
    fl.us += 10 * NS.ARM_TTL_US
    for k in range(4):
        assert tick(fl, k % 2) == (0, []) and fl.sb("WGATE") == 1
    while fl.op({1: 0})[1][30] == 1:
        pass
    assert fl.sb("WGATE") == 0 and fl.read_capture(3)[1] == payload(8)
    # a split COMMIT's phase with the gate locked and nothing mounted (no op leads there): still no card access
    fl = booted(store_card([1]), env=DEBUG_ENV)
    fl.wr(NS.REGION["SESS"][0] + NS.SESS["C_PHASE"], struct.pack("<I", 1))
    assert tick(fl) == (0, []) and tick(fl, 1) == (0, []) and fl.sb("MOUNT") == 0


def test_idle_blank_and_foreign():
    """A blank range: one read per boot (the pre-check: never blank_check's 128), IDLE_ST BLANK, then nothing; INFO
    answers mounted 0. FN6c's store (format 1): each try reads file 0's first sector 3 times and never mounts; a try
    every IDLE_RETRY_US (not sooner), IDLE_RETRIES + 1 tries in all, then GIVEN_UP and nothing more; INFO answers
    mounted 0 and key 35 GIVEN_UP (its count in bits 8..15). A card read error on file 0 looks like "not ours": the try 1 s later mounts. Without
    the store core (NAM_STORE_EMMC off) the idle path reads nothing and gives up the same way."""
    fl = booted({})
    assert tick(fl) == (1, [FILE0]) and idle_state(fl) == (IDLE["BLANK"], 0) and fl.sb("GEN") == 0
    for k in range(200):
        fl.us += 100_000
        assert tick(fl, k % 2) == (0, [])
    info = fl.op({1: 0})[1]
    assert info[5] == 0 and info[1] is None and info[35] == IDLE["BLANK"]
    fl = booted(fmt1_card(8))
    for n in range(1, NS.IDLE_RETRIES + 2):
        assert tick(fl) == (1, [FILE0] * 3), n
        want = IDLE["FOREIGN"] if n <= NS.IDLE_RETRIES else IDLE["GIVEN_UP"]
        assert idle_state(fl) == (want, n) and fl.sb("MOUNT") == 0 and fl.sb("IDLE_T") == fl.us, n
        fl.us += NS.IDLE_RETRY_US - 1
        assert tick(fl) == (0, []) and tick(fl, 1) == (0, []), n
        fl.us += 1
    for k in range(100):
        fl.us += 500_000
        assert tick(fl, k % 2) == (0, [])
    info = fl.op({1: 0})[1]
    assert info[5] == 0 and info[35] == IDLE["GIVEN_UP"] | (NS.IDLE_RETRIES + 1) << 8 and fl.sb("GEN") == 0
    assert fl.writes == []
    fl = booted(store_card([1]))
    fl.read_fail = True
    assert tick(fl) == (1, [FILE0] * 2) and idle_state(fl) == (IDLE["FOREIGN"], 1) and fl.sb("MOUNT") == 0
    fl.read_fail = False
    fl.us += NS.IDLE_RETRY_US
    assert tick(fl) == (1, [FILE0] * 3) and idle_state(fl)[0] == IDLE["MOUNTED"] and fl.sb("GEN") == 1
    fl = booted(store_card([1]), env={"NAM_STORE_CMD": "1", "NAM_AFB": "1"})
    for n in range(NS.IDLE_RETRIES + 1):
        assert tick(fl) == (1, []), n
        fl.us += NS.IDLE_RETRY_US
    assert idle_state(fl)[0] == IDLE["GIVEN_UP"] and tick(fl) == (0, []) and fl.reads == 0


def test_view_gen_and_dirty():
    """The shared view after the idle mount, one Floor throughout (no remount; the dirty bits cleared after each event
    so its own marks show): an arm that fixes nothing: nothing; COMMIT at a new number: its bit, GEN unchanged;
    REPLACE at SEL: + 1; DELETE at LASTRD (SEL elsewhere): + 1; DELETE at neither: + 0; SB_MOUNT never 0. The arm's
    rescan on needs-fix files (2 V/G, 3 G/V, 4 G/Z fixed; 5 G/G not): each fixed number's bit, GEN + 1 when SEL or
    LASTRD names a fixed number (once when both do), + 0 elsewhere; the next arm fixes nothing; a fixed descriptor
    (file 0) is no number: only its mount from 0's GEN + 1. A lost mount (the arm's
    rescan hits a card read error: MOUNT 1 -> 0): GEN + 1, all dirty (and left: no mount to read them), IDLE_ST pending;
    locked again, the idle path mounts (GEN + 1). Each mark shows as its number's refilled name-cache entry."""
    fl = booted(store_card([1, 5]), env=RELEASE_ENV)
    assert tick(fl)[0] == 1 and fl.sb("GEN") == 1
    clear_dirty(fl)
    g, w = fl.sb("GEN"), cache_words(fl)

    def expect(n, marks, what):
        """GEN moved by n; the numbers marked are exactly marks (each op's reply is followed by the name cache's
        refill of its dirty numbers: those entries, and only those, change; no bit is left)."""
        nonlocal g, w
        assert fl.sb("GEN") == g + n, (what, fl.sb("GEN") - g)
        assert refilled(fl, w) == set(marks) and dirty(fl) == set(), (what, refilled(fl, w), dirty(fl))
        assert fl.sb("MOUNT") != 0, what
        g, w = fl.sb("GEN"), cache_words(fl)
    fl.set_sb("SEL", 5)
    assert fl.arm() == ("ok", {14: 1})
    expect(0, (), "an arm that fixes nothing")
    assert upload(fl, 7, idx=7)[0] == "ok"
    expect(0, {7}, "COMMIT at a new number")
    assert fl.arm() == ("ok", {14: 1}) and replace_new(fl, 5, 9)[0] == "ok"
    expect(1, {5}, "REPLACE at SEL")
    assert fl.read_capture(7)[0] == NS.PLEN and fl.sb("LASTRD") == 7
    fl.set_sb("SEL", 1)
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 7, 9: cid_of(7)}) == ("ok", {11: 7})
    expect(1, {7}, "DELETE at LASTRD")
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 5, 9: cid_of(5)}) == ("ok", {11: 5})
    expect(0, {5}, "DELETE at neither")
    assert fl.read_capture(5)[0] == -60 and fl.read_capture(1)[1] == payload(1)
    for sel, last, n in ((3, 0, 1), (9, 2, 1), (0, 0, 0), (3, 3, 1), (2, 4, 2)):
        fl = booted(needs_fix_card(), env=RELEASE_ENV)
        assert tick(fl)[0] == 1
        clear_dirty(fl)
        g, w = fl.sb("GEN"), cache_words(fl)
        fl.set_sb("SEL", sel)
        fl.set_sb("LASTRD", last)
        assert fl.arm() == ("ok", {14: 1})
        expect(n, {2, 3, 4}, (sel, last))
        assert fl.arm() == ("ok", {14: 1})
        expect(0, (), "the next arm")
    fl = booted(T.card_with_file0(store_card([1]), slot_img(rec("V", 32, 1), rec("G"), NS.DESC)))
    assert fl.arm() == ("ok", {14: 1}) and fl.sb("MOUNT") == 2 and fl.sb("GEN") == 1
    assert refilled(fl, [0] * NS.NCAP) == ALL and dirty(fl) == set()
    assert fl.core("CLASSIFY", 0, 0) == NS.ST_OK                       # the descriptor fixed: no number, no GEN
    fl = booted(store_card([1]))
    assert tick(fl)[0] == 1
    clear_dirty(fl)
    g = fl.sb("GEN")
    fl.read_fail = True
    assert fl.arm() == ("ok", {14: 1}) and fl.sb("MOUNT") == 0
    assert fl.sb("GEN") == g + 1 and dirty(fl) == ALL and fl.sb("IDLE_ST") == IDLE["PENDING"]
    fl.read_fail = False
    assert tick(fl) == (0, [])                                          # armed: never the idle mount
    assert fl.arm(False) == ("ok", {14: 0})
    assert tick(fl) == (1, [FILE0] * 3) and fl.sb("MOUNT") == 1 and fl.sb("GEN") == g + 2
    assert idle_state(fl)[0] == IDLE["MOUNTED"] and fl.writes == []


def test_model_change_during_commit():
    """The LASTRD race: AFB read slot 4 (its capture in flight or in DSP 1), the Model moved to 6 (SEL 6) before
    AFB read 6, and a REPLACE of 4 ended in that window: GEN moves (LASTRD names 4), so when the Model comes back to 4
    AFB pushes 4's new capture, not the old one it served. The same for a DELETE. Once AFB has read 6, a change at 4
    moves nothing; SEL and LASTRD both naming the number: one bump."""
    fl = booted(store_card([4, 6]), env=RELEASE_ENV)
    assert tick(fl)[0] == 1
    fl.set_sb("SEL", 4)
    assert fl.read_capture(4)[1] == payload(4) and fl.sb("LASTRD") == 4
    fl.set_sb("SEL", 6)
    g = fl.sb("GEN")
    assert fl.arm() == ("ok", {14: 1}) and replace_new(fl, 4, 11)[0] == "ok"
    assert fl.sb("GEN") == g + 1, "a REPLACE of the number AFB last read must move GEN"
    assert fl.read_capture(6)[1] == payload(6) and fl.sb("LASTRD") == 6
    fl.set_sb("SEL", 4)
    assert fl.read_capture(4)[1] == payload(11) and fl.sb("LASTRD") == 4
    g = fl.sb("GEN")
    assert fl.arm() == ("ok", {14: 1}) and replace_new(fl, 4, 12)[0] == "ok" and fl.sb("GEN") == g + 1
    fl.set_sb("SEL", 6)
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 4, 9: cid_of(4)}) == ("ok", {11: 4})
    assert fl.sb("GEN") == g + 2, "a DELETE of the number AFB last read must move GEN"
    assert fl.read_capture(6)[0] == NS.PLEN
    assert fl.arm() == ("ok", {14: 1}) and upload(fl, 13, idx=4)[0] == "ok" and fl.sb("GEN") == g + 2


def test_debug_writes_mark_the_view():
    """TORN and CRAFT (the debug twin's armed ops) write a number's file: like COMMIT / DELETE, its dirty bit is set (its
    name-cache entry is refilled after the reply), and GEN moves when SEL or LASTRD names it (once when both do); a
    refused op marks nothing."""
    for op, n, p in ((0x43, 3, {13: 4}), (0x42, 9, {12: 1000})):
        for sel, last, bump in ((n, 0, 1), (0, n, 1), (n, n, 1), (1, 2, 0)):
            fl = booted(store_card([1, 2, 3]), env=DEBUG_ENV)
            assert fl.arm() == ("ok", {14: 1})
            fl.set_sb("SEL", sel)
            fl.set_sb("LASTRD", last)
            g, w = fl.sb("GEN"), cache_words(fl)
            assert fl.op({1: op, 11: n, **p})[0] == "ok"
            assert fl.sb("GEN") == g + bump, (hex(op), sel, last, fl.sb("GEN") - g)
            assert refilled(fl, w) == {n} and dirty(fl) == set(), (hex(op), refilled(fl, w))
        fl = booted(store_card([1, 2, 3]), env=DEBUG_ENV)
        assert fl.arm() == ("ok", {14: 1})
        fl.set_sb("SEL", n)
        g, w = fl.sb("GEN"), cache_words(fl)
        assert fl.op({1: op, 11: 3 if op == 0x42 else 129, **p})[0] == "err"   # TORN into a filled number
        assert fl.sb("GEN") == g and refilled(fl, w) == set() and dirty(fl) == set()


# --- the name cache (what the store title module shows; nam_title.py) -----------------------------------------------
TS = NS.TITLE_STATE
NAMED, NONAME, TEMPTY = TS["NAMED"], TS["NONAME"], TS["EMPTY"]
HDR_NAME = NS.REGION["HDR"][0] + NS.H["NAME"]
NAME_FIELD = NS.H["HCRC"] - NS.H["NAME"]


def cache_words(fl):
    b = fl.rd(NS.TITLE, NS.TITLE_LEN)
    return [struct.unpack_from("<I", b, NS.TITLE_ENTRY * i)[0] for i in range(NS.NCAP)]


def cache(fl, n):
    """Number n's entry: (state, or None when not read yet; gen; the name's bytes up to its NUL; the raw name field)."""
    b = fl.rd(NS.TITLE + NS.TITLE_ENTRY * (n - NS.LO), NS.TITLE_ENTRY)
    w = struct.unpack_from("<I", b)[0]
    return (w & 0xFF if w >> 24 == NS.TITLE_TAG else None), (w >> 8) & 0xFFFF, b[4:].split(b"\0")[0], b[4:]


def refilled(fl, before):
    """The numbers whose entry word changed since cache_words gave `before`."""
    return {NS.LO + i for i, (a, b) in enumerate(zip(before, cache_words(fl))) if a != b}


def sanitised(raw):
    """What the cache keeps of a header's name field: up to its NUL, the title font's glyphs only, at most
    TITLE_NAME - 1 of them."""
    return bytes(c for c in raw[:NAME_FIELD].split(b"\0")[0] if 0x20 <= c <= 0x7A and c != 0x60)[:NS.TITLE_NAME - 1]


def truth(fl, n):
    """(state, name) the card says for number n (the core's classify, then HDR's name)."""
    st = fl.core("CLASSIFY", n - (NS.LO - 1), 1)
    assert st >= 0, (n, st)
    if st != NS.ST_OK:
        return TEMPTY, b""
    nm = sanitised(fl.rd(HDR_NAME, NAME_FIELD))
    return (NAMED, nm) if nm else (NONAME, b"")


def check_names(fl, what=""):
    """Readable store (mounted, no split COMMIT): every entry is the card's truth, NUL-padded, no dirty bit, TREADY 1.
    Otherwise every dirty number's entry is not read yet."""
    if fl.sb("MOUNT") == 0 or fl.sess("C_PHASE") == 1:
        assert all(cache(fl, n)[0] is None for n in dirty(fl)), what
        return
    assert dirty(fl) == set() and fl.sb("TREADY") == 1, (what, sorted(dirty(fl))[:8], fl.sb("TREADY"))
    for n in ALL:
        st, _, nm, field = cache(fl, n)
        assert (st, nm) == truth(fl, n), (what, n, st, nm, truth(fl, n))
        assert field == nm.ljust(NS.TITLE_NAME, b"\0"), (what, n, field)


def named_card(names):
    """A store whose files {f: name bytes} hold captures with those names (the header's 76-byte field)."""
    card = store_card()
    for f, nm in names.items():
        d = payload(f)
        body = header(f, d, cid_of(f), nm) + d
        put_slot(card, f, slot_img(rec("V", len(body), 1), rec("Z"), body))
    return card


def test_names_after_a_host_mount():
    """A host op's mount from 0 reads every number into the name cache after its reply (GEN as the mount alone moves
    it, every dirty bit cleared, TREADY 1): an OK capture -> NAMED with its sanitised name (bytes 0x20..0x7a but the
    backquote, up to the first NUL, at most TITLE_NAME - 1) or NONAME when nothing printable is left; empty, damaged,
    needs-fix, foreign and re-send -> EMPTY. Before: nothing read (nc_init zeroed the stale SDRAM), TREADY 0."""
    names = {1: b"Plexi 59", 2: b"Plexi\r\n 59`{|}~\xc3\xa9!", 3: b"Z" * NAME_FIELD, 4: b"\x01\x02\x80", 5: b"",
             6: b"a\0hidden", 128: b"Top"}
    fl = booted(named_card(names), env=RELEASE_ENV)
    assert cache_words(fl) == [0] * NS.NCAP and fl.sb("TREADY") == 0
    info = fl.op({1: 0})[1]
    assert info[5] == 1 and fl.sb("GEN") == 1
    check_names(fl, "INFO")
    want = {1: b"Plexi 59", 2: b"Plexi 59!", 3: b"Z" * (NS.TITLE_NAME - 1), 6: b"a", 128: b"Top"}
    for n in ALL:
        st, gen, nm, _ = cache(fl, n)
        assert gen == 1, (n, gen)
        if n in want:
            assert (st, nm) == (NAMED, want[n]), (n, st, nm)
        elif n in (4, 5):
            assert (st, nm) == (NONAME, b""), (n, st, nm)
        else:
            assert (st, nm) == (TEMPTY, b""), (n, st, nm)
    fl = booted(needs_fix_card(), env=RELEASE_ENV)
    assert fl.op({1: 0})[0] == "ok"
    check_names(fl, "needs-fix card")
    assert [cache(fl, n)[0] for n in range(1, 9)] == [NAMED, TEMPTY, TEMPTY, TEMPTY, TEMPTY, TEMPTY, TEMPTY, TEMPTY]


def test_names_follow_commit_and_delete():
    """One mount, no reboot: a COMMIT at a new number, a REPLACE and a DELETE each refill exactly their number's entry
    after the reply (gen + 1, the new state and name), TREADY stays 1, MOUNT never 0, and the capture plays at once."""
    fl = booted(store_card([1, 5]), env=RELEASE_ENV)
    assert fl.op({1: 0})[0] == "ok"
    check_names(fl)
    w = cache_words(fl)
    assert fl.arm() == ("ok", {14: 1}) and upload(fl, 7, idx=7, name=b"Plexi 59")[0] == "ok"
    assert refilled(fl, w) == {7} and cache(fl, 7)[:3] == (NAMED, 2, b"Plexi 59") and fl.sb("TREADY") == 1
    assert fl.read_capture(7)[1] == payload(7)
    check_names(fl, "COMMIT")
    w = cache_words(fl)
    assert fl.arm() == ("ok", {14: 1}) and replace_new(fl, 5, 9)[0] == "ok"
    assert refilled(fl, w) == {5} and cache(fl, 5)[0] == NAMED and cache(fl, 5)[1] == 2
    check_names(fl, "REPLACE")
    w = cache_words(fl)
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 1, 9: cid_of(1)}) == ("ok", {11: 1})
    assert refilled(fl, w) == {1} and cache(fl, 1)[:3] == (TEMPTY, 2, b"") and fl.sb("MOUNT") != 0
    check_names(fl, "DELETE")
    w = cache_words(fl)
    for p in ({1: 0}, {1: 1}, {1: 0x48, 12: NS.ARM_MAGIC, 13: 0}):
        assert fl.op(p)[0] == "ok"
    assert refilled(fl, w) == set(), "an op that changes no file refilled an entry"


def test_names_after_an_idle_mount_follow_a_host():
    """The unit standalone, then a host: the idle mount (no host), its refill to TREADY; then a host session COMMITs
    number 7 and DELETEs number 5 on the same mount (no remount, no reboot): 7 plays its new capture and shows its name,
    5 plays nothing and shows empty, every other entry unchanged, TREADY stays 1."""
    fl = booted(store_card([1, 5, 9]), env=RELEASE_ENV)
    assert tick(fl) == (1, [FILE0] * 3) and fl.sb("MOUNT") == 1 and idle_state(fl)[0] == IDLE["MOUNTED"]
    for _ in range(NS.NCAP // NS.TITLE_IDLE + 1):          # (bounded: a refill that never ends fails, never hangs)
        if fl.sb("TREADY"):
            break
        assert tick(fl, 1)[0] == 1
    assert fl.sb("TREADY") == 1
    check_names(fl, "idle")
    w = cache_words(fl)
    assert fl.arm() == ("ok", {14: 1}) and upload(fl, 7, idx=7, name=b"Plexi 59")[0] == "ok"
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 5, 9: cid_of(5)}) == ("ok", {11: 5})
    assert refilled(fl, w) == {5, 7} and fl.sb("MOUNT") != 0 and fl.sb("TREADY") == 1
    assert cache(fl, 7)[::2] == (NAMED, b"Plexi 59") and cache(fl, 5)[0] == TEMPTY
    assert fl.read_capture(7)[1] == payload(7) and fl.read_capture(5)[0] == -60
    check_names(fl, "host after the idle mount")
    assert fl.writes and all(T.slot_of(s) in (0, 5, 7) for s, _, _ in fl.writes)

def test_names_during_a_split_commit():
    """A split COMMIT (the debug twin's SLOW_COMMIT): from its start the number's entry is not read yet (gen kept) while
    the file is in flux, through every INFO step; the INFO that ends it reads it (NAMED, gen + 1)."""
    fl = booted(store_card([3]), env=DEBUG_ENV)
    assert fl.op({1: 0})[0] == "ok" and cache(fl, 3)[:3] == (NAMED, 1, b"capture 3")
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 0x44, 13: 1})[0] == "ok"
    r = replace_new(fl, 3, 21)
    assert r[0] == "ok" and fl.sess("C_PHASE") == 1, r
    assert cache(fl, 3)[:2] == (None, 1)
    steps = 0
    while fl.sess("C_PHASE") == 1:
        assert cache(fl, 3)[0] is None and 3 in dirty(fl)
        assert fl.op({1: 0})[0] == "ok"
        steps += 1
    assert steps > 1 and cache(fl, 3)[:2] == (NAMED, 2) and dirty(fl) == set()
    check_names(fl, "split COMMIT end")


def test_names_without_a_mount():
    """The mount lost (the arm's rescan hits a card read error), or CLEAR_OLD: every entry not read yet (gens kept),
    TREADY 0; the next mount reads them all again."""
    fl = booted(store_card([1, 2]), env=RELEASE_ENV)
    assert fl.op({1: 0})[0] == "ok"
    gens = [cache(fl, n)[1] for n in ALL]
    fl.read_fail = True
    assert fl.arm() == ("ok", {14: 1}) and fl.sb("MOUNT") == 0
    fl.read_fail = False
    assert all(cache(fl, n)[0] is None for n in ALL) and [cache(fl, n)[1] for n in ALL] == gens
    assert fl.sb("TREADY") == 0 and dirty(fl) == ALL
    assert fl.arm(False)[0] == "ok" and fl.op({1: 0})[0] == "ok"
    check_names(fl, "remount")
    assert all(cache(fl, n)[1] == g + 1 for n, g in zip(ALL, gens))
    fl = booted(fmt1_card(8), env=DEBUG_ENV)
    assert fl.op({1: 0})[1][5] == 0
    assert all(cache(fl, n)[0] is None for n in ALL) and fl.sb("TREADY") == 0
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 0x4B, 12: NS.CLEAR_MAGIC})[0] == "ok"
    assert all(cache(fl, n)[0] is None for n in ALL) and fl.sb("TREADY") == 0


def test_names_card_error():
    """A card read error while a number is read: its bit stays and its entry is not read yet (TREADY 0 after a mount);
    the next op's flush reads it."""
    fl = booted(store_card([1, 4]), env=RELEASE_ENV)
    sec4 = NS.BASE_SEC + 4 * NS.SPF
    fl.read_fail = lambda sec, cnt: sec <= sec4 < sec + cnt
    assert fl.op({1: 0})[0] == "ok"
    assert dirty(fl) == {4} and cache(fl, 4)[0] is None and fl.sb("TREADY") == 0 and cache(fl, 1)[0] == NAMED
    fl.read_fail = False
    assert fl.op({1: 0})[0] == "ok"
    check_names(fl, "retried")
    assert cache(fl, 4)[:3] == (NAMED, 1, b"capture 4")


def test_names_card_error_after_a_delete():
    """DELETE 5 on a read cache, then the refill's read of 5 hits a card error: entry 5 is not read yet (gen kept,
    never the old name: the title shows the model's own, the Full's knob filter skips it, slot 5 plays nothing), its bit
    stays, TREADY stays 1; the next op's flush reads it: EMPTY, gen + 1."""
    fl = booted(store_card([1, 5]), env=RELEASE_ENV)
    assert fl.op({1: 0})[0] == "ok" and cache(fl, 5)[:3] == (NAMED, 1, b"capture 5") and fl.sb("TREADY") == 1
    sec5 = NS.BASE_SEC + 5 * NS.SPF
    assert fl.arm() == ("ok", {14: 1})
    n0, after = len(fl.writes), []

    def fail(sec, cnt):                             # after DELETE's writes: its own read back passes, the refill's fails
        if len(fl.writes) > n0 and sec <= sec5 < sec + cnt:
            after.append(sec)
            return len(after) > 1
        return False
    fl.read_fail = fail
    assert fl.op({1: 6, 11: 5, 9: cid_of(5)}) == ("ok", {11: 5})
    fl.read_fail = False
    assert len(after) == 2, after
    st, gen, nm, _ = cache(fl, 5)
    assert (st, gen) == (None, 1) and dirty(fl) == {5} and fl.sb("TREADY") == 1, (st, gen, nm, dirty(fl))
    assert fl.read_capture(5)[0] == -60 and cache(fl, 1)[0] == NAMED
    assert fl.op({1: 0})[0] == "ok"
    assert cache(fl, 5)[:3] == (TEMPTY, 2, b"") and dirty(fl) == set() and fl.sb("TREADY") == 1
    check_names(fl, "retried after the DELETE")


# The Full's Model knob (ir_filter with the store title) run in the store rig's own unicorn, on the live name
# cache: the filter as the FN6c step writes it (the Lite's id; if_full the Full's, if_sb = SB) just past the modules
FILTER_VA = NS.SB + NS.FN_SPAN + 0x4000
KNOB_FRAME, KNOB_QUERY = T.STACK - 0x2000, T.STACK - 0x2400
STEP_FN = 0x28122A48


def knob(fl, old, new, delta=None, switch=1, pid=None, lite=False):
    """One turn of the Full's Model knob from old to new (the stock step stubbed: it gives new; delta its sign, or 0
    for the settle) through ir_filter's if_step, from the knob window to its return -> the value the knob lands on.
    switch: Global Settings > Unbound "IR/NAM / Slot Filter" (ID 61; 1 On, its default; 0 Off).
    lite: the NAM_STORE_LITE filter (every store block in if_ktab); pid: the block's preset id (the Full's).
    Asserts: no store or card code runs, no card read or write, nothing written in FN's SDRAM block."""
    import ir_filter as IFL
    import fn1_arm_facts as F
    from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R9,
                                   UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)
    uc = fl.uc
    if delta is None:
        delta = (new > old) - (new < old)
    if lite:
        code, syms = IFL.build([], 0, sb=NS.SB, ktab=list(IFL.KTAB))
    else:
        code, syms = IFL.build([F.FN6A_PIDS["lite"]], 0, full_pid=F.FN6A_PIDS["full"], sb=NS.SB)
    uc.mem_write(FILTER_VA, code)
    sw = IFL.settings.value_addr(IFL.SETTINGS[0].id)            # the switch's value word (if_on names it)
    try:
        uc.mem_write(sw, struct.pack("<i", switch))
    except Exception:                                           # (not mapped in this rig: map its page)
        uc.mem_map(sw & ~0xFFF, 0x1000)
        uc.mem_write(sw, struct.pack("<i", switch))
    f = KNOB_FRAME
    uc.mem_write(f, bytes(0x150))
    uc.mem_write(f, struct.pack("<3I", f + 0x38, 1, 0))
    uc.mem_write(f + 0x1C, struct.pack("<i", delta))
    uc.mem_write(f + 0x34, struct.pack("<i", old))
    uc.mem_write(f + 0x80, struct.pack("<H", F.FN6A_PIDS["full"] if pid is None else pid))
    uc.mem_write(f + 0x88, bytes([12, 0]))
    uc.mem_write(KNOB_QUERY, struct.pack("<iIB", -2, 0, 0))
    pcs, sd = [], []

    def step(u, addr, size, _):
        out = struct.unpack("<I", bytes(u.mem_read(u.reg_read(UC_ARM_REG_SP), 4)))[0]
        u.mem_write(out + 4, struct.pack("<i", new))
        u.reg_write(UC_ARM_REG_R0, 0)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
    hooks = [uc.hook_add(UC_HOOK_CODE, step, begin=STEP_FN, end=STEP_FN),
             uc.hook_add(UC_HOOK_CODE, lambda u, a, n, _: pcs.append(a), begin=0x10000000, end=FILTER_VA - 1),
             uc.hook_add(UC_HOOK_MEM_WRITE, lambda u, a, addr, n, v, _: sd.append(addr), begin=NS.SB,
                         end=NS.SB + NS.FN_SPAN - 1)]
    reads, writes = fl.reads, len(fl.writes)
    for reg, v in ((UC_ARM_REG_R2, f + 0x30), (UC_ARM_REG_R3, delta & 0xFFFFFFFF), (UC_ARM_REG_R4, KNOB_QUERY),
                   (UC_ARM_REG_R9, 0x20004000), (UC_ARM_REG_SP, f)):
        uc.reg_write(reg, v)
    try:
        uc.emu_start((FILTER_VA + syms["if_step"]) | 1, IFL.WINDOW_RET, count=20000)
    finally:
        for h in hooks:
            uc.hook_del(h)
    assert uc.reg_read(UC_ARM_REG_PC) == IFL.WINDOW_RET and uc.reg_read(UC_ARM_REG_SP) == f
    assert not [a for a in pcs if a != STEP_FN], f"other code ran on the knob path: {[hex(a) for a in pcs[:4]]}"
    assert fl.reads == reads and len(fl.writes) == writes and not sd, "the knob path touched the card or the store"
    return struct.unpack("<i", bytes(uc.mem_read(f + 0x3C, 4)))[0]


def sweep(fl, start, d, **kw):
    """Turn the knob one step at a time from start in direction d until it stays: the values it lands on."""
    got, v = [], start
    for _ in range(NS.NCAP + 1):                    # (bounded: a knob that never stops fails, never hangs)
        n = knob(fl, v, v + d, **kw)
        if n == v:
            return got
        got.append(n)
        v = n
    raise AssertionError(f"the knob never stopped: {got[:8]}")


def test_full_knob_follows_the_store():
    """The Full knob filter in the store rig: the Full's Model knob steps only through numbers whose name cache entry holds a
    capture, read live (no card access, nothing written): stock until a mount's refill is complete (TREADY), then the
    store's captures both ways; a COMMIT adds its number and a DELETE removes its number as soon as the op's reply is in
    (no remount); a number whose refill hit a card error is skipped; a new Full block settles on the first capture."""
    fl = booted(store_card([1, 5, 9]), env=RELEASE_ENV)
    assert knob(fl, 1, 2) == 2 and knob(fl, 4, 3) == 3              # no mount yet (TREADY 0): stock
    assert fl.op({1: 0})[0] == "ok" and fl.sb("TREADY") == 1
    assert sweep(fl, 1, 1) == [5, 9] and sweep(fl, 9, -1) == [5, 1]
    assert knob(fl, 2, 2, 0) == 1 and knob(fl, 9, 9, 0) == 9
    assert fl.arm() == ("ok", {14: 1}) and upload(fl, 7, idx=7, name=b"Plexi 59")[0] == "ok"
    assert sweep(fl, 1, 1) == [5, 7, 9] and sweep(fl, 9, -1) == [7, 5, 1]
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 5, 9: cid_of(5)}) == ("ok", {11: 5})
    assert sweep(fl, 1, 1) == [7, 9] and sweep(fl, 9, -1) == [7, 1]
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 1, 9: cid_of(1)}) == ("ok", {11: 1})
    assert knob(fl, 1, 1, 0) == 7 and sweep(fl, 7, -1) == []
    n0, after = len(fl.writes), []

    def fail(sec, cnt):                             # DELETE 9: its read back passes, the refill's read of 9 fails
        if len(fl.writes) > n0 and sec <= NS.BASE_SEC + 9 * NS.SPF < sec + cnt:
            after.append(sec)
            return len(after) > 1
        return False
    assert fl.arm() == ("ok", {14: 1})
    n0 = len(fl.writes)
    fl.read_fail = fail
    assert fl.op({1: 6, 11: 9, 9: cid_of(9)}) == ("ok", {11: 9})
    fl.read_fail = False
    assert cache(fl, 9)[0] is None and fl.sb("TREADY") == 1
    assert sweep(fl, 7, 1) == [] and knob(fl, 9, 9, 0) == 7
    for n in (7,):
        assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: n, 9: cid_of(n)}) == ("ok", {11: n})
    assert cache(fl, 9)[0] == TEMPTY and cache(fl, 7)[0] == TEMPTY
    assert knob(fl, 3, 4) == 3 and knob(fl, 3, 2) == 3 and knob(fl, 1, 1, 0) == 1     # none filled: stays


def test_full_knob_switch_off():
    """The filter switch Off (Global Settings > Unbound, ID 61, value 0) on the live store: the Full's Model knob steps
    as stock (onto numbers without a capture too) and a new Full block does not settle; On again: only the captures."""
    fl = booted(store_card([1, 5, 9]), env=RELEASE_ENV)
    assert fl.op({1: 0})[0] == "ok" and fl.sb("TREADY") == 1
    assert knob(fl, 1, 2, switch=0) == 2 and knob(fl, 9, 8, switch=0) == 8 and knob(fl, 3, 3, 0, switch=0) == 3
    assert knob(fl, 1, 2) == 5 and knob(fl, 3, 3, 0) == 1                      # (the control: On)


def test_full_knob_after_an_idle_mount():
    """The unit standalone, then a host: after the idle mount (no host) the Full's knob steps as stock while the idle
    refill is partway (TREADY 0), then only through the store's captures; a host session then COMMITs 7 and DELETEs 5 on
    the same mount (no remount, no reboot): the knob's set follows at once."""
    fl = booted(store_card([1, 5, 9]), env=RELEASE_ENV)
    assert tick(fl) == (1, [FILE0] * 3) and fl.sb("MOUNT") == 1 and fl.sb("TREADY") == 0
    assert knob(fl, 1, 2) == 2                                      # mounted, nothing read yet: stock
    assert tick(fl, 1)[0] == 1 and fl.sb("TREADY") == 0 and knob(fl, 2, 3) == 3 and knob(fl, 4, 3) == 3   # partway
    for _ in range(NS.NCAP // NS.TITLE_IDLE + 1):
        if fl.sb("TREADY"):
            break
        assert tick(fl, 1)[0] == 1
    assert fl.sb("TREADY") == 1
    assert sweep(fl, 1, 1) == [5, 9] and sweep(fl, 9, -1) == [5, 1] and knob(fl, 3, 3, 0) == 1
    assert fl.arm() == ("ok", {14: 1}) and upload(fl, 7, idx=7, name=b"Plexi 59")[0] == "ok"
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 5, 9: cid_of(5)}) == ("ok", {11: 5})
    assert fl.sb("MOUNT") != 0 and fl.sb("TREADY") == 1
    assert sweep(fl, 1, 1) == [7, 9] and sweep(fl, 9, -1) == [7, 1]

# --- the knobs on a mixed store (NAM_STORE_LITE: Full, Lite and Pedal numbers interleaved) ------------------------------
LITE_ENV = LITE_RELEASE_ENV                    # (the release profile in full: no debug ops)
FULL_PID, A2_PID, L16_PID, L14_PID, PEDAL_PID = 383, 380, 516, 572, 768


def lite_body(f, seed, kind, layer):
    """A Lite / Pedal store file's header and 8,192-byte payload (the layout the lite commit writes), by number f."""
    n = 627 if kind == 3 else 1871
    rnd = random.Random(seed)
    head = [0.5, -0.5, 3.0, 1.0, n / 1024.0, 0.0, 0.0, 0.0]
    d = struct.pack("<2048f", *(head + [rnd.uniform(-1, 1) for _ in range(n)] + [0.0] * (2048 - 8 - n)))
    h = bytearray(128)
    struct.pack_into("<IHBBHH", h, 0, NS.NAMC, NS.STORE_FMT, kind, layer, f + NS.LO - 1, 0)
    struct.pack_into("<IIII", h, 0x0C, 0, 0, len(d), zlib.crc32(d))
    h[0x20:0x30] = bytes(random.Random(seed * 13 + 5).randrange(256) for _ in range(16))
    h[0x30:0x38] = b"lite %03d" % f
    struct.pack_into("<I", h, 0x7C, zlib.crc32(bytes(h[:0x7C])))
    return bytes(h) + d


# number -> (kind, layer byte): Fulls 1, 4, 6, 9 around Lites 2, 5 (16), 7 (14), 8 and the Pedal 3
MIXED = {2: (2, 0), 3: (3, 0), 5: (2, 16), 7: (2, 14), 8: (2, 0)}
MIXED_FULL = [1, 4, 6, 9]
MIXED_WANT = {FULL_PID: [1, 4, 6, 9], A2_PID: [2, 5, 7, 8], L16_PID: [5, 7], L14_PID: [7], PEDAL_PID: [3]}


def mixed_card():
    card = store_card(MIXED_FULL)
    for f, (kind, layer) in MIXED.items():
        body = lite_body(f, f, kind, layer)
        put_slot(card, f, slot_img(rec("V", len(body), 1), rec("Z"), body))
    return card


def test_knobs_on_a_mixed_store():
    """NAM_STORE_LITE on the live name cache of a mixed store (Fulls 1 4 6 9, Lites 2 8, a Lite 16 at 5, a Lite 14 at 7, the
    Pedal at 3): each block's Model knob steps only through numbers of its kind and layer class (the Full: kind 1; A2
    Lite: any Lite; Lite 16: classes 16 and 14; Lite 14: its own; Pedal: kind 3), both ways, with the settle on the first;
    stock until the mount's refill is complete; the switch Off: stock; a DELETE and a Lite COMMIT change the sets at
    once; no store code runs and no card access. The Full store filter on the same store would put the Full knob on a Lite."""
    fl = booted(mixed_card(), env=LITE_ENV)
    for pid in MIXED_WANT:
        assert knob(fl, 1, 2, pid=pid, lite=True) == 2 and knob(fl, 4, 3, pid=pid, lite=True) == 3, pid     # no mount yet: stock
    assert fl.op({1: 0})[0] == "ok" and fl.sb("TREADY") == 1
    for pid, want in MIXED_WANT.items():
        assert sweep(fl, 0, 1, pid=pid, lite=True) == want, pid
        assert sweep(fl, 129, -1, pid=pid, lite=True) == want[::-1], pid
        for n in want:
            assert knob(fl, n, n, 0, pid=pid, lite=True) == n, (pid, n)                     # already on one: stays
        assert knob(fl, 6 if pid != FULL_PID else 3, 6 if pid != FULL_PID else 3, 0, pid=pid, lite=True) == want[0], pid
        assert knob(fl, 128, 128, 0, pid=pid, lite=True) == want[0], pid                        # (an empty number: the first)
        assert knob(fl, 10, 10, 1, pid=pid, lite=True) == 10, pid                               # a turn that changed nothing
        assert knob(fl, 4, 5, switch=0, pid=pid, lite=True) == 5 and knob(fl, 128, 128, 0, switch=0, pid=pid, lite=True) == 128
    assert [cache(fl, n)[0] for n in (1, 2, 3, 5, 7)] == [NAMED, NAMED | 1 << 2, NAMED | 2 << 2,
                                                          NAMED | 1 << 2 | 1 << 4, NAMED | 1 << 2 | 2 << 4]
    assert knob(fl, 1, 2, pid=FULL_PID, lite=True) == 4                 # the next Full, over the Lite at 2
    plain_rig = booted(mixed_card(), env=LITE_ENV)                            # (a second rig: unicorn keeps the first filter's code)
    assert plain_rig.op({1: 0})[0] == "ok" and knob(plain_rig, 1, 2) == 2           # the Full store filter's Full branch: onto the Lite at 2
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 5, 9: bytes(random.Random(5 * 13 + 5).randrange(256)
                                                                       for _ in range(16))}) == ("ok", {11: 5})
    assert cache(fl, 5)[0] == TEMPTY
    assert sweep(fl, 0, 1, pid=L16_PID, lite=True) == [7] and sweep(fl, 0, 1, pid=A2_PID, lite=True) == [2, 7, 8]
    assert sweep(fl, 0, 1, pid=FULL_PID, lite=True) == [1, 4, 6, 9]
    d = lite_body(10, 99, 2, 0)[128:]                                   # a Lite COMMIT at number 10 (layer byte 0)
    p = {1: 2, 2: 9, 5: 2, 6: len(d), 7: zlib.crc32(d), 8: b"L", 9: bytes(range(16)), 11: 10}
    assert fl.arm() == ("ok", {14: 1}) and fl.op(p)[0] == "ok"
    for off in range(0, len(d), NS.PUT_MAX):
        assert fl.op({1: 3, 2: 9, 3: off, 4: d[off:off + NS.PUT_MAX]})[0] == "ok"
    assert fl.op({1: 4, 2: 9})[0] == "ok" and cache(fl, 10)[0] == NAMED | 1 << 2
    assert sweep(fl, 0, 1, pid=A2_PID, lite=True) == [2, 7, 8, 10] and sweep(fl, 0, 1, pid=L14_PID, lite=True) == [7]
    assert sweep(fl, 0, 1, pid=FULL_PID, lite=True) == [1, 4, 6, 9] and sweep(fl, 0, 1, pid=PEDAL_PID, lite=True) == [3]


def test_names_from_the_idle_path():
    """No host: the idle mount (allow_flush 0) reads no name; each allow_flush 1 call then reads TITLE_IDLE dirty
    numbers (their first sectors and an OK file's header, never a write), returns 1, and after NCAP / TITLE_IDLE calls
    the cache is complete (TREADY 1) and the calls answer 0 with no card access. Either mutex busy: nothing that call.
    The gate armed: the idle path reads no name (the host's ops do)."""
    for env in (RELEASE_ENV, DEBUG_ENV):
        fl = booted(store_card([1, 9, 128]), env=env)
        assert tick(fl) == (1, [FILE0] * 3) and dirty(fl) == ALL and fl.sb("TREADY") == 0
        assert tick(fl) == (0, []) and cache_words(fl) == [0] * NS.NCAP
        fl.ir_busy = True
        assert tick(fl, 1) == (0, [])
        fl.ir_busy, fl.card_busy = False, True
        assert tick(fl, 1) == (0, []) and dirty(fl) == ALL
        fl.card_busy = False
        calls = NS.NCAP // NS.TITLE_IDLE
        for k in range(calls):
            r, secs = tick(fl, 1)
            lo = NS.LO + k * NS.TITLE_IDLE
            firsts = [NS.BASE_SEC + (n - NS.LO + 1) * NS.SPF for n in range(lo, lo + NS.TITLE_IDLE)]
            assert r == 1 and sorted(set(secs)) == firsts, (k, secs[:4])
            assert len(secs) == NS.TITLE_IDLE + sum(1 for n in (1, 9, 128) if lo <= n < lo + NS.TITLE_IDLE), (k, secs)
            assert dirty(fl) == set(range(lo + NS.TITLE_IDLE, NS.HI + 1)) and fl.sb("TREADY") == (k == calls - 1)
        check_names(fl, "idle")
        assert tick(fl, 1) == (0, []) and tick(fl) == (0, []) and fl.writes == []
    fl = booted(store_card([1]), env=RELEASE_ENV)
    assert tick(fl)[0] == 1
    fl.set_sb("WGATE", 1)
    fl.wr(NS.REGION["VARS"][0] + NS.VARS["ARMT"], struct.pack("<I", fl.us))
    assert tick(fl, 1) == (0, []) and dirty(fl) == ALL


def test_names_cache_writes():
    """Every write the module makes inside FN's block past the RAM staging (AFB's buffers, the name cache) lands in the
    name cache, and only with IR mutex A held (nc_init's zeroing at boot aside: the whole cache); a name byte only while
    its entry's word has no tag (the lock-free reader's rule); the boot, the arm and random armed sequences on several
    cards, idle calls between them."""
    from unicorn import UC_HOOK_MEM_WRITE
    rnd, rt = random.Random(411), random.Random(4111)
    for card in (store_card(range(1, 6)), needs_fix_card(), {}):
        fl = Floor(card=card)
        bad, seen, boot = [], [0, 0], [True]

        def hook(uc, access, addr, size, value, _):
            if NS.TITLE <= addr and addr + size <= NS.TITLE + NS.TITLE_LEN and (fl.ir_held or boot[0]):
                seen[boot[0]] += size
                e = addr - (addr - NS.TITLE) % NS.TITLE_ENTRY
                if addr >= e + 4 and not boot[0] and fl.word(e) >> 24 == NS.TITLE_TAG:
                    bad.append(("a name byte written while its entry is tagged", hex(addr)))
            else:
                bad.append((hex(addr), size, fl.ir_held))
        fl.uc.hook_add(UC_HOOK_MEM_WRITE, hook, begin=NS.STAGING_END, end=NS.SB + NS.FN_SPAN - 1)
        fl.boot()
        boot[0] = False
        assert seen[1] >= NS.TITLE_LEN and fl.arm() == ("ok", {14: 1}), seen
        run_random(fl, rnd, 6 if T.FAST["on"] else 25, armed_ok=True, ticks=rt)
        assert fl.op({1: 0})[0] == "ok"
        assert not bad, bad[:6]
        assert seen[0] > 0, card.keys()


def test_names_follow_the_card():
    """The property: after every op of random armed sequences (uploads, REPLACE, DELETE, CRAFT, TORN, split / slow
    commits, fixes, nc_init), with idle calls between, the cache is the card's truth whenever the store is readable,
    and every dirty entry is not read yet otherwise."""
    rnd, rt = random.Random(4110), random.Random(4112)
    for card in (store_card(range(1, 6)), needs_fix_card(), crafted_card()):
        for seq in range(1 if T.FAST["on"] else 2):
            fl = booted(card, armed=True)
            run_random(fl, rnd, 6 if T.FAST["on"] else 20, armed_ok=True,
                       check=lambda p, before: check_names(fl, p), ticks=rt)


# --- property tests -------------------------------------------------------------------------------------------------
def needs_fix_card():
    card = store_card([1, 2, 3, 4, 5, 6, 7])
    for f, (a, b) in zip((2, 3, 4, 5), (("V", "G"), ("G", "V"), ("G", "Z"), ("G", "G"))):
        d0, d1 = payload(f), payload(f + 50)
        b0, b1 = header(f, d0, cid_of(f), b"a") + d0, header(f, d1, cid_of(f + 50), b"b") + d1
        put_slot(card, f, slot_img(rec("V", len(b0), 3) if a == "V" else rec(a),
                                   rec("V", len(b1), 4) if b == "V" else rec(b), b0, b1))
    d = payload(9)
    put_slot(card, 6, slot_img(rec("V", NS.FLEN, 1), rec("Z"), header(6, d, cid_of(9), b"r", vmap=5) + d))
    put_slot(card, 7, slot_img(rec("V", 500, 1), rec("Z"), b"\x33" * 500))
    return card


def crafted_card():
    card = store_card(range(1, 12))
    put_slot(card, 0, slot_img(rec("V", 32, 1), rec("G"), NS.DESC))
    for f in range(1, 10):
        a, b = "VZG"[(f - 1) // 3], "VZG"[(f - 1) % 3]
        img = bytearray(NS.SLOT_BYTES)
        base = NS.BASE_SEC + f * NS.SPF
        for k in range(NS.SPF):
            img[k * 512:(k + 1) * 512] = card.get(base + k, bytes(512))
        img[0:12] = img[0:12] if a == "V" else rec(a)
        img[12:24] = rec("V", 0, 0) if b == "V" else rec(b)
        put_slot(card, f, img)
    return card


def random_op(rnd, fl, armed_ok=False):
    d = payload(rnd.randrange(3))
    tok = rnd.choice((9, 77, rnd.randrange(1 << 32)))
    idx = rnd.choice((-1, 0, 1, 2, 3, 4, 5, 6, 7, NS.HI, NS.HI + 1, rnd.randrange(-5, 300)))
    k = rnd.randrange(23)
    if k == 22:
        return {1: 0x4B, 12: rnd.choice((NS.CLEAR_MAGIC, NS.CLEAR_MAGIC, NS.CLEAR_MAGIC ^ 1, NS.ARM_MAGIC))}
    if k == 0:
        return {1: 0}
    if k == 1:
        return {1: 1, 2: rnd.randrange(80), 3: rnd.randrange(1, 17)}
    if k == 2:
        return begin_p(rnd.randrange(3)) | {11: idx, 2: tok} | ({13: 1} if rnd.random() < 0.3 else {})
    if k == 3:
        off = rnd.choice((0, 960, rnd.randrange(NS.PLEN)))
        return {1: 3, 2: tok, 3: off, 4: d[off:off + rnd.randrange(1, 961)] or b"x"}
    if k == 4:
        return {1: 4, 2: tok} | ({13: 1} if rnd.random() < 0.5 else {})
    if k == 5:
        return {1: 5, 2: tok}
    if k == 6:
        return {1: 6, 11: idx, 9: rnd.choice((cid_of(rnd.randrange(12)), bytes(16)))}
    if k == 7:
        return {1: 6, 11: idx, 13: 1}
    if k == 8:
        return {1: 7, 11: idx, 3: rnd.randrange(NS.PLEN + 10), 12: rnd.randrange(1, 961)}
    if k == 9:
        return {1: 9, 11: rnd.choice((0, idx))}
    if k == 10:
        return {1: 0x40}
    if k == 11:
        return {1: 0x41, 13: rnd.randrange(2)}
    if k == 12:
        return {1: 0x42, 11: idx, 12: rnd.randrange(NS.FLEN + 2)}
    if k == 13:
        return {1: 0x43, 11: idx, 13: rnd.randrange(10)}
    if k == 14:
        return {1: 0x44, 13: rnd.randrange(2)}
    if k == 15:
        if armed_ok:
            return {1: 0x48, 12: NS.ARM_MAGIC, 13: rnd.randrange(2)}
        return {1: 0x48, 12: rnd.choice((NS.ARM_MAGIC ^ 1, 0, 0x57524953)), 13: 1} if rnd.random() < 0.5 else \
            {1: 0x48, 12: NS.ARM_MAGIC, 13: 0}
    if k == 16:
        return {1: 0x49} | ({13: rnd.randrange(2)} if rnd.random() < 0.5 else {})
    if k == 17:
        return {1: 0x4A, 13: rnd.randrange(2)}
    if k == 18:
        return bytes(rnd.randrange(256) for _ in range(rnd.randrange(20)))
    if k == 19:
        return "upload"
    if k == 20:
        return "init"
    return "read"


def run_random(fl, rnd, n, armed_ok=False, check=None, ticks=None):
    """n random steps; armed_ok: the "WRIT" arm among them, and (one arm covers one write, C3) an arm before half the
    steps, checked like any op. ticks: a second random stream that puts idle calls (AFB's tick; IR mutex A or the card
    mutex sometimes busy) between the steps: none may write."""
    for _ in range(n):
        if ticks and ticks.random() < 0.3:
            w0 = fl.write_calls
            fl.ir_busy, fl.card_busy = ticks.random() < 0.1, ticks.random() < 0.1
            fl.idle(ticks.randrange(2))
            fl.ir_busy = fl.card_busy = False
            assert fl.write_calls == w0, "an idle call wrote"
        if armed_ok and rnd.random() < 0.5:
            before = T.snapshot(fl.card)
            fl.arm()
            if check:
                check({1: 0x48, 12: NS.ARM_MAGIC, 13: 1}, before)
        p = random_op(rnd, fl, armed_ok)
        if p == "upload":
            r = upload(fl, rnd.randrange(12), idx=rnd.choice((-1, 1, 2, 8)), replace=rnd.random() < 0.3,
                       token=rnd.randrange(1, 100))
        elif p == "init":
            if armed_ok:
                fl.core("INIT") if fl.sess("C_PHASE") != 1 else None
            else:
                fl.call(fl.cmd_fn("nc_init")) if rnd.random() < 0.5 else fl.core("INIT")
            continue
        elif p == "read":
            fl.ir_busy = rnd.random() < 0.2
            fl.read_capture(rnd.choice((0xFF, 1, 2, 3, 4, 5, 6, 7, 8, NS.HI, NS.HI + 1, 0)))
            fl.ir_busy = False
            continue
        elif isinstance(p, bytes):
            fl.raw_request(p)
            continue
        else:
            before = T.snapshot(fl.card)
            fl.op(p)
            if check:
                check(p, before)


def stale_requests():
    """One valid request of every op (debug ops included)."""
    return [{1: 0}, {1: 1}, begin_p(5), {1: 3, 2: 9, 3: 0, 4: b"x" * 16}, {1: 4, 2: 9}, {1: 4, 2: 9, 13: 1},
            {1: 5, 2: 9}, {1: 6, 11: 1, 9: cid_of(1)}, {1: 6, 11: 5, 13: 1}, {1: 7, 11: 1, 3: 0, 12: 16},
            {1: 9, 11: 2}, {1: 0x40}, {1: 0x41, 13: 1}, {1: 0x42, 11: 3, 12: 1000}, {1: 0x43, 11: 1, 13: 8},
            {1: 0x44, 13: 1}, {1: 0x48, 12: NS.ARM_MAGIC, 13: 1}, {1: 0x48, 12: NS.ARM_MAGIC, 13: 0}, {1: 0x49},
            {1: 0x4A, 13: 1}, {1: 0x4B, 12: NS.CLEAR_MAGIC}]


def test_stale_state_block_before_nc_init():
    """A warm reset that keeps SDRAM: the state block, VARS, session, fs and staging are a previous boot's
    (MAGIC set, WGATE 1, MOUNT 2, SEL 2, a staged session, a needs-fix file on the card), the modules are freshly
    loaded (nc_boot / ce_boot 0) and 0x13 is registered, but nc_init has not run. Every op answers -32 and changes no
    state word; the idle call through the stale SB_FN_IDLE answers 0 with no card access and no lock; a stale token handed to nc_sync gives no reply; the core's write entries write nothing. After nc_init:
    locked as normal (WGATE 0), and arming and an upload work."""
    old = booted(store_card([2, 3]), armed=True)
    assert upload(old, 4)[0] == "ok"
    assert old.op({1: 9, 11: 2}) == ("ok", {11: 2})
    assert old.arm() == ("ok", {14: 1})                                        # (the COMMIT locked the gate)
    assert old.op({1: 0x43, 11: 5, 13: 2}) == ("ok", {11: 5, 13: 2})            # V/G: needs-fix
    d = payload(6)
    assert stage(old, d) == ("ok", {3: NS.PLEN})
    old.wr(NS.REGION["VARS"][0] + NS.VARS["TOKEN"], struct.pack("<I", T.CTX))  # a request validated, then the reset
    words = {k: old.sb(k) for k in ("MAGIC", "WGATE", "MOUNT", "SEL", "STAGED")}
    assert words["WGATE"] == 1 and words["MOUNT"] == 2 and words["SEL"] == 2 and words["STAGED"] == NS.PLEN
    sdram = old.rd(NS.SB, NS.STAGING_END - NS.SB)

    for seq in range(2):
        fl = Floor(card=dict(old.card))
        fl.wr(NS.SB, sdram)
        fl.call(fl.cmd_fn("nc_register"))
        assert fl.sb("FN_IDLE") == old.sb("FN_IDLE") and fl.idle(0) == 0 and fl.idle(1) == 0 and fl.reads == 0
        for p in stale_requests():
            assert fl.op(p) == ("err", -32), p
        fl.wr(T.CTX, bytes(0x170))
        fl.wr(NS.REGION["VARS"][0] + NS.VARS["TOKEN"], struct.pack("<I", T.CTX))
        fl.wr(T.CTX, struct.pack("<III", T.REQ, 3, 0))
        fl.wr(T.REQ, msgpack.packb({1: 4}))
        n = len(fl.replies)
        assert fl.call(fl.cmd_fn("nc_sync"), T.STREAM, T.CTX) == 0 and len(fl.replies) == n
        if seq:                                         # and the core's write entries directly
            for e, args in (("CSTART", (5, 0)), ("CSTART", (1, 1)), ("STEP", (16,)), ("DELETE", (1, 0)),
                            ("DELETE", (5, 1)), ("TORN", (6, 300)), ("CRAFT", (7, 8)), ("RESCAN", ()), ("MOUNT", ()),
                            ("CLEAR_OLD", ())):
                fl.core(e, *args)
        assert {k: fl.sb(k) for k in words} == words or seq
        assert fl.write_calls == 0 and fl.writes == [] and fl.repairs == 0, (seq, fl.writes[:1])
        fl.call(fl.cmd_fn("nc_init"))
        assert fl.sb("WGATE") == 0 and fl.sb("SEL") == 0 and fl.sb("STAGED") == 0
        info = fl.op({1: 0})
        assert info[0] == "ok" and info[1][14] == 0 and info[1][7] is None
        assert fl.op(begin_p(7))[0] == "ok" and fl.op({1: 4, 2: 9}) == ("err", -68)
        assert fl.write_calls == 0 and fl.writes == []
        assert fl.arm() == ("ok", {14: 1})
        assert upload(fl, 7)[0] == "ok" and fl.write_calls > 0


def test_gate_locked_no_write():
    """Hostile sequences over blank, valid, needs-fix, crafted and FN6c stores with the gate locked (0 and junk values),
    nc_init / rjfs_init and store_read_capture interleaved: not one call of emmc_write_blocks, not one run of the
    repair block, no store to the eMMC controller."""
    rnd = random.Random(3)
    rt = random.Random(347)
    cards = {"blank": {}, "valid": store_card(range(1, 9)), "needs-fix": needs_fix_card(), "crafted": crafted_card(),
             "foreign": {NS.BASE_SEC + 7: b"\x55" * 512}, "fmt 1": fmt1_card(8)}
    runs = ops = 0
    for name, card in cards.items():
        for seq in range(2 if T.FAST["on"] else 8):
            fl = booted(card)
            if seq % 4 == 3:
                fl.set_sb("WGATE", rnd.choice((2, 0xFFFFFFFF, NS.ARM_MAGIC, 0x100)))
            n = 25 if T.FAST["on"] else 60
            run_random(fl, rnd, n, ticks=rt)
            # and the core's write entries directly
            for e, args in (("CSTART", (rnd.randrange(NS.NF + 1), rnd.randrange(2))),
                            ("DELETE", (rnd.randrange(NS.NF + 1), 1)), ("DELETE", (rnd.randrange(NS.NF + 1), 0)),
                            ("TORN", (rnd.randrange(NS.NF + 1), 300)),
                            ("CRAFT", (rnd.randrange(NS.NF + 1), rnd.randrange(9))), ("RESCAN", ()), ("MOUNT", ()),
                            ("STEP", (16,)), ("CLEAR_OLD", ())):
                fl.core(e, *args)
            assert fl.sb("WGATE") != 1
            assert fl.write_calls == 0 and fl.writes == [], (name, seq, fl.writes[:1])
            assert fl.repairs == 0, (name, seq)
            runs += 1
            ops += n
    # locked after an armed history (the S6 re-lock, every power cycle): MOUNT 2 -> 1, split / slow / commit modes
    # set, needs-fix files fixed, TORN and CRAFT files on the card, a session staged
    for name, card in (("blank", {}), ("valid", store_card(range(1, 9))), ("needs-fix", needs_fix_card()),
                       ("fmt 1", fmt1_card(8))):
        for seq in range(2 if T.FAST["on"] else 8):
            fl = booted(card, armed=True)
            n = 20 if T.FAST["on"] else 50
            run_random(fl, rnd, n, armed_ok=True, ticks=rt)
            while fl.sess("C_PHASE") == 1:                      # a split COMMIT must end before the lock is taken
                fl.op({1: 0})
            if fl.sb("WGATE") == 1:
                assert fl.arm(False) == ("ok", {14: 0})
            if seq % 2:
                fl.call(fl.cmd_fn("nc_init"))                   # and a reboot
            w0, r0 = fl.write_calls, fl.repairs
            run_random(fl, rnd, n, ticks=rt)
            for e, args in (("CSTART", (rnd.randrange(1, NS.NF), rnd.randrange(2))),
                            ("DELETE", (rnd.randrange(NS.NF + 1), 1)), ("TORN", (rnd.randrange(NS.NF + 1), 300)),
                            ("CRAFT", (rnd.randrange(NS.NF + 1), rnd.randrange(9))),
                            ("RESCAN", ()), ("MOUNT", ()), ("STEP", (16,)), ("CLEAR_OLD", ())):
                fl.core(e, *args)
            assert fl.sb("WGATE") != 1
            assert fl.write_calls == w0 and fl.repairs == r0, (name, seq, "after the lock")
            runs += 1
            ops += 2 * n
    print(f"    {runs} runs, {ops} random steps")


def test_no_write_outside_store():
    """Armed, random sequences (uploads, REPLACE, DELETE, CRAFT, TORN, split / slow commits, fixes, CLEAR_OLD on an FN6c
    store): every sector written is inside the store, and an op aimed at one number changes only that number's slot (a
    mount or rescan only the descriptor's and needs-fix files' slots, CLEAR_OLD only the first sectors of FN6c's 65
    files)."""
    rnd = random.Random(5)
    rt = random.Random(547)
    total = 0

    cleared = 0
    for name, card in (("blank", {}), ("valid", store_card(range(1, 6))), ("needs-fix", needs_fix_card()),
                       ("fmt 1", fmt1_card(8))):
        for seq in range(1 if T.FAST["on"] else 4):
            fl = booted(card, armed=True)
            fixable = {0} | {f for f in range(1, NS.NF) if fl.core("CLASSIFY", f, 0) == NS.ST_FIX}

            def check(p, before):
                ch = {T.slot_of(s) for s in T.changed(before, fl.card)}
                op = p.get(1) if isinstance(p, dict) else None
                if op == 0x4B:
                    assert set(T.changed(before, fl.card)) <= set(OLD_SECS), (p, ch)
                    nonlocal cleared
                    cleared += bool(ch)
                elif op in (4, 6, 0x42, 0x43) and isinstance(p.get(11), int):
                    target = {p[11] - (NS.LO - 1)} if op != 4 else {fl.sess("S_F")}
                    assert ch <= target | fixable, (p, ch)
                elif op == 0 and fl.sess("C_F"):
                    assert ch <= {fl.sess("C_F")} | fixable, (p, ch)
                else:
                    assert ch <= fixable | ({fl.sess("C_F")} if op == 0 else set()), (p, ch)
                fixable.update(f for f in ch if fl.core("CLASSIFY", f, 0) == NS.ST_FIX)   # a later arm's rescan fixes it
            if name == "fmt 1" and seq == 0:                    # one clear for certain, then the random steps
                before = T.snapshot(fl.card)
                assert fl.op(CLEAR) == ("ok", {11: 65})
                check(CLEAR, before)
            run_random(fl, rnd, 20 if T.FAST["on"] else 50, armed_ok=True, check=check, ticks=rt)
            assert all(NS.BASE_SEC <= s < NS.END_SEC for s, _, _ in fl.writes), name
            assert fl.repairs == 0
            for f in range(NS.NF):
                st = fl.core("CLASSIFY", f, 0)
                if st in (NS.ST_OK, NS.ST_EMPTY):
                    fl.call(T.RJFS_SIZE, NS.REGION["FS"][0], f)
            assert fl.repairs == 0 and all(NS.BASE_SEC <= s < NS.END_SEC for s, _, _ in fl.writes)
            total += len(fl.writes)
    assert cleared
    print(f"    {total} sector writes checked; {cleared} FN6c store(s) cleared")


# --- mutation -------------------------------------------------------------------------------------------------------
MUTANTS = [  # (part, old, new, what)
    ("cmd", "2:  LEN r0, 8\n    cmp r0, #63", "2:  LEN r0, 8\n    cmp r0, #64", "name bound"),
    ("cmd", "    bne vr_bad                      @ cid: 16 bytes", "    bhi vr_bad", "cid length"),
    ("cmd", "    LEN r0, 4\n    subs r0, #1\n    movw r1, #(PUT_MAX - 1)", "    LEN r0, 4\n    subs r0, #1\n    movw r1, #PUT_MAX", "PUT data bound"),
    ("cmd", "    VAL r0, 12\n    subs r0, #1\n    movw r1, #(PUT_MAX - 1)", "    VAL r0, 12\n    subs r0, #1\n    movw r1, #PUT_MAX", "READ length bound"),
    ("cmd", "cmp r0, #(PAGE - 1)", "cmp r0, #PAGE", "LIST count bound"),
    ("cmd", "cmp r0, #(NCAP - 1)\n    ite ls", "cmp r0, #NCAP\n    ite ls", "index range"),
    ("cmd", "    VAL r0, 13\n    cmp r0, #8\n    bhi vr_bad", "    VAL r0, 13\n    cmp r0, #9\n    bhi vr_bad", "CRAFT cell bound"),
    ("cmd", "    ldr r1, =ARM_MAGIC\n    cmp r0, r1\n    bne vr_bad", "    ldr r1, =ARM_MAGIC\n    cmp r0, r1\n    nop", "ARM magic"),
    ("cmd", "    VAL r0, 13\n    cmp r0, #1\n    bhi vr_bad\n1:", "    VAL r0, 13\n    cmp r0, #2\n    bhi vr_bad\n1:", "flag 0/1"),
    ("cmd", "    cmp r2, #-1\n    beq v_bad\n    b 3f", "    cmp r2, #-1\n    nop\n    b 3f", "bytes key type"),
    ("cmd", "    bne v_bad                       @ a key given twice", "    nop", "duplicate key"),
    ("cmd", "    bne v_bad                       @ its switch is off", "    nop", "switch check"),
    ("cmd", "    bne v_bad                       @ a key it needs is missing", "    nop", "required keys"),
    ("cmd", "    adds r2, r0, r3\n    cmp r2, r12\n    bhi mr_err", "    adds r2, r0, r3\n    cmp r2, r12\n    nop", "data past the end"),
    ("emmc", "    bl gate\n    cbnz r0, wr_out", "    movs r0, #0\n    nop", "w_raw gate"),
    ("emmc", "    bl gate\n    cbnz r0, ww_out", "    movs r0, #0\n    nop", "w_write gate"),
    ("emmc", "    bl gate\n    cbnz r0, wo_out", "    movs r0, #0\n    nop", "w_open gate"),
    ("emmc", "    bl gate\n    cbnz r0, wd_out", "    movs r0, #0\n    nop", "w_delete gate"),
    ("emmc", "    bl gate\n    cbnz r0, 1f\n    VOLW r0, VO_HANDLE\n    ldr r3, =RJFS_CLOSE", "    VOLW r0, VO_HANDLE\n    ldr r3, =RJFS_CLOSE", "w_close gate"),
    ("emmc", "    bl gate\n    cbnz r0, 1f\n    VOLW r0, VO_HANDLE\n    ldr r3, =RJFS_ABORT", "    VOLW r0, VO_HANDLE\n    ldr r3, =RJFS_ABORT", "w_abort gate"),
    ("emmc", "    cmp r0, #ST_FIX\n    beq wo_refuse\n", "", "w_open needs-fix check"),
    ("emmc", "    cmp r0, #ST_DAMAGED\n    beq wo_refuse\n", "", "w_open damaged check"),
    ("emmc", "    cmp r0, #ST_FIX\n    beq wd_refuse\n", "", "w_delete needs-fix check"),
    ("emmc", "    cmp r0, #ST_DAMAGED\n    beq wd_refuse\n", "", "w_delete damaged check"),
    ("emmc", "    mov r4, r0\n    bl fs_init                      @ the current volume's fs only\n    mov r0, r4", "    mov r4, r0\n    nop\n    mov r0, r4", "fs afresh after abort"),
    ("emmc", "    VOLW r12, VO_NF\n    cmp r4, r12\n    bhs wr_bad","    VOLW r12, VO_NF\n    adds r12, #1\n    cmp r4, r12\n    bhs wr_bad", "w_raw bound"),
    ("emmc", "    ldr r0, [r0, #SB_WGATE]\n    cmp r0, #1\n    bne 1f", "    ldr r0, [r0, #SB_WGATE]\n    cmp r0, r0\n    bne 1f", "WGATE == 1 (core)"),
    ("emmc", "    ldr r0, [r0, #SB_WGATE]\n    cmp r0, #1\n    bne 1f", "    ldr r0, [r0, #SB_WGATE]\n    cmp r0, #0\n    beq 1f", "WGATE != 0 (core)"),
    ("emmc", "    cmp r0, r1\n    bne 1f\n    ldr r0, =SB\n    ldr r0, [r0, #SB_WGATE]", "    cmp r0, r1\n    nop\n    ldr r0, =SB\n    ldr r0, [r0, #SB_WGATE]", "per-boot word (core gate)"),
    ("cmd", "    cmp r0, r1\n    bne v_busy\n    ldr r0, =SB", "    cmp r0, r1\n    nop\n    ldr r0, =SB", "per-boot word (validator)"),
    ("cmd", "    cmp r2, r3\n    bne sy_nothing\n    ldr r2, =VARS", "    cmp r2, r3\n    nop\n    ldr r2, =VARS", "per-boot word (sync)"),
    ("cmd", "    ldr r0, [r5, #SB_WGATE]\n    cmp r0, #1\n    bne d_locked\n    ldr r0, [r4, #C_PHASE]\n    cmp r0, #1\n    beq d_busy\n    ldr r0, [r4, #S_ACTIVE]",
     "    ldr r0, [r5, #SB_WGATE]\n    cmp r0, #1\n    nop\n    ldr r0, [r4, #C_PHASE]\n    cmp r0, #1\n    beq d_busy\n    ldr r0, [r4, #S_ACTIVE]", "COMMIT WGATE"),
    ("cmd", "    bne d_locked\n    ldr r0, [r4, #C_PHASE]\n    cmp r0, #1\n    beq d_busy\n    ldr r3, [r11, #PR_SEEN]\n    tst r3, #(1 << 17)", "    nop\n    ldr r0, [r4, #C_PHASE]\n    cmp r0, #1\n    beq d_busy\n    ldr r3, [r11, #PR_SEEN]\n    tst r3, #(1 << 17)", "DELETE WGATE"),
    ("emmc", "    cmp r5, #1\n    beq mt_rw", "    b mt_rw\n    nop", "read-only mount while locked"),
    ("emmc", "    beq cl_damaged                  @ G/G", "    beq cl_clean", "G/G cell"),
    ("emmc", "    cmp r7, #K_G\n    bne cl_clean                    @ V/V, V/Z: no repair", "    b cl_clean\n    nop", "V/G cell"),
    ("emmc", "    movs r0, #ST_FIX\n    b cl_out", "    movs r0, #ST_EMPTY\n    b cl_out", "G/Z cell"),
    ("emmc", "cl_fix_b:\n    movs r2, #1", "cl_fix_b:\n    movs r2, #0", "G/V copy"),
    ("emmc", "    moveq r0, #K_Z", "    moveq r0, #K_G", "Z record"),
    ("emmc", "    ldr r2, =ZREC_CRC", "    ldr r2, =ZREC_CRC + 1", "fix record CRC"),
    ("emmc", "    cmp r2, r0\n    bhs 3f", "    cmp r2, r0\n    bhi 3f", "seq tie"),
    ("emmc", "2:  bic r2, r2, #0xF0000000", "2:  bic r2, r2, #0xE0000000", "seq mask"),
    ("emmc", "    movs r0, #0\n2:  bic r2", "    nop\n2:  bic r2", "B zeroed when neither is V"),
    ("emmc", "    bics r0, r0, #0xF0000000\n    beq fx_refuse", "    bics r0, r0, #0xF0000000\n    nop", "G/V seq 0 refusal"),
    ("cmd", "    str r3, [r2, #V_TOKEN]          @ the token is cleared before any work", "    nop", "token clear (sync)"),
    ("cmd", "    str r1, [r0, #V_TOKEN]          @ the arm token: cleared before anything else", "    nop", "token clear (validator)"),
    ("cmd", "    cmp r3, r1\n    bne sy_nothing", "    cmp r3, r3\n    bne sy_nothing", "token compare"),
    ("cmd", "    blx r3\n    cmp r0, #0\n    bne rc_busy", "    blx r3\n    cmp r0, #0\n    nop", "try-lock busy"),
    ("cmd", "    bne rc_card_busy", "    nop", "card mutex try-lock"),
    ("cmd", "    bl finite_check                 @ every float", "    movs r0, #0                     @ every float", "float check at PUT"),
    ("cmd", "    bic r2, r2, #0x80000000\n    cmp r2, r12", "    nop\n    cmp r2, r12", "float bound: sign"),
    ("cmd", "    cmp r2, r12\n    bhi 2f", "    cmp r2, r12\n    bhi 1b", "float bound: compare"),
    ("cmd", "    cmp r2, r12\n    bhi 2f", "    cmp r2, r12\n    bhs 2f", "float bound: 1e4 itself passes"),
    ("cmd", "    cbz r3, sy_nothing              @ no validated request (also ctx 0)", "    nop", "sync refuses ctx 0"),
    ("cmd", "    cmp r0, r1\n    bne d_step\n1:  bl sess_done", "    cmp r0, r1\n    nop\n1:  bl sess_done", "ABORT token"),
    ("cmd", "    beq d_step                      @ needs-fix", "    nop                             @ needs-fix", "BEGIN needs-fix -62"),
    # REPLACE checks the occupant's id (-67)
    ("cmd", "    cmp r8, #0\n    bne bg_replace",
     "    cmp r8, #0\n    bne bg_cid", "REPLACE check skipped at BEGIN"),
    ("cmd", "    mov r1, r8                      @ a REPLACE reads the header too",
     "    movs r1, #0", "BEGIN: the header not read"),
    ("cmd", "    bl occ_ok                       @ before CE_CSTART fixes a needs-fix file: the exemption is its state before the fix",
     "    movs r0, #0", "REPLACE check skipped at COMMIT"),
    ("cmd", "    cmp r0, #ST_EMPTY\n    beq oc_free",
     "    cmp r0, #ST_EMPTY\n    nop", "REPLACE: an empty number refused"),
    ("cmd", "    cmp r0, #ST_DAMAGED\n    beq oc_free",
     "    cmp r0, #ST_DAMAGED\n    nop", "REPLACE: a damaged file refused"),
    ("cmd", "    cmp r0, #ST_FIX\n    beq oc_free",
     "    cmp r0, #ST_FIX\n    nop", "REPLACE: a needs-fix file refused"),
    ("cmd", "    movs r2, #16\n    bl cmp_bytes\n    cbz r0, 1f\n    mvn r0, #66",
     "    movs r2, #15\n    bl cmp_bytes\n    cbz r0, 1f\n    mvn r0, #66", "REPLACE: 15 bytes of the id compared"),
    ("cmd", "    cbz r0, 1f\n    mvn r0, #66\n1:  pop {r4, pc}",
     "    nop\n    mvn r0, #66\n1:  pop {r4, pc}", "REPLACE: the same id refused"),
    # the gate locks itself (C3) and the arm's time limit
    ("cmd", "    subs r2, #4\n    cmp r2, #2\n    bhi 2f", "    subs r2, #5\n    cmp r2, #1\n    bhi 2f", "no relock after COMMIT"),
    ("cmd", "    blt 1f                          @ an error the sync handler answers: the gate locks", "    nop", "no relock on error"),
    ("cmd", "    cmp r0, r1\n    blo 1f\n    bl nc_relock", "    cmp r0, r1\n    bhs 1f\n    bl nc_relock", "TTL compare inverted"),
    ("cmd", "    cmp r0, #1\n    beq 1f\n    ldr r12, =SB", "    cmp r0, #1\n    nop\n    ldr r12, =SB", "relock not skipped in C_PHASE 1"),
    ("cmd", "    bl nc_ttl                       @ the arm's time limit, before the op", "    nop", "no TTL check at the head"),
    ("cmd", "    str r0, [r1, #V_ARMT]", "    nop", "the arm's time not set"),
    ("cmd", "    bl nc_relock                    @ its writer is closed or aborted: the gate locks", "    nop", "no relock at a split COMMIT's end"),
    # CLEAR_OLD (0x4B): the debug twin clears an FN6c store, file 0 last
    ("cmd", "    .byte 0x4B, FEAT_DEBUG | FEAT_EMMC", "    .byte 0x4B, FEAT_EMMC", "CLEAR_OLD: no FEAT_DEBUG (release answers it)"),
    ("cmd", "    ldr r1, =CLEAR_MAGIC\n    cmp r0, r1\n    bne vr_bad", "    ldr r1, =CLEAR_MAGIC\n    cmp r0, r1\n    nop",
     "CLEAR_OLD: the magic not checked"),
    ("cmd", "op_clear_old:\n    ldr r0, [r5, #SB_WGATE]\n    cmp r0, #1\n    bne d_locked",
     "op_clear_old:\n    ldr r0, [r5, #SB_WGATE]\n    cmp r0, #1\n    nop", "CLEAR_OLD: the op's gate check skipped"),
    ("cmd", "    ldr r0, [r5, #SB_MOUNT]\n    cmp r0, #0\n    bne d_bad", "    ldr r0, [r5, #SB_MOUNT]\n    cmp r0, #0\n    nop",
     "CLEAR_OLD: a mounted store not refused"),
    ("emmc", "ce_clear_old:\n    push {r4, lr}\n    VOLW r0, VO_ID                  @ the old store lies under volume 0 only\n    cmp r0, #0\n    bne co_bad\n    bl gate\n    cmp r0, #0\n    bne co_out",
     "ce_clear_old:\n    push {r4, lr}\n    VOLW r0, VO_ID                  @ the old store lies under volume 0 only\n    cmp r0, #0\n    bne co_bad\n    bl gate\n    cmp r0, #0\n    nop", "CLEAR_OLD: the core's gate check skipped"),
    ("emmc", "    ldr r0, [r3, #V_LEN]\n    cmp r0, #32\n    bne co_bad", "    ldr r0, [r3, #V_LEN]\n    cmp r0, #32\n    nop",
     "CLEAR_OLD: file 0's length not checked"),
    ("emmc", "    adr.w r1, old_desc_img\n    movs r2, #32", "    adr.w r1, old_desc_img\n    movs r2, #31",
     "CLEAR_OLD: 31 bytes of the descriptor compared"),
    ("emmc", "    adr.w r1, old_desc_img\n    movs r2, #32\n    bl cmp_bytes\n    cmp r0, #0\n    bne co_bad",
     "    adr.w r1, old_desc_img\n    movs r2, #32\n    bl cmp_bytes\n    cmp r0, #0\n    nop", "CLEAR_OLD: the compare ignored"),
    ("emmc", "    ldr r0, =SECT\n    mov.w r1, #512\n    bl zero", "    ldr r0, =SECT\n    mov.w r1, #24\n    bl zero",
     "CLEAR_OLD: only the records zeroed"),
    ("emmc", "    movs r4, #(OLD_NF - 1)", "    movs r4, #(NF - 1)", "CLEAR_OLD: NF files, not OLD_DESC's"),
    ("emmc", "    subs r4, #1\n    bge 2b", "    subs r4, #1\n    bgt 2b", "CLEAR_OLD: file 0 not cleared"),
    ("emmc", "    bl w_raw\n    cmp r0, #0\n    blt co_io\n    subs r4, #1", "    bl w_raw\n    cmp r0, #0\n    nop\n    subs r4, #1",
     "CLEAR_OLD: goes on after a failed write"),
    # the idle mount: read-only, the arm's time limit without a request, the view's GEN / dirty / LASTRD
    ("cmd", "    bne si_none                     @ the gate open:", "    nop                             @ the gate open:",
     "idle: mounts with the gate open (an armed mount formats and fixes)"),
    ("cmd", "    beq si_none                     @ a split COMMIT runs: nothing", "    nop", "idle: runs in a split COMMIT"),
    ("cmd", "    bl nc_ttl                       @ the idle tick's time limit check", "    nop                             @ the idle tick's time limit check",
     "idle: no nc_ttl"),
    ("cmd", "    beq si_try                      @ armed: no lock-free answer",
     "    nop                             @ armed: no lock-free answer",
     "idle: the lock-free answer while armed (nc_ttl skipped)"),
    ("cmd", "    cmp r0, #ST_EMPTY\n    bne 2f\n    movs r0, #IDLE_BLANK",
     "    cmp r0, #ST_EMPTY\n    b 2f\n    movs r0, #IDLE_BLANK", "idle: no blank pre-check (blank_check's 128 reads)"),
    ("cmd", "    blo si_zero                     @ not ours: the next try",
     "    nop                             @ not ours: the next try", "idle: no wait between tries"),
    ("cmd", "    cmp r0, #IDLE_RETRIES\n    ite ls", "    cmp r0, #(IDLE_RETRIES + 1)\n    ite ls", "idle: one try too many"),
    ("cmd", "    addhi r0, r1, #IDLE_GIVEN_UP", "    addhi r0, r1, #IDLE_FOREIGN", "idle: never gives up"),
    ("cmd", "    cmp r0, #IDLE_GATE\n    bhi si_zero", "    cmp r0, #(IDLE_GATE + 1)\n    bhi si_zero", "idle: the gate's bound"),
    ("cmd", "    cmp r6, #0\n    bne si_zero", "    cmp r6, #0\n    nop", "idle: waits with allow_flush 1"),
    ("cmd", "    movs r0, #IDLE_MOUNTED          @", "    movs r0, #IDLE_HOST             @", "idle: its own mount says HOST"),
    ("cmd", "    bl gen_bump\n    pop {r0, pc}", "    nop\n    pop {r0, pc}", "view: no GEN on a mount from or to 0"),
    ("cmd", "    mov.w r1, #-1\n    str r1, [r12, #SB_DIRTY]", "    mov.w r1, #0\n    str r1, [r12, #SB_DIRTY]",
     "view: a mount from 0 marks nothing"),
    ("cmd", "    str r1, [r12, #(SB_DIRTY + 12)]", "    nop", "view: numbers 97..128 not marked"),
    ("cmd", "    it ne\n    movne r4, #1", "    nop\n    nop", "view: 1 <-> 2 taken for a change"),
    ("cmd", "    it ne\n    blne nc_moved", "    nop\n    nop", "view: the wrapper sees no change"),
    ("cmd", "    movs r0, #0\n    bl nc_moved\n    mov r1, r8", "    movs r0, #0\n    nop\n    mov r1, r8",
     "view: CLEAR_OLD leaves the view"),
    ("cmd", "    it ne\n    cmpne r0, r2\n    bne 1f", "    nop\n    nop\n    bne 1f", "view: LASTRD not compared"),
    ("cmd", "    str r4, [r3, #SB_LASTRD]", "    nop", "view: LASTRD not recorded"),
    ("cmd", "    str r2, [r1, #SB_DIRTY]\n2:  pop {r0-r3}", "    nop\n2:  pop {r0-r3}", "view: a changed number not marked"),
    ("cmd", "1:  subs r0, #LO\n    cmp r0, #(NCAP - 1)", "1:  subs r0, #(LO - 1)\n    cmp r0, #(NCAP - 1)",
     "view: the dirty bit one number off"),
    ("emmc", "    bne 1f\n    ldr r2, [r12, #SB_GEN]", "    b 1f\n    ldr r2, [r12, #SB_GEN]", "fix: no GEN at SEL / LASTRD"),
    ("emmc", "    it ne\n    cmpne r1, r3", "    nop\n    nop", "fix: LASTRD not compared"),
    ("emmc", "    str r3, [r2, #SB_DIRTY]\n2:  bx lr", "    nop\n2:  bx lr", "fix: the fixed number not marked"),
    ("emmc", "    cmp r4, #0\n    beq 2f\n    VOLW r1, VO_ID", "    cmp r4, #0\n    nop\n    VOLW r1, VO_ID",
     "fix: the descriptor taken for a number"),
    ("cmd", "    CORE CE_TORN\n    cmp r0, #0\n    blt d_ret\n    VAL r0, 11\n    bl gen_if_sel",
     "    CORE CE_TORN\n    cmp r0, #0\n    blt d_ret\n    VAL r0, 11\n    nop", "debug: TORN leaves the view"),
    ("cmd", "    CORE CE_CRAFT\n    cmp r0, #0\n    blt d_ret\n    VAL r0, 11\n    bl gen_if_sel",
     "    CORE CE_CRAFT\n    cmp r0, #0\n    blt d_ret\n    VAL r0, 11\n    nop", "debug: CRAFT leaves the view"),
    ("cmd", "    movs r0, #NCAP\n    bl nc_names", "    movs r0, #NCAP\n    nop.w", "names: no refill after an op"),
    ("cmd", "    movs r0, #T_IDLE\n    bl nc_names", "    movs r0, #T_IDLE\n    nop.w", "names: no refill from the idle path"),
    ("cmd", "si_names:                           @ mounted: the name cache's dirty numbers, T_IDLE a call (allow_flush 1 only)\n    cmp r6, #0\n    beq si_zero",
     "si_names:\n    cmp r6, #0\n    nop", "names: the idle refill with allow_flush 0"),
    ("cmd", "    ubfx r0, r0, #8, #16\n    lsls r0, r0, #8\n    str r0, [r11]\n    b tf_next",
     "    ubfx r0, r0, #8, #16\n    lsls r0, r0, #8\n    nop\n    b tf_next", "names: unreadable entries kept as they were"),
    ("cmd", "    str r1, [r11]                   @ not read yet while the name changes (gen kept)",
     "    nop", "names: the name written under the old word"),
    ("cmd", "    bic r1, r1, r10\n    str r1, [r9, #SB_DIRTY]", "    bic r1, r1, r10\n    nop", "names: the bit not cleared"),
    ("cmd", "    cmp r0, #0x60\n    beq 7f", "    cmp r0, #0x60\n    nop", "names: the backquote kept"),
    ("cmd", "    cmp r0, #0x7A\n    bhi 7f", "    cmp r0, #0x7B\n    bhi 7f", "names: 0x7b kept"),
    ("cmd", "    cmp r3, #(T_NAME - 1)\n    beq 5f", "    cmp r3, #T_NAME\n    beq 5f", "names: one byte too many"),
    ("cmd", "    movs r3, #T_NONAME\n3:", "    movs r3, #T_NAMED\n3:", "names: an OK capture without a name taken as named"),
    ("cmd", "    cmp r2, #ST_OK\n    bne 3f", "    cmp r2, #ST_OK\n    nop", "names: every class taken as a capture"),
    ("cmd", "    blt tf_unread                   @ a card error: not read yet (never the old name), the bit stays", "    nop",
     "names: a card error taken as a class"),
    ("cmd", "    blt tf_unread                   @ a card error: not read yet (never the old name), the bit stays",
     "    blt tf_next", "names: a card error keeps the old entry"),
    ("cmd", "    movs r0, #1\n    str r0, [r4, #SB_TREADY]", "    movs r0, #0\n    str r0, [r4, #SB_TREADY]", "names: TREADY never set"),
    ("cmd", "    movs r1, #0\n    str r1, [r12, #SB_TREADY]", "    nop\n    nop", "names: a mount leaves TREADY"),
    ("cmd", "    ldr r0, [r4, #SB_MOUNT]\n    cbz r0, 1f\n    movs r7, #1", "    ldr r0, [r4, #SB_MOUNT]\n    nop\n    movs r7, #1",
     "names: read with nothing mounted"),
    ("cmd", "    ldr r0, [r0, #C_PHASE]\n    cmp r0, #1\n    beq 1f", "    ldr r0, [r0, #C_PHASE]\n    cmp r0, #1\n    nop",
     "names: read during a split COMMIT"),
    ("cmd", "    mov.w r1, #T_LEN\n    bl zero", "    mov.w r1, #T_SHIFT\n    bl zero", "names: a stale cache at boot"),
]


def run_mutants():
    import test_store_emmc
    T.segments()                                        # a skipped test is no kill: refuse (Skip) without the image
    client_mods()                                       # ... or the client
    quick = [t for t in test_store_emmc.TESTS] + [t for t in TESTS if t is not test_mutants]
    T.FAST["on"] = True
    src = {p: open(NS.PARTS[p]["src"], encoding="ascii").read() for p in NS.PARTS}
    lite = T.LITE_ALL                                   # HX_STORE_LITE=1: the Floors run the lite bins, so do the mutants
    killed, survived = [], []
    for part, old, new, what in MUTANTS:
        assert src[part].count(old) == 1, (what, src[part].count(old))
        code = NS.assemble(part, source=src[part].replace(old, new), lite=lite)
        if lite and code[0] == NS.load(part, lite=True)[0]:
            print(f"    not in the lite bins: {what}")      # (a Full store-only line, `.else` of a LITE block)
            continue
        T.MOD.clear()
        T.MOD[part] = code
        T.MOD["lite"] = lite
        by = None
        for t in quick:
            try:
                t()
            except Skip:
                T.MOD.clear()
                T.FAST["on"] = False
                raise                                       # not a kill: the run is not valid
            except Exception as e:                          # noqa: BLE001
                by = f"{t.__name__} ({type(e).__name__})"
                break
        (killed if by else survived).append((what, by))
        print(f"    {'killed' if by else 'SURVIVED'}: {what}" + (f" by {by}" if by else ""))
    T.MOD.clear()
    T.FAST["on"] = False
    return killed, survived


def test_mutants():
    killed, survived = run_mutants()
    print(f"    {len(killed)} of {len(MUTANTS)} mutants killed")
    assert not survived, survived


TESTS = [v for k, v in list(globals().items()) if k.startswith("test_")]

if __name__ == "__main__":
    tests = TESTS if "--mutants" in sys.argv else [t for t in TESTS if t is not test_mutants]
    sys.exit(1 if T.run(tests, sys.argv) else 0)
