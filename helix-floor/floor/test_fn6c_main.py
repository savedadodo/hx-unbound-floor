"""FN6c A5 (stage_full.fn6c_apply_e0, FN6C_DOC): Entry 0 built in this process the way --full does it
(stage_main.build_e0 under FN6b's settings from the release image's stock copy (Entry 1) and models (Entry 4) -> part
R -> the lock, with NAM_AFB as the switches say -> the FN6c step), then checked as bytes and run in Unicorn
(Cortex-M4) on the built Entry 0's four segments:
- every FN6c switch off (and the DSP-only ones on): the FN6c step returns its input, the lock is the plain one (no HOLD)
  at the release image's lock base (its json's LOCK); against the release image Entry 0 differs only in what the
  switches add;
- all on (the release profile's switches, ALL): the diff against the off build = the info module (at the json's
  FN6C.ARM info_module, in its room in the tables' hole: fullnam_route.info_place), the lock (HOLD) and the FN6c ARM tail
  after it in the hole (seg0, fullnam_route.fn6a_place), the 8-byte boot site; nothing else; no segment changes length;
  Entry 0 == the release image's;
- the boot hook: 0x2811431c from its start (callees stubbed): app_init1, app_init2, then nc_init, then AFB's init, then
  the stock return with r0 = app_init2's result; on the error paths (r4 < 0) neither init runs;
- the real nc_init and AFB init on the built bytes: the state block's header, the listener (class 3, handler = tick);
  no card access;
- the editor registrations (the trampoline at 0x280ee594, the mirror's fm_regall): 0x52, 0x51, 0x50, 0x4f, then 0x13
  with {nc_valid, nc_sync, 0}; without NAM_STORE_CMD no 0x13;
- 0x4f's reply carries the FN6c table (the `store` map), <= 200 B, then the manifest's 4096 bytes (one card read of 8
  sectors at 0x45FFF0 into MFBUF; any other card read fails);
- the move: the info module's two words name the tail's places in the tables' hole (ui_tabp the table, ui_more
  nc_register), 0x4f's reply is read through them and carries no ARM address, 0x13's handlers are the hole's;
- the switch asserts (Needs, HOLD both or neither) and every module's check_stock on the built Entry 0;
- the two profiles (fn_profile; ALL is the release's switch set, DEBUG the debug twin's): feat, nc_feat 5 / 7, one
  op_table (0x48 without a switch, SELECT and the debug ops with FEAT_DEBUG), Entry 0 differing only at the profile's
  words.
The release image (fn_release_image: this tree's build_floor2.py --full from the stock .hxf; HX_FN_IMAGE, or
HX_FLOOR_HXF to build it) is the input of every Entry 0 built here and the reference of the two pinned tests; without it
the tests that need it skip with a message. NAM_FULL_A2 is removed from this process's environment, so the generator here
is the release's (the blank built-in table) like the image's.
usage: python test_fn6c_main.py [-k name]   (run directly: pytest's import of unicorn crashes in this environment)"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_floor2 as B  # noqa: E402  (its env dicts only; main() is never called)

# FN6b's stage_main settings, as build_floor2's FN6B_ENV sets them, before anything imports fullnam_cost / stage_main
for _k in [k for k in os.environ if k.startswith("NAM_") and k != "NAM_FN_OVERLAY"]:
    del os.environ[_k]
os.environ.update(B.FN6B_ENV)
os.environ.update(B.FN6B_KERNEL_ENV)
os.environ.update(NAM_SCREEN_MIRROR="1", NAM_DIAG="1", NAM_KERNEL=B.FN3_KERNEL, NAM_MAX_BLOCKS="16",
                  NAM_MAX_STEADY="60000")
BUILD_ENV = dict(os.environ)                              # (the FN6c step's environment, with each test's switches)


def image_models():
    """How many FN models the release image has (its json's IDS: three, or six with fn1_arm_facts.FN_ALL_BLOCKS), read
    before stage_main is imported; None without an image (the tests that need it skip or fail when they ask for it).
    An image that is there and is not a release image fails here, with fn_release_image's message."""
    import fn_release_image as RI
    try:
        return len(RI.info()["IDS"])
    except RI.Missing:
        return None


# The Entry 0 built here must have the image's models: stage_main fixes its rows when it is imported, from the switch
# in force (fn1_arm_facts.fn_all_blocks(): the constant, in a NAM Full build, NAM_FULL=1 as FN6B_ENV sets it above, of
# a lite profile, which it knows by NAM_LITE_POOL). A six-model image: this process is the lite profile's for every
# build below (NAM_LITE_POOL stays set; stage_main is imported with NAM_STORE_LITE, which its import asks for with six
# models, and set back to the plain form after it: pre_lock picks the form per build). A three-model image (the
# fallback, or the constant False): as it was.
IMAGE_MODELS = image_models()
if IMAGE_MODELS == 6:
    os.environ.update(fn_profile_lite := {"NAM_LITE_POOL": "1", "NAM_STORE_LITE": "1"})

import msgpack  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,  # noqa: E402
                               UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
                               UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR,
                               UC_ARM_REG_PC)

import stage_main as sm  # noqa: E402
import stage_full as sf  # noqa: E402
import fullnam_route  # noqa: E402
import fullnam_lock  # noqa: E402
import fn1_arm_facts as F  # noqa: E402
import nam_store  # noqa: E402
import nam_afb  # noqa: E402
import fn_profile  # noqa: E402
import unbound_info  # noqa: E402
import screen_mirror  # noqa: E402

if IMAGE_MODELS == 6:
    assert fn_profile.LITE == fn_profile_lite and sm.LITE and len(sm.EXTRAS) == 5, sm.EXTRAS
    del os.environ["NAM_STORE_LITE"]
    sm.LITE = False
assert IMAGE_MODELS is None or (IMAGE_MODELS == 6) == F.fn_all_blocks() == (len(sm.EXTRAS) == 5), \
    f"the release image has {IMAGE_MODELS} FN models, this process builds {1 + len(sm.EXTRAS)}"

# 0x4f's blocks [preset id, DSP cost]: the three FN models; with every NAM block the Pedal and the Lite n blocks too
BLOCKS = [[380, 3250 if IMAGE_MODELS == 6 else 3600], [383, 100], [517, 7500]] + ([[768, 750], [516, 2800], [572, 2575]] if IMAGE_MODELS == 6 else [])
assert IMAGE_MODELS is None or BLOCKS == [list(b) for b in sf.fn6a_blocks()], sf.fn6a_blocks()
LOCK_SIZE = 0x684                                         # the plain lock module (no HOLD)
MF_READ = (0x29904000, 0x45FFF0, 8)                       # the identify reply's one card read: MFBUF, sector, count
MF = bytes(range(256)) * 16                               # the 4096 bytes the stub reads
DSP_ONLY = dict(NAM_FN6C="1", NAM_NO_POKE="1", NAM_TONE="1", NAM_FLOOD_RIDE="1", NAM_POLARITY="1")
# every switch --full sets, in the release profile (fn_profile, NAM_FN_OVERLAY unset) and in the debug twin's: ALL and
# DEBUG the Full store forms (NAM_FN_FULL_ONLY: the fallback image's; the profiles have NAM_STORE_LITE in both builds), LITE_REL and
# LITE below the profiles in full
_SW = dict(DSP_ONLY, NAM_AFB="1", NAM_STORE_CMD="1", NAM_STORE_EMMC="1", NAM_STORE_TITLE="1")
ALL = dict(_SW, **fn_profile.switches({fn_profile.FULL_ONLY_ENV: "1"}))
DEBUG = dict(_SW, **fn_profile.switches({fn_profile.fn_overlay.ENV: "x", fn_profile.FULL_ONLY_ENV: "1"}))
LITE_REL = dict(_SW, **fn_profile.switches({}))
AFB_ONLY = dict(NAM_FN6C="1", NAM_AFB="1")
CMD_ONLY = dict(NAM_FN6C="1", NAM_STORE_CMD="1")
_CACHE = {}


class Skip(Exception):
    """A resource the test needs is not here (main prints SKIP and the reason; it is not a failure)."""


def env_of(sw):
    return dict(BUILD_ENV, **sw)


def release():
    """fn_release_image (the module), its image built or found; Skip without it. The image is the release profile's form
    (RI.lite: the lite store; a Full store image fails here, BadImage, unless HX_FN_IMAGE_FULL_ONLY=1)."""
    import fn_release_image as RI
    try:
        RI.path()
    except RI.Missing as e:
        raise Skip(f"no release image: {e}")
    RI.lite()
    return RI


def release_data():
    return release().data()


def lock_base():
    """The plain lock's base: the release image's json LOCK base."""
    return release().lock()["base"]


def lock_end():
    return lock_base() + LOCK_SIZE


def info_base():
    """main's info module: the release image's json FN6C.ARM info_module."""
    return release().arm()["info_module"]


def stage_main_e0(data):
    """stage_main.main's Entry 0 from an image's stock copy (Entry 1) and its Entry 4 (the models)."""
    pa = sm.pa
    db = pa.parse_entry3_full(pa.get_entry_swapped(data, sm.E_DB))
    src_ni = pa.find_model(db, 'HD2_AmpLine6Clarity')['words'][2]
    nam = pa.find_model(db, sm.NAME)
    new_ni, n_params = nam['words'][2], len(nam['params'])
    extras = []
    for xname, xdisp, xpid, xcost, *xo in sm.EXTRAS:
        extras.append((pa.find_model(db, xname)['words'][2], xdisp, xpid, xcost, *xo))
    e0 = pa.get_entry_swapped(data, sm.E_COPY)
    new0, _pid, _log, addrs = sm.build_e0(e0, src_ni, new_ni, n_params, None, None, extras)
    sm.verify(new0, src_ni, new_ni, addrs, None, extras)
    return new0


def pre_lock(rel=False, lite=False):
    """Entry 0 after stage_main and part R (the lock's input), from the release image's Entries 1 and 4; rel: the
    route block's release form (fullnam_route.ROUTE_DOC_RELEASE), else the FN6c one. lite (NAM_STORE_LITE): stage_main's
    lite form (the lite filter, ir_title's caves without the Lite's id) and the hole's lite room."""
    key = ("routed", bool(rel), bool(lite))
    if key not in _CACHE:
        data = release_data()
        syms = F.fn6a_symbols(release().path())
        was = (sm.LITE, os.environ.get("NAM_STORE_LITE"))
        sm.LITE = bool(lite)
        if lite:
            os.environ["NAM_STORE_LITE"] = "1"
        try:
            s4m = stage_main_e0(data)
            routed, _info, _log = fullnam_route.apply_e0_fn6a(s4m, syms, release=bool(rel))
        finally:
            sm.LITE = was[0]
            if was[1] is None:
                os.environ.pop("NAM_STORE_LITE", None)
            else:
                os.environ["NAM_STORE_LITE"] = was[1]
        _CACHE.update({key: routed}, syms=syms, template=sf.fn6c_template(data))
        _CACHE.setdefault("s4m", s4m) if not lite else None
        _CACHE["s4m", bool(lite)] = s4m
    return _CACHE[key]


def built(sw, lite=None):
    """(Entry 0 after the lock and the FN6c step, the locked one, lock info, FN6c info) for the switches sw; lite:
    stage_main's lite form (None: sw's NAM_STORE_LITE; True with sw off: the lite release's Entry 0 before FN6c)."""
    key = tuple(sorted(sw.items())) + (() if lite is None else (("lite", bool(lite)),))
    if key not in _CACHE:
        env = env_of(sw)
        lite = env.get("NAM_STORE_LITE") == "1" if lite is None else bool(lite)
        routed = pre_lock(fullnam_route.release_profile(env), lite)
        saved = {k: os.environ.get(k) for k in ("NAM_AFB", "NAM_RELEASE")}
        for k in saved:                              # fullnam_lock.apply_e0 reads NAM_AFB (HOLD) and NAM_RELEASE (its
            os.environ.pop(k, None)                  # release form, with NAM_AFB) from the environment
            if env.get(k) == "1":
                os.environ[k] = "1"
        try:
            locked, linfo, _ = fullnam_lock.apply_e0(routed, None, _CACHE["syms"])
        finally:
            for k, v in saved.items():
                os.environ.pop(k, None)
                if v is not None:
                    os.environ[k] = v
        fullnam_lock.verify_e0(locked, routed, linfo)
        new, info, _ = sf.fn6c_apply_e0(locked, linfo, _CACHE["template"], env)
        sf.fn6c_verify_e0(new, locked, info)
        _CACHE[key] = (new, locked, linfo, info)
    return _CACHE[key]


def release_e0():
    """The release image's Entry 0 (the build with every FN6c switch the release profile turns on: rel_sw())."""
    return release().entry0()


def rel_lite():
    """The release image is the lite one (its json's FN6C.ARM lite, checked against fn_profile.RELEASE)."""
    return release().lite()          # (fn_release_image.lite: the release profile's form, else BadImage)


def rel_sw():
    """The switches the release image was built with: LITE_REL (the lite release) or ALL (the Full-only fallback's forms)."""
    return LITE_REL if rel_lite() else ALL


def release_form_words(linfo):
    """The words the release profile's code forms change (fullnam_lock.LOCK_DOC_RELEASE: MAP and H1;
    fullnam_route.ROUTE_DOC_RELEASE: the insert's branch): {word address: (release word, FN6c word)}, from the builders
    at the release image's places (its json's ROUTE, linfo's lock)."""
    rt = release().info()["ROUTE"]
    num = lambda v: int(v, 16) if isinstance(v, str) else v     # noqa: E731
    la = [linfo[k] for k in ("base", "wrap", "pre", "shadow", "st_add", "st_del", "st_ins", "st_rin")]
    lk = dict(nam_pid=linfo["full_pid"], engine_pid=linfo["engine_pid"], own=linfo["own"], hold=True)
    out = {}
    for va, f in ((linfo["base"], lambda r: fullnam_lock.build(*la, **lk, release=r).assemble()),
                  (num(rt["route"]), lambda r: fullnam_route.build(num(rt["route"]), num(rt["pid"]), True,
                                                                   num(rt["engine_pid"]), num(rt["own"]),
                                                                   release=r).assemble())):
        x, y = f(True), f(False)
        assert len(x) == len(y)
        for w in sorted({(va + i) & ~3 for i in range(len(x)) if x[i] != y[i]}):
            out[w] = (struct.unpack_from("<I", x, w - va)[0], struct.unpack_from("<I", y, w - va)[0])
    return out


def only_fn6c_parts(ref, new, info, linfo):
    """Entry 0 `new` differs from `ref` in the FN6c parts only: the info module (its room in the tables' hole), the
    lock and the FN6c ARM tail after it (seg0, the hole, up to the FN6c end, the store title module last), ir_title's two
    exit words (the title's, stage_full.title_words), with the IR / NAM slot filter the filter's two words for the Full
    (stage_full.filter_full_words), the boot site's 8 bytes (info, linfo: the all-on build's), and with the release's
    lock (linfo "release") the route block's release word (release_form_words); segments keep their addresses."""
    ui0, ui1 = info["info_module"], info["info_module"] + info["info_size"]
    allowed = [(0, ui0, ui1), (0, linfo["base"], info["end"]), (2, sf.BOOT_SITE, sf.BOOT_SITE + 8)]
    allowed += [(0, int(va, 16), int(va, 16) + 4) for va in info.get("title", {}).get("words", {})]
    allowed += [(0, int(va, 16), int(va, 16) + 4) for va in info.get("filter_full", {})]
    if linfo.get("release"):
        allowed += [(0, w, w + 4) for w in release_form_words(linfo) if not linfo["base"] <= w < info["end"]]
    runs = sf.entry0_diff(ref, new)
    assert runs, "no difference"
    for k, lo, hi in runs:
        assert any(k == s and x <= lo and hi <= y for s, x, y in allowed), f"seg{k} {lo:#x}..{hi:#x} outside the list"
    assert [s[3] for s in sm.Image(ref).segs] == [s[3] for s in sm.Image(new).segs]


# ------------------------------------------------------------------------------------------------- the machine
RET = 0x0FFF0000                            # a return address nothing maps as code: the run stops there
STACK = 0x200F0000
SAVED = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10,
         UC_ARM_REG_R11)
ARGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
SB = nam_store.SB
EMMC_READ, EMMC_WRITE = 0x1000504C, 0x10005194


class Floor:
    """The built Entry 0's segments in Unicorn; stubs = {address: handler(floor) -> r0 or None}; every stub logs its
    name, asserts SP % 8 == 0 and returns to LR."""

    def __init__(self, e0, stubs):
        mu = self.mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for base, size in ((0x0FFF0000, 0x10000), (0x10000000, 0x100000), (0x20000000, 0x100000),
                           (0x28000000, 0x2000000)):
            mu.mem_map(base, size)
        im = sm.Image(e0)
        for _, p, ln, d, _ in im.segs:
            mu.mem_write(d, bytes(im.b[p:p + ln]))
        mu.mem_write(SB, b"\xa5" * 0x40000)                  # the shared region: nothing zero at boot (A3)
        self.e0, self.im, self.stubs, self.log = e0, im, dict(stubs), []
        self.stubs.setdefault(EMMC_READ, ("EMMC_READ", lambda f: f.fail("a card read at boot")))
        self.stubs.setdefault(EMMC_WRITE, ("EMMC_WRITE", lambda f: f.fail("a card write")))
        mu.hook_add(UC_HOOK_CODE, self._hook)
        mu.hook_add(UC_HOOK_MEM_WRITE, self._periph, begin=0x40000000, end=0x400FFFFF)
        self.err = None

    def fail(self, why):
        self.err = why
        self.mu.emu_stop()

    def r(self, reg):
        return self.mu.reg_read(reg)

    def u32(self, va):
        return struct.unpack("<I", bytes(self.mu.mem_read(va, 4)))[0]

    def _periph(self, uc, access, addr, size, value, _):
        self.fail(f"a store to the controller {addr:#x}")

    def _hook(self, uc, addr, size, _):
        if addr == RET:
            uc.emu_stop()
            return
        st = self.stubs.get(addr)
        if st is None:
            return
        name, fn = st
        if self.r(UC_ARM_REG_SP) % 8:
            self.fail(f"stack not 8-byte aligned at {name}")
            return
        self.log.append((name, tuple(self.r(a) for a in ARGS)))
        v = fn(self)
        if self.err:
            return
        if v is not None:
            uc.reg_write(UC_ARM_REG_R0, v & 0xFFFFFFFF)
        for reg in (UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R12):
            uc.reg_write(reg, 0xDEAD0000)                 # caller-saved: clobbered, as a real callee may
        uc.reg_write(UC_ARM_REG_PC, self.r(UC_ARM_REG_LR))

    def call(self, va, *args, count=5_000_000):
        for reg, v in zip(ARGS, args):
            self.mu.reg_write(reg, v)
        self.mu.reg_write(UC_ARM_REG_SP, STACK)
        self.mu.reg_write(UC_ARM_REG_LR, RET | 1)
        for reg in SAVED:
            self.mu.reg_write(reg, 0xA5A5A5A5)
        self.log.clear()
        self.mu.emu_start(va | 1, 0, count=count)
        assert self.err is None, self.err
        assert self.r(UC_ARM_REG_PC) & ~1 == RET, f"did not return: pc {self.r(UC_ARM_REG_PC):#x}"
        assert self.r(UC_ARM_REG_SP) == STACK, "stack not balanced"
        assert all(self.r(reg) == 0xA5A5A5A5 for reg in SAVED), "callee-saved register clobbered"
        return self.r(UC_ARM_REG_R0)

    def names(self):
        return [n for n, _ in self.log]


def ret(v):
    return lambda f: v


def s32(v):
    return v - (1 << 32) if v & 0x80000000 else v


# 0x2811431c's callees before app_init2 (memset x2, two library calls, the logger), app_init1 and app_init2
BOOT_CALLEES = {0x28155F34: "MEMSET", 0x28137B04: "LIB_A", 0x28137BCC: "LIB_B", 0x281474CC: "LIB_C",
                0x28109CE8: "LOG"}
APP_INIT1, APP_INIT2 = 0x280931FC, sf.APP_INIT2


def memset(f):
    """0x28155f34 (dst, byte, n), as 0x2811431c and nc_init call it."""
    d, c, n = f.r(UC_ARM_REG_R0), f.r(UC_ARM_REG_R1), f.r(UC_ARM_REG_R2)
    assert n < 0x100000, n
    f.mu.mem_write(d, bytes([c & 0xFF]) * n)
    return d


def boot_floor(e0, info, init1=0, init2=7, real_inits=False):
    stubs = {a: (n, ret(0)) for a, n in BOOT_CALLEES.items()}
    stubs[0x28155F34] = ("MEMSET", memset)
    stubs[APP_INIT1] = ("APP_INIT1", ret(init1))
    stubs[APP_INIT2] = ("APP_INIT2", ret(init2))
    if info and not real_inits:
        if "store" in info:
            stubs[info["store"]["nc_init"] & ~1] = ("NC_INIT", ret(0x11))
        if "afb" in info:
            stubs[info["afb"]["init"] & ~1] = ("AFB_INIT", ret(0x22))
    return Floor(e0, stubs)


# ------------------------------------------------------------------------------------------------- the tests
def test_off_returns_input():
    """FN6b's settings, every FN6c switch off, and the DSP-only switches on: the FN6c step returns its input (the
    lock stays the plain one at the release image's lock base, no HOLD); the DSP-only switches do not change Entry 0.
    Against the release image: Entry 0 differs only in what the FN6c switches add."""
    for sw in ({}, DSP_ONLY):
        new, locked, linfo, info = built(sw)
        assert info == {} and new is locked and "hold" not in linfo
        assert (linfo["base"], linfo["end"]) == (lock_base(), lock_end()), f"{linfo['base']:#x}..{linfo['end']:#x}"
    assert built({})[0] == built(DSP_ONLY)[0], "the DSP-only switches changed Entry 0"
    # stage_main.main's checks of the FN6c switches do not change its bytes (the FN6c step is after the lock)
    assert sf.fn6c_switches(env_of(ALL))["NAM_STORE_CMD"]
    _, _, linfo_on, info_on = built(rel_sw())
    only_fn6c_parts(release_e0(), built({}, lite=rel_lite())[0], info_on, linfo_on)


def test_all_on_diff_list():
    """The release profile's FN6c switches (ALL): Entry 0 differs from the off build's in the info module (0x4f, same
    size, in its room in the tables' hole), the lock (HOLD; same base), the FN6c ARM tail after it in the hole, and the
    boot site's 8 bytes. Nothing else; segments keep their addresses and lengths. The result is the release image's Entry 0,
    byte for byte,
    and the lock and info module are where its json says; the lock and the tail at fullnam_route.fn6a_place's places,
    inside the hole (fullnam_route.image_hole). The release image's switches (rel_sw: the lite release, its
    lite modules, table slot and hole rooms)."""
    lite = rel_lite()
    sw = rel_sw()
    new, locked, linfo, info = built(sw)
    ref = built({}, lite=lite)[0]
    a, b = sm.Image(ref), sm.Image(new)
    assert linfo["base"] == lock_base() and "hold" in linfo, "the lock moved or has no HOLD"
    ui0, ui1 = info["info_module"], info["info_module"] + info["info_size"]
    hole = fullnam_route.fn_hole(fullnam_route.image_hole_end(a), lite=lite, every=fullnam_route.image_every(a))
    assert ui0 == info_base() == hole.at("info") and ui1 <= hole.at("filter"), "the info module is not in its room"
    only_fn6c_parts(ref, new, info, linfo)
    assert [s[2] for s in b.segs] == [s[2] for s in a.segs] == [s[2] for s in sm.Image(_CACHE["s4m", lite]).segs], \
        "a segment changed length"
    assert b.rd(sf.BOOT_SITE, 8) == sf.boot_tramp(info["place"]["stub"])
    assert b.rd(0x280EE594, 8) == a.rd(0x280EE594, 8), "the 0x4f trampoline changed"
    h = fullnam_route.image_fn_hole(b, lite=lite)           # (image_hole: the environment's NAM_STORE_LITE)
    lo, hi = h.start, h.top()
    slot = sf.table_slot(lite)
    assert info["table_slot"] == slot == ((unbound_info.MAX_TABLE_LITE if lite else unbound_info.MAX_TABLE) + 3) & ~3 \
        >= info["table_len"]
    tail = [("lock", linfo["size"])] + [(k, slot if k == "table" else info["sizes"][k]) for k in info["place"]]
    place = fullnam_route.fn6a_place(_CACHE["syms"], linfo["full_pid"], linfo["engine_pid"], tail)
    assert place["guard"] == lo and place["lock"] == linfo["base"] and place["tail_end"] == info["end"] <= hi, \
        (place, hex(lo), hex(hi))
    assert all(place[k] == v for k, v in info["place"].items()), (place, info["place"])
    assert info["used"] + info["left"] == hi - linfo["end"]
    assert info["afb"]["tpl_hash"] == nam_afb.tables()["hash"] == nam_afb.tpl_hash(_CACHE["template"]), \
        "the AFB template hash is not the blank built-in table's"
    for k in ("NAM_FN6C", "NAM_AFB", "NAM_STORE_CMD", "NAM_STORE_EMMC", "NAM_STORE_TITLE") + ("NAM_STORE_LITE",) * lite:
        assert info["switches"][k] == 1
    assert info["switches"]["NAM_STORE_DEBUG"] == 0, "the release profile has no store debug ops"
    assert info["store"]["feat"] == nam_store.FEAT_EMMC | nam_store.FEAT_AFB
    # the placement: word aligned, in order, after the lock, nothing overlapping
    pl, sz = info["place"], info["sizes"]
    order = ["cmd", "emmc", "afb", "stub", "table", "title"]
    assert list(pl) == order and pl["cmd"] == linfo["end"]
    for x, y in zip(order, order[1:]):
        assert pl[x] % 4 == 0 and pl[x] + sz[x] <= pl[y]
    assert pl["title"] == pl["table"] + slot and info["end"] == pl["title"] + sz["title"]
    import nam_title
    assert b.rd(pl["title"], sz["title"]) == nam_title.load(lite)[0]
    assert {int(k, 16): tuple(v) for k, v in info["title"]["words"].items()} == sf.title_words(a, pl["title"], lite)
    for va, (old, w) in sf.title_words(a, pl["title"], lite).items():
        assert a.u32(va) == old and b.u32(va) == w
    # the modules' bytes as their own builds give them at those addresses
    c, e = nam_store.build(pl["cmd"], pl["emmc"], env_of(sw))
    assert b.rd(pl["cmd"], len(c)) == c and b.rd(pl["emmc"], len(e)) == e
    lk = {k: linfo[k] for k in ("scan0", "cens1", "getm", "setm", "map", "hold", "shadow")}
    acode = nam_afb.build(lk, template=_CACHE["template"], selm=1, lite=lite)     # (the release: C_SELM 1)
    assert b.rd(pl["afb"], len(acode)) == acode
    assert struct.unpack("<I", b.rd(pl["cmd"] + nam_store.load("cmd", lite)[1]["nc_core"], 4))[0] == pl["emmc"] | 1
    assert new == release_e0(), "Entry 0 is not the release image's"
    k = release().lock()
    assert all(linfo[n] == k[n] for n in ("base", "end", "hold", "scan0", "follow", "unlock", "last")), \
        "the lock is not where the release image's json says"


def test_partials():
    """AFB only and the store command only: each its own parts; the other side's bytes absent."""
    new, locked, linfo, info = built(AFB_ONLY)
    assert "hold" in linfo and "afb" in info and "store" not in info and info["ui_more"] == 0
    assert info["inits"] == ["afb_init"] and list(info["place"]) == ["afb", "stub", "table"]
    t = msgpack.unpackb(bytes.fromhex(info["table"]) + MF)           # (the table ends with the "mf" head: its bytes follow)
    assert "store" not in t and t["feat"] == ["mirror", "afb"]
    new, locked, linfo, info = built(CMD_ONLY)
    assert "hold" not in linfo and linfo["end"] == lock_end() and "afb" not in info
    assert info["inits"] == ["nc_init"] and list(info["place"]) == ["cmd", "stub", "table"]
    assert info["ui_more"] == info["store"]["nc_register"]
    assert msgpack.unpackb(bytes.fromhex(info["table"]) + MF)["store"] == nam_store.store_table()
    # the lock is the plain one (the off build's) byte for byte without NAM_AFB
    assert sm.Image(new).rd(lock_base(), LOCK_SIZE) == sm.Image(built({})[0]).rd(lock_base(), LOCK_SIZE)


def op_table(code, syms):
    """The command module's op_table -> {op: (the switches it needs, the keys it needs)}, up to its 0xFF end."""
    out, at = {}, syms["op_table"]
    while code[at] != 0xFF:
        out[code[at]] = (code[at + 1], struct.unpack_from("<H", code, at + 2)[0])
        at += 4
    return out


def test_profiles():
    """The release profile (the release image's switches) against the debug twin's: profile_pair on the Full store forms (ALL /
    DEBUG: NAM_FN_FULL_ONLY, the fallback) and on the lite ones (LITE_REL / LITE: the profiles in full)."""
    assert fn_profile.switches({}) == {"NAM_RELEASE": "1", "NAM_LITE_POOL": "1", "NAM_STORE_LITE": "1"}   # (the release carries the lite store)
    assert fn_profile.switches({"NAM_FN_OVERLAY": "x"}) == {"NAM_STORE_DEBUG": "1", "NAM_FN_TEST_MODELS": "1",
                                                            "NAM_LITE_POOL": "1",     # (the Lite kernels' pool)
                                                            "NAM_STORE_LITE": "1"}    # (the lite store in the twin)
    assert fn_profile.switches({fn_profile.FULL_ONLY_ENV: "1"}) == {"NAM_RELEASE": "1"}
    assert set(fn_profile.OWNED) == {"NAM_RELEASE", "NAM_STORE_DEBUG", "NAM_FN_TEST_MODELS", "NAM_LITE_POOL", "NAM_STORE_LITE"}
    profile_pair(ALL, DEBUG, False)
    profile_pair(LITE_REL, LITE, True)


def profile_pair(rsw, dsw, lite):
    """The release's switches rsw against the debug twin's dsw (lite: both with NAM_STORE_LITE, the lite modules): the
    0x4f `feat` has "store" and "afb" and keeps "mirror", and only the twin's has "store_debug" (the lite pair: both
    tables have the kinds marker); nc_feat 5 against 7; one op_table in both: ARM_WRITES (0x48) needs no switch, SELECT
    (9) and every op 0x40..0x4B but 0x48 (and the lite module's 0x4C POOL) need FEAT_DEBUG. Entry 0 of the two differs
    only at the nc_feat word, the info module's ui_len word, the FN6c 0x4f table (the twin's is 12 B longer:
    "store_debug", inside the same table slot) and the release's code forms (AFB's C_SELM 1 / 0; the lock's MAP and H1
    words and the route block's insert word, each its builder's); the segments, the places and the tail's end / used /
    left are the same."""
    rel, _, _, info_r = built(rsw)
    dbg, _, _, info_d = built(dsw)
    t_r, t_d = (msgpack.unpackb(bytes.fromhex(i["table"]) + MF) for i in (info_r, info_d))
    assert {"store", "afb", "mirror"} <= set(t_r["feat"]) and "store_debug" not in t_r["feat"], t_r["feat"]
    assert t_d["feat"] == t_r["feat"] + ["store_debug"] and info_d["table_len"] == info_r["table_len"] + 12
    assert (info_r["store"]["feat"], info_d["store"]["feat"]) == (5, 7)
    assert t_r["store"] == t_d["store"] == nam_store.store_table(lite), (t_r["store"], t_d["store"])
    assert (nam_store.STORE_KINDS in t_r["store"]) == lite
    code, syms = nam_store.load("cmd", lite)
    ot = op_table(code, syms)
    assert ot[0x48][0] == 0 and ot[0x09][0] == nam_store.FEAT_DEBUG, (ot[0x48], ot[0x09])
    assert all(ot[op][0] & nam_store.FEAT_DEBUG for op in (0x40, 0x41, 0x42, 0x43, 0x44, 0x49, 0x4A, 0x4B) + (0x4C,) * lite)
    assert (0x4C in ot) == lite
    assert all(ot[op][0] == 0 for op in range(8)), "a store op needs a switch"
    assert info_r["place"] == info_d["place"] and info_r["info_module"] == info_d["info_module"]
    tail = ("tail", "end", "used", "left", "table_slot")
    assert {k: info_r[k] for k in tail} == {k: info_d[k] for k in tail}, "the tail's end depends on the profile"
    assert info_r["place"]["title"] == info_r["place"]["table"] + sf.table_slot(lite)      # (the store title module last)
    assert info_r["table_slot"] == sf.table_slot(lite) and bool(info_r.get("lite")) == lite == bool(info_d.get("lite"))
    assert info_r["end"] == info_r["place"]["title"] + info_r["sizes"]["title"] == info_d["end"]
    for e0, i in ((rel, info_r), (dbg, info_d)):
        im = sm.Image(e0)
        assert op_table(im.rd(i["place"]["cmd"], len(code)), syms) == ot
        assert im.u32(i["place"]["cmd"] + syms["nc_feat"]) == i["store"]["feat"]
    a, b = sm.Image(rel), sm.Image(dbg)
    assert [s[2:4] for s in a.segs] == [s[2:4] for s in b.segs], "the segments differ"
    usyms = unbound_info.load(fn6c=True)[1]
    tab = info_r["place"]["table"]
    words = {info_r["place"]["cmd"] + syms["nc_feat"], info_r["info_module"] + usyms["ui_len"]} | \
        set(range(tab, tab + ((info_d["table_len"] + 3) & ~3), 4))
    # the release's code forms: AFB's C_SELM word (1 / 0), the lock's MAP and H1 and the route's insert words
    linfo_r, linfo_d = built(rsw)[2], built(dsw)[2]
    assert linfo_r.get("release") is True and "release" not in linfo_d
    forms = release_form_words(linfo_r)
    selm_at = info_r["afb"]["cfg"] + 4 * nam_afb.CFG.index("selm")
    assert (a.u32(selm_at), b.u32(selm_at)) == (1, 0) and info_r["afb"].get("selm") == 1 and "selm" not in info_d["afb"]
    assert all((a.u32(w), b.u32(w)) == v for w, v in forms.items()), "a code form is not its builder's"
    assert len(forms) == 3, sorted(hex(x) for x in forms)
    words |= set(forms) | {selm_at}
    diff = {va & ~3 for k, lo, hi in sf.entry0_diff(rel, dbg) for va in range(lo, hi)}
    assert diff and diff <= words, sorted(hex(x) for x in diff - words)
    assert info_r["place"]["cmd"] + syms["nc_feat"] in diff and info_r["info_module"] + usyms["ui_len"] in diff
    assert set(forms) | {selm_at} <= diff


def test_boot_hook_order():
    """0x2811431c from its start on the built bytes: ... app_init1, app_init2, nc_init, AFB's init, and back with r0 =
    app_init2's result and the frame popped (call() checks SP, r4..r11 and the return)."""
    new, _, _, info = built(ALL)
    f = boot_floor(new, info, init2=7)
    assert f.call(sf.BOOT_FUNC) == 7
    n = f.names()
    assert n[-4:] == ["APP_INIT1", "APP_INIT2", "NC_INIT", "AFB_INIT"], n
    assert "EMMC_READ" not in n and "EMMC_WRITE" not in n
    for sw, want in ((AFB_ONLY, "AFB_INIT"), (CMD_ONLY, "NC_INIT")):
        new, _, _, info = built(sw)
        f = boot_floor(new, info, init2=0)
        assert f.call(sf.BOOT_FUNC) == 0 and f.names()[-3:] == ["APP_INIT1", "APP_INIT2", want], f.names()
    # every switch off: no hook
    f = boot_floor(built({})[0], None, init2=5)
    assert f.call(sf.BOOT_FUNC) == 5 and f.names()[-2:] == ["APP_INIT1", "APP_INIT2"]


FOLDER_SCAN, PID_ITEM_MAP = 0x2813E6F4, 0x284E575C     # the core's start-up scan and its preset id -> item map
TABLE1_INIT = 0x28134D84                                # main's init: the reverse map (the scan's preset id lookup)


def nam_folder(im, engine):
    """The NAM folder in an Entry 0: (its BLIST slot, list address, count, the items' model symbols); the one list that
    holds the engine's item."""
    hits = []
    for idx in range(76):
        lp, lc = im.u32(sm.BLIST_PTR_TAB + 4 * idx), im.u32(sm.BLIST_CNT_TAB + 4 * idx)
        mis = [im.u32(lp + 48 * k + 4) for k in range(lc if lp else 0)]
        if engine in mis:
            hits.append((idx, lp, lc, mis))
    assert len(hits) == 1 and hits[0][0] // 4 == sm.FOLDER[0], [h[:3] for h in hits]
    return hits[0]


def test_boot_hides_the_engine():
    """The engine's item is the NAM folder's last and the image counts it: the core's start-up scan (run here on the built
    bytes after main's table init) maps preset id 517 to that item, block type 0x11 (setBlockModel's insert reads it
    there). The boot stub (r4 >= 0) then writes the folder's count word less one (info's hide: [word, count]), so the
    browser and Look A list every NAM block but the engine; on an error path (r4 < 0) the count stays."""
    new, _, linfo, info = built(ALL)
    im = sm.Image(new)
    engine = linfo["syms"]["engine"]
    idx, lp, n, mis = nam_folder(im, engine)
    others = [s for k, s in linfo["syms"].items() if k != "engine"]
    assert mis == others + [engine] and n == 1 + len(sm.EXTRAS), (mis, others)
    word = sm.BLIST_CNT_TAB + 4 * idx
    assert info["hide"] == [word, n - 1], info.get("hide")
    f = Floor(new, {0x28109CE8: ("LOG", ret(0))})
    f.call(TABLE1_INIT)
    f.call(FOLDER_SCAN, 0, 0)
    item = f.u32(PID_ITEM_MAP + 4 * linfo["engine_pid"])
    assert item == lp + 48 * (n - 1) and im.rd(item, 1) == b"\x11", (hex(item), hex(lp))
    assert f.u32(PID_ITEM_MAP + 4 * linfo["full_pid"]) == lp + 48 * others.index(linfo["syms"]["full"])
    assert "LOG" not in f.names(), f.names()
    f = boot_floor(new, info, init2=7)
    assert f.u32(word) == n and f.call(sf.BOOT_FUNC) == 7 and f.u32(word) == n - 1
    f = boot_floor(new, info, init1=-5)
    assert s32(f.call(sf.BOOT_FUNC)) == -5 and f.u32(word) == n


def test_boot_hook_error_paths():
    """r4 < 0 at the join (app_init1 failed: the error path jumps to 0x28114368; app_init2 returned < 0): neither init
    runs, r0 = the error."""
    new, _, _, info = built(ALL)
    f = boot_floor(new, info, init1=-5)
    assert s32(f.call(sf.BOOT_FUNC)) == -5
    assert "APP_INIT2" not in f.names() and "NC_INIT" not in f.names() and "AFB_INIT" not in f.names(), f.names()
    assert "LOG" in f.names()
    f = boot_floor(new, info, init2=-9)
    assert s32(f.call(sf.BOOT_FUNC)) == -9
    assert f.names()[-1] == "APP_INIT2" and "NC_INIT" not in f.names(), f.names()


def test_boot_hook_real_inits():
    """The real nc_init and AFB init on the built bytes (rjfs_init_buffered and the rest real; ui_addListenerNamed
    stubbed): the state block's header (MAGIC, VERSION, WGATE 0, FN_READ = store_read_capture), AFB's listener (class
    3, handler = tick, name "nam_afb"), HOLD 0; no card access, no controller store."""
    new, _, linfo, info = built(ALL)
    lst = {}

    def listener(f):
        lp, name = f.r(UC_ARM_REG_R0), f.r(UC_ARM_REG_R1)
        lst.update(lp=lp, handler=f.u32(lp + 8), cls=f.mu.mem_read(lp + 0x10, 1)[0],
                   name=bytes(f.mu.mem_read(name, 16)).split(b"\0")[0])
        return 0
    f = boot_floor(new, info, init2=0, real_inits=True)
    f.stubs[0x2808C1E4] = ("ADD_LISTENER", listener)
    f.mu.mem_write(linfo["hold"], struct.pack("<I", 0x5A5A5A5A))
    assert f.call(sf.BOOT_FUNC) == 0
    sb = struct.unpack("<%dI" % 64, bytes(f.mu.mem_read(SB, 256)))
    o = nam_store.SB_OFF
    assert sb[o["MAGIC"] // 4] == 0x43364E46 and sb[o["VERSION"] // 4] == 1 and sb[o["WGATE"] // 4] == 0
    assert sb[o["FN_READ"] // 4] == info["store"]["store_read_capture"], hex(sb[o["FN_READ"] // 4])
    assert lst["handler"] == info["afb"]["tick"] and lst["cls"] == 3 and lst["name"] == b"nam_afb", lst
    assert info["place"]["afb"] <= lst["lp"] < info["place"]["stub"], "the listener struct is not in AFB's data"
    assert f.u32(linfo["hold"]) == 0
    assert "EMMC_READ" not in f.names() and "EMMC_WRITE" not in f.names()
    assert f.names().index("APP_INIT2") < f.names().index("ADD_LISTENER")


# the editor's registrations and 0x4f's reply (stubs as test_unbound_info's, at the firmware's addresses)
REG = dict(REGISTER=0x280EE19C, REGALL_A=0x280F0528, REGALL_B=0x280F01A4, REGALL_REST=0x280EE59E, WRITER=0x280ED570,
           PREFIX_LEN=0x280ED594, PREFIX=0x280ED5B8, PREFIX_RESET=0x280ED5DC, REPLY_HEAD=0x280ED620,
           LOCK=0x10089148, UNLOCK=0x10089168)
STREAM, VTAB, WRITER_OBJ, PFX, PFX_LEN, S_WRITE, S_DONE = (0x20010000, 0x20010100, 0x20010200, 0x20010300,
                                                           0x20010400, 0x20011000, 0x20011010)
PFX_BYTES = b"HEAD-MAP"


def editor_floor(e0):
    out, regs, reads = bytearray(), [], []

    def emmc_read(f):                            # emmc_read_blocks(buffer, sector, count): the manifest's one read
        got = (f.r(UC_ARM_REG_R0), f.r(UC_ARM_REG_R1), f.r(UC_ARM_REG_R2))
        if got != MF_READ or reads:
            f.fail(f"a card read other than the manifest's one: buffer {got[0]:#x}, sector {got[1]:#x}, count {got[2]}"
                   + (" (a second read)" if reads else ""))
            return None
        reads.append(got)
        f.mu.mem_write(got[0], MF)
        return 0

    def register(f):
        regs.append((f.r(UC_ARM_REG_R0), struct.unpack("<3I", bytes(f.mu.mem_read(f.r(UC_ARM_REG_R1), 12)))))
        return 0

    def rest(f):                                 # the registrations' rest: ...; movs r0, #0; pop {r3, pc}
        sp = f.r(UC_ARM_REG_SP)
        r3, pc = struct.unpack("<2I", bytes(f.mu.mem_read(sp, 8)))
        f.mu.reg_write(UC_ARM_REG_SP, sp + 8)
        f.mu.reg_write(UC_ARM_REG_R3, r3)
        f.mu.reg_write(UC_ARM_REG_LR, pc)        # (the stub returns to LR)
        return 0

    def s_write(f):
        out.extend(f.mu.mem_read(f.r(UC_ARM_REG_R1), f.r(UC_ARM_REG_R2)))
        return 0

    def prefix_len(f):
        f.mu.mem_write(PFX_LEN, struct.pack("<I", len(PFX_BYTES)))
        return PFX_LEN

    def prefix(f):
        f.mu.mem_write(PFX, PFX_BYTES)
        return PFX
    stubs = {REG["REGISTER"]: ("REGISTER", register), REG["REGALL_A"]: ("REGALL_A", ret(0)),
             REG["REGALL_B"]: ("REGALL_B", ret(0)), REG["REGALL_REST"]: ("REGALL_REST", rest),
             REG["WRITER"]: ("WRITER", ret(WRITER_OBJ)), REG["PREFIX_LEN"]: ("PREFIX_LEN", prefix_len),
             REG["PREFIX"]: ("PREFIX", prefix), REG["PREFIX_RESET"]: ("PREFIX_RESET", ret(0)),
             REG["REPLY_HEAD"]: ("REPLY_HEAD", ret(0)), REG["LOCK"]: ("LOCK", ret(0)), REG["UNLOCK"]: ("UNLOCK", ret(0)),
             S_WRITE: ("S_WRITE", s_write), S_DONE: ("S_DONE", ret(0x55)), EMMC_READ: ("EMMC_READ", emmc_read)}
    f = Floor(e0, stubs)
    f.mf_reads = reads
    f.mu.mem_write(STREAM, struct.pack("<I", VTAB))
    f.mu.mem_write(VTAB, struct.pack("<4I", 0, S_WRITE | 1, 0, S_DONE | 1))
    f.mu.mem_write(WRITER_OBJ, struct.pack("<2I", 0xC0FFEE, 0))
    return f, regs, out


def test_0x13_registered():
    """The trampoline at 0x280ee594 on the built bytes: the mirror's 0x52 / 0x51 / 0x50, 0x4f, then (NAM_STORE_CMD)
    0x13 = {nc_valid | 1, nc_sync | 1, 0} of the placed command module. AFB only and every switch off: no 0x13."""
    csyms = nam_store.load("cmd")[1]
    usyms = unbound_info.load(fn6c=True)[1]
    for sw in (ALL, CMD_ONLY):
        new, _, _, info = built(sw)
        f, regs, _ = editor_floor(new)
        assert f.call(unbound_info.REGALL) == 0
        cmds = [c for c, _ in regs]
        assert cmds == [0x52, 0x51, 0x50, 0x4F, 0x13], [hex(c) for c in cmds]
        cva = info["place"]["cmd"]
        assert regs[-1][1] == ((cva + csyms["nc_valid"]) | 1, (cva + csyms["nc_sync"]) | 1, 0), regs[-1]
        assert regs[-2][1][0] == (info["info_module"] + usyms["ui_cmd"]) | 1
        assert f.names()[:3] == ["REGALL_A", "REGALL_B", "REGALL_REST"]
    for e0 in (built(AFB_ONLY)[0], built({})[0]):
        f, regs, _ = editor_floor(e0)
        assert f.call(unbound_info.REGALL) == 0
        assert [c for c, _ in regs] == [0x52, 0x51, 0x50, 0x4F]


REQ = 0x20012000


def reply(e0, ui_cmd):
    """0x4f's reply on the built bytes (ui_cmd: the info module's handler) -> the reply's table (what comes before the
    manifest's bytes)."""
    f, _, out = editor_floor(e0)
    f.mu.mem_write(REQ, bytes(12) + struct.pack("<H", 0x1234))
    assert f.call(ui_cmd, STREAM, REQ) == 0x55
    assert f.mf_reads == [MF_READ], f.mf_reads
    m = bytes(out)
    n = struct.unpack_from("<HHI", m, 0)
    assert n[:2] == (0, 6) and m[8:8 + len(PFX_BYTES)] == PFX_BYTES and n[2] == len(m) - 8
    body = m[8 + len(PFX_BYTES):]
    assert len(body) > len(MF) and body[-len(MF):] == MF, "the reply does not end with the manifest's bytes"
    return body[:-len(MF)]


def test_0x4f_reply_store_table():
    """0x4f's reply on the built bytes: the head's prefix, the FN6c table (fmt, FN6b's blocks, feat by the switches,
    the `store` map = nam_store.store_table(), ver, the "mf" head), <= 200 B, then the manifest's 4096 bytes from the
    one card read (8 sectors at 0x45FFF0 into MFBUF; the stub fails any other read). The off build's reply is the base
    table."""
    req = REQ
    assert MF_READ == (unbound_info.MFBUF, *unbound_info.MANIFEST)
    usyms = unbound_info.load(fn6c=True)[1]
    new, _, _, info = built(ALL)
    tab = reply(new, info["info_module"] + usyms["ui_cmd"])
    assert tab.hex() == info["table"] and len(tab) <= unbound_info.MAX_TABLE
    t = msgpack.unpackb(tab + MF)
    assert t["mf"] == MF and t["ver"] == unbound_info.VERSION == 1          # the store is the `store` map, not ver
    assert t["fmt"] == 1 and t["blocks"] == BLOCKS
    assert t["feat"] == ["mirror", "afb", "store", "store_emmc"]
    assert t["store"] == nam_store.store_table() == {"fmt": 2, "n": 128, "lo": 1, "hi": 128, "layout": "558f6eb3",
                                                    "vmap": "8c35131c", "put_max": 960, "versions": 1}
    new_d, _, _, info_d = built(DEBUG)                          # the debug twin's: store_debug after them
    t_d = msgpack.unpackb(reply(new_d, info_d["info_module"] + usyms["ui_cmd"]) + MF)
    assert t_d["feat"] == ["mirror", "afb", "store", "store_emmc", "store_debug"] and \
        {k: v for k, v in t_d.items() if k != "feat"} == {k: v for k, v in t.items() if k != "feat"}
    client = os.environ.get("UNBOUND_CLIENT_SRC")             # the hx-edit-unbound client's src (as test_store_cmd)
    assert client, "UNBOUND_CLIENT_SRC (the hx-edit-unbound format-2 client's src) is not set: the client's parse is part " \
        "of this test"
    sys.path.insert(0, client)
    import floor_firmware
    assert floor_firmware.STORE_FMT == nam_store.STORE_FMT, f"the client in {client} speaks store format " \
        f"{floor_firmware.STORE_FMT}: set UNBOUND_CLIENT_SRC to a format-{nam_store.STORE_FMT} client"
    for raw in (tab, reply(new_d, info_d["info_module"] + usyms["ui_cmd"])):
        fw = floor_firmware.from_identity(msgpack.unpackb(raw + MF))
        assert fw is not None and fw.store is not None and fw.store_update is None, fw
        assert fw.store.layout == nam_store.LAYOUT and fw.store.vmap == nam_store.VMAP and fw.store.fmt == 2 \
            and (fw.store.lo, fw.store.hi, fw.store.n, fw.store.put_max) == (1, 128, 128, 960), fw.store
        assert fw.full and fw.engine, fw
    old = msgpack.unpackb(tab + MF)                         # an older store format (the table's fmt): "update the Floor"
    old["store"] = dict(old["store"], fmt=1)
    fw = floor_firmware.from_identity(old)
    assert fw is not None and fw.store is None and fw.store_update == "floor", fw
    base = reply(built({}, lite=rel_lite())[0], info_base() + unbound_info.load()[1]["ui_cmd"])
    assert msgpack.unpackb(base + MF) == {"fmt": 1, "blocks": BLOCKS, "feat": ["mirror"],
                                          "ver": unbound_info.VERSION, "mf": MF}
    # any other card read fails: a second read, another sector
    f, _, _ = editor_floor(new)
    f.mf_reads.append(MF_READ)
    f.mu.mem_write(req, bytes(12) + struct.pack("<H", 0x1234))
    try:
        f.call(info["info_module"] + usyms["ui_cmd"], STREAM, req)
        raise RuntimeError("a second card read was accepted")
    except AssertionError as e:
        assert "a second read" in str(e), e


LITE = dict(_SW, **fn_profile.switches({fn_profile.fn_overlay.ENV: "x"}))   # the twin's profile in full (fn_profile.DEBUG: the Lite store)


def test_lite_variant():
    """NAM_STORE_LITE (nam_store.switches; with the twin's NAM_LITE_POOL and NAM_AFB): the lite store modules and AFB's
    lite variant (the Lite feed) in the tables' hole after the lock, store_read_lite among the store's entries, the 0x4f
    table with the kinds marker (nam_store.STORE_KINDS: [1, 2, 3]) in its own slot TABLE_SLOT_LITE (256 B; the title module
    after it), the editor's parse of the reply: kinds (1, 2, 3), lite. Refused (fail closed), in either profile: without
    NAM_LITE_POOL (the kernels would read the IR slots) or without NAM_AFB (no feed)."""
    new, locked, linfo, info = built(LITE)
    _, _, _, info_d = built(DEBUG)
    t = msgpack.unpackb(bytes.fromhex(info["table"]) + MF)
    assert t["store"] == nam_store.store_table(True) and t["store"][nam_store.STORE_KINDS] == [1, 2, 3]
    assert info["table_len"] == info_d["table_len"] + 10 <= unbound_info.MAX_TABLE_LITE, info["table_len"]
    assert info["table_slot"] == sf.TABLE_SLOT_LITE == sf.table_slot(True) and sf.table_slot() == sf.TABLE_SLOT == 200 \
        and sf.TABLE_SLOT_LITE == 256
    sz = info["sizes"]
    assert (sz["cmd"], sz["emmc"]) == (len(nam_store.load("cmd", True)[0]), len(nam_store.load("emmc", True)[0]))
    lock = {k: linfo[k] for k in ("scan0", "cens1", "getm", "setm", "map", "hold", "shadow")}
    acode = nam_afb.build(lock, template=_CACHE["template"], lite=True)
    im = sm.Image(new)
    assert sz["afb"] == len(acode) and im.rd(info["place"]["afb"], len(acode)) == acode
    assert info["store"]["store_read_lite"] == (info["place"]["cmd"] + nam_store.load("cmd", True)[1]["store_read_lite"]) | 1
    assert info["afb"]["tick"] == (info["place"]["afb"] + nam_afb.load(True)[1]["afb_tick"]) | 1
    assert info["place"]["title"] == info["place"]["table"] + sf.TABLE_SLOT_LITE and info["left"] >= 0
    only_fn6c_parts(locked, new, info, linfo)                # (as every FN6c build: its parts only)
    # the byte oracle against the twin (DEBUG): the FN6c ARM tail from the lock's end, the info module's words, the
    # title's exit words, the boot site's literal (the stub's new place); nothing else of Entry 0
    new_d = built(DEBUG)[0]
    ui0, ui1 = info["info_module"], info["info_module"] + info["info_size"]
    tw = {int(va, 16) for i in (info, info_d) for va in i.get("title", {}).get("words", {})}
    end = max(info["end"], info_d["end"])
    for k, lo, hi in sf.entry0_diff(new_d, new):
        if k == 2 and sf.BOOT_SITE + 4 <= lo and hi <= sf.BOOT_SITE + 8:
            assert struct.unpack("<I", sm.Image(new).rd(sf.BOOT_SITE + 4, 4))[0] == info["place"]["stub"] | 1
            continue
        # the lite build also has the lite filter (24 B bigger: the settings / info / filter reserve at the hole's top moves
        # down), ir_title's caves without the Lite's id (12 B shorter, the relay and the filter's sites pointing into them):
        # words from the tail to the caves' end, and the pointers into that region (the by-value oracle is a local twin test)
        reg_hi = fullnam_route.image_hole_end(sm.Image(new)) + 0x100
        def ptr_to_region(x, w):
            try:
                return info["tail"] <= (sm.Image(x).u32(w & ~3) & ~1) < reg_hi
            except SystemExit:                                  # (not a mapped word of that image)
                return False
        ptr = all(ptr_to_region(x, w) for w in range(lo, hi) for x in (new, new_d))   # (a site's literal: the filter's / title's)
        assert (k == 0 and (info["tail"] <= lo and hi <= end or ui0 <= lo and hi <= ui1 or
                            all((w & ~3) in tw for w in range(lo, hi)) or
                            (info["tail"] <= lo and hi <= reg_hi)) or ptr), f"seg{k} {lo:#x}..{hi:#x}: unexplained"
    print(f"    lite: tail {info['used']} B used, {info['left']} B of the hole left (the twin without it: {info_d['used']} / "
          f"{info_d['left']}); cmd {sz['cmd']}, emmc {sz['emmc']}, afb {sz['afb']}, table {info['table_len']}")
    usyms = unbound_info.load(fn6c=True)[1]
    raw = reply(new, info["info_module"] + usyms["ui_cmd"])
    assert raw.hex() == info["table"]
    client = os.environ.get("UNBOUND_CLIENT_SRC")
    assert client, "UNBOUND_CLIENT_SRC is not set"
    sys.path.insert(0, client)
    import floor_firmware
    fw = floor_firmware.from_identity(msgpack.unpackb(raw + MF))
    if hasattr(fw.store, "kinds"):
        assert fw.store.kinds == (1, 2, 3) and fw.store.lite, fw.store
    else:
        print(f"    SKIP the kinds parse: the client in {client} has no kinds (set UNBOUND_CLIENT_SRC to unbound-lite)")
    # a release takes the lite store (no release refusal); the pair NAM_STORE_LITE / NAM_LITE_POOL is refused apart, either way
    for sw, li, why in ((dict(ALL, NAM_STORE_LITE="1"), built(ALL), "NAM_STORE_LITE needs NAM_AFB (the Lite feed) and NAM_LITE_POOL"),
                        ({k: v for k, v in LITE_REL.items() if k != "NAM_LITE_POOL"}, built(ALL), "NAM_STORE_LITE needs"),
                        ({k: v for k, v in LITE_REL.items() if k != "NAM_AFB"}, built(ALL), "NAM_STORE_LITE needs"),
                        ({k: v for k, v in LITE.items() if k != "NAM_LITE_POOL"}, built(DEBUG), "NAM_STORE_LITE needs"),
                        # the other side: the pool without the lite store (the Lite kernels read a pool no feed fills)
                        (dict(ALL, NAM_LITE_POOL="1"), built(ALL), "NAM_LITE_POOL needs NAM_STORE_LITE"),
                        (dict(DEBUG, NAM_LITE_POOL="1"), built(DEBUG), "NAM_LITE_POOL needs NAM_STORE_LITE")):
        try:
            sf.fn6c_apply_e0(li[1], li[2], _CACHE["template"], env_of(sw))
            raise RuntimeError("NAM_STORE_LITE without the pool / the pool without NAM_STORE_LITE was built")
        except AssertionError as e:
            assert why in str(e), e


def numbers(v):
    """Every number a decoded reply holds (map keys and values, lists; text of 8 hex digits read as a word)."""
    if isinstance(v, dict):
        return [x for k, y in v.items() for x in numbers(k) + numbers(y)]
    if isinstance(v, (list, tuple)):
        return [x for y in v for x in numbers(y)]
    if isinstance(v, bool) or not isinstance(v, (int, str)):
        return []
    if isinstance(v, str):
        return [int(v, 16)] if len(v) == 8 and all(c in "0123456789abcdefABCDEF" for c in v) else []
    return [v]


def test_0x4f_follows_the_move():
    """The FN6c ARM tail in the tables' hole: the info module (in its room in the hole) reads it through two words, and
    both name the hole's places. ui_tabp = the FN6c table's place, ui_more = nc_register | 1 of the 0x13 command
    module, both inside the hole (fullnam_route.image_hole) and the release image's json's (FN6C.ARM place / ui_more).
    0x4f's reply on the built bytes is the table read through ui_tabp: the bytes at its place == the json's table ==
    the reply's.
    The reply names no ARM address: no number in it (but the manifest's bytes) lies in local SRAM or in an Entry 0
    segment, so a host reads the move from no field; the 0x13 registration after it names the hole's command module.
    (The release image's switches: rel_sw.)"""
    new, _, linfo, info = built(rel_sw())
    im = sm.Image(new)
    h = fullnam_route.image_fn_hole(im, lite=rel_lite())
    lo, hi = h.start, h.top()
    usyms = unbound_info.load(fn6c=True)[1]
    rel = release().arm()
    tabp, more = im.u32(info["ui_tabp_word"]), im.u32(info["ui_more_word"])
    assert (info["ui_tabp_word"], info["ui_more_word"]) == (info["info_module"] + usyms["ui_tabp"],
                                                            info["info_module"] + usyms["ui_more"])
    assert tabp == info["place"]["table"] == rel["place"]["table"] and lo <= tabp and tabp + info["table_len"] <= hi, \
        (hex(tabp), hex(lo), hex(hi))
    assert more == info["ui_more"] == info["store"]["nc_register"] == rel["ui_more"] and more & 1 and \
        lo <= info["place"]["cmd"] < more < hi, (hex(more), hex(lo), hex(hi))
    tab = reply(new, info["info_module"] + usyms["ui_cmd"])
    assert tab == im.rd(tabp, info["table_len"]) == bytes.fromhex(info["table"]) == bytes.fromhex(rel["table"])
    t = msgpack.unpackb(tab + MF)
    spans = [(0x10000000, 0x10100000)] + [(s[3], s[3] + s[2]) for s in im.segs]
    named = [hex(v) for v in numbers({k: v for k, v in t.items() if k != "mf"}) if any(a <= v < b for a, b in spans)]
    assert not named, f"0x4f's reply names ARM addresses {named}"
    f, regs, _ = editor_floor(new)
    assert f.call(unbound_info.REGALL) == 0 and regs[-1][0] == 0x13 and all(lo <= (x & ~1) < hi for x in regs[-1][1][:2])


def test_switch_asserts():
    """The Needs column, a release with NAM_STORE_DEBUG, and HOLD both or neither."""
    for sw, msg in ((dict(NAM_AFB="1"), "NAM_FN6C"), (dict(NAM_FN6C="1", NAM_STORE_EMMC="1"), "NAM_STORE_CMD"),
                    (dict(NAM_FN6C="1", NAM_STORE_DEBUG="1"), "NAM_STORE_CMD"), (dict(NAM_FN6C="1", NAM_TONE="1"), "NAM_NO_POKE"),
                    (dict(NAM_FN6C="1", NAM_POLARITY="1"), "NAM_FLOOD_RIDE"),
                    (dict(CMD_ONLY, NAM_STORE_TITLE="1"), "NAM_STORE_EMMC"),
                    (dict(CMD_ONLY, NAM_STORE_DEBUG="1", NAM_RELEASE="1"), "release")):
        try:
            sf.fn6c_switches(env_of(sw))
            raise AssertionError(f"{sw} accepted")
        except AssertionError as e:
            assert msg in str(e), (sw, str(e))
    env = dict(BUILD_ENV)
    env.pop("NAM_FN6B")
    try:
        sf.fn6c_switches(dict(env, NAM_FN6C="1"))
        raise AssertionError("NAM_FN6C without NAM_FN6B accepted")
    except AssertionError as e:
        assert "NAM_FN6B" in str(e)
    _, locked_nohold, linfo_nohold, _ = built(CMD_ONLY)
    _, locked_hold, linfo_hold, _ = built(AFB_ONLY)
    for e0, li, sw in ((locked_nohold, linfo_nohold, AFB_ONLY), (locked_hold, linfo_hold, CMD_ONLY)):
        try:
            sf.fn6c_apply_e0(e0, li, _CACHE["template"], env_of(sw))
            raise AssertionError("a lock built with the other NAM_AFB accepted")
        except AssertionError as e:
            assert "HOLD" in str(e), str(e)


def test_check_stock_and_sites():
    """Every module's check_stock passes on the built Entry 0; the boot-site check refuses a changed byte, a second
    FN6c step (the site is no longer stock) and a branch into the window; the template check refuses another table."""
    new, locked, linfo, info = built(ALL)
    im = sm.Image(new)
    nam_store.check_stock(im)
    nam_afb.check_stock(im)
    unbound_info.check_stock_after_mirror(im)
    try:
        sf.fn6c_apply_e0(new, dict(linfo, end=info["end"]), _CACHE["template"], env_of(ALL))
        raise AssertionError("applied twice")
    except AssertionError as e:
        assert "not" in str(e)
    bad = sm.Image(locked)
    bad.wr(sf.BOOT_SITE + 2, b"\x0e\xf5")
    try:
        sf.fn6c_check_boot_site(bad)
        raise AssertionError("a changed boot site accepted")
    except AssertionError as e:
        assert "not stock" in str(e)
    t = list(_CACHE["template"])
    t[5] ^= 1
    try:
        sf.fn6c_apply_e0(locked, linfo, t, env_of(ALL))
        raise AssertionError("a template with a changed word accepted")
    except AssertionError as e:
        assert "template" in str(e) or "W[2]" in str(e), str(e)


def test_info_variants():
    """unbound_info: the base binary is the committed one (FN6b's), the FN6c variant assembles to its committed bytes,
    and the FN6c table refuses more than 200 B."""
    unbound_info.assemble(check=True)
    unbound_info.assemble(check=True, fn6c=True)
    try:
        unbound_info.table_fn6c([(380, 3600)] * 12, ["x" * 30] * 3, nam_store.store_table(), env_of(ALL))
        raise AssertionError("an oversize table accepted")
    except AssertionError as e:
        assert "bytes" in str(e)
    raw = unbound_info.table([(380, 3600), (383, 100)], {"NAM_SCREEN_MIRROR": "1"})
    assert unbound_info.unpack_table(raw) == ([(380, 3600), (383, 100)], ["mirror"])


def _k2():
    """The debug kernel (nam_floor5k2): a local piece, importable from the debug overlay (NAM_FN_OVERLAY) only."""
    import fn_overlay
    ov = fn_overlay.path()
    if ov and ov not in sys.path:
        sys.path.insert(0, ov)
    import nam_floor5k2
    return nam_floor5k2


def test_fn_irq_matches_k2():
    """fn_irq's IRPTEN / IRQ_OFF / irq_back equal the debug kernel's (nam_floor5k2, when the overlay has it: otherwise
    this skips). Last in the file: importing nam_floor5k2 patches nam_floor5 in place."""
    import fn_irq
    try:
        k2 = _k2()
    except ImportError as e:
        print(f"SKIP test_fn_irq_matches_k2: nam_floor5k2 is not importable ({e})")
        return
    assert fn_irq.IRPTEN == k2.IRPTEN
    assert fn_irq.IRQ_OFF == k2.IRQ_OFF
    assert fn_irq.irq_back("x") == k2.irq_back("x")


# fn2_ep.hook_text() (the endpoint's receive hook) as assembled input: pinned, so a change to fn_link_hook shows here
HOOK_TEXT_MD5 = "80ab36c630b9f20d72ffaede017512f9"


def test_fn_link_hook_matches_k2():
    """fn_link_hook's code is nam_floor5k2.hook_src() from t2_rx_cb: on (when the overlay has nam_floor5k2:
    otherwise this skips), and fn2_ep.hook_text() (its output) is unchanged. Last in the file (see above)."""
    import hashlib
    import fn2_ep
    import fn_link_hook
    out = fn2_ep.hook_text()
    assert hashlib.md5(out.encode()).hexdigest() == HOOK_TEXT_MD5, "fn2_ep.hook_text() changed"
    assert ".section" not in fn_link_hook.hook_code() and fn_link_hook.hook_code().startswith("t2_rx_cb:")
    try:
        k2 = _k2()
    except ImportError as e:
        print(f"SKIP test_fn_link_hook_matches_k2 (k2 comparison): nam_floor5k2 is not importable ({e})")
        return
    t = k2.hook_src()
    assert fn_link_hook.hook_code() == t[t.index("t2_rx_cb:"):]


TESTS = [v for k, v in list(globals().items()) if k.startswith("test_")]


def main():
    sel = sys.argv[sys.argv.index("-k") + 1] if "-k" in sys.argv else None
    ok = bad = skipped = 0
    for t in TESTS:
        if sel and sel not in t.__name__:
            continue
        try:
            t()
            print(f"PASS {t.__name__}")
            ok += 1
        except Skip as e:
            print(f"SKIP {t.__name__}: {e}")
            skipped += 1
        except Exception as e:                       # noqa: BLE001
            import traceback
            traceback.print_exc()
            print(f"FAIL {t.__name__}: {e!r}")
            bad += 1
    print(f"{ok} passed, {bad} failed" + (f", {skipped} skipped" if skipped else ""))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
