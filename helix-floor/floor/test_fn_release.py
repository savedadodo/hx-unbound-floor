"""The FN kernel's release build and its debug overlay (fn_overlay): the reader, KCODE2's POKE and pk_tgt runs are
same-length fills without NAM_FN_OVERLAY, and come from the overlay folder with it.

- test_overlay_partial_refused: NAM_FN_OVERLAY naming no folder, or a folder without nam_floor5k.py / fn_debug_kernel.py, stops
  the kernel's import with SystemExit naming what is missing (never a silent release kernel).
- test_release_runs: the release FN6c kernel (assembled in a child): every section the size it has, the three runs at
  their pinned places, each `JUMP pk_no` then NOPs, pk_no at FN_PASS, no reader / POKE label but the anchors.
- test_ep0_latch_exit: FN6c's EP0 (FN6b's kernel text with every EP0 switch, fn6c_tone.apply) with and without the
  latch exit: the exit takes LX_N of the room's NOPs (room 11 -> 1), every label but the new ep_lx keeps its place, and
  the PM words differ exactly at ep_m's latched branch (now to ep_lx) and ep_lx's LX_N words just before the room's last
  NOP; ep_lx's text is fn6c_tone.lx_text() (LX_CALLS calls).
- test_trip_hold: the FN6c kernel (NAM_AFB) against FN6b's (fn6c_diff, in a child): FN_TRIP's `R6 = LATCH_HOLD;` loads
  TRIP_HOLD (HOLD_CALLS << 2 = 5,408 calls) instead of HOLD_CALLS << 20, the same instruction at the same PC between
  FN_TRIP and fn_hold; KCODE differs from FN6b's exactly at that word, the cap's CALL, the cap's CAP_N words and the 8
  MODEL_* sites (release).
- test_ep0_release_word: the release's EP0 decode word (fn6c_tone.apply_release_decode; nam_full2_floor applies it in
  the release kernel under NAM_AFB): FN6c's EP0 text (every EP0 switch, the latch exit) with and without it assembles to
  the same labels and section sizes and differs in one PM word, inside EP0, `COMP(R15, R14);` -> `COMP(R14, R14);`; the
  release kernel has the new word there; the release image against the debug twin (test_release_diff_budget's pair):
  that word is one of Entry 2's two PM words outside the debug runs (its boot words only), and Entry 5 differs at chain F's
  sources of those boot words (image F's copy of EP0).
- test_no_store_debug_ops_in_user_builds: the release in the Full-only mix (LOOK_A_MIX) and the page's NAM Full build (--mix
  WORKER_MIX) have no store debug op (json and the nc_feat word in the image: FEAT_EMMC | FEAT_AFB).
- test_selm_needs_release_decode: AFB's C_SELM (Model = slot) and the kernel's EP0 release decode only together
  (build_floor2.release_decode_check refuses either alone); the release has both, the debug twin neither.
- test_twin_poll_record: the debug twin's poll record (fn6b_island.apply_poll_record): the release
  kernel has the island flush's NOP at fn6b_island.poll_record_pm (ISL_OFF + 8), the debug kernel (NAM_FN_OVERLAY)
  `DM(fn6b_island.PL) = R2;` there with every label at the same PC; the release image against the debug twin: that PM
  word is the other of Entry 2's two words outside the debug runs (its boot words only).
- test_filter_off_mix: the Full-only mix without NAM_IR_FILTER (the page's MNLF), in the release (the lite form) and in the Full-only
  fallback (FULL_ONLY_EXTRA): the filter's room is zeros (752 B / 728 B), no class table in the live.json, the settings module
  is the meter's alone (1,840 B), the info module at its usual room for that form (FILTER_OFF), s4 ==
  LITE_NOFILTER_S4_MD5 / FULL_ONLY_NOFILTER_S4_MD5.
- test_trip_cap: the cap (NAM_AFB): FN_TRIP's ST_LATCHED increment is `IF EQ CALL fn_cap;` (2 after the hold word),
  fn_cap is fn6c_tone.cap_text() at FN_HOOK_END = KCODE_PM + 1,391 (KCODE 1,391 + CAP_N <= KCODE_MAX), every KCODE label
  of FN6b's kernel at its FN6b PC, and fn6c_diff's KCODE set is exactly the MODEL_* sites, the hold word, the CALL and
  fn_cap's words.
- test_build_needs_only_stock: the release build (NAM_FULL_A2 unset) -> s4 == RELEASE_S4_MD5, rc 0, it reads only
  the stock .hxf and runs in one process; the plain Full-only fallback (FULL_ONLY_EXTRA) -> s4 == FULL_ONLY_PLAIN_S4_MD5, its json's
  profile named release-full-only (the release's: release); the overlay-on build (NAM_FN_OVERLAY and NAM_FULL_A2 from this process's
  environment) -> rc 0, and only the overlay's code opens an earlier image.
- test_fn_run_stage: fn_run.stage on small code (no stock needed): the stage's environment, module graph, sys.path,
  working folder and streams are its own and the caller's come back; a failure is a StageError; fn_run.memo outlives
  every drop.
- test_no_subprocess_on_build_path: the release --full build run as the web builder runs a step (the DRIVER text of
  floor-worker.js: setenv, then runpy of build_floor2.py; capstone None), NAM_DIAG=1, in a fresh process where starting
  a process raises (subprocess.run / Popen / call / check_call / check_output, os.system / spawn* / exec* / popen /
  startfile, and an audit hook on every process-start event): s4 == RELEASE_S4_MD5, no start attempted. Prints the
  build's wall time and peak memory (that process ran this one build first).
- test_diag_does_not_change_bytes: that build (NAM_DIAG=1: no simulator check) and the CLI release build (NAM_DIAG
  unset: image L's KernelCheck runs, its log says PASS) give the same .hxf MD5.
- test_two_builds_one_process: in that same process after it, a Lite-only build (the web builder's stage sequence of
  the store mix with no other option, C) == MAIN_LITE_MD5 (the CLI build of that mix, its REFERENCE), then the --full build again ==
  RELEASE_S4_MD5 and the first .hxf: no module state, environment or stream left over in either direction.
- test_worker_mix_no_subprocess: then, in that same process, the web builder's NAM Full build (build_floor2.py --mix
  WORKER_MIX): no process start, and the .hxf is the worker's REFERENCE for that mix.
- test_fn_requires_tables_sdram: --full's environment sets NAM_TABLES_SDRAM=1; stage_main with NAM_FULL=1 and without
  it is refused at import, by name.
- test_full_flag: --full is the NAM Full image's flag (build_floor2.FN6C_BUILDS), its switches and environment are the
  profile's (fn_profile: the release without NAM_FN_OVERLAY, the debug twin with it); --fn6c is an unknown flag, refused
  before anything is read.
- test_meter_at_prebuilt: NAM Full with NAM_DSP_METER=1 (and NAM_EMMC_ART=1) puts the meter at Look A's prebuilt
  place 0x1001F484 (dm_cfg 0x1001FB34; stage_full.meter_pad's 332 B after the IR title), the same module bytes as
  without NAM Full (relocated), and look_layout.find gives look_a.json's layout for that dm_cfg.
- test_meter_without_fn_at_main_place: without NAM_FULL the meter stays at main's own place, 0x1001F82C (dm_cfg
  0x1001FEDC), right after the screen mirror.
- test_same_mix_fn_zero: the Full-only fallback's Entry 0 (FULL_ONLY_EXTRA) against stage_main WITHOUT NAM_FULL in the same mix
  (nofn_build): every differing byte is in an FN module's range or hook site from the json, or in one of three classes checked by content
  ("FN extra rows" in the tables, "title at the hole end", "mirror / info placement under FN").
- test_same_mix_fn_zero_with_filter: the same with NAM_IR_FILTER=1: one more owned class, "IR filter placement" (the
  filter's module and its six sites: in the tables' hole's last bytes with FN, in the cave after the mirror without;
  with FN the store title's build writes the filter's two words for the Full, stage_full.filter_full_words).
- test_lite_same_mix_fn_zero, test_lite_same_mix_fn_zero_with_filter: the same on the release build itself (the lite
  form; the child checks the json's ARM lite is the form asked for): the IR title's caves name no id and their two exit
  words name the lite store title module (nam_title.entries(.., lite=True)), the info module at the lite room's place;
  with the filter FN's module is the lite variant (stage_full.lite_filter_build: no Full words for the FN6c step) in the
  hole's last 752 B, the image without FN's ir_filter.build([Lite's id]).
- test_hole_contents: in the Full-only fallback (FULL_ONLY_EXTRA) the tables' cave hole (the json's FN6C.TABLES) holds FN's modules at its start, back to back
  (FN_HOLE: the guard, PRE, route, lock, 0x13 command, store core, AFB, boot stub and FN6c 0x4f table, each its
  builder's bytes; the only FN json ranges inside it), the editor info module filling its room (FN_INFO: the 404 B
  below the filter's room) and zeros everywhere else; the hole's last 728 B stay free for the IR filter whether or not
  the build has it.
- test_hole_contents_with_filter: that hole in a build with NAM_IR_FILTER=1: FN's modules as above and the filter's
  module (the Lite's id only; the Full's id and the store's state block in its two Full words), its builder's bytes, in
  the hole's last 728 B (FN_FILTER), and the settings module (the filter's ID 61 declares a page) in its room reserved
  from the top below the info module's; zeros elsewhere.
- test_lite_hole_contents, test_lite_hole_contents_with_filter: the same on the release build (the lite form): FN_HOLE_LITE
  (the tail's lite variants, the 0x4f table in its 256 B slot, the lite store title module), FN_INFO_LITE, the lite
  filter in the hole's last 752 B (FN_FILTER_LITE), each its builder's bytes; zeros elsewhere.
- test_ir_filter_excludes_full: NAM_IR_FILTER=1 with NAM Full filters the NAM A2 Lite only by the slot classes
  (stage_main.filter_pids; in the built Full-only fallback the module lists the build json's Lite id and neither Full's nor the
  engine's; its Full words name the Full's id and nam_store.SB: the Full steps by the store's filled numbers), placed in
  the hole past FN's tail and below segment 1; the module's runtime is test_ir_filter.py's TestFullBesideLite and
  TestFullStore.
- test_lite_ir_filter_excludes_engine: the release build with NAM_IR_FILTER=1 holds the lite filter: its bytes
  stage_full.lite_filter_build()'s, its kinds table every NAM block (the NAM A2 Lite, the Full, the NAM Pedal, the NAM
  Lite 16 and NAM Lite 14, with ir_filter.KTAB's kind and classes), no engine, its state block word nam_store.SB, no Full words left for the FN6c step, in the hole's last 752 B
  (FN_FILTER_LITE), its six sites pointing at it.
- test_ir_filter_refused_beside_a_full_main_row: NAM_FULL=1 without NAM_FN6A (one NAM row, the Full block itself) refuses
  NAM_IR_FILTER=1 at import, by name; --full's three models load with it.
- test_seg1_below_look_a: no FN module in segment 1 (the json's lock and FN6c ARM places and the editor info module
  all in the tables' hole, the info module at its room's start); segment 1 ends with the screen mirror, at or below
  Look A's header module (m4/look_a.json parts.header), in the release mix and in Look A's widest mix with NAM Full
  (the screen mirror, NAM_DSP_METER, NAM_EMMC_ART, NAM_CLK_STOP, NAM_IR_FILTER, NAM_NAMES with the repo's
  names/real_names.csv; the filter's code in the hole too); pinned (SEG1_END).
- test_addrs_by_name: stage_main.build_e0's places are a namedtuple (stage_main.Addrs) that every reader takes by name
  (no `addrs[` and no tuple unpack in stage_main.py, stage_full.py, scripts/firmware_map.py); on the release in the
  Full-only mix (LOOK_A_MIX) live.json's settings / fs_tab are Addrs.sett's (build_e0 run again in the build's environment).
- test_settings_in_hole: on the release in the Full-only mix (LOOK_A_MIX) the settings module (the DSP meter's settings) is in the tables' hole, in
  the allocator's room reserved from the top below the info module's (settings.build's bytes at that base, its 13
  trampolines' literals base + the symbols, the room replayed from the image the same), FN's tail below it; segment 1
  ends with the screen mirror (nothing in the reserve); the hole holds zeros but in its allocator's rooms
  (Addrs.fx.hole.used()); Look A accepts the image.
- test_hook_sites_disjoint: FN's 10 hook sites and the info trampoline share no byte with settings.patches; the module
  holds none of Look A's look_layout patterns nor the meter's two words.
- test_store_look_a_fits: stage_look.py accepts the release in the Full-only mix (LOOK_A_MIX; and with NAM_FN_OVERLAY the twin) with segment 1 ending
  at SEG1_END["Look A"], no reserve in use.
- test_non_full_mix_unchanged: the MC and MLC mixes (no NAM Full: the store's placement, stage_store) are the worker's
  REFERENCE; the store mix with no other option's (C) REFERENCE is the Lite build test_two_builds_one_process makes.
- test_hole_take_never_overlaps_reserves: fn_hole.Hole refuses a take into the rooms reserved from the top and a reserve
  into what is taken, naming the free bytes between them.
- test_store_look_a: the Full-only mix (build_floor2.STORE_MIX) in the Full-only fallback (FULL_ONLY_EXTRA): s4 == FULL_ONLY_RELEASE_S4_MD5; stage_look.py (Look A, its
  prebuilt parts) accepts it: the meter at 0x1001F484 (dm_cfg 0x1001FB34), each pattern found once and the layout
  look_a.json's, Entry 0 only grows but at stage_look's five swapped words, the info trampoline untouched, the other
  entries identical; l6ia_verify ALL OK on the final image, whose md5 is FULL_ONLY_RELEASE_MD5; FIRMWARE_MAP.md's Full-only
  placement table is that build's. With NAM_FN_OVERLAY set the debug twin (the blank table) the same way, with the
  release's segments.
- test_lite_release_look_a: the same for the release (the lite form, the Full-only mix): s4 == LITE_RELEASE_S4_MD5, with Look
  A LITE_RELEASE_MD5, FIRMWARE_MAP.md's lite placement table is that build's, its 0x4f table has the store's kinds
  [1, 2, 3]; with NAM_FN_OVERLAY the lite twin.
- test_store_dsp_opt: the Full-only mix's final s4 (the release, the lite form; and the blank twin with NAM_FN_OVERLAY) is the s4 FN's checks read
  (kept as s4 + .preopt; its md5 printed by the build after them) with stage_dsp_opt's parcels and nothing else
  (stage_dsp_opt.check), its .hxf carries those entries, and the check catches one stray byte.
- test_blank_table_structure: the built-in weights with NAM_FULL_A2 unset (the release's): the A2 Full generator's
  12,146 words, every one +0.0; the table's ids, W[2] and AFB template hash pinned (BLANK_W2, BLANK_TPL_HASH).
- test_release_diff_budget: --full without the overlay (the blank table) -> against the reference s4 (the
  overlay-on build's, or FN_STAGE_A_S4: an s4 file built that way, with a capture): Entries 1, 3, 4, 6..15 identical;
  Entry 2 differs only inside the three runs the build's fn6c_images.pkl lists (starts asserted: reader 0xE4CD8 x 107,
  pk_tgt 0xE44C9 x 9, POKE 0xE4464 x 82), at the EP0 release decode word (test_ep0_release_word) and at the twin's
  poll record (test_twin_poll_record), the built reader
  and pk_tgt runs are the release kernel's `JUMP pk_no` then NOPs; Entry 5 differs only at chain F's sources of those
  words, at the Full table's value positions and, when the reference reads the Lite captures elsewhere than the
  release (the release's Lite kernels read the pool, NAM_LITE_POOL), at the Lite kernels' n_chk words (image L, F0L 13 /
  14: fn6c_checks.lite_pool_part); Entry 0
  only at the AFB module's template-hash word, the profile's words (the command module's nc_feat, 5 in the release and
  7 in the twin; the info module's ui_len and the FN6c 0x4f table: the two decoded tables are equal in every key but
  "feat", and the twin's feat is the release's + ["store_debug"], profile_table_problems), the profile's code forms
  (AFB's C_SELM word, 1 in the release and 0 in the twin; the lock's MAP and H1 halfwords and the route block's insert
  halfword, each word as its builder makes it in that profile: fullnam_lock.LOCK_DOC_RELEASE,
  fullnam_route.ROUTE_DOC_RELEASE) and its header's CRC word.
- test_profile_table_compare_bites: profile_table_problems passes the two profiles' tables and refuses any other
  difference (ver, fmt, a block, a store entry, a missing key, another feat).
- test_blank_build_diff_budget: the same two images, the table's part: the Full table (its place from the release
  build's json) differs only at the value map's positions (floats, the 32 integers with W[2]), its structure words are
  the reference's, the release's table is the blank generator's (W[2] BLANK_W2) and the reference's is not; Entry 0's
  one differing segment word but the profile's is the AFB template hash at the json's AFB module (BLANK_TPL_HASH in the
  release, the reference's own table's hash in the reference), and its header differs only in the CRC word.
- test_dsp_opt_beside_fn: --full with NAM_DSP_OPT=1 (stage_dsp_opt, DSP_OPT.md) against the release: every listed
  group applied (its stock hash holds on FN's Entry 2), only its parcels differ, none lies in FN's changes or
  regions, and no static jump links FN code and a rewritten routine either way.

The checks here hold for the blank release and for a reference built with any capture: no value of a capture is pinned
in the repo. Which s4 the overlay-on build must give is the overlay's own check (its reference module and tests).

Each build must end with rc 0 (post_s4_ok: the checks after s4 included). POST_S4_KNOWN names a failure that may be
tolerated while one is known (its last traceback frame, assert line and message); None means none.

The build tests need HX_FLOOR_HXF (the stock .hxf) and, for the overlay ones, NAM_FN_OVERLAY (the local overlay folder)
and NAM_FULL_A2 (the test capture the overlay-on build carries); without them they print SKIP. The
release build runs without NAM_FULL_A2 whatever this process's environment holds. Each build takes a few minutes and
writes only into a temporary folder (NAM_STAGE_DIR, -o).

Speed: the builds the selected tests need are run first, in parallel (prebuild: a pool of FN_RELEASE_JOBS builds, default
min(8, cpu_count // 2); FN_RELEASE_JOBS=1: none, every build runs where its test asks, one after another); the tests
then run in their order against those results, and check what they always did. Output: PREBUILD lines for the pool, the
builds' own lines at the test that first uses them, TIME lines (seconds) after each test and at the end.

usage: python test_fn_release.py [-k name]   (run directly, as test_fn6c_main)"""
import hashlib
import json
import os
import re
import shutil
import site
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
OVERLAY_ENV = "NAM_FN_OVERLAY"
# The release carries the Lite captures in the store (fn_profile.RELEASE: NAM_STORE_LITE, NAM_LITE_POOL);
# NAM_FN_FULL_ONLY (fn_profile.FULL_ONLY_ENV, FULL_ONLY_EXTRA as a build's extra) builds it without them: the Full-only's bytes, the fallback image.
FULL_ONLY_EXTRA = ("NAM_FN_FULL_ONLY=1",)
RELEASE_S4_MD5 = "9a9d2673d3cad2cd1f299939d2bc0d27"     # the release --full s4 (the blank Full table, tables in SDRAM)
FULL_ONLY_PLAIN_S4_MD5 = "7443f15f21528fea1ecd2fd59fe49b75"   # the same with FULL_ONLY_EXTRA (the Full-only's release --full s4)
# The release of the Full-only mix (build_floor2.STORE_MIX, NAM_FN_OVERLAY unset): its s4, and the .hxf after stage_look.py (Look A),
# the lite release (LITE_*) and the Full-only fallback (FULL_ONLY_*: FULL_ONLY_EXTRA, the Full-only's pins). The debug twin (the overlay, the blank
# table) is the overlay's own pin: the overlay is not in the repository.
LITE_RELEASE_S4_MD5 = "f2d2de01f1992a93dc9ce55bbf40a0f1"
LITE_RELEASE_MD5 = "5d6631471dcc83bcf3c36a545d614df1"
FULL_ONLY_RELEASE_S4_MD5 = "b6e67de6ea966fc2a3adbdd40613ae8a"
FULL_ONLY_RELEASE_MD5 = "e340732d9e19ebf627cf0688d1e37df4"
# The same mix without NAM_IR_FILTER (the page's MNLF, filter option off): the release s4 (lite; FULL_ONLY_EXTRA)
LITE_NOFILTER_S4_MD5 = "678799c3771ee8adefd1bdbf2fe52d39"
FULL_ONLY_NOFILTER_S4_MD5 = "00436c9bb3c1adfe0e41a11e4f861f4e"
RUNS = {"reader": (0xE4CD8, 107), "pk_tgt": (0xE44C9, 9), "poke": (0xE4464, 82)}    # release_debug_inventory 2.1
_CACHE = {}
# Prebuild (FN_RELEASE_JOBS, see prebuild() at the end): the results it computed wait in _CACHE like any build's, the lines
# a build prints when it first runs wait in _PENDING until the test that first asks for it (so the log reads as in a
# sequential run), a build that failed is raised again to each test that asks for it (_PRE["failed"]).
_PENDING = {}
_PRE = {"ran": False, "failed": {}}
JOBS_ENV = "FN_RELEASE_JOBS"
# A tolerated failure after s4 (a traceback's last frame suffix, its assert line, its message), or None: rc 0 only.
POST_S4_KNOWN = None


def base_env():
    """This process's environment without NAM_* and FN6* (NAM_FULL_A2 too: the release's blank table)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "FN6")) and k != JOBS_ENV}
    env["PYTHONUTF8"] = "1"
    return env


def _raise_prebuilt(key):
    """A prebuilt job that failed raises its error again where the test asks for it (as the build would have, run there)."""
    err = _PRE["failed"].get(key)
    if err is not None:
        raise err


def _emit(key):
    """Print the lines a build's first use prints (a prebuilt build's are held back until its first test)."""
    for line in _PENDING.pop(key, ()):
        print(line)


def run_child(code, env, *args, timeout=1800):
    return subprocess.run([PY, "-c", code, HERE, *args], env=env, cwd=HERE, capture_output=True, text=True,
                          timeout=timeout)


# ------------------------------------------------------------------ the overlay's refusals (no local resource needed)
_IMPORT = "import sys; sys.path.insert(0, sys.argv[1]); import nam_full_floor"


def test_overlay_partial_refused():
    tmp = tempfile.mkdtemp(prefix="fn_overlay_")
    try:
        r = run_child(_IMPORT, dict(base_env(), **{OVERLAY_ENV: os.path.join(tmp, "nope")}))
        assert r.returncode != 0 and "not a folder" in r.stderr, r.stderr[-800:]
        open(os.path.join(tmp, "fn_debug_kernel.py"), "w").write("# a partial overlay\n")
        r = run_child(_IMPORT, dict(base_env(), **{OVERLAY_ENV: tmp}))
        assert r.returncode != 0 and "nam_floor5k.py" in r.stderr and "Traceback" not in r.stderr, r.stderr[-800:]
        os.remove(os.path.join(tmp, "fn_debug_kernel.py"))
        open(os.path.join(tmp, "nam_floor5k.py"), "w").write("PEEK = ''\n")
        r = run_child(_IMPORT, dict(base_env(), **{OVERLAY_ENV: tmp}))
        assert r.returncode != 0 and "fn_debug_kernel.py" in r.stderr and "Traceback" not in r.stderr, r.stderr[-800:]
        r = run_child(_IMPORT + "; assert not nam_full_floor.DEBUG", base_env())
        assert r.returncode == 0, r.stderr[-800:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ the blank Full table (no built-in capture)
BLANK_W2 = 0x5BFB3633                        # the blank table's W[2] (the structure words' sum)
BLANK_TPL_HASH = 0xDEE4266E                  # nam_afb.tpl_hash of the blank table (the AFB template check)
_TABLE = r"""
import json, os, struct, sys
sys.path.insert(0, sys.argv[1])
import a2_ref
import nam_full_floor as K1
import nam_full_raw as R
import nam_afb as A
import nam_store as NS
w = K1.builtin_weights()
tab = R._table()
t = A.tables()
print("TABLE " + json.dumps(dict(n=len(w), n_gen=a2_ref.n_weights(K1.L.C), bits=sorted({struct.unpack("<I",
      struct.pack("<f", x))[0] for x in w}), words=len(tab), w2=tab[2], layout=R.layout_id(tab), vmap=R.vmap_id(),
      ids=[NS.LAYOUT, NS.VMAP], hash=t["hash"], tpl=A.check_template(tab, t), wsum=tab[t["wsum_pos"]],
      roll=[tab[r] for _p, _n, r in t["roll"]], a2=(w == a2_ref.load(os.environ["NAM_FULL_A2"], K1.L.C))
      if os.environ.get("NAM_FULL_A2") else None)))
"""


def blank_table(a2=None):
    """The generator's table facts in a child: NAM_FULL_A2 unset (the repo default), or set to a2."""
    env = base_env()
    if a2:
        env["NAM_FULL_A2"] = a2
    r = run_child(_TABLE, env)
    line = [x for x in r.stdout.splitlines() if x.startswith("TABLE ")]
    assert r.returncode == 0 and line, r.stderr[-3000:]
    return json.loads(line[-1][6:])


def test_blank_table_structure():
    """NAM_FULL_A2 unset: the built-in weights are the A2 Full generator's 12,146 words, every one +0.0; the table is
    13,495 words with the image's layout and value-map ids (nam_store.LAYOUT / VMAP), W[2] = BLANK_W2, the 30 rolling
    references and S_WSUM_REF 0, the AFB template check passes with hash BLANK_TPL_HASH. NAM_FULL_A2 set (a debug /
    overlay build): the weights are that capture's, the same length."""
    d = blank_table()
    assert d["n"] == d["n_gen"] == 12146 and d["bits"] == [0], (d["n"], d["n_gen"], d["bits"][:4])
    assert d["words"] == 13495 and [d["layout"], d["vmap"]] == d["ids"], (d["layout"], d["vmap"], d["ids"])
    assert d["w2"] == BLANK_W2 and d["hash"] == d["tpl"] == BLANK_TPL_HASH, (hex(d["w2"]), hex(d["hash"]))
    assert d["wsum"] == 0 and d["roll"] == [0] * 30 and d["a2"] is None
    a2 = os.environ.get("NAM_FULL_A2")
    if not (a2 and os.path.isfile(a2)):
        print("SKIP test_blank_table_structure (NAM_FULL_A2 half): NAM_FULL_A2 (the test capture) is not set")
        return
    d2 = blank_table(a2)
    assert d2["a2"] is True and d2["n"] == 12146 and d2["ids"] == [d2["layout"], d2["vmap"]]
    assert d2["w2"] != BLANK_W2 and d2["hash"] != BLANK_TPL_HASH


# ------------------------------------------------------------------ the release kernel's runs
_KERNEL = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
import nam_full2_floor as K
import fn6c_tone as TN
assert K.FN6C and not K.K.DEBUG
src = K.kernel_src(TN.FN6B_TABLES_BASE)
secs, syms = K.sasm.assemble(src, "nam_full2_floor.asm")
pm = {s.addr: list(s.words) for s in secs if s.kind == "pm"}
nop = K.sasm.assemble(".section pm 0x0\n    NOP;\n", "nop.asm")[0][0].words[0]
print("KERNEL " + json.dumps(dict(syms={k: v for k, v in syms.items() if isinstance(v, int)},
                                  pm={a: w for a, w in pm.items()}, nop=nop, src=src)))
"""


def release_kernel():
    if "rel" not in _CACHE:
        sys.path.insert(0, HERE)
        import build_floor2 as BF2
        env = dict(base_env(), **BF2.FN6C_KERNEL_ENV, NAM_MAX_BLOCKS="16")
        r = run_child(_KERNEL, env)
        line = [x for x in r.stdout.splitlines() if x.startswith("KERNEL ")]
        assert r.returncode == 0 and line, r.stderr[-3000:]
        _CACHE["rel"] = json.loads(line[-1][7:])
    return _CACHE["rel"]


def test_release_runs():
    import fn6c_tone as TN
    k = release_kernel()
    s, pm, src = k["syms"], {int(a): w for a, w in k["pm"].items()}, k["src"]
    want = sorted((a, n + (TN.CAP_N if x == "KCODE" else 0)) for x, a, n in TN.SECTIONS)    # (NAM_AFB: the cap)
    assert [(a, len(pm[a])) for a in sorted(pm)] == want, "a section's size"
    assert (s["FN_PEEK"], s["FN_PASS"] - s["FN_PEEK"]) == RUNS["reader"] and s["PK_NO"] == s["FN_PASS"]
    assert (s["PK_TGT"], s["LK_LOOP"] - s["PK_TGT"]) == RUNS["pk_tgt"]
    assert (TN.TONE_PM, s["FN_DMA_ABORT"] - TN.TONE_PM) == RUNS["poke"]
    jump = None
    for name, (lo, n) in RUNS.items():
        sec = max(a for a in pm if a <= lo)
        ws = pm[sec][lo - sec: lo - sec + n]
        if name == "poke":                       # (FN6c: NAM_NO_POKE's hole holds ep_tone; the fill is below)
            continue
        jump = ws[0] if jump is None else jump
        assert ws[0] == jump and all(w == k["nop"] for w in ws[1:]), f"{name}: not JUMP pk_no + NOPs"
    for lab in ("PK_INT", "PK_TGT_OK", "PK_RD", "PK_BAD", "PK_OUT", "PK_B", "PK_W", "PK_SUM", "PK_CS", "PK_WL",
                "PK_END", "PK_R2"):
        assert lab not in s, f"release kernel still has {lab}"
    code = "\n".join(x.split("//")[0] for x in src.splitlines())
    for frag in ("pk_tgt_ok", "pk_pk", "pk_int", "pk_sum", "DM(FN_BASE + S_PK_"):
        assert frag not in code, f"release kernel text has {frag!r}"


# ------------------------------------------------------------------ EP0's latch exit, DSP 1's timed trip latch
_ROWS = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import fn6c_tone as TN
base = TN.fn6b_kernel_text()
asm = TN._sasm().assemble(base, "fn6b.asm")
out = {}
for name, x in (("lx", True), ("nolx", False)):
    r = TN.room_row(base, name, asm, no_poke=True, tone=True, flood_ride=True, polarity=True, latch_exit=x)
    pm = {s.addr: list(s.words) for s in r["secs"] if s.kind == "pm"}
    out[name] = dict(room=r["ep0_room"], syms={k: v for k, v in r["syms"].items() if isinstance(v, int)}, pm=pm,
                     text=r["text"], moved=r["pins_moved"], sizes_ok=r["sizes_ok"])
j = TN._sasm().assemble(f".section pm {out['lx']['syms']['EP_M'] + 3:#x}\n    IF EQ JUMP {out['lx']['syms']['EP_LX']:#x};\n", "j.asm")
out["jump"] = j[0][0].words[0]
print("ROWS " + json.dumps(out))
"""


def latch_rows():
    if "rows" not in _CACHE:
        r = run_child(_ROWS, base_env())
        line = [x for x in r.stdout.splitlines() if x.startswith("ROWS ")]
        assert r.returncode == 0 and line, r.stderr[-3000:]
        _CACHE["rows"] = json.loads(line[-1][5:])
    return _CACHE["rows"]


def test_ep0_latch_exit():
    import fn6c_tone as TN
    d = latch_rows()
    a, b = d["nolx"], d["lx"]
    assert (a["room"], b["room"]) == (TN.LX_N + 1, 1), (a["room"], b["room"])
    assert a["sizes_ok"] and b["sizes_ok"] and a["moved"] == b["moved"] == [], (a["moved"], b["moved"])
    sa, sb = a["syms"], b["syms"]
    assert set(sb) - set(sa) == {"EP_LX"} and not set(sa) - set(sb), sorted(set(sa) ^ set(sb))
    moved = sorted(k for k in sa if sa[k] != sb[k])
    assert not moved, f"labels moved by the exit: {moved[:8]}"
    lx = sb["EP_LX"]
    assert lx + TN.LX_N + 1 == sb["EP0_MAIN_END"], (hex(lx), hex(sb["EP0_MAIN_END"]))
    diff = sorted(int(s) + k for s in b["pm"] for k, (x, y) in enumerate(zip(b["pm"][s], a["pm"][s])) if x != y)
    assert [len(b["pm"][s]) for s in sorted(b["pm"])] == [len(a["pm"][s]) for s in sorted(a["pm"])]
    assert diff == [sa["EP_M"] + 3] + list(range(lx, lx + TN.LX_N)), [hex(x) for x in diff]
    ep0 = str(TN.SECTIONS[4][1])
    assert b["pm"][ep0][sa["EP_M"] + 3 - int(ep0)] == d["jump"], "ep_m's latched branch is not IF EQ JUMP ep_lx"
    t = b["text"]
    assert t.count(TN.lx_text()) == 1 and t.count("JUMP ep_lx;") == 1 and TN.LATCHED_OLD not in t
    assert TN.n_instr(TN.lx_text()) == TN.LX_N and f"    R1 = {TN.LX_CALLS};" in TN.lx_text()
    assert TN.LX_CALLS > 3000, "LX_CALLS must exceed LATCH_WINDOW: the next session's first under-run starts a run"
    print(f"    room {a['room']} -> {b['room']}; ep_lx {lx:#x} x {TN.LX_N}; ep_m's branch {sa['EP_M'] + 3:#x}; "
          f"no label moved; LX_CALLS {TN.LX_CALLS}")


_RELW = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import fn6c_tone as TN
base = TN.fn6b_kernel_text()
asm = TN._sasm().assemble(base, "fn6b.asm")
out = {}
for name, x in (("rel", True), ("twin", False)):
    r = TN.room_row(base, name, asm, no_poke=True, tone=True, flood_ride=True, polarity=True, release_decode=x)
    pm = {s.addr: list(s.words) for s in r["secs"] if s.kind == "pm"}
    out[name] = dict(room=r["ep0_room"], syms={k: v for k, v in r["syms"].items() if isinstance(v, int)}, pm=pm,
                     moved=r["pins_moved"], sizes_ok=r["sizes_ok"], n_rel=r["text"].count(TN.REL_NEW),
                     n_old=r["text"].count(TN.REL_OLD))
w = lambda line: TN._sasm().assemble(f".section pm 0x0\n{line}\n", "w.asm")[0][0].words[0]
out["old"], out["new"] = w("    COMP(R15, R14);"), w("    COMP(R14, R14);")
print("RELW " + json.dumps(out))
"""


def ep0_release_word():
    """The release decode word on FN6c's EP0 text (every EP0 switch, the latch exit): {pc, old, new, rows}."""
    if "relw" not in _CACHE:
        r = run_child(_RELW, base_env())
        line = [x for x in r.stdout.splitlines() if x.startswith("RELW ")]
        assert r.returncode == 0 and line, r.stderr[-3000:]
        d = json.loads(line[-1][5:])
        a, b = d["twin"], d["rel"]
        diff = sorted(int(sec) + k for sec in b["pm"] for k, (x, y) in enumerate(zip(b["pm"][sec], a["pm"][sec]))
                      if x != y)
        assert len(diff) == 1, [hex(x) for x in diff]
        d["pc"] = diff[0]
        _CACHE["relw"] = d
    return _CACHE["relw"]


def test_ep0_release_word():
    import fn6c_tone as TN
    d = ep0_release_word()
    a, b, pc = d["twin"], d["rel"], d["pc"]
    assert a["sizes_ok"] and b["sizes_ok"] and a["moved"] == b["moved"] == [] and a["room"] == b["room"], \
        (a["moved"], b["moved"], a["room"], b["room"])
    assert a["syms"] == b["syms"], sorted(k for k in a["syms"] if a["syms"][k] != b["syms"].get(k))[:8]
    ep0 = str(TN.SECTIONS[4][1])
    assert TN.SECTIONS[4][0] == "EP0" and int(ep0) <= pc < b["syms"]["EP0_MAIN_END"], (hex(pc), TN.SECTIONS[4])
    assert (a["pm"][ep0][pc - int(ep0)], b["pm"][ep0][pc - int(ep0)]) == (d["old"], d["new"]) != (d["new"], d["new"]), \
        (hex(a["pm"][ep0][pc - int(ep0)]), hex(b["pm"][ep0][pc - int(ep0)]))
    assert (b["n_rel"], b["n_old"], a["n_rel"], a["n_old"]) == (1, 0, 0, 1)
    assert b["pm"][ep0][pc - int(ep0) + 1] == a["pm"][ep0][pc - int(ep0) + 1], "the branch after the decode changed"
    k = release_kernel()                          # the release kernel (nam_full2_floor.kernel_src, NAM_FN_OVERLAY unset)
    pm = {int(x): v for x, v in k["pm"].items()}
    assert pm[int(ep0)][pc - int(ep0)] == d["new"], hex(pm[int(ep0)][pc - int(ep0)])
    assert k["src"].count(TN.REL_NEW) == 1 and TN.REL_OLD not in k["src"]
    bd, why = budget()                            # the images: the release against the debug twin
    if bd is None:
        print(f"    (the image part skipped: {why})")
    else:
        assert hex(pc) in bd["pm_outside"] and sorted(bd["pm_outside"]) == sorted(listed_outside()) and \
            bd["e5_ep0"], (bd["pm_outside"], bd["e5_ep0"])
        assert bd["pm_outside_boot"][hex(pc)] and set(bd["boot_outside"]) <= \
            {w for p in listed_outside() for w in bd["pm_outside_boot"][p]}, bd["boot_outside"]
    print(f"    EP0 decode at {pc:#x}: {d['old']:#014x} -> {d['new']:#014x} (release); no label moved"
          + ("" if bd is None else f"; Entry 2 {bd['pm_outside']}, image F's copy at Entry 5 {bd['e5_ep0']}"))


_RELDEC = r"""
import sys
sys.path.insert(0, sys.argv[1])
import build_floor2 as B
on = "FN6c: switches NAM_AFB; EP0 room 0; EP0 release decode on"
off = on[:-2] + "off"
assert B.release_decode_check({"afb": {"selm": 1}}, on) == 1
assert B.release_decode_check({"afb": {"init": 1}}, off) == 0 and B.release_decode_check({}, off) == 0
refused = 0
for finfo, kline in (({"afb": {"selm": 1}}, off), ({"afb": {}}, on), ({}, on), ({"afb": {"selm": 1}}, on[:on.rindex(";")])):
    try:
        B.release_decode_check(finfo, kline)
    except AssertionError:
        refused += 1
print("RELDEC", refused)
"""


def test_selm_needs_release_decode():
    """Model = slot (AFB's C_SELM, the release) and EP0's release decode in the kernel go together:
    build_floor2.release_decode_check refuses C_SELM without the decode, the decode without C_SELM and a kernel line that
    does not say; the release build's json has both (ARM afb selm 1, KERNEL kline "EP0 release decode on"), and with
    the overlay the debug twin has neither (the Full-only mix's builds)."""
    r = run_child(_RELDEC, base_env())
    assert r.returncode == 0 and "RELDEC 4" in r.stdout, r.stdout[-800:] + r.stderr[-1500:]
    res, why = build_res()
    if res is None:
        print(f"    (the builds' part skipped: {why})")
        return
    for overlay, selm, dec in ((None, 1, "on"), (os.environ.get(OVERLAY_ENV), 0, "off")):
        if overlay is None and selm == 0:
            continue
        stage = fn6c_build(overlay, LOOK_A_MIX, a2=False)              # (the Full-only mix: test_store_look_a's builds)
        j = json.load(open(os.path.join(os.path.dirname(stage[0]), "fn6c.hxf.fn2.json"), encoding="utf-8"))
        got = (j["FN6C"]["ARM"].get("afb", {}).get("selm", 0), j["FN6C"]["KERNEL"]["kline"].rsplit(";", 1)[-1].strip())
        assert got == (selm, f"EP0 release decode {dec}"), (overlay, got)
    print("    C_SELM and EP0's release decode: refused alone (4 cases); release (1, on)"
          + (", debug twin (0, off)" if os.environ.get(OVERLAY_ENV) else ""))


_TWINK = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
import nam_full2_floor as K
import fn6c_tone as TN
import fn6b_island as BI
assert K.FN6C and K.K.DEBUG
src = K.kernel_src(TN.FN6B_TABLES_BASE)
secs, syms = K.sasm.assemble(src, "nam_full2_floor.asm")
pm = {s.addr: list(s.words) for s in secs if s.kind == "pm"}
rec = K.sasm.assemble(f".section pm 0x0\n    DM({BI.PL:#x}) = R2;\n", "r.asm")[0][0].words
print("TWINK " + json.dumps(dict(syms={k: v for k, v in syms.items() if isinstance(v, int)}, pm=pm, rec=list(rec),
                                 n_new=src.count(BI.PL_NEW), n_old=src.count(BI.PL_OLD))))
"""


def twin_kernel():
    """The debug kernel (NAM_FN_OVERLAY set: nam_full_floor.DEBUG) as kernel_src composes it, or None without the
    overlay."""
    if "twink" not in _CACHE:
        ov = os.environ.get(OVERLAY_ENV)
        if not ov:
            return None
        sys.path.insert(0, HERE)
        import build_floor2 as BF2
        env = dict(base_env(), **BF2.FN6C_KERNEL_ENV, NAM_MAX_BLOCKS="16")
        env[OVERLAY_ENV] = ov
        r = run_child(_TWINK, env)
        line = [x for x in r.stdout.splitlines() if x.startswith("TWINK ")]
        assert r.returncode == 0 and line, r.stderr[-3000:]
        _CACHE["twink"] = json.loads(line[-1][6:])
    return _CACHE["twink"]


def poll_record_pc():
    import fn6b_island as BI
    return BI.poll_record_pm(release_kernel()["syms"])


def listed_outside():
    """Entry 2's PM words outside the debug runs, release against the twin: the EP0 release decode word and the twin's
    poll record (hex, as the budget child reports them)."""
    return [hex(ep0_release_word()["pc"]), hex(poll_record_pc())]


def test_twin_poll_record():
    import fn6b_island as BI
    k = release_kernel()
    pm = {int(a): w for a, w in k["pm"].items()}
    p = poll_record_pc()
    assert p == k["syms"]["ISL_OFF"] + 8 and k["syms"]["ISL_OFF"] < p < k["syms"]["ISL_SIL"], hex(p)
    sec = max(a for a in pm if a <= p)
    assert pm[sec][p - sec] == k["nop"] and k["src"].count(BI.PL_OLD) == 1 and BI.PL_NEW not in k["src"], \
        hex(pm[sec][p - sec])
    assert BI.PL == BI.H4D + 6 and not BI.H4D_RANGE[0] <= BI.PL < BI.H4D_RANGE[1], hex(BI.PL)
    t = twin_kernel()
    if t is None:
        print(f"    (the debug kernel part skipped: {overlay_skip()})")
    else:
        tpm = {int(a): w for a, w in t["pm"].items()}
        assert (t["n_new"], t["n_old"]) == (1, 0) and len(t["rec"]) == 1 and tpm[sec][p - sec] == t["rec"][0], \
            (t["n_new"], t["n_old"], hex(tpm[sec][p - sec]))
        moved = sorted(x for x in k["syms"] if x in t["syms"] and k["syms"][x] != t["syms"][x])   # (the debug runs add labels)
        assert not moved and set(k["syms"]) <= set(t["syms"]), (moved[:8], sorted(set(k["syms"]) - set(t["syms"]))[:8])
        diff = sorted(a + i for a in pm for i, (x, y) in enumerate(zip(pm[a], tpm[a])) if x != y)
        assert hex(p) in map(hex, diff) and [len(pm[a]) for a in sorted(pm)] == [len(tpm[a]) for a in sorted(tpm)]
    bd, why = budget()
    if bd is None:
        print(f"    (the image part skipped: {why})")
    else:
        assert hex(p) in bd["pm_outside"] and bd["pm_outside_boot"][hex(p)], (bd["pm_outside"], hex(p))
    print(f"    the twin's poll record at {p:#x}: NOP (release) -> DM({BI.PL:#x}) = R2 (debug twin); no label moved")


_TRIP = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import nam_full2_floor as K
import fn6c_tone as TN
d = K.fn6c_diff()
src = K.kernel_src(TN.FN6B_TABLES_BASE)
w = lambda line, pc: K.sasm.assemble(f".section pm {pc:#x}\n{line}\n", "w.asm")[0][0].words[0]
print("TRIP " + json.dumps(dict(pm=d["pm"], sites=d["model_sites"], trip=d["trip_hold"], call=d["cap_call"],
      cap=d["cap"], syms={k: v for k, v in d["syms"].items() if isinstance(v, int)}, base_syms={k: v for k, v in
      d["base_syms"].items() if isinstance(v, int)}, release=d["release"], hold_calls=K.K.HOLD_CALLS,
      call_word=w("    IF EQ CALL " + hex(d["syms"]["FN_CAP"]) + ";", d["cap_call"]), src_cap=src.count(TN.cap_text()),
      src_cap_old=src.count(TN.CAP_OLD),
      old=w("    R6 = " + hex(K.K.HOLD_CALLS << 20) + ";", d["trip_hold"]), new=w("    R6 = 5408;", d["trip_hold"]),
      src_old=src.count(TN.TRIP_OLD), src_new=src.count(TN.TRIP_NEW))))
"""


def trip_child():
    if "trip" not in _CACHE:
        sys.path.insert(0, HERE)
        import build_floor2 as BF2
        r = run_child(_TRIP, dict(base_env(), **BF2.FN6C_KERNEL_ENV, NAM_MAX_BLOCKS="16"))
        line = [x for x in r.stdout.splitlines() if x.startswith("TRIP ")]
        assert r.returncode == 0 and line, r.stderr[-3000:]
        _CACHE["trip"] = json.loads(line[-1][5:])
    return _CACHE["trip"]


def test_trip_hold():
    import fn6c_tone as TN
    d = trip_child()
    s, t = d["syms"], d["trip"]
    assert TN.TRIP_HOLD == d["hold_calls"] << 2 == 5408, (TN.TRIP_HOLD, d["hold_calls"])
    assert s["FN_TRIP"] < t < s["FN_HOLD"], (hex(t), hex(s["FN_TRIP"]), hex(s["FN_HOLD"]))
    assert d["release"] and d["pm"]["KCODE"] == sorted(d["sites"] + [t, d["call"]] + d["cap"]),         [hex(x) for x in d["pm"]["KCODE"]]
    assert (d["src_old"], d["src_new"]) == (0, 1), (d["src_old"], d["src_new"])
    k = release_kernel()
    pm = {int(a): w for a, w in k["pm"].items()}
    sec = max(a for a in pm if a <= t)
    assert pm[sec][t - sec] == d["new"] != d["old"], (hex(pm[sec][t - sec]), hex(d["new"]), hex(d["old"]))
    print(f"    FN_TRIP's R6 load at {t:#x}: {d['old']:#014x} -> {d['new']:#014x} (HOLD_CALLS << 2 = {TN.TRIP_HOLD})")


def test_trip_cap():
    import fn6c_tone as TN
    d = trip_child()
    s, b = d["syms"], d["base_syms"]
    cap = s["FN_CAP"]
    assert cap == b["FN_HOOK_END"] == s["FN_HOOK_END"] == TN.SECTIONS[0][1] + TN.KCODE_N, (hex(cap), hex(b["FN_HOOK_END"]))
    assert d["cap"] == list(range(cap, cap + TN.CAP_N)) and TN.KCODE_N + TN.CAP_N <= 1400, d["cap"]
    assert d["call"] == d["trip"] + 2 and s["FN_TRIP"] < d["call"] < s["FN_HOLD"], (hex(d["call"]), hex(d["trip"]))
    lo, hi = TN.SECTIONS[0][1], TN.SECTIONS[0][1] + TN.KCODE_N
    moved = sorted(k for k, v in b.items() if lo <= v < hi and s.get(k) != v)
    assert not moved and [k for k, v in s.items() if lo <= v <= cap + TN.CAP_N and k not in b] == ["FN_CAP"], moved
    assert (d["src_cap"], d["src_cap_old"]) == (1, 0), (d["src_cap"], d["src_cap_old"])
    k = release_kernel()
    pm = {int(a): w for a, w in k["pm"].items()}
    assert len(pm[lo]) == TN.KCODE_N + TN.CAP_N and pm[lo][d["call"] - lo] == d["call_word"]
    print(f"    fn_cap {cap:#x} x {TN.CAP_N} (KCODE {TN.KCODE_N} -> {TN.KCODE_N + TN.CAP_N}); CALL at {d['call']:#x}; "
          f"no KCODE label moved")


# ------------------------------------------------------------------ the repo holds no debug-only tool
RE_MODULES = ("nam_floor5k", "nam_floor5k2", "t2_image_kernel", "peek_proto", "slot" + "_watch", "dsp1_mem_read")
# (the host tools, the reader's source folder, debug images and the work folder, written in pieces so this file does
# not match its own grep)
HOST_TOOL = "nam" + "_send"                  # the host-tool folder's bare name: never in a code line of helix-floor/floor *.py
LOCAL_RE = "|".join([HOST_TOOL, "slot" + "_watch", "PEEK" + "2", "src" + "-peek",
                     "(?i:local" + " only|local" + " test|not for" + " commit)", "[A-Z0-9]+_(?:BUILD_" + "PLAN|DESI" + "GN)" + chr(92) + "b|STAGE" + "3",
                     "mem" + "_reads", "[A-Za-z0-9]_stu" + "dy" + chr(92) + "b", "fn6[abc]" + chr(92) + "w*_bu" + "ilt" + chr(92) + "b", chr(92) + "bT" + "2(?:'s| image| kernel| block| window)",
                     "fullnam1" + "_map", "fn5" + "_boot", chr(92) + "bTa" + "sks? " + chr(92) + "d", chr(92) + "bdes" + "ign " + chr(92) + "d",
                     chr(92) + "bpl" + "an " + chr(92) + "d",
                     chr(92) + "bJ[12]" + chr(92) + "b|J" + "2-DSP|decision [A-Z]" + chr(92) + "d|plan " + "sketch|" + chr(92) + "bitems? [A-Z]" + chr(92) + "d|review [MR]" + chr(92) + "d" + chr(92) + "b|coordin" + "ator|" + chr(92) + "bU1" + chr(92) + "b|[Tt]he pl" + "an's " + chr(92) + "d|[Ss]tudy " + chr(92) + "d",
                     "(?<![" + chr(92) + "w.])work" + "[/" + chr(92) * 2 + "]"])


# documents the upstream files name that are not in this repo (not ours: left as they are); any other .md a file of
# helix-floor/floor names must be a file of the repo
UPSTREAM_DOC_REFS = {"floor-port-findings.md", "REVIEW_2026-11-01.md", "NAM_LITE_DSP_LOAD.md", "KIT_UNIT_MEASUREMENTS.md",
                     "self.md", "LIVE_LOOK.md", "LINK_SHARING.md"}   # (the last two: hx-edit-unbound docs, named by the live tools)


def test_guard_patterns_catch_samples():
    """LOCAL_RE matches each kind of local reference (a sample of each, written in pieces) and none of the clean lines."""
    import re
    pat = re.compile(LOCAL_RE)
    dirty = ["see " + "mem" + "_reads/20261204.json", "the direct_upload" + "_stu" + "dy 2.4", "as in fn6b_f0l" + "_built 5",
             "T" + "2's window", "fullnam1" + "_map.py's first fit", "(fn5" + "_boot/e2.bin)", "Ta" + "sk 5: the clock", "(des" + "ign 3.2)",
             "FN6C pl" + "an 1.5", "the " + "wo" + "rk/ folder", "(J" + "1 S3)", "decision U" + "1", "the pl" + "an's 3", "(stu" + "dy 2.1)", "the coordin" + "ator's call", "nam" + "_send/x.py", "PEE" + "K2 decodes", "local " + "only"]
    clean = ["the DMA's window", "The plan's RAM writes", "the tasks are queued", "a design that is fixed", "the NAM Lite kernel (nam_floor)", "plan B",
             "t2_layout.frame_csum", "STOCK_BASE_PCT: DSP 1's stock load"]
    missed = [s for s in dirty if not pat.search(s)]
    wrong = [s for s in clean if pat.search(s)]
    assert not missed and not wrong, f"not caught: {missed}; caught but clean: {wrong}"


def code_words(text):
    """[(line, word)] of a Python source's code: identifiers, defined and imported names and string constants (f-string
    parts included); comments and docstrings are left out."""
    import ast
    tree = ast.parse(text)
    docs = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body:
            first = n.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                docs.add(id(first.value))
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
            out.append((n.lineno, n.value))
        elif isinstance(n, ast.Name):
            out.append((n.lineno, n.id))
        elif isinstance(n, ast.Attribute):
            out.append((n.lineno, n.attr))
        elif isinstance(n, (ast.alias, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.append((n.lineno, n.name))
        elif isinstance(n, ast.ImportFrom) and n.module:
            out.append((n.lineno, n.module))
    return out


def test_code_scan_sees_code_not_comments():
    """code_words: a path built from the host-tool folder, an import of it and an identifier of that name are code; a
    comment and a docstring that name it are not (the docs are cleaned separately; this scan holds the code to the rule)."""
    w, q3 = HOST_TOOL, chr(34) * 3
    code = {
        "path": f"import os\np = os.path.join(WORK, '{w}', 'x')\n",
        "fstring": f"p = f'{{WORK}}/{w}/x'\n",
        "import": f"import {w}\n",
        "from": f"from {w}.sub import f\n",
        "name": f"{w} = 1\n",
        "attr": f"x.{w}()\n",
        "def": f"def {w}():\n    pass\n",
    }
    for kind, src in code.items():
        assert any(w in s for _, s in code_words(src)), f"a {kind} that names the folder is not seen"
    quiet = {
        "comment": f"x = 1  # see {w}/tool.py\n",
        "module doc": f"{q3}Uses {w}.{q3}\nx = 1\n",
        "function doc": f"def f():\n    {q3}The {w} tool.{q3}\n    return 1\n",
    }
    for kind, src in quiet.items():
        assert not any(w in s for _, s in code_words(src)), f"a {kind} is read as code"


def repo_files():
    """The files git tracks under helix-floor/ (or, outside a git checkout, the files on disk but caches)."""
    top = os.path.normpath(os.path.join(HERE, "..", ".."))
    r = subprocess.run(["git", "-C", top, "ls-files", "--", "helix-floor"], capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip():
        return [os.path.join(top, x) for x in r.stdout.splitlines()]
    out = []
    for d, dirs, files in os.walk(os.path.join(top, "helix-floor")):
        dirs[:] = [x for x in dirs if x not in ("__pycache__", "build", "node_modules")]
        out += [os.path.join(d, f) for f in files]
    return out


def whole_repo_files():
    """Every file the repo tracks (helix-floor/ and the tools the build imports), or the files on disk but caches."""
    top = os.path.normpath(os.path.join(HERE, "..", ".."))
    r = subprocess.run(["git", "-C", top, "ls-files"], capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip():
        return [os.path.join(top, x) for x in r.stdout.splitlines()]
    out = []
    for d, dirs, files in os.walk(top):
        dirs[:] = [x for x in dirs if x not in ("__pycache__", "build", "node_modules", ".git")]
        out += [os.path.join(d, f) for f in files]
    return out


def test_repo_has_no_re_modules():
    """No debug-only module is in the repo, and nothing in helix-floor/floor (code, comment or docstring) names the host
    tools, the reader's source folder, a debug image, a path into the work folder or a document that is not in the
    repo (they are local: NAM_FN_OVERLAY)."""
    import re
    files = repo_files()
    stems = {os.path.splitext(os.path.basename(f))[0] for f in files if f.endswith(".py")}
    have = sorted(set(RE_MODULES) & stems)
    assert not have, f"debug-only modules in the repo: {have}"
    pat = re.compile(LOCAL_RE)
    docs = {os.path.basename(f) for f in files if f.endswith(".md")} | UPSTREAM_DOC_REFS
    floor = os.path.join(os.path.normpath(os.path.join(HERE, "..", "..")), "helix-floor", "floor")
    hits, code_hits = [], []
    for f in files:
        if not os.path.normpath(f).startswith(floor) or f.endswith((".bin", ".png", ".hxf", ".l6ia")):
            continue
        try:
            text = open(f, encoding="utf-8").read()
        except (UnicodeDecodeError, OSError):
            continue
        hits += [f"{os.path.relpath(f, floor)}:{n}" for n, line in enumerate(text.splitlines(), 1) if pat.search(line)]
        hits += [f"{os.path.relpath(f, floor)}:{n} ({d})" for n, line in enumerate(text.splitlines(), 1)
                 for d in re.findall(r"[\w-]+\.md\b", line) if d not in docs]     # a document that is not in the repo
        if f.endswith(".py"):                        # the folder's bare name in code (comments and docstrings aside)
            try:
                code_hits += [f"{os.path.relpath(f, floor)}:{n}" for n, w in code_words(text) if HOST_TOOL in w]
            except SyntaxError:
                pass
    assert not hits, f"the repo names a local tool: {hits[:8]}"
    assert not code_hits, f"code in the repo names the host-tool folder: {sorted(set(code_hits))[:8]}"


# ------------------------------------------------------------------ comments and docstrings name only what the repo has
# Every file-like token of a comment or docstring in the FN / NAM files (a name with a file extension, a `dir/` path, a
# `module.name` whose module is not a module of the repo) must be a file of the repo, a build product of one (the same
# stem: x.s -> x.bin), a placeholder, or on this short list of what the files name from outside the repo.
REF_UPSTREAM = {
    "floor-port-findings.md", "REVIEW_2026-11-01.md", "NAM_LITE_DSP_LOAD.md", "KIT_UNIT_MEASUREMENTS.md", "self.md",
    "a2_fast.cpp",                                           # the NAM core's WaveNet source the A2 kernel follows
    "lt_port.py", "lt_pedal.py", "shared.py", "names_map.csv",     # the upstream tree's tools and name table
    "floor_capture_store.py", "floor_firmware",              # the hx-edit-unbound client (a sibling checkout)
    "nam_catalog",                                           # the editor's model catalog
    "nam_floor5k.py", "fn_debug_kernel.py",                  # the overlay's two required files (fn_overlay)
    "fn6c_reference.py",                                     # the overlay's reference checks (build_floor2 loads it)
}
REF_PLACEHOLDER_STEMS = {"in", "out", "live", "store"}       # <in>.l6ia / <out>.hxf / live.json: any file of the kind
REF_EXTS = "py|json|txt|bin|hxf|l6ia|md|csv|png|s|c|h|asm|cpp|ascr|log"
FILE_REF = re.compile(r"(?<![\w/-])(?<!\w\.)((?:[\w-]+/)*\.?[\w-]{2,}\.(?:%s))(?![\w(])" % REF_EXTS)   # (also after a ".": <out>.x.json -> x.json)
STEM_PRODUCT_EXTS = {"bin", "json", "txt", "log", "hxf", "l6ia", "png", "h", "asm"}    # a build product of a repo file: same stem
DIR_REF = re.compile(r"(?<![\w./-])([a-z][a-z0-9]*(?:[_-][a-z0-9]+)+|[a-z]+\d\w*)/(?![\w*.])")
MODULE_REF = re.compile(r"(?<![\w.])([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\.([A-Za-z_]\w*)")
BARE_REF = re.compile(r"(?<![\w.])((?:test|sim)_[a-z0-9_]*[a-z0-9])\b(?!\.)")
REF_FILES = re.compile(r"(?:fn\w*|fullnam\w*|nam_\w+|a2_\w+|arm_\w+|stage_(?:full|kernel|model|main|slots2?)|build_floor2|"
                       r"test_(?:fn|afb|store)\w*)\.(?:py|s|c)$")


def comment_lines(path, text):
    """([(line number, text)] of a source's comments and docstrings, the names and short strings its code holds): a
    .py's comments and docstrings (and the *_DOC / *_CONTRACT texts), an assembly file's `@` comments, a C file's
    `//` and block comments."""
    import ast
    import io
    import tokenize
    out, names = [], set()
    if path.endswith(".py"):
        tree = ast.parse(text)
        for n in ast.walk(tree):
            if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
                out += [(n.lineno + i, s) for i, s in enumerate(n.value.value.splitlines())]     # a docstring
            elif isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)                     and any(isinstance(g, ast.Name) and re.search(r"DOC|CONTRACT|MEANING", g.id) for g in n.targets):
                out += [(n.lineno + i, s) for i, s in enumerate(n.value.value.splitlines())]     # a *_DOC text
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and len(n.value) <= 80 and chr(10) not in n.value:
                names.add(n.value)                       # a name the code itself uses (a region label, a file suffix)
            if isinstance(n, ast.Name):
                names.add(n.id)
            elif isinstance(n, ast.arg):
                names.add(n.arg)
            elif isinstance(n, ast.alias):
                names.add((n.asname or n.name).split(".")[0])
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(n.name)
        out += [(t.start[0], t.string) for t in tokenize.generate_tokens(io.StringIO(text).readline)
                if t.type == tokenize.COMMENT]
    elif path.endswith(".s"):
        out = [(i, s[s.index("@"):]) for i, s in enumerate(text.splitlines(), 1) if "@" in s]
    elif path.endswith(".c"):
        out = [(i, s) for i, s in enumerate(text.splitlines(), 1) if "//" in s or re.match(r"\s*(/\*|\*)", s)]
    return out, names


class RepoRefs:
    """What a comment may name: the repo's files (basenames and paths), their stems, its directories, its Python
    modules, the names its code defines."""

    def __init__(self, files):
        rel = [os.path.relpath(f, os.path.join(HERE, "..", "..")).replace("\\", "/") for f in files]
        self.paths = rel
        self.base = {os.path.basename(p) for p in rel}
        self.stems = {os.path.splitext(b)[0] for b in self.base}
        self.dirs = {d for p in rel for d in p.split("/")[:-1]}
        self.modules = {os.path.splitext(b)[0] for b in self.base if b.endswith(".py")}
        self.defs, self.consts = set(), set()
        import ast
        for f in files:
            if f.endswith(".py"):                       # (this file's own sample strings are not the repo's names)
                own = os.path.basename(f) == os.path.basename(__file__)
                try:
                    tree = ast.parse(open(f, encoding="utf-8").read())
                except (SyntaxError, UnicodeDecodeError, OSError):
                    continue
                self.defs |= {n.name for n in ast.walk(tree)
                              if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
                if not own:
                    self.consts |= {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)
                                    and isinstance(n.value, str) and 0 < len(n.value) <= 40 and chr(10) not in n.value}

    def unresolved(self, line, local=frozenset()):
        """The tokens of one comment line that name nothing the repo has."""
        out = []
        for m in FILE_REF.finditer(line):
            tok = m.group(1)
            stem = os.path.splitext(os.path.basename(tok))[0]
            if tok in REF_UPSTREAM or os.path.basename(tok) in REF_UPSTREAM or stem.lower() in REF_PLACEHOLDER_STEMS:
                continue
            if tok in local or tok in self.consts or "." + tok in self.consts:     # a name the code itself spells out
                continue
            if "/" in tok:
                if any(p == tok or p.endswith("/" + tok) for p in self.paths):
                    continue
            elif tok in self.base or (stem in self.stems and tok.rsplit(".", 1)[1] in STEM_PRODUCT_EXTS):
                continue
            out.append(tok)
        for m in DIR_REF.finditer(line):
            if m.group(1) not in self.dirs:
                out.append(m.group(1) + "/")
        for m in MODULE_REF.finditer(line):
            mod, name = m.groups()
            if name in REF_EXTS.split("|") or mod in self.modules or mod in local or mod in self.dirs \
                    or mod in REF_UPSTREAM:
                continue
            out.append(m.group(0))
        for m in BARE_REF.finditer(line):
            if m.group(1) not in self.modules | self.defs | local:
                out.append(m.group(1))
        return out


def test_ref_scan_samples():
    """RepoRefs over the WHOLE repo file set names each kind of reference to something the repo does not have, and
    passes the ones it does have."""
    refs = RepoRefs(whole_repo_files())
    local = {"K", "pm"}
    dirty = ["see test_fn1_layout.py", "a local fn4.json", "the fn5_lite/ folder", "fn2_sim0.check_build pins them",
             "as test_fn1_sim does", "(sim_fn6 runs it)", "notes in room.py", "run fn5_lite/fn4_syms.txt",
             "reads the dump in capture_a2.bin", "in <image>.fn4.json under LOCK", "the dump a/e2.bin"]
    clean = ["see stage_main.py and m4/nam_afb.s", "the stage_main.main entry", "an <in>.l6ia and an out.hxf",
             "nam_afb.bin, built from nam_afb.s", "K.sasm and pm.addr", "the NAM_FN_OVERLAY folder", "r1/r2 and I/O",
             "floor-port-findings.md (upstream)", "test_afb runs it", "e.g. and i.e. are words",
             "the <out>.fn2.json companion", "the .fn6c.json beside it"]
    missed = [s for s in dirty if not refs.unresolved(s, local)]
    wrong = [(s, refs.unresolved(s, local)) for s in clean if refs.unresolved(s, local)]
    assert not missed and not wrong, f"not caught: {missed}; caught but clean: {wrong}"
    for tok in ("fn4.json", "room.py", "test_fn1_layout.py", "fn5_lite/fn4_syms.txt"):
        assert tok in [x for s in dirty for x in refs.unresolved(s, local)], f"{tok} is not flagged"


def test_comments_name_only_repo_files():
    """No comment or docstring of the FN / NAM files names a file, folder, module or test the repo does not have (a
    scratch file, a tool, a test run elsewhere): the names are the repo's, or REF_UPSTREAM's."""
    files = repo_files()
    refs = RepoRefs(whole_repo_files())
    floor = os.path.join(os.path.normpath(os.path.join(HERE, "..", "..")), "helix-floor", "floor")
    hits = []
    for f in files:
        rel = os.path.relpath(f, floor).replace("\\", "/")
        if rel.startswith("..") or not REF_FILES.match(os.path.basename(f)) or rel.count("/") > 1:
            continue
        if rel.count("/") == 1 and not rel.startswith("m4/"):
            continue
        text = open(f, encoding="utf-8").read()
        lines, names = comment_lines(f, text)
        for n, line in lines:
            hits += [f"{rel}:{n} {t}" for t in refs.unresolved(line, names)]
    assert not hits, f"{len(hits)} comment names are not in the repo: {hits[:12]}"


# ------------------------------------------------------------------ builds
BUILD_DIR = os.path.normpath(os.path.join(HERE, "..", "build"))
WORKTREE = os.path.normpath(os.path.join(HERE, "..", ".."))
REF_NAMES = ("Helix_Floor_v3.80.0_NAM_FN6A.hxf", "Helix_Floor_v3.80.0_NAM_FN6B.hxf",
             "Helix_Floor_v3.80.0_NAM_FULLNAM5.hxf")     # earlier images (and their companions): never a build input
HIDE_DIR = os.path.join(BUILD_DIR, "refs_hidden")       # where a build moves them for its run (restored after it)
# Every process of a build runs with this sitecustomize on PYTHONPATH: it logs each file opened for reading or writing
# (but Python sources) with the calling stack's files, each Python source or bytecode file opened (a module loaded,
# also one a stage drops later), and at exit every loaded module's file.
_AUDIT = r'''
import atexit, os, sys
_LOG = os.environ.get("HX_AUDIT_LOG")
_IN = [False]


def _w(kind, a, b=""):
    fd = os.open(_LOG, os.O_WRONLY | os.O_APPEND | os.O_CREAT)
    try:
        os.write(fd, (f"{kind}\t{os.getpid()}\t{a}\t{b}\n").encode("utf-8"))
    finally:
        os.close(fd)


def _hook(ev, args):
    if ev != "open" or not _LOG or _IN[0]:
        return
    _IN[0] = True
    try:
        p = args[0]
        if isinstance(p, int) or not isinstance(p, (str, bytes, os.PathLike)):
            return
        p = os.path.abspath(os.fsdecode(p))
        if p.endswith((".py", ".pyc")):
            _w("mod", p, "(opened)")
            return
        if p.endswith((".pyd", ".dll")) or os.path.normcase(p) == os.path.normcase(_LOG):
            return
        fr, f = [], sys._getframe(1)
        while f is not None:
            fr.append(f.f_code.co_filename)
            f = f.f_back
        _w("open", p, "|".join(fr))
    except Exception:
        pass
    finally:
        _IN[0] = False


def _mods():
    _IN[0] = True
    for name, m in list(sys.modules.items()):
        p = getattr(m, "__file__", None)
        if p:
            _w("mod", os.path.abspath(p), name)


if _LOG:
    sys.addaudithook(_hook)
    atexit.register(_mods)
'''


def restore_refs():
    """Put back what a build moved aside (also a run that was killed before it restored them)."""
    if not os.path.isdir(HIDE_DIR):
        return
    for f in os.listdir(HIDE_DIR):
        assert not os.path.exists(os.path.join(BUILD_DIR, f)), f"{f} is both in {BUILD_DIR} and in {HIDE_DIR}"
        os.replace(os.path.join(HIDE_DIR, f), os.path.join(BUILD_DIR, f))
    os.rmdir(HIDE_DIR)


def hide_refs():
    """Move the earlier images and their companions out of helix-floor/build (into HIDE_DIR). Returns their names."""
    restore_refs()
    names = sorted(f for f in (os.listdir(BUILD_DIR) if os.path.isdir(BUILD_DIR) else [])
                   if f.startswith(REF_NAMES))
    if names:
        os.makedirs(HIDE_DIR)
        for f in names:
            os.replace(os.path.join(BUILD_DIR, f), os.path.join(HIDE_DIR, f))
    return names


def audit_read(path):
    """The audit log: (opens [(pid, path, frames)], modules [(pid, path, name)])."""
    opens, mods = [], []
    for line in open(path, encoding="utf-8").read().splitlines():
        kind, pid, a, b = line.split("\t")
        (opens if kind == "open" else mods).append((pid, os.path.normpath(a), b.split("|") if kind == "open" else b))
    return opens, mods


def build_res():
    """(stock, overlay, A2) from this environment, or the reason to skip. overlay is None unless both NAM_FN_OVERLAY and
    NAM_FULL_A2 (the capture the overlay-on build carries) are set; then A2 is that capture's path."""
    stock, ov, a2 = os.environ.get("HX_FLOOR_HXF"), os.environ.get(OVERLAY_ENV), os.environ.get("NAM_FULL_A2")
    if not (stock and os.path.isfile(stock)):
        return None, "HX_FLOOR_HXF (the stock .hxf) is not set"
    if not (ov and a2 and os.path.isfile(a2)):
        return (stock, None, None), None
    return (stock, ov, a2), None


def overlay_skip():
    """Why the overlay-on build cannot run here (NAM_FN_OVERLAY or NAM_FULL_A2 missing), or None."""
    if not os.environ.get(OVERLAY_ENV):
        return f"{OVERLAY_ENV} (the local overlay) is not set"
    a2 = os.environ.get("NAM_FULL_A2")
    if not (a2 and os.path.isfile(a2)):
        return "NAM_FULL_A2 (the A2 test capture the overlay-on build carries) is not set"
    return None


def build_key(overlay, extra=(), a2=True):
    """fn6c_build's cache key (also what the prebuild's plan names a build by)."""
    return ("build", overlay) + tuple(extra) + (() if a2 or not overlay else ("blank",))


def fn6c_build(overlay, extra=(), a2=True):
    """build_floor2.py --full in a temporary folder -> (stage dir, rc, log tail, audit log). overlay None: the release
    build, without NAM_FULL_A2 (the blank table); else the overlay folder, built with NAM_FULL_A2 (build_res' A2: the
    overlay's check build), or without it with a2 False (the debug twin: the blank table, the installed form).
    extra: ("NAM_X=1", ...) added to the build's environment (another mix). The earlier images in helix-floor/build
    (REF_NAMES) are moved aside for the build and put back after it, and every process of the build runs under the
    _AUDIT hook. s4 must exist, and the build must end as post_s4_ok allows.
    With FN_RELEASE_JOBS above 1 the builds the selected tests need are run up front (prebuild): this then returns the
    cached result (and prints the build's line, as when the build ran here), or raises what the build raised."""
    key = build_key(overlay, extra, a2)
    if key not in _CACHE:
        _raise_prebuilt(key)
        if _PRE["ran"]:
            print(f"    NOTE: {key[1:]} was not planned by the prebuild: built here")
        hidden = hide_refs()
        try:
            _CACHE[key], _PENDING[key] = _fn6c_run(overlay, extra, a2, len(hidden))
        finally:
            restore_refs()
    _emit(key)
    return _CACHE[key]


def _fn6c_run(overlay, extra, a2, n_hidden):
    """One build_floor2.py --full run (the body of fn6c_build, which moves the earlier images aside around it) -> (the
    result tuple, the line to print). Touches no module state: its own temporary folder, its own child process."""
    (stock, _ov, a2_path), why = build_res()
    tmp = tempfile.mkdtemp(prefix="fn_release_")
    stage = os.path.join(tmp, "stage")
    os.makedirs(os.path.join(tmp, "audit"))
    open(os.path.join(tmp, "audit", "sitecustomize.py"), "w").write(_AUDIT)
    log = os.path.join(tmp, "audit.log")
    env = base_env()
    env["NAM_STAGE_DIR"] = stage
    env["HX_AUDIT_LOG"] = log
    env["PYTHONPATH"] = os.pathsep.join(x for x in (os.path.join(tmp, "audit"), env.get("PYTHONPATH")) if x)
    if overlay:
        env[OVERLAY_ENV] = overlay
        if a2:
            assert a2_path, "the overlay's check build needs NAM_FULL_A2"
            env["NAM_FULL_A2"] = a2_path
    env.update(a.split("=", 1) for a in extra)
    r = subprocess.run([PY, os.path.join(HERE, "build_floor2.py"), stock, "--full", "--keep-preopt", "-o",
                        os.path.join(tmp, "fn6c.hxf")], env=env, cwd=HERE, capture_output=True, text=True,
                       timeout=3600)
    open(os.path.join(tmp, "build.log"), "w", encoding="utf-8").write(r.stdout + r.stderr)
    s4 = os.path.join(stage, "floor2_s4.l6ia")
    assert os.path.isfile(s4), f"no s4 (rc {r.returncode}):\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}"
    post_s4_ok(r.returncode, r.stderr)
    line = (f"    --full {'overlay ' + overlay if overlay else 'release'}{'' if a2 or not overlay else ' (blank twin)'}"
            f"{' + ' + ' '.join(extra) if extra else ''}: "
            f"rc {r.returncode}, s4 md5 "
            f"{md5(s4)} ({stage}; {n_hidden} earlier-image files moved aside for the build)")
    return (stage, r.returncode, (r.stdout + r.stderr)[-1500:], log), [line]


def post_s4_ok(rc, err):
    """The build's end after s4: rc 0, or rc 1 whose stderr ends in POST_S4_KNOWN's traceback (its frame and assert line
    in entry0_part, then exactly its message). Anything else is a failure after s4, the images checks included."""
    if rc == 0:
        return
    lines = [x for x in err.rstrip().splitlines() if x.strip().strip("^~") != ""]   # (Python's caret markers)
    known = POST_S4_KNOWN is not None and rc == 1 and lines[-1] == POST_S4_KNOWN[2] and \
        POST_S4_KNOWN[0][0] in lines[-3] and lines[-3].endswith(POST_S4_KNOWN[0][1]) and \
        lines[-2].strip() == POST_S4_KNOWN[1]
    assert known, f"the build failed after s4 (rc {rc}):\n{err[-3000:]}"


def md5(path):
    return hashlib.md5(open(path, "rb").read()).hexdigest()


def outside(path, *roots):
    p = os.path.normcase(os.path.normpath(path))
    return not any(p == os.path.normcase(r) or p.startswith(os.path.normcase(r) + os.sep) for r in roots)


def test_build_needs_only_stock():
    """The release build reads only the stock .hxf (no capture: NAM_FULL_A2 unset, the blank table): with the earlier
    images moved out of helix-floor/build, s4 == RELEASE_S4_MD5 and rc 0; no process of it opens an earlier image, a
    file of helix-floor/build or a file outside the worktree, the temporary folders (its own and tempfile's) and
    Python's, but the stock .hxf; every module it loads is the worktree's, its own temporary folder's (the audit hook) or
    Python's (its install, or its per-user package folder when that is on). The overlay-on build (NAM_FN_OVERLAY and
    NAM_FULL_A2 set) ends with rc 0 (the overlay's reference checks included); only the overlay's own code opens an
    earlier image."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_build_needs_only_stock: {why}")
        return
    stock, ov, _a2 = res
    py = {os.path.normpath(p) for p in (sys.prefix, sys.base_prefix, sys.exec_prefix)}
    if site.ENABLE_USER_SITE:              # a per-user package folder (Microsoft Store Python installs there)
        py.add(os.path.normpath(site.getusersitepackages()))
    py = sorted(py)
    stage, rc, _log, audit = fn6c_build(None)
    tmp = os.path.dirname(stage)
    assert rc == 0 and md5(os.path.join(stage, "floor2_s4.l6ia")) == RELEASE_S4_MD5, (rc, RELEASE_S4_MD5)
    opens, mods = audit_read(audit)
    assert opens and mods, "the audit hook logged nothing"
    refs = sorted({p for _pid, p, _f in opens if os.path.basename(p).startswith(REF_NAMES)})
    assert not refs, f"the release build opened earlier images: {refs}"
    inbuild = sorted({p for _pid, p, _f in opens if not outside(p, BUILD_DIR)})
    assert not inbuild, f"the release build opened files of helix-floor/build: {inbuild[:6]}"
    extra = sorted({p for _pid, p, _f in opens if outside(p, WORKTREE, tmp, tempfile.gettempdir(), *py)} -
                   {os.path.normpath(stock)})
    assert not extra, f"the release build opened files outside the worktree: {extra[:6]}"
    bad = sorted({p for _pid, p, _n in mods if outside(p, WORKTREE, tmp, *py)})
    assert not bad, f"the release build loaded modules from outside the worktree: {bad[:6]}"
    npid = len({pid for pid, _p, _f in opens} | {pid for pid, _p, _n in mods})
    assert npid == 1, f"the release build ran in {npid} processes (every stage runs in the build's own: fn_run)"
    print(f"    release: {len(opens)} opens, {len(mods)} module files, in {npid} process; outside the worktree only "
          f"{os.path.basename(stock)}")
    # the plain Full-only fallback (NAM_FN_FULL_ONLY=1): the Full-only's release s4 byte for byte, its json naming the profile release-full-only
    # (the lite release's names it release)
    full_only_stage, rc, _log, _audit = fn6c_build(None, FULL_ONLY_EXTRA)
    assert rc == 0 and md5(os.path.join(full_only_stage, "floor2_s4.l6ia")) == FULL_ONLY_PLAIN_S4_MD5, \
        (rc, md5(os.path.join(full_only_stage, "floor2_s4.l6ia")), FULL_ONLY_PLAIN_S4_MD5)
    prof = [json.load(open(os.path.join(os.path.dirname(st), "fn6c.hxf.fn6c.json")))["FN6C"]["profile"]
            for st in (stage, full_only_stage)]
    assert [p["name"] for p in prof] == ["release", "release-full-only"] and prof[1]["set"] == {"NAM_RELEASE": "1"}, prof
    print(f"    Full-only fallback (plain): s4 {FULL_ONLY_PLAIN_S4_MD5}, profile {prof[1]['name']}")
    if not ov:
        print(f"SKIP test_build_needs_only_stock (overlay-on half): {overlay_skip()}")
        return
    stage, rc, _log, audit = fn6c_build(ov)
    assert rc == 0, rc
    opens, _mods = audit_read(audit)
    inbuild = sorted({p for _pid, p, _f in opens if not outside(p, BUILD_DIR)})
    assert not inbuild, f"the overlay-on build opened files of helix-floor/build: {inbuild[:6]}"
    by_repo = sorted({p for _pid, p, fr in opens if os.path.basename(p).startswith(REF_NAMES) and
                      not any(not outside(f, os.path.normpath(ov)) for f in fr)})
    assert not by_repo, f"repo code opened earlier images in the overlay-on build: {by_repo}"
    n = len({p for _pid, p, _f in opens if os.path.basename(p).startswith(REF_NAMES)})
    print(f"    overlay-on: the overlay opened {n} earlier-image files; repo code none")


# ------------------------------------------------------------------ one process (the web builder's Pyodide)
def test_fn_run_stage():
    """fn_run.stage: the stage's environment is exactly its env (restored after), it imports its own copies of the repo
    modules (the caller's are set aside and come back, the stage's are dropped), its sys.argv / sys.path / working
    folder / streams are its own; SystemExit 0 / None is success, a message or an exception a StageError with the
    stage's output; fn_run.memo outlives the drops; an installed package is never a repo module; fresh imports anew."""
    sys.path.insert(0, HERE)
    import fn_run
    import upstream
    code = ("import os, sys; sys.path.append(sys.argv[3]); import upstream; "
            "print(os.environ.get('T_A'), os.environ.get('T_B'), sys.argv[1:3] == ['x', 'y'], "
            "os.path.normcase(os.getcwd()), os.path.normcase(sys.path[0]), id(upstream)); print('e', file=sys.stderr)")
    env0, path0, cwd0, out0, main0 = dict(os.environ), list(sys.path), os.getcwd(), sys.stdout, sys.modules["__main__"]
    tmp = tempfile.mkdtemp(prefix="fn_run_")
    os.environ["T_B"] = "b"
    try:
        out = fn_run.stage(["-c", code, "x", "y", HERE], env={"T_A": "a"}, cwd=tmp)
        got = out.split()
        assert got[:3] == ["a", "None", "True"] and got[3] == got[4] == os.path.normcase(tmp), out
        assert got[5] != str(id(upstream)), "the stage saw the caller's upstream module"
        assert os.environ.get("T_B") == "b" and "T_A" not in os.environ and os.getcwd() == cwd0
        assert sys.path == path0 and sys.stdout is out0 and sys.modules["__main__"] is main0
        assert sys.modules["upstream"] is upstream and sys.modules["fn_run"] is fn_run
        fn_run.memo("t")["k"] = 1
        fn_run.stage(["-c", "import fn_run; assert fn_run.memo('t') == {'k': 1}"])
        assert sys.modules["upstream"] is upstream
        assert fn_run.stage(["-c", "import sys; sys.exit(0)"]) == "" and fn_run.stage(["-c", "raise SystemExit"]) == ""
        for c, want in (("raise SystemExit('nope')", "nope"), ("import sys; sys.exit(3)", "exit status 3"),
                        ("print('o'); assert 1 == 2, 'boom'", "AssertionError: boom")):
            try:
                fn_run.stage(["-c", c])
            except fn_run.StageError as e:
                assert want in e.why and want in str(e) and sys.stdout is out0, (c, e.why)
            else:
                raise AssertionError(f"{c}: no StageError")
        script = os.path.join(tmp, "s.py")
        open(script, "w").write("import os, sys\nprint(__name__, sys.argv[1], os.path.normcase(sys.path[0]))\n")
        assert fn_run.stage([script, "z"]).split() == ["__main__", "z", os.path.normcase(tmp)]
        assert sys.modules["__main__"] is main0 and sys.path == path0
        venv_mod = os.path.join(fn_run.TOP, ".venv", "Lib", "site-packages", "numpy", "__init__.py")
        assert not fn_run._under(venv_mod, fn_run._roots()), "an installed package inside the checkout is a repo module"
        assert fn_run._under(os.path.join(HERE, "upstream.py"), fn_run._roots())
        held = fn_run.drop()
        try:
            assert fn_run.fresh("upstream") is not upstream and "upstream" in sys.modules
        finally:
            fn_run.drop()
            sys.modules.update(held)
        assert sys.modules["upstream"] is upstream
    finally:
        os.environ.clear()
        os.environ.update(env0)
        shutil.rmtree(tmp, ignore_errors=True)


MAIN_LITE_MD5 = "eec5befce3eb0c29e4775797644cabaa"   # the web builder's store mix with no other option (CLI build_floor2.py
                                                     # --mix C: BASE_ENV + the store + NAM_DSP_OPT=1, in the tables' hole)
# A fresh process that builds as the web builder does (floor-worker.js's DRIVER: setenv, run = runpy of one script),
# with every way to start a process refused. argv: <floor> <repository> <stock .hxf> <folder> <plan json>; prints
# "WORKER <json>": per build its error, the process starts attempted, s4 / .hxf MD5s, the simulator line, wall time and
# the process's peak memory so far.
_WORKER = r'''
import ctypes, json, os, re, sys, time
top, stock, tmp = (os.path.abspath(x) for x in sys.argv[2:5])
plan = json.loads(sys.argv[5])
SPAWN = []


def refuse(what):
    def f(*a, **k):
        SPAWN.append(what)
        raise OSError(f"no child processes here: {what}")
    return f


import subprocess
for n in ("run", "call", "check_call", "check_output", "getoutput", "getstatusoutput"):
    setattr(subprocess, n, refuse("subprocess." + n))


class NoPopen:
    def __init__(self, *a, **k):
        refuse("subprocess.Popen")()


subprocess.Popen = NoPopen
for n in dir(os):
    if n.startswith(("spawn", "exec", "posix_spawn")) or n in ("system", "popen", "startfile", "fork", "forkpty"):
        setattr(os, n, refuse("os." + n))
EVENTS = {"subprocess.Popen", "os.system", "os.spawn", "os.exec", "os.posix_spawn", "os.startfile", "os.fork",
          "os.forkpty", "_winapi.CreateProcess", "_posixsubprocess.fork_exec"}


def hook(ev, args):
    if ev in EVENTS:
        SPAWN.append(ev)
        raise OSError(f"no child processes here: {ev}")


sys.addaudithook(hook)


def peak():
    if os.name != "nt":
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024, None
    class PMC(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + \
            [(n, ctypes.c_size_t) for n in ("peak_ws", "ws", "qpp", "qp", "qpnp", "qnp", "pf", "peak_pf")]
    c = PMC()
    c.cb = ctypes.sizeof(c)
    k32 = ctypes.WinDLL("kernel32")
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.K32GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), ctypes.c_ulong]
    assert k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb)
    return c.peak_ws, c.peak_pf


src = open(os.path.join(top, "floor-web", "floor-worker.js"), encoding="utf-8").read()
body = re.search(r"var DRIVER = \[\r?\n(.*?)\r?\n\]\.join", src, re.S)[1]
driver = "\n".join(json.loads(x.strip().rstrip(",")) for x in body.splitlines())
assert driver.count("'/repo'") == 1 and driver.count("'/repo/'") == 1, driver
driver = driver.replace("'/repo/'", repr(top + os.sep)).replace("'/repo'", repr(top))
g = {"__name__": "driver"}
exec(driver, g)
under = lambda p: os.path.normcase(os.path.abspath(p)).startswith(os.path.normcase(top) + os.sep)  # noqa: E731
md5 = lambda p: g["md5"](p) if os.path.isfile(p) else None  # noqa: E731
F = "helix-floor/floor/"
res = []
for item in plan:
    g["setenv"](item["env"])
    left = [n for n, m in sys.modules.items() if under(str(getattr(m, "__file__", "") or "") or "/")]
    t, log, err, n0 = time.time(), "", None, len(SPAWN)
    try:
        assert not left, f"setenv left repo modules: {left[:5]}"
        assert sys.modules["capstone"] is None
        if item["kind"] == "fn":
            log = g["run"]([F + "build_floor2.py", stock, "--full", "-o", item["out"]])
        elif item["kind"] == "mix":                  # floor-worker.js build() of a NAM Full mix
            log = g["run"]([F + "build_floor2.py", stock, "--mix", item["mix"], "-o", item["out"]])
        else:                                        # floor-worker.js build(): the store mix with no other option (C)
            w = item["work"]
            os.makedirs(w)
            cur = os.path.join(w, "s0.l6ia")
            log += g["run"](["tools/hxf.py", "unpack", stock, cur])
            k = 0
            for step in (["stage_slots2.py"], ["stage_model.py"], ["stage_kernel.py"], ["stage_main.py"], "verify",
                         ["stage_dsp_opt.py", F + "dsp_opt_floor.json"]):
                if step == "verify":
                    if os.path.exists(cur + ".live.json"):
                        os.remove(cur + ".live.json")
                    v = g["run"](["tools/l6ia_verify.py", cur])
                    assert "ALL OK" in v, v
                    continue
                k += 1
                nxt = os.path.join(w, f"s{k}.l6ia")
                log += g["run"]([F + step[0], cur, nxt, *step[1:]])
                cur = nxt
            log += g["run"]([F + "floor_hxf.py", "pack", cur, item["out"], "--donor", stock])
    except BaseException as e:                       # noqa: BLE001
        err = f"{type(e).__name__}: {str(e)[-6000:]}"
    open(item["out"] + ".worker.log", "w", encoding="utf-8").write(log + "\n" + (err or ""))
    pw, pp = peak()
    s4 = item["env"].get("NAM_STAGE_DIR")
    res.append(dict(kind=item["kind"], err=err, spawn=SPAWN[n0:], wall=round(time.time() - t, 1), peak_ws=pw,
                    peak_private=pp, hxf=md5(item["out"]), s4=md5(os.path.join(s4, "floor2_s4.l6ia")) if s4 else None,
                    sim="KernelCheck PASS" in log, env_left=sorted(k for k in os.environ if k.startswith("FN6")),
                    stdout_ok=sys.stdout is sys.__stdout__))
print("WORKER " + json.dumps(res))
'''


def worker_env():
    """floor-worker.js's BASE_ENV with its store toggle (the Lite builds' environment: the mix C)."""
    src = open(os.path.join(WORKTREE, "floor-web", "floor-worker.js"), encoding="utf-8").read()
    body = re.search(r"var BASE_ENV = \{(.*?)\};", src, re.S)[1]
    store = re.search(r"var TOGGLE_ENV = \{.*?\n  store: \{([^}]*)\}", src, re.S)[1]
    return dict(re.findall(r'(\w+): "([^"]*)"', body) + re.findall(r'(\w+): "([^"]*)"', store))


def worker_builds(top=None):
    """In one fresh process (_WORKER on the repository `top`, default this one): the release --full build (NAM_DIAG=1),
    the Lite-only build of the store mix with no other option (C), the --full build again, the --mix WORKER_MIX build. -> (folder,
    [result per build]). (One process on purpose: test_two_builds_one_process asserts what a second build there sees.)"""
    top = top or WORKTREE
    key = ("build", "worker", top)
    if key not in _CACHE:
        _raise_prebuilt(key)
        if _PRE["ran"]:
            print("    NOTE: the worker process was not planned by the prebuild: run here")
        _CACHE[key], _PENDING[key] = _worker_run(top)
    _emit(key)
    return _CACHE[key]


def _worker_run(top):
    """The worker process (the body of worker_builds) -> (the result, the lines to print). Its own temporary folder."""
    stock = os.environ["HX_FLOOR_HXF"]
    tmp = tempfile.mkdtemp(prefix="fn_worker_")
    fn = lambda n: dict(kind="fn", env={"NAM_DIAG": "1", "NAM_STAGE_DIR": os.path.join(tmp, n)},  # noqa: E731
                        out=os.path.join(tmp, n + ".hxf"))
    plan = [fn("fn1"), dict(kind="lite", env=worker_env(), work=os.path.join(tmp, "lite"),
                            out=os.path.join(tmp, "lite.hxf")), fn("fn2"),
            dict(fn("mix"), kind="mix", mix=WORKER_MIX)]
    r = run_child(_WORKER, base_env(), top, stock, tmp, json.dumps(plan), timeout=5400)
    line = [x for x in r.stdout.splitlines() if x.startswith("WORKER ")]
    assert r.returncode == 0 and line, f"the worker process failed (rc {r.returncode}):\n{r.stdout[-3000:]}\n" \
        f"{r.stderr[-3000:]}"
    res = (os.path.join(tmp, "fn1"), json.loads(line[-1][7:]))
    return res, [f"    worker {b['kind']}: {b['wall']} s, peak working set {b['peak_ws'] / 2 ** 20:.0f} MiB, peak "
                 f"private {(b['peak_private'] or 0) / 2 ** 20:.0f} MiB, s4 {b['s4']}, hxf {b['hxf']}, "
                 f"process starts {b['spawn']}, error {(b['err'] or '-')[-300:]}" for b in res[1]]


WORKER_MIX = "SMNLF"                         # the widest NAM Full mix the page builds
PEAK_FLAG = 1.5 * 2 ** 30                    # the browser's few GB: a build above this is flagged


def test_no_subprocess_on_build_path():
    if not os.environ.get("HX_FLOOR_HXF"):
        print("SKIP test_no_subprocess_on_build_path: HX_FLOOR_HXF (the stock .hxf) is not set")
        return
    b = worker_builds()[1][0]
    assert b["err"] is None and b["spawn"] == [], (b["err"], b["spawn"])
    assert b["s4"] == RELEASE_S4_MD5, b["s4"]
    assert not b["sim"] and b["env_left"] == [] and b["stdout_ok"], b
    for what, v in (("working set", b["peak_ws"]), ("private bytes", b["peak_private"] or 0)):
        if v > PEAK_FLAG:
            print(f"NOTE test_no_subprocess_on_build_path: peak {what} {v / 2 ** 30:.2f} GiB > 1.5 GiB")


def test_worker_mix_no_subprocess():
    """The web builder's NAM Full build (build_floor2.py --mix WORKER_MIX, run by the DRIVER after the three builds
    above, in the same process): no process start, no error, and the file is the worker's REFERENCE for that mix."""
    if not os.environ.get("HX_FLOOR_HXF"):
        print("SKIP test_worker_mix_no_subprocess: HX_FLOOR_HXF (the stock .hxf) is not set")
        return
    b = worker_builds()[1][3]
    assert b["err"] is None and b["spawn"] == [] and b["env_left"] == [] and b["stdout_ok"], b
    src = open(os.path.join(WORKTREE, "floor-web", "floor-worker.js"), encoding="utf-8").read()
    ref = dict(re.findall(r'"([SPMNLF]*)": "([0-9a-f]{32})"', src.split("var REFERENCE = {")[1].split("};")[0]))
    assert b["hxf"] == ref[WORKER_MIX], (b["hxf"], ref[WORKER_MIX])


_NCFEAT = r"""
import json, struct, sys
sys.path.insert(0, sys.argv[1])
from upstream import TOOLS
sys.path.insert(0, TOOLS)
import patch_amp as pa, stage_main as sm, nam_store as NS
out = {}
for hxf in sys.argv[2:]:
    j = json.load(open(hxf + ".fn2.json", encoding="utf-8"))["FN6C"]
    im = sm.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(hxf)[0], 0))
    lite = bool(j["ARM"].get("lite"))                     # (the lite release: the lite command module's nc_feat)
    word = struct.unpack("<I", im.rd(j["ARM"]["place"]["cmd"] + NS.load("cmd", lite)[1]["nc_feat"], 4))[0]
    out[hxf] = [j["STORE"]["debug_ops"], j["ARM"]["store"]["feat"], word, NS.FEAT_EMMC | NS.FEAT_AFB, NS.FEAT_DEBUG, lite]
print("NCFEAT " + json.dumps(out))
"""


def test_no_store_debug_ops_in_user_builds():
    """The NAM Full builds a user gets have no store debug op: the Full-only release (build_floor2.STORE_MIX) and the page's NAM
    Full build (--mix WORKER_MIX, in the worker's process): the build json's STORE debug_ops false, ARM store feat
    FEAT_EMMC | FEAT_AFB (no FEAT_DEBUG), and the command module's nc_feat word in the image's Entry 0 is that feat. The
    ops' refusals without FEAT_DEBUG (0x40..0x44, 0x49, 0x4A, 0x4B, SELECT): test_store_cmd.py's test_release_ops."""
    res, why = build_res()
    if res is None or not os.environ.get("HX_FLOOR_HXF"):
        print(f"SKIP test_no_store_debug_ops_in_user_builds: {why or 'HX_FLOOR_HXF is not set'}")
        return
    rel = os.path.join(os.path.dirname(fn6c_build(None, LOOK_A_MIX)[0]), "fn6c.hxf")
    page = os.path.join(os.path.dirname(worker_builds()[0]), "mix.hxf")
    r = run_child(_NCFEAT, base_env(), rel, page, timeout=600)
    assert r.returncode == 0 and "NCFEAT " in r.stdout, r.stdout[-1500:] + r.stderr[-2000:]
    d = json.loads(r.stdout.split("NCFEAT ", 1)[1])
    for hxf, (debug_ops, feat, word, want, fdebug, lite) in d.items():
        assert not debug_ops and feat == word == want and not feat & fdebug, (hxf, debug_ops, feat, word)
        assert lite == lite_release(), (hxf, lite)
    print(f"    no store debug op: the Full-only release and the page's {WORKER_MIX} build, nc_feat {sorted({v[2] for v in d.values()})}")


def test_diag_does_not_change_bytes():
    res, why = build_res()
    if res is None:
        print(f"SKIP test_diag_does_not_change_bytes: {why}")
        return
    stage, rc, _log, _audit = fn6c_build(None)               # the CLI release build: NAM_DIAG unset
    tmp = os.path.dirname(stage)
    log = open(os.path.join(tmp, "build.log"), encoding="utf-8").read()
    assert rc == 0 and "KernelCheck PASS" in log, "the CLI build ran no simulator check (image L's KernelCheck)"
    b = worker_builds()[1][0]                               # NAM_DIAG=1
    assert b["err"] is None and not b["sim"], (b["err"], b["sim"])
    assert b["hxf"] == md5(os.path.join(tmp, "fn6c.hxf")), (b["hxf"], md5(os.path.join(tmp, "fn6c.hxf")))


def test_two_builds_one_process():
    if not os.environ.get("HX_FLOOR_HXF"):
        print("SKIP test_two_builds_one_process: HX_FLOOR_HXF (the stock .hxf) is not set")
        return
    fn1, lite, fn2 = worker_builds()[1][:3]
    for b in (fn1, lite, fn2):
        assert b["err"] is None and b["spawn"] == [] and b["env_left"] == [] and b["stdout_ok"], b
    assert lite["hxf"] == MAIN_LITE_MD5, f"Lite after --full: {lite['hxf']}, main's {MAIN_LITE_MD5}"
    assert fn1["s4"] == fn2["s4"] == RELEASE_S4_MD5 and fn1["hxf"] == fn2["hxf"], (fn1, fn2)


_BUDGET = r"""
import json, os, pickle, struct, sys
sys.path.insert(0, sys.argv[1])
os.environ.setdefault("NAM_MAX_BLOCKS", "16")
import fn6a_images as FI6
import fn6c_images as C
import fn6c_checks as G6
import build_floor2 as BF2
import nam_afb as A
import nam_full_raw as R
rel, ref, pkl, fjp = sys.argv[2:6]
LITE = len(sys.argv) > 7 and sys.argv[6] == "lite"       # the reference is the lite twin's build (fn_profile.DEBUG has NAM_STORE_LITE)
LIVE = json.load(open(sys.argv[7])) if LITE else None    # (the release's live json: the meter, where the title caves end)
pa = FI6.pa
a, b = pa.load_l6ia_from_any(rel)[0], pa.load_l6ia_from_any(ref)[0]
ea, eb = FI6.l6ia.parse(a), FI6.l6ia.parse(b)
raw = lambda d, e, i: d[e[i]["payload_off"]: e[i]["payload_off"] + e[i]["payload_len"]]   # noqa: E731
carve = pickle.load(open(pkl, "rb"))["fn6c"]["carve"]
fj = json.load(open(fjp))
runs = {n: (int(lo, 0), int(hi, 0)) for n, (lo, hi) in carve["runs"].items()}
out = dict(release=carve["release"], runs={n: [lo, hi - lo] for n, (lo, hi) in runs.items()}, n=[len(ea), len(eb)])
same = []
for i in range(len(eb)):
    if i in (0, 2, 5):
        continue
    assert raw(a, ea, i) == raw(b, eb, i), f"Entry {i} differs"
    same.append(i)
out["same"] = same


def segs(e):
    # Entry 0's segments {address: (offset of the data in the entry, length)}
    s, off = {}, 0x34
    for _ in range(struct.unpack_from("<I", e, 16)[0]):
        slen, dst, nxt = struct.unpack_from("<3I", e, off)
        s[dst] = (off + 12, slen)
        off = nxt
    return s


e0a, e0b = bytes(pa.get_entry_swapped(a, 0)), bytes(pa.get_entry_swapped(b, 0))
sa = segs(e0a)
assert len(e0a) == len(e0b) and sa == segs(e0b), "Entry 0's segment table differs"
where = {}
for dst, (o, n) in sa.items():
    for k in range(n):
        where[o + k] = dst + k
e0d = [k for k in range(len(e0a)) if e0a[k] != e0b[k]]
e0w = sorted({where[k] & ~3 for k in e0d if k in where})
out["e0_hdr"] = sorted({k & ~3 for k in e0d if k not in where})     # header words (8: the entry's CRC)
tpl_at = fj["FN6C"]["ARM"]["afb"]["cfg"] + 4 * A.CFG.index("tpl_hash")
assert tpl_at % 4 == 0


def word0(e, va):
    dst = max(d for d in sa if d <= va)
    o, n = sa[dst]
    assert va + 4 <= dst + n
    return struct.unpack_from("<I", e, o + va - dst)[0]


arm = fj["FN6C"]["ARM"]
import nam_store as NS
import unbound_info as U
feat_at = arm["place"]["cmd"] + NS.load("cmd", bool(arm.get("lite")))[1]["nc_feat"]   # (the lite release: the lite module)
len_at = arm["info_module"] + U.load(fn6c=True)[1]["ui_len"]
tab0, tab_n = arm["place"]["table"], (max(arm["table_len"], word0(e0b, len_at)) if not LITE else 0)
prof = {feat_at, len_at} | set(range(tab0, tab0 + ((tab_n + 3) & ~3), 4)) if not LITE else set()
# the profile's code forms: AFB's C_SELM word, the lock's MAP and H1 halfwords, the route block's insert halfword
import fullnam_lock as FLK
import fullnam_route as FRT
num = lambda v: int(v, 16) if isinstance(v, str) else v   # noqa: E731
LK, RT = {k: num(v) for k, v in fj["LOCK"].items()}, {k: num(v) for k, v in fj["ROUTE"].items()}
lk_a = [LK[k] for k in ("base", "wrap", "pre", "shadow", "st_add", "st_del", "st_ins", "st_rin")]
lk_k = dict(nam_pid=LK["full_pid"], engine_pid=LK["engine_pid"], own=LK["own"], hold=True)
forms = {}
for rel_ in (True, False):
    forms[rel_] = {LK["base"]: FLK.build(*lk_a, **lk_k, release=rel_).assemble(),
                   RT["route"]: FRT.build(RT["route"], RT["pid"], True, RT["engine_pid"], RT["own"],
                                          release=rel_).assemble()}
form = set()
for va in forms[True]:
    x, y = forms[True][va], forms[False][va]
    assert len(x) == len(y), "a profile's form changes a module's length"
    form |= {(va + i) & ~3 for i in range(len(x)) if x[i] != y[i]}
selm_at = arm["afb"]["cfg"] + 4 * A.CFG.index("selm")
form.add(selm_at)


def built_word(rel_, w):
    for va, b in forms[rel_].items():
        if va <= w and w + 4 <= va + len(b):
            return struct.unpack_from("<I", b, w - va)[0]
    return None


out["form_n"] = len(form)
out["form_words"] = sorted(hex(x) for x in e0w if x in form)
out["selm"] = [word0(e0a, selm_at), word0(e0b, selm_at)]
out["form_ok"] = all(word0(e0a, w) == built_word(True, w) and word0(e0b, w) == built_word(False, w)
                     for w in form if w != selm_at)
prof |= form
out["profile_words"] = [hex(x) for x in e0w if x in prof]
if LITE:
    # the lite twin (NAM_STORE_LITE) holds other modules than the release in the tables' hole after FN's seg0 block (the
    # store, AFB, the 0x4f table, the title, the settings and info modules, the filter) and the title caves up to the meter:
    # every Entry 0 word that differs is one of those, a pointer into that region (both builds' values), or a profile form
    # (the lock's and route's words, which the lite modules do not change). The by-value explanation of each word, against
    # the Full-only twin, is a local oracle outside the repo (the twin test's lite mode).
    t_lo, t_hi, meter = arm["tail"], num(fj["FN6C"]["TABLES"]["hole"][1]), num(LIVE["meter"])
    cls = dict(region=0, pointer=0, form=0, other=[])
    for w in e0w:
        if t_lo <= w < meter:
            cls["region"] += 1
        elif w in form:
            cls["form"] += 1
        elif all(t_lo <= (word0(e, w) & ~1) < meter for e in (e0a, e0b)):
            cls["pointer"] += 1
        else:
            cls["other"].append(hex(w))
    out["lite_classes"] = dict(cls, hole=[hex(t_lo), hex(t_hi)], meter=hex(meter))
    out["nc_feat"] = out["ui_len"] = out["tables"] = None
    out["selm"] = None
    e0w = [int(x, 16) for x in cls["other"]]
else:
    out["nc_feat"] = [word0(e0a, feat_at), word0(e0b, feat_at)]
    out["ui_len"] = [word0(e0a, len_at), word0(e0b, len_at)]
    tab_bytes = lambda e, n: b"".join(struct.pack("<I", word0(e, tab0 + 4 * k)) for k in range((n + 3) // 4))[:n]   # noqa: E731
    import msgpack
    out["tables"] = [{k: v for k, v in msgpack.unpackb(tab_bytes(e, n) + bytes(4096)).items() if k != "mf"}
                     for e, n in ((e0a, out["ui_len"][0]), (e0b, out["ui_len"][1]))]
    e0w = [x for x in e0w if x not in prof]
out["e0_words"] = [hex(x) for x in e0w]
out["tpl_at"] = hex(tpl_at)
out["lite"] = LITE
out["e0_tpl"] = [word0(e0a, tpl_at), word0(e0b, tpl_at)]
out["json_tpl"] = fj["FN6C"]["ARM"]["afb"]["tpl_hash"]
e2a, e2b = raw(a, ea, 2), raw(b, eb, 2)
assert len(e2a) == len(e2b)
(wa, ba), (wb, bb) = BF2._ldr_blocks(e2b), BF2._ldr_blocks(e2a)
assert wa[:384] == wb[:384] and [x[:3] for x in ba] == [x[:3] for x in bb], "Entry 2's structure differs"
inrun = lambda p: any(lo <= p < hi for lo, hi in runs.values())   # noqa: E731
dpm = []
for x, y in zip(ba, bb):
    if x == y:
        continue
    assert x[0] == 5, f"Entry 2: data block at {x[2]:#x} differs"
    ix, iy = G6.block_instr_of(x, "ref"), G6.block_instr_of(y, "release")
    dpm += [p for p in range(x[2], x[2] + x[1]) if ix(p) != iy(p)]
out["pm_outside"] = [hex(p) for p in dpm if not inrun(p)]
out["pm_outside_boot"] = {hex(p): sorted(hex(w) for w in C.pm_words(p, p + 1)) for p in dpm if not inrun(p)}


def instr_rel(p):
    blk = [y for y in bb if y[0] == 5 and y[2] <= p < y[2] + y[1]]
    assert len(blk) == 1, f"PM {p:#x}: {len(blk)} code blocks"
    return G6.block_instr_of(blk[0], "release")(p)


out["built"] = {n: [instr_rel(p) for p in range(*runs[n])] for n in ("reader", "pk_tgt")}
out["pm_per_run"] = {n: sum(1 for p in dpm if lo <= p < hi) for n, (lo, hi) in runs.items()}
boot_a, _t = FI6.boot_of(e2a)
boot_b, _t = FI6.boot_of(e2b)
assert set(boot_a) == set(boot_b)
cw = set().union(*(C.pm_words(lo, hi) for lo, hi in runs.values()))
bw = {w for w in boot_a if boot_a[w] != boot_b[w]}
out["boot_outside"] = [hex(w) for w in sorted(bw - cw)]
out["boot_words"] = len(bw)
sm = C.src_map()
allowed = {sm[w] for w in bw if w in sm}
w5a, la, oa = FI6.blob0_tail(pa.get_entry_swapped(a, 5))
w5b, lb, ob = FI6.blob0_tail(pa.get_entry_swapped(b, 5))
assert (la, oa) == (lb, ob) and len(w5a) == len(w5b)
d5 = [k for k in range(len(w5a)) if w5a[k] != w5b[k]]
base = FI6.BLOB0_BASE
ft = fj["FN6C"]["IMAGES"]["full_table"].split()
tbase, tw = int(ft[0], 16), int(ft[2])
assert (tbase, tw) == (C.FULL_TABLE_BASE, FI6.FULL_TABLE_WORDS), ft
tab = tbase - base + oa
vm = R.value_map()
vals = set(vm.floats) | set(vm.ints)
in_vals = lambda k: tab <= k < tab + tw and k - tab in vals   # noqa: E731
chains = {"L": C.B.K_L, "G13": C.B.K_F0L13, "G14": C.B.K_F0L14}   # the Lite kernels' n_chk words (the profile's switch)
lp = [G6.lite_pool_part(lambda d, w=w: w[oa + d - base], chains) for w in (w5a, w5b)]
pool_src = set(lp[0]["src"]) | set(lp[1]["src"])
out["lite_pool"] = [x["pool"] for x in lp]
out["lite_sites_same"] = lp[0]["images"] == lp[1]["images"] and lp[0]["src"] == lp[1]["src"]
out["e5_pool"] = sorted(hex(base + k - oa) for k in d5 if k >= oa and base + k - oa in pool_src)
out["e5_outside"] = [hex(base + k - oa) for k in d5 if not in_vals(k) and (k < oa or base + k - oa not in allowed)
                     and (k < oa or base + k - oa not in pool_src)]
ep0_src = {sm[w] for p in dpm if not inrun(p) for w in C.pm_words(p, p + 1) if w in sm and w in bw}
out["e5_ep0"] = [hex(base + k - oa) for k in d5 if k >= oa and base + k - oa in ep0_src]
out["e5_words"] = len(d5)
out["e5_allowed"] = len(allowed)
out["allowed_in_table"] = sum(1 for x in allowed if tbase <= x < tbase + tw)
ta, tb = w5a[tab: tab + tw], w5b[tab: tab + tw]
td = [p for p in range(tw) if ta[p] != tb[p]]
out["table"] = [hex(tbase), tw]
out["table_diff_n"] = len(td)
out["table_diff_outside"] = [p for p in td if p not in vals]
out["n_vals"] = len(vals)
out["table_blank"] = ta == R._table()
out["model_sum"] = [ta[2], tb[2]]
out["tpl_hash"] = [A.tpl_hash(ta), A.tpl_hash(tb)]
print("BUDGET " + json.dumps(out))
"""


def lite_twin():
    """Is the debug twin the lite one (fn_profile.DEBUG has NAM_STORE_LITE, the overlay on)? Its Entry 0 holds the lite
    modules."""
    import fn_profile
    return bool(os.environ.get("NAM_FN_OVERLAY")) and fn_profile.DEBUG.get("NAM_STORE_LITE") == "1"


def lite_release():
    """Is the release the lite one (fn_profile.RELEASE has NAM_STORE_LITE)?"""
    import fn_profile
    return fn_profile.RELEASE.get("NAM_STORE_LITE") == "1"


def lite_mixed():
    """The twin lite and the release not (an earlier profile pair): the release / twin comparisons take their lite forms (the
    budget's lite classes, the local overlay's oracle). Both lite (fn_profile now): the exact profile-word forms, the lite symbols."""
    return lite_twin() and not lite_release()


def budget():
    """The _BUDGET child's facts on the release build (the blank table) against the reference s4 (the overlay-on build's,
    or FN_STAGE_A_S4: an s4 file built with a capture), cached; or (None, the reason to skip)."""
    if "budget" not in _CACHE:
        res, why = build_res()
        ref = os.environ.get("FN_STAGE_A_S4")
        mix = LOOK_A_MIX if lite_mixed() else ()     # the lite twin beside the Full-only release: the Full-only mix (its title caves are 12 B shorter; the meter's pad
        #                                              (Look A's prebuilt place, stage_main) absorbs them: the segments stay put)
        if res is not None and not ref and res[1]:
            ref = os.path.join(fn6c_build(res[1], mix)[0], "floor2_s4.l6ia")
        if res is None or not ref:
            return None, why or f"no reference s4 ({overlay_skip()}; or set FN_STAGE_A_S4)"
        assert os.path.isfile(ref), f"the reference s4 {ref} is missing"
        stage, _rc, _log, _audit = fn6c_build(None, mix)
        env = dict(base_env(), NAM_MAX_BLOCKS="16")
        lite = lite_mixed()
        r = run_child(_BUDGET, env, os.path.join(stage, "floor2_s4.l6ia"), ref, os.path.join(stage, "fn6c_images.pkl"),
                      os.path.join(os.path.dirname(stage), "fn6c.hxf.fn2.json"),
                      *(["lite", os.path.join(os.path.dirname(stage), "fn6c.hxf.live.json")] if lite else []), timeout=3600)
        line = [x for x in r.stdout.splitlines() if x.startswith("BUDGET ")]
        assert r.returncode == 0 and line, f"{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
        _CACHE["budget"] = json.loads(line[-1][7:])
        print(f"    {json.dumps({k: v for k, v in _CACHE['budget'].items() if k != 'built'})}")
    return _CACHE["budget"], None


def profile_table_problems(rel, twin, lite=False):
    """The release's and the debug twin's decoded 0x4f tables (without "mf") -> [problem]: equal in every key but
    "feat", and the twin's feat is the release's + ["store_debug"] (the release's has none). lite (the lite twin,
    NAM_STORE_LITE): the twin's store entry also has "kinds": [1, 2, 3] (the kinds the store holds: Full, Lite, Pedal) and is
    otherwise the release's."""
    if lite:
        if (twin.get("store") or {}).get("kinds") != [1, 2, 3]:
            return [f"the lite twin's store entry has no kinds [1, 2, 3]: {twin.get('store')!r}"]
        twin = dict(twin, store={k: v for k, v in twin["store"].items() if k != "kinds"})
    bad = []
    if set(rel) != set(twin):
        bad.append(f"keys {sorted(rel)} / {sorted(twin)}")
    bad += [f"{k}: {rel.get(k)!r} / {twin.get(k)!r}" for k in sorted(set(rel) | set(twin))
            if k != "feat" and rel.get(k) != twin.get(k)]
    if "store_debug" in rel.get("feat", []) or twin.get("feat") != rel.get("feat", []) + ["store_debug"]:
        bad.append(f"feat {rel.get('feat')} / {twin.get('feat')}")
    return bad


def test_profile_table_compare_bites():
    """profile_table_problems (the budget's table check) passes the two profiles' tables and catches any other
    difference: a changed ver, fmt, block, store entry, a missing key, or a feat that differs otherwise."""
    rel = {"fmt": 1, "blocks": [[380, 3600], [383, 100]], "feat": ["mirror", "afb", "store", "store_emmc"], "ver": 1,
           "store": {"lo": 8, "hi": 71, "layout": "0a1b2c3d"}}
    twin = json.loads(json.dumps(rel))
    twin["feat"] = rel["feat"] + ["store_debug"]
    assert profile_table_problems(rel, twin) == []
    for change in (lambda t: t.update(ver=2), lambda t: t.update(fmt=2), lambda t: t["blocks"][1].__setitem__(1, 101),
                   lambda t: t["store"].update(hi=72), lambda t: t.pop("ver"), lambda t: t["feat"].remove("afb"),
                   lambda t: t["feat"].append("x"), lambda t: t.update(feat=rel["feat"])):
        t = json.loads(json.dumps(twin))
        change(t)
        assert profile_table_problems(rel, t), t
    assert profile_table_problems(dict(rel, feat=rel["feat"] + ["store_debug"]), dict(twin, feat=twin["feat"] + ["store_debug"]))
    lt = json.loads(json.dumps(twin))                                      # the lite twin: the same plus the store's kinds
    lt["store"]["kinds"] = [1, 2, 3]
    assert profile_table_problems(rel, lt, lite=True) == [] and profile_table_problems(rel, lt)
    for kinds in ([1, 2], [1, 2, 3, 4], None):
        t = json.loads(json.dumps(lt))
        t["store"].pop("kinds")
        if kinds:
            t["store"]["kinds"] = kinds
        assert profile_table_problems(rel, t, lite=True), kinds
    lt["store"]["hi"] = 72
    assert profile_table_problems(rel, lt, lite=True)


def test_release_diff_budget():
    d, why = budget()
    if d is None:
        print(f"SKIP test_release_diff_budget: {why}")
        return
    assert d["release"] is True
    assert {n: tuple(v) for n, v in d["runs"].items()} == RUNS, d["runs"]
    assert d["same"] == [i for i in range(d["n"][1]) if i not in (0, 2, 5)] and d["n"][0] == d["n"][1]
    out = listed_outside()                       # the EP0 release decode word and the twin's poll record
    assert sorted(d["pm_outside"]) == sorted(out), (d["pm_outside"][:6], out)
    assert d["boot_outside"] and set(d["boot_outside"]) <= {w for p in out for w in d["pm_outside_boot"][p]}, \
        (d["boot_outside"][:6], d["pm_outside_boot"])
    assert d["pm_per_run"]["reader"] > 0 and d["pm_per_run"]["pk_tgt"] > 0
    k = release_kernel()                         # the built reader / pk_tgt runs: the release kernel's JUMP + NOPs
    pm = {int(a): w for a, w in k["pm"].items()}
    for name in ("reader", "pk_tgt"):
        lo, n = RUNS[name]
        sec = max(a for a in pm if a <= lo)
        want = pm[sec][lo - sec: lo - sec + n]
        assert want[0] != k["nop"] and want[1:] == [k["nop"]] * (n - 1), f"{name}: the kernel's run is not JUMP + NOPs"
        assert d["built"][name] == want, f"{name}: the built run is not the release kernel's JUMP + NOPs"
    assert d["pm_per_run"]["poke"] == 0, "FN6c's POKE run is ep_tone in both builds"
    assert d["e5_outside"] == [], d["e5_outside"][:6]
    # the Lite kernels (image L, F0L 13 / 14): the release's read the pool (fn_profile.RELEASE's NAM_LITE_POOL; the Full-only
    # fallback's the IR slots); the reference's n_chk words are the pool's when it was built with
    # the twin's NAM_LITE_POOL, every one at the same site (value-checked by fn6c_checks.lite_pool_part), so Entry 5
    # differs there and only there when the two profiles' modes differ
    assert d["lite_pool"][0] is lite_release() and d["lite_sites_same"], (d["lite_pool"], d["lite_sites_same"])
    assert bool(d["e5_pool"]) == (d["lite_pool"][0] != d["lite_pool"][1]), (d["lite_pool"], d["e5_pool"])
    assert [w for w in d["e0_words"] if w != d["tpl_at"]] == [] and d["e0_hdr"] in ([], [8]), \
        (d["e0_words"][:6], d["e0_hdr"])
    if d["lite"]:
        # the lite twin: Entry 0 differs from the release in the lite modules' region, pointers into it, and the profile's
        # code forms (the lock's MAP and H1 and the route's insert halfwords), nothing else; the release's tables, nc_feat and
        # info length are not at the lite twin's places (lite_oracle compares them with the Full-only twin's)
        c = d["lite_classes"]
        assert c["other"] == [] and c["region"] > 1000 and c["pointer"] > 0 and d["form_ok"] and d["form_n"] == 4, c
        assert c["form"] == 3, c                   # (the AFB cfg's C_SELM word lies in the region: the fourth form word)
        return
    assert d["nc_feat"] == [5, 7] and d["ui_len"][1] == d["ui_len"][0] + 12, (d["nc_feat"], d["ui_len"])
    # the profile's code forms: C_SELM 1 / 0, and the lock's MAP and H1 and the route's insert halfwords (each word as
    # its builder makes it in that profile): 4 words, every one differing
    assert d["selm"] == [1, 0] and d["form_ok"] and d["form_n"] == 4 and len(d["form_words"]) == 4, \
        (d["selm"], d["form_ok"], d["form_n"], d["form_words"])
    bad = profile_table_problems(*d["tables"])
    assert not bad, (bad, d["tables"])
    kinds = [(t.get("store") or {}).get("kinds") for t in d["tables"]]       # (the lite pair: both hold the store's kinds)
    assert kinds == ([[1, 2, 3]] * 2 if lite_release() and lite_twin() else [None, None]), kinds


def test_blank_build_diff_budget():
    d, why = budget()
    if d is None:
        print(f"SKIP test_blank_build_diff_budget: {why}")
        return
    assert d["table"] == [hex(0x297FDE), 13495] and d["allowed_in_table"] == 0, (d["table"], d["allowed_in_table"])
    assert d["table_diff_outside"] == [] and 0 < d["table_diff_n"] <= d["n_vals"] == 12107, \
        (d["table_diff_outside"][:6], d["table_diff_n"], d["n_vals"])
    assert d["table_blank"] and d["model_sum"][0] == BLANK_W2 != d["model_sum"][1], [hex(x) for x in d["model_sum"]]
    if d["lite"]:
        # the lite twin's AFB is elsewhere than the release's: the template-hash word lies in the lite region (the budget's
        # classes); its value is the local twin test's (twin vs check build: Entry 0 differs only at AFB's template-hash word)
        assert d["e0_words"] == [] and d["e0_hdr"] == [8] and d["json_tpl"] == d["tpl_hash"][0] == BLANK_TPL_HASH, \
            (d["e0_words"][:6], d["e0_hdr"])
        assert d["tpl_hash"][1] != BLANK_TPL_HASH, "the reference's template hash is not its own table's"
        return
    assert d["e0_words"] == [d["tpl_at"]] and d["e0_hdr"] == [8], (d["e0_words"][:6], d["tpl_at"], d["e0_hdr"])
    assert d["e0_tpl"][0] == d["json_tpl"] == d["tpl_hash"][0] == BLANK_TPL_HASH, [hex(x) for x in d["e0_tpl"]]
    assert d["e0_tpl"][1] == d["tpl_hash"][1] != BLANK_TPL_HASH, "the reference's template hash is not its own table's"


# ------------------------------------------------------------------ the mix: tables in SDRAM, the meter's place
_MIX = r"""
import os, sys
sys.path.insert(0, sys.argv[1])
import build_floor2 as B
for k in [k for k in os.environ if k.startswith("NAM_")]:
    del os.environ[k]
os.environ.update(B.FN6B_ENV)
for k, v in (a.split("=", 1) for a in sys.argv[2:]):
    if v:
        os.environ[k] = v
    else:
        os.environ.pop(k, None)
try:
    import stage_main
except AssertionError as e:
    print("REFUSED", e)
    raise SystemExit(0)
print("BUILDS", stage_main.TABLES_SDRAM, bool(stage_main.sf))
"""


def mix_child(*kv):
    """stage_main imported under build_floor2's FN6B_ENV with kv ("NAM_X=1", "NAM_Y=" unsets) -> its one line."""
    r = run_child(_MIX, base_env(), *kv, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    return r.stdout.strip().splitlines()[-1]


def test_fn_requires_tables_sdram():
    """NAM Full needs NAM_TABLES_SDRAM=1: --full's environment (build_floor2.FN6A_ENV, so FN6B_ENV / the stages' and
    checks' full_env) sets it; stage_main with NAM_FULL=1 and without it is refused at import, by name; with it the
    stage loads (NAM Full on, the tables in SDRAM)."""
    line = mix_child("NAM_TABLES_SDRAM=")
    assert line.startswith("REFUSED NAM_FULL=1 needs NAM_TABLES_SDRAM=1"), line
    line = mix_child()
    assert line == "BUILDS True True", line
    code = "import sys; sys.path.insert(0, sys.argv[1]); import build_floor2 as B; print(B.FN6A_ENV['NAM_TABLES_SDRAM'], " \
           "B.FN6B_ENV['NAM_TABLES_SDRAM'], B.FN6C_ENV['NAM_TABLES_SDRAM'])"
    r = run_child(code, base_env(), timeout=300)
    assert r.returncode == 0 and r.stdout.split() == ["1", "1", "1"], (r.stdout, r.stderr[-1500:])


_FLAG = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
import build_floor2 as B
ov = {"NAM_FN_OVERLAY": "x"}
print("FLAG " + json.dumps(dict(builds=sorted(B.FN6C_BUILDS), flag=B.FULL_FLAG, rel=B.full_switches({}),
                                dbg=B.full_switches(ov), rel_env=B.full_build_env({}), dbg_env=B.full_build_env(ov),
                                env=B.FN6C_ENV, switches=B.FN6C_SWITCHES)))
"""


def test_full_flag():
    """--full is the NAM Full image's flag (FN6C_BUILDS' one key); the switches it turns on and its environment follow
    the profile (fn_profile): the release (NAM_FN_OVERLAY unset) has every FN6c switch but NAM_STORE_DEBUG,
    NAM_RELEASE=1 and NAM_LITE_POOL=1 (its Lite kernels read the pool too), the debug twin NAM_STORE_DEBUG=1,
    NAM_FN_TEST_MODELS=1 and NAM_LITE_POOL=1 and no NAM_RELEASE; FN6C_ENV is the
    release's. --fn6c is an unknown flag: the build stops before it reads anything (no stock .hxf needed), and so does
    --fn6c beside --full."""
    r = run_child(_FLAG, base_env(), timeout=300)
    line = [x for x in r.stdout.splitlines() if x.startswith("FLAG ")]
    assert r.returncode == 0 and line, r.stderr[-1500:]
    d = json.loads(line[0][5:])
    assert d["builds"] == ["--full"] and d["flag"] == "--full", d
    sw = d["switches"]
    assert d["rel"] == [k for k in sw if k != "NAM_STORE_DEBUG"] and d["dbg"] == sw, d
    for e, on, prof in ((d["rel_env"], d["rel"], {"NAM_RELEASE": "1", "NAM_LITE_POOL": "1"}),
                        (d["dbg_env"], d["dbg"], {"NAM_STORE_DEBUG": "1", "NAM_FN_TEST_MODELS": "1",
                                                  "NAM_LITE_POOL": "1"})):
        assert {k: e.get(k) for k in sw} == {k: ("1" if k in on else None) for k in sw}, e
        assert {k: e.get(k) for k in ("NAM_RELEASE", "NAM_FN_TEST_MODELS", "NAM_LITE_POOL")} == \
            {k: prof.get(k) for k in ("NAM_RELEASE", "NAM_FN_TEST_MODELS", "NAM_LITE_POOL")}, e
        assert e["NAM_TABLES_SDRAM"] == "1" and e["NAM_FN6B"] == "1"
    assert d["env"] == d["rel_env"]
    missing = os.path.join(tempfile.gettempdir(), "no_such_stock.hxf")
    for argv in (["--fn6c"], ["--full", "--fn6c"]):
        r = subprocess.run([PY, os.path.join(HERE, "build_floor2.py"), missing, *argv], env=base_env(), cwd=HERE,
                           capture_output=True, text=True, timeout=300)
        assert r.returncode != 0 and "unknown flag --fn6c" in r.stderr and "Traceback" not in r.stderr, \
            (argv, r.returncode, r.stderr[-1500:])
    r = subprocess.run([PY, os.path.join(HERE, "build_floor2.py"), missing, "--full"], env=base_env(), cwd=HERE,
                       capture_output=True, text=True, timeout=300)
    assert r.returncode != 0 and "unknown flag" not in r.stderr and "no_such_stock" in r.stderr, r.stderr[-1500:]


_PAD = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
import stage_full as sf, dsp_meter
look = json.load(open(os.path.join(sys.argv[1], "m4", "look_a.json")))
dm = dsp_meter.load()[1]["dm_cfg"]
out = dict(at=sf.METER_AT, dm=dm, look=sorted(look["boot"]), off=[len(sf.meter_pad(a, False)) for a in (0x1001f338, 0x1001f484, 0x1001f600)],
           on=len(sf.meter_pad(0x1001f338, True)), on_zero=not any(sf.meter_pad(0x1001f338, True)),
           at_place=len(sf.meter_pad(sf.METER_AT, True)))
try:
    sf.meter_pad(sf.METER_AT + 4, True)
    out["past"] = "no refusal"
except AssertionError as e:
    out["past"] = str(e)
print("PAD " + json.dumps(out))
"""


_METER = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
from upstream import TOOLS
sys.path.insert(0, TOOLS)
import patch_amp as pa, stage_main as sm, dsp_meter as DM, focus_emmc as FE, look_layout as LL
fn_p, live_p, ref_p, rlive_p = sys.argv[2:6]
e0 = pa.get_entry_swapped(pa.load_l6ia_from_any(fn_p)[0], 0)
F, N = sm.Image(e0), sm.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(ref_p)[0], 0))
live, rlive = (json.load(open(p)) for p in (live_p, rlive_p))
h = lambda v: int(v, 16)
code, syms = DM.load()
fm, nm = h(live["meter"]), h(rlive["meter"])
assert (h(live["dm_cfg"]), h(rlive["dm_cfg"])) == (fm + syms["dm_cfg"], nm + syms["dm_cfg"])
def built(va):                                          # the module with focus_emmc's patches for its own address
    b = bytearray(code)
    for off, jb in FE.patches(va, code)[0].items():
        b[off:off + len(jb)] = jb
    return bytes(b)
fb, nb = F.rd(fm, len(code)), N.rd(nm, len(code))
assert fb == built(fm) and nb == built(nm), "a meter module not as built"
# relocated: the two differ only in the one pc-relative call out of the module (bl fe_hook), to the same target
bl = FE.hook_site(code) + 4
diff = [i for i in range(len(code)) if fb[i] != nb[i]]
assert all(bl <= i < bl + 4 for i in diff), [hex(i) for i in diff]
assert FE.decode_bl(fm + bl, fb[bl:bl + 4]) == FE.decode_bl(nm + bl, nb[bl:bl + 4]) == FE.VA + FE.HOOK
for im, va in ((F, fm), (N, nm)):                       # the meter's sites point at its own module in each image
    for a, want in DM.patches(va, syms, focus=True).items():
        assert im.rd(a, len(want)) == want, (hex(va), hex(a))
look = json.load(open(os.path.join(sys.argv[1], "m4", "look_a.json")))
lay = LL.find(e0, fm, h(live["dm_cfg"]))
want = {k: h(v) for k, v in look["boot"][live["dm_cfg"]]["layout"].items()}
print("METER " + json.dumps(dict(meter=hex(fm), dm_cfg=live["dm_cfg"], ref=[hex(nm), rlive["dm_cfg"]],
                                 diff=[hex(i) for i in diff], layout_ok=lay == want,
                                 layout={k: hex(v) for k, v in lay.items()})))
"""


METER_MIX = ("NAM_DSP_METER=1", "NAM_EMMC_ART=1")
DSP_OPT_MIX = ("NAM_DSP_OPT=1",)


def test_meter_at_prebuilt():
    """NAM Full with the DSP meter puts it at Look A's prebuilt place. stage_main loads with NAM Full and NAM_DSP_METER=1.
    stage_full.meter_pad: METER_AT 0x1001F484 (dm_cfg = METER_AT + dsp_meter's dm_cfg offset = 0x1001FB34, a key of
    m4/look_a.json's boot code); nothing without the meter (whatever the cave's end), 332 zeros after the IR title
    (0x1001f338, its end with NAM Full's tables) with it, refused past METER_AT. The release build with
    NAM_DSP_METER=1 NAM_EMMC_ART=1 (rc 0): live.json meter 0x1001F484, dm_cfg 0x1001FB34; the meter module there
    == the same mix's without NAM Full (nofn_build: 0x1001F82C, dm_cfg 0x1001FEDC) relocated: each is dsp_meter's
    module with focus_emmc's patches for its own address, they differ only in the bl fe_hook (the same target), and
    the meter's sites point at its own module; look_layout.find on the image == look_a.json boot["0x1001fb34"]'s
    layout (HOME_PAINT, FILL_AT and the Focus View reader's FE_CFG / PROBE_AT / WIPE_AT / WIPE_WORD / PICTURE_AT)."""
    line = mix_child("NAM_DSP_METER=1")
    assert line == "BUILDS True True", line
    r = run_child(_PAD, base_env(), timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    p = json.loads(r.stdout.split("PAD ", 1)[1])
    assert p["at"] == 0x1001F484 and p["at"] + p["dm"] == 0x1001FB34 and "0x1001fb34" in p["look"], p
    assert p["off"] == [0, 0, 0] and p["on"] == 332 and p["on_zero"] and p["at_place"] == 0, p
    assert "past the meter's place 0x1001f484" in p["past"], p["past"]
    res, why = build_res()
    if res is None:
        print(f"SKIP test_meter_at_prebuilt (the image half): {why}")
        return
    mix = METER_MIX
    stage, rc, _log, _audit = fn6c_build(None, mix)
    assert rc == 0, rc
    tmp = os.path.dirname(stage)
    ref, _rlive = nofn_build(mix)
    r = run_child(_METER, base_env(), os.path.join(stage, "floor2_s4.l6ia"), os.path.join(tmp, "fn6c.hxf.live.json"),
                  ref, ref + ".live.json", timeout=600)
    assert r.returncode == 0 and "METER " in r.stdout, f"{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
    d = json.loads(r.stdout.split("METER ", 1)[1])
    assert (d["meter"], d["dm_cfg"], d["ref"]) == ("0x1001f484", "0x1001fb34", ["0x1001f82c", "0x1001fedc"]), d
    assert d["layout_ok"], d["layout"]
    print(f"    meter {d['meter']} (dm_cfg {d['dm_cfg']}); without NAM Full {d['ref']}; bytes differ at {d['diff']} "
          f"(bl fe_hook); Look A layout {d['layout']}")


def nofn_build(extra=(), lite_cost=None):
    """stage_main WITHOUT NAM_FULL on the release build's input (its s4 with Entry 0 = Entry 1, the stock copy that
    stage_main leaves: stage_main reads only Entries 0 / 1 and the model database, which no later step changes), in the
    release's mix (NAM_TABLES_SDRAM=1, NAM_SCREEN_MIRROR=1, NAM A2 Lite at 3,600; lite_cost: another cost, as the NAM Full
    release's 3,250, which the no-Full build's default layout only takes with NAM_COST_UNSAFE) + extra ("NAM_X=1", ...)
    -> (s4, its live.json dict)."""
    key = ("nofn", tuple(extra), lite_cost)
    if key not in _CACHE:
        stage, _rc, _log, _audit = fn6c_build(None)
        tmp = os.path.dirname(stage)
        src = os.path.join(tmp, "nofn_in.l6ia")
        if not os.path.isfile(src):
            code = ("import sys; sys.path.insert(0, sys.argv[1]); from upstream import TOOLS; sys.path.insert(0, TOOLS); "
                    "import l6ia, patch_amp as pa; d = pa.load_l6ia_from_any(sys.argv[2])[0]; "
                    "img = l6ia.rebuild_archive(d, {0: pa.get_entry_swapped(d, 1)})[0]; open(sys.argv[3], 'wb').write(img)")
            r = run_child(code, base_env(), os.path.join(stage, "floor2_s4.l6ia"), src, timeout=600)
            assert r.returncode == 0, r.stderr[-2000:]
        out = os.path.join(tmp, "nofn_%d.l6ia" % len([k for k in _CACHE if k[0] == "nofn"]))
        env = dict(base_env(), NAM_TABLES_SDRAM="1", NAM_SCREEN_MIRROR="1", NAM_MAX_BLOCKS="16")
        if lite_cost:
            env.update(NAM_DSP_COST=str(lite_cost), NAM_COST_UNSAFE="1")
        env.update(a.split("=", 1) for a in extra)
        r = subprocess.run([PY, os.path.join(HERE, "stage_main.py"), src, out], env=env, cwd=HERE, capture_output=True,
                           text=True, timeout=900)
        assert r.returncode == 0, f"stage_main without NAM_FULL: rc {r.returncode}\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}"
        _CACHE[key] = (out, json.load(open(out + ".live.json")))
    return _CACHE[key]


def test_meter_without_fn_at_main_place():
    """Without NAM Full the meter keeps main's own place: the release's mix without NAM_FULL + NAM_DSP_METER=1 puts it
    right after the screen mirror in the cave, at 0x1001F82C (dm_cfg 0x1001FEDC, the other layout Look A's boot code
    is built for), with no pad."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_meter_without_fn_at_main_place: {why}")
        return
    _s4, live = nofn_build(("NAM_DSP_METER=1",))
    code = "import sys; sys.path.insert(0, sys.argv[1]); import screen_mirror; print(len(screen_mirror.load()[0]))"
    r = run_child(code, base_env(), timeout=300)
    assert r.returncode == 0, r.stderr[-1500:]
    look = json.load(open(os.path.join(HERE, "m4", "look_a.json")))
    assert int(live["meter"], 16) == int(live["mirror"], 16) + ((int(r.stdout) + 3) & ~3) == 0x1001F82C, live
    assert live["dm_cfg"] == "0x1001fedc" and live["dm_cfg"] in look["boot"], live


_SAME = r"""
import json, os, struct, sys
sys.path.insert(0, sys.argv[1])
from upstream import TOOLS
sys.path.insert(0, TOOLS)
import build_floor2 as B
for k in [k for k in os.environ if k.startswith("NAM_")]:
    del os.environ[k]
os.environ.update(B.FN6B_ENV)                            # (stage_main's EXTRAS as the FN build's: stage_full.configure)
_j = json.load(open(sys.argv[3]))
if len(_j["FN6A_ARM"]["IDS"]) > 3:                       # (a build with every NAM block: its profile, which the switch
    os.environ.update(_j["FN6C"]["profile"]["set"])      #  reads, fn1_arm_facts.fn_all_blocks; stage_main's EXTRAS follow)
import patch_amp as pa, stage_main as sm, stage_full as sf, arm_guards as AG, ir_title as IT, screen_mirror as SM
import unbound_info as U, focus_emmc as FE, fullnam_guard as G, fullnam_cost as C, fullnam_route as R, fullnam_lock as L
fn_p, j_p, live_p, ref_p, rlive_p, form = sys.argv[2:8]
LT = form == "lite"                                     # the form the caller asks for (the image must be it): the lite
assert form in ("lite", "full_only")                          # release's (NAM_STORE_LITE) or the Full-only fallback's
F = sm.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(fn_p)[0], 0))
N = sm.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(ref_p)[0], 0))
j, live, rlive = (json.load(open(p)) for p in (j_p, live_p, rlive_p))
h = lambda v: int(v, 16) if isinstance(v, str) else v
r4 = lambda n: (n + 3) & ~3
assert [s[3] for s in F.segs] == [s[3] for s in N.segs], "segments at other addresses"
EX = []
def ex(lo, hi, owner):
    assert lo < hi, (owner, hex(lo), hex(hi))
    EX.append((lo, hi, owner))
# 1. the FN modules' ranges (the json) and FN's hook sites (FN's jump in the FN image, the stock / HOOK bytes in the other;
#    the budget check's and the route fan-out's words as the lock leaves them: its PRE2 / WRAP2)
A, RT, LK, ARM = j["FN6A_ARM"], j["ROUTE"], j["LOCK"], j["FN6C"]["ARM"]
assert bool(ARM.get("lite")) == LT, f"the image is not the {form} form (ARM lite {ARM.get('lite')!r})"
syms = {k: h(v) for k, v in A["SYMS"].items()}
gva, pva, (blo, bhi) = h(A["GUARD"]), h(A["PRE"]), (h(x) for x in A["BLOCK"])
assert blo == gva and gva + r4(A["GUARD_BYTES"]) == pva and pva + r4(A["PRE_BYTES"]) == RT["route"] and \
    RT["end"] == bhi, "FN's seg0 block: guard, PRE, route back to back"
for lo, hi, owner in ((gva, pva, "FN guard"), (pva, RT["route"], "FN PRE"), (RT["route"], RT["end"], "FN route block"),
                      (LK["base"], LK["end"], "FN lock"), (ARM["tail"], ARM["end"], "FN6c ARM tail")):
    ex(lo, hi, owner)
assert LK["base"] == bhi and LK["end"] == ARM["tail"], "FN's lock and FN6c ARM tail: right after the seg0 block"
sites = [(G.PATCH_SITE, G.patch_bytes(gva), G.PATCH_STOCK, "hook: guard window"),
         (AG.TRAMP, C.tramp_bytes(LK["pre2"]), AG.tramp_bytes(), "hook: budget check -> the lock's PRE2 (without FN: HOOK)"),
         (R.SITE, bytes.fromhex(RT["patch"])[:4] + struct.pack("<I", LK["wrap2"] | 1), R.SITE_STOCK,
          "hook: route fan-out -> the lock's WRAP2"),
         (sf.BOOT_SITE, bytes.fromhex(ARM["boot_tramp"]), sf.BOOT_STOCK, "hook: boot")] + \
        [(va, L.patch_bytes(LK[lab]), stock, f"hook: lock {lab}") for va, stock, lab in L.SITES]
for va, want_f, want_n, owner in sites:
    assert F.rd(va, 8) == want_f and N.rd(va, 8) == want_n, owner
    ex(va, va + 8, owner)
# 2. "FN extra rows": the tables, row by row; their layout and words as the row difference predicts
HOME, E2END = sm.TABLES_HOME, sm.E2_COPY[1]
def movw(im, va):                                       # the count: a whole movw (its encoding round-trips)
    rd, imm = pa._decode_thumb_movw(im.rd(va, 4))
    assert im.rd(va, 4) == pa._encode_thumb_movw(rd, imm), f"{va:#x} is not a plain movw"
    return imm
FNK = [k for k in syms if k != "lite"]                   # FN's models but the NAM A2 Lite: full, engine (and, with
fnsyms = {syms[k] for k in FNK}                          # every NAM block, pedal, l16, l14), in stage_main's order
EV = R.image_every(F)                                    # (the image's own answer: its Table 1)
assert EV == (len(FNK) == 5) and len(FNK) in (2, 5), FNK
def tables(im):
    a1, c1 = im.u32(sm.TAB1_BASE_PTRS[0]), movw(im, sm.TAB1_CNT_INSN)
    assert a1 == HOME and all(im.u32(p) == a1 for p in sm.TAB1_BASE_PTRS) and im.u32(sm.TAB1_END_PTR) == a1 + 12 * c1
    assert all(movw(im, a) == c1 - 1 for a in sm.TAB1_CNT_M1_INSNS)
    a2, c2 = im.u32(sm.TAB2_BASE_PTR), movw(im, sm.TAB2_CNT_INSN)
    lists = {}
    for idx in range(pa.E0_BLIST_SLOTS):
        lp, lc = im.u32(sm.BLIST_PTR_TAB + 4 * idx), im.u32(sm.BLIST_CNT_TAB + 4 * idx)
        if HOME <= lp < E2END:
            lists[idx] = (lp, lc, [im.rd(lp + 48 * k, 48) for k in range(lc)])
    at = a2 + 44 * c2                                    # the layout: Table 1, Table 2, the lists, back to back
    assert a2 == a1 + 12 * c1
    for lp, lc, _ in sorted(lists.values()):
        assert lp == at, (hex(lp), hex(at))
        at += 48 * lc
    return dict(t1=[im.rd(a1 + 12 * i, 12) for i in range(c1)], t2=[im.rd(a2 + 44 * i, 44) for i in range(c2)],
                lists=lists, end=at, c1=c1, c2=c2)
tf, tn = tables(F), tables(N)
sym0 = lambda row, o=0: struct.unpack_from("<I", row, o)[0]
keep1 = [r for r in tf["t1"] if sym0(r) not in fnsyms]
keep2 = [r for r in tf["t2"] if sym0(r) not in fnsyms]
assert keep1 == tn["t1"] and keep2 == tn["t2"], "the tables without FN's rows differ from the tables without NAM Full"
assert tf["c1"] - tn["c1"] == tf["c2"] - tn["c2"] == len(fnsyms) == len(tf["t1"]) - len(keep1), (tf["c1"], tn["c1"])
assert sorted(tf["lists"]) == sorted(tn["lists"]), "other relocated lists"
for va in (sm.TAB1_CNT_INSN, *sm.TAB1_CNT_M1_INSNS, sm.TAB2_CNT_INSN):   # the same register, the count + FN's rows
    (rf, nf), (rn, nn) = (pa._decode_thumb_movw(im.rd(va, 4)) for im in (F, N))
    assert rf == rn and nf - nn == len(fnsyms), (hex(va), rf, rn, nf, nn)
# FN's rows and items themselves, as stage_main.tables builds them from stage_full.configure's extras (name, display,
# preset id, cost, folder only, Table 2 knobs shown): Table 1 (sym, id, 0, cost) after Lite's; Table 2 Lite's row with
# the sym, the display name and (knobs shown) the word at +24; a browser item Lite's item with the sym, the preset id
# (ci -1) and the display name, after Lite's item, a folder-only model's in the NAM folder only and last there
X = [(syms[k], tuple(x) + (False, None)[len(x) - 4:]) for k, x in zip(FNK, sm.EXTRAS)]   # (a plain row: every list, Lite's knobs)
assert [x[2] for _, x in X] == [A["IDS"][k] for k in FNK] and len(sm.EXTRAS) == len(FNK), sm.EXTRAS
lite = syms["lite"]
nx = len(X)
assert [sym0(r) for r in tf["t1"][-nx - 1:]] == [sym0(r) for r in tf["t2"][-nx - 1:]] == [lite] + [s for s, _ in X]
lrow2 = tf["t2"][-nx - 1]
for (xni, (_n, xdisp, xpid, xcost, fonly, knobs)), r1, r2 in zip(X, tf["t1"][-nx:], tf["t2"][-nx:]):
    assert r1 == struct.pack("<IHHI", xni, xpid, 0, xcost), (r1.hex(), xdisp)
    want = bytearray(lrow2)
    struct.pack_into("<I", want, 0, xni)
    want[4:20] = xdisp.encode("latin1")[:16].ljust(16, b"\0")
    if knobs is not None:
        struct.pack_into("<I", want, 24, knobs)
    assert r2 == bytes(want), (r2.hex(), xdisp)
items = 0
for idx, (lp, lc, its) in tf["lists"].items():
    keep = [x for x in its if sym0(x, 4) not in fnsyms]
    assert keep == tn["lists"][idx][2], idx
    k = [sym0(x, 4) for x in its].index(lite)
    bt, _mi, ci, lu = struct.unpack_from("<IIiH", its[k], 0)
    want = []
    for xni, (_n, xdisp, xpid, _c, fonly, _kn) in sorted(X, key=lambda x: x[1][4]):    # (folder-only last; stable)
        if fonly and idx // 4 != sm.FOLDER[0]:
            continue
        p = bytearray(its[k])
        struct.pack_into("<IIiH", p, 0, bt, xni, ci, xpid if ci == -1 else lu)
        p[14:40] = xdisp.encode("latin1")[:25].ljust(26, b"\0")
        want.append(bytes(p))
    assert its[k + 1:k + 1 + len(want)] == want, (idx, [x.hex() for x in its[k + 1:k + 1 + len(want)]])
    assert len(its) - len(keep) == len(want) and lc == tn["lists"][idx][1] + len(want), (idx, lc)
    items += len(want)
# (Full in the two lists that hold Lite, Full + the engine in the folder: 4; every NAM block: the NAM Pedal and the two
#  NAM Lite n in those three lists too, 9 more)
assert items == sum(1 if fonly else len(tf["lists"]) for _, (_n, _d, _p, _c, fonly, _k) in X) == {2: 4, 5: 13}[nx], \
    f"{items} FN browser items"
ex(HOME, max(tf["end"], tn["end"]), "FN extra rows: the tables (row by row)")
words = [sm.TAB1_END_PTR, sm.TAB1_CNT_INSN, *sm.TAB1_CNT_M1_INSNS, sm.TAB2_BASE_PTR, sm.TAB2_CNT_INSN] + \
        [b + 4 * idx for idx in tf["lists"] for b in (sm.BLIST_PTR_TAB, sm.BLIST_CNT_TAB)]
for va in words:
    ex(va, va + 4, "FN extra rows: pointer / count word")
# 3. "title at the hole end": each image's hole (zeros; FN's modules at FN's hole's start) ends where its tables'
#    bytes end, the title is there
hook = r4(len(AG.build().assemble()))
th = j["FN6C"]["TABLES"]
holes = {}
for im, t, name in ((F, tf, "FN"), (N, tn, "without FN")):
    lo, hi = AG.CAVE + hook, AG.CAVE + hook + t["end"] - HOME
    if im is F:                                         # (every NAM block: the hole is cut at the three-model end)
        hi = sf.hole_end(hi, EV)
    z = ARM["end"] if im is F else lo                   # (FN: the hole after its modules: the seg0 block, lock, tail)
    stop = hi - R.filter_room(LT) if im is F and "ir_cls" in live else hi  # (FN's filter: the hole's last bytes)
    gaps = [(z, R.info_place(hi, LT, EV)), (ARM["info_module"] + ARM["info_size"], stop)] if im is F else [(z, stop)]
    if im is F and "settings" in live and lo <= h(live["settings"]) < hi:      # (the settings module in the tables' hole,
        gaps[0] = (z, h(live["settings"]))                                     # right below the info room: judged below)
    assert (im is N or blo == lo) and not any(any(im.rd(a, b - a)) for a, b in gaps), f"{name}: the hole is not zeros"
    # (the lite form's caves name no id: the store title module names every block; the image without FN: the Lite's id)
    tcode, ca, cb = IT.build(hi, [] if im is F and LT else [A["IDS"]["lite"]])
    if im is F and "title" in ARM:                      # NAM_STORE_TITLE: the caves' two exit words name the store title
        import nam_title as NT                          # (the two exit words: ir_title.exits of these caves -> the title
        xw, en = IT.exits(ca, [] if LT else [A["IDS"]["lite"]]), NT.entries(ARM["place"]["title"], lite=LT)   # module's)
        want_w = {hex(xw["w_non_ir"]): [IT.NON_IR | 1, en["nt_title"]], hex(xw["w_b_ret"]): [IT.B_RET | 1, en["nt_knob"]]}
        assert {k: list(v) for k, v in ARM["title"]["words"].items()} == want_w, (ARM["title"]["words"], want_w)
        tcode = bytearray(tcode)
        for va, (old, new) in ARM["title"]["words"].items():
            assert struct.unpack_from("<I", tcode, int(va, 16) - ca)[0] == old, va
            struct.pack_into("<I", tcode, int(va, 16) - ca, new)
        tcode = bytes(tcode)
    assert ca == hi and im.rd(ca, len(tcode)) == tcode, f"{name}: the IR title is not at the hole's end"
    for va, b in IT.site_patches(ca, cb).items():
        assert im.rd(va, len(b)) == b, f"{name}: title site {va:#x}"
        ex(va, va + len(b), "title at the hole end: site word")
    ex(ca, ca + len(tcode), f"title at the hole end ({name})")
    holes[name] = (lo, hi, ca + r4(len(tcode)))
assert [h(x) for x in th["hole"]] == list(holes["FN"][:2]), (th, holes["FN"])
# The filter declares an on-unit setting (ID 61), so a mix with it holds the settings module (settings.py): with FN in
# the tables' hole, in its room reserved from the top below the info module's (stage_full.settings_place); without FN
# in the cave right after the filter (stage_main's rule). Its bytes (settings.build for the filter's declaration at each
# image's own place) and its patches are owned.
sett = {}
if "settings" in live:
    import ir_filter as IFS
    import settings as ST
    assert "ir_cls" in live and "settings" in rlive, "the settings module is the filter's alone in this mix"
    IFS.ENABLED = True
    decl, ub = ST.collect([IFS]), ST.unbound_pages([IFS])
    for im, lv, name in ((F, live, "FN"), (N, rlive, "without FN")):
        sb = h(lv["settings"])
        smod, ssyms = ST.build(decl, 0, {}, ub, sb, list(ST.STOCK_COUNTS))
        assert im.rd(sb, len(smod)) == smod, f"{name}: the settings module is not settings.build's"
        ex(sb, sb + len(smod), f"settings module ({name})")
        for va, b in ST.patches(sb, ssyms, decl, ST.Placement([], {})).items():
            assert im.rd(va, len(b)) == b, f"{name}: settings patch at {va:#x}"
            ex(va, va + len(b), "settings patches")
        sett[name] = (sb, r4(len(smod)))
assert F.segs[0][3] + F.segs[0][2] == holes["FN"][2], "FN: seg0 does not end at the title's end"
# 4. "mirror / info placement under FN": the mirror after seg1 (first in the tail, segment 1's last module) with FN, in
#    the cave after the title without; the same bytes; the info module in its room in the tables' hole with FN (after the
#    mirror without), as unbound_info defines it (FN6c's variant with FN's blocks)
mcode, msyms = SM.load()
fm, rm = h(live["mirror"]), h(rlive["mirror"])
assert fm == FE.VA and rm == holes["without FN"][2], (hex(fm), hex(rm))
assert F.rd(fm, len(mcode)) == mcode == N.rd(rm, len(mcode)), "the screen mirror's bytes"
assert h(live["fm_ptr"]) - fm == h(rlive["fm_ptr"]) - rm == msyms["fm_ptr"]
ex(fm, fm + r4(len(mcode)), "mirror under FN (after seg1)")
ex(rm, rm + r4(len(mcode)), "mirror without FN (in the cave)")
ui, usize = ARM["info_module"], ARM["info_size"]
assert ui == R.info_place(holes["FN"][1], LT, EV), hex(ui)
assert ARM["ui_impl"] == (fm + msyms["fm_regall"]) | 1, hex(ARM["ui_impl"])
traw = bytes.fromhex(ARM["table"])
assert F.rd(ui, usize) == U.build_fn6c(ui, usize, ARM["ui_impl"], ARM["ui_more"], ARM["place"]["table"], traw)
assert F.rd(U.REGALL, 8) == U.tramp(ui + U.load(fn6c=True)[1]["ui_regall"]), "REGALL -> the FN6c info module"
assert F.segs[1][3] + F.segs[1][2] == fm + r4(len(mcode)), "FN: segment 1 does not end with the screen mirror"
code, us = U.load()
nlen = N.u32(FE.VA + us["ui_len"])
nraw = N.rd(FE.VA + us["ui_table"], nlen)
nblocks, nfeat = U.unpack_table(nraw)
nmod = U.build(FE.VA, nblocks, rm + msyms["fm_regall"],
               env=dict(NAM_SCREEN_MIRROR="1", NAM_TABLES_SDRAM="1", **({"NAM_IR_FILTER": "1"} if "ir_cls" in rlive else {})))  # (the mix)
# (without FN the settings module of a mix with the filter, when the cave is full, follows the info module after segment 1)
nsb = sett.get("without FN", (0, 0))
n_end = FE.VA + len(nmod)
if nsb[0] >= FE.VA:
    assert nsb[0] == FE.VA + r4(len(nmod)), "the settings module is not right after the info module"
    n_end = nsb[0] + nsb[1]
assert N.rd(FE.VA, len(nmod)) == nmod and N.segs[1][3] + N.segs[1][2] == n_end, "the info module without FN"
assert N.rd(U.REGALL, 8) == U.tramp(FE.VA + us["ui_regall"]), "REGALL -> the info module without FN"
fdata = U.unpack(bytes([traw[0] - 1]) + traw[1:-len(U.mf_head())])[0]
fpids = {A["IDS"][k] for k in FNK}
assert [tuple(b) for b in fdata["blocks"] if b[0] not in fpids] == list(nblocks) and \
    len(fdata["blocks"]) == len(nblocks) + len(fpids), (fdata["blocks"], nblocks)
assert fdata["feat"][:len(nfeat)] == list(nfeat), (fdata["feat"], nfeat)
ex(ui, ui + usize, "info module under FN (FN6c variant)")
ex(FE.VA, FE.VA + len(nmod), "info module without FN")
ex(U.REGALL, U.REGALL + 8, "REGALL trampoline")
# 5. "IR filter placement": the same module (the Lite's id only) in both images, in the hole's last bytes under FN, in the
#    cave after the mirror without it; its six patch sites point at it
assert ("ir_cls" in live) == ("ir_cls" in rlive), "the filter is in one image only"
fplace = {}
if "ir_cls" in live:
    import ir_filter as IFL
    import nam_store as NS
    ffull = {int(va, 16): w for va, (_o, w) in ARM.get("filter_full", {}).items()}   # (the Full's two words, FN only)
    flen = {}
    for im, lv, name in ((F, live, "FN"), (N, rlive, "without FN")):
        # FN's: the lite variant (stage_full.lite_filter_build: no id list, the kinds table of every NAM block, the store's
        # state block, all stage_main's) in the lite form, else ir_filter.build([Lite's id]) with the FN6c step's two
        # Full words; without FN: ir_filter.build([Lite's id])
        fcode, fsyms = sf.lite_filter_build() if im is F and LT else IFL.build([A["IDS"]["lite"]], 0)
        fb = h(lv["ir_cls"]) - fsyms["if_cls"]
        want = bytearray(fcode)
        if im is F and LT:
            assert not ffull, ("the lite filter has no words left for the FN6c step", ffull)
        elif im is F:
            assert ffull and set(ffull) == {fb + fsyms["if_pedal"], fb + fsyms["if_sb"]}, ("the Full's words", ffull)
            want = bytearray(IFL.build([A["IDS"]["lite"]], 0, full_pid=A["IDS"]["full"], sb=NS.SB)[0])
            assert all(struct.unpack_from("<I", want, va - fb)[0] == w for va, w in ffull.items()), ffull
        assert im.rd(fb, len(fcode)) == bytes(want), f"{name}: the IR filter module is not its builder's"
        for va, b in IFL.site_patches(fb, fsyms).items():
            assert im.rd(va, len(b)) == b, f"{name}: IR filter site {va:#x}"
            ex(va, va + len(b), "IR filter placement: site word")
        ex(fb, fb + len(fcode), f"IR filter placement ({name})")
        fplace[name], flen[name] = fb, len(fcode)
    assert fplace["FN"] == R.filter_place(holes["FN"][1], LT) and fplace["FN"] + flen["FN"] == holes["FN"][1], fplace
    assert fplace["without FN"] == rm + r4(len(mcode)), "without FN the filter is not right after the mirror in the cave"
# every other byte equal
owner = lambda va: next((o for lo, hi, o in EX if lo <= va < hi), None)    # noqa: E731
bad, hit = [], {}
for (_, pf, lf, d, _), (_, pn, ln, _, _) in zip(F.segs, N.segs):
    a, b = bytes(F.b[pf:pf + lf]), bytes(N.b[pn:pn + ln])
    n = max(lf, ln)
    for blk in range(0, n, 4096):
        x, y = a[blk:blk + 4096], b[blk:blk + 4096]
        if x == y:
            continue
        for i in range(blk, min(n, blk + 4096)):
            if (a[i] if i < lf else None) != (b[i] if i < ln else None):
                o = owner(d + i)
                if o is None:
                    bad.append(d + i)
                else:
                    hit[o] = hit.get(o, 0) + 1
runs = []
for va in bad:
    if runs and runs[-1][1] == va:
        runs[-1][1] = va + 1
    else:
        runs.append([va, va + 1])
print("SAME " + json.dumps(dict(bad=[[hex(x), hex(y)] for x, y in runs[:20]], nbad=len(bad), hit=hit,
                                fn_rows=len(fnsyms), fn_items=items, holes={k: [hex(x) for x in v] for k, v in holes.items()},
                                mirror=[hex(fm), hex(rm)], info=[hex(ui), hex(ui + usize)], ref_info=[hex(FE.VA), hex(FE.VA + len(nmod))],
                                tables_end=[hex(tf["end"]), hex(tn["end"])],
                                filter={k: hex(v) for k, v in fplace.items()},
                                settings={k: [hex(v[0]), v[1]] for k, v in sett.items()})))
"""


def form_of(mix):
    """The form a build of mix must be: "full_only" (the Full-only fallback: FULL_ONLY_EXTRA in it) or "lite" (the release profile's)."""
    return "full_only" if set(FULL_ONLY_EXTRA) <= set(mix) else "lite"


def same_mix(mix):
    """Same mix, FN zero: the release image's Entry 0 against stage_main WITHOUT NAM_FULL in the same mix (nofn_build:
    tables in SDRAM, the screen mirror, NAM A2 Lite). Every differing byte is owned:
    - the FN modules' ranges (the json: FN's seg0 block (guard, PRE, route), the lock and the FN6c ARM tail, back to
      back) and FN's hook sites (FN's jump in one image, the stock bytes / HOOK's jump in the other);
    - "FN extra rows": both images' tables, parsed: FN's without the rows and browser items of its models but the NAM A2 Lite == the other's,
      both laid out back to back from TABLES_HOME, the count / pointer words as that layout and those rows give (the
      count movw's register as the other's); FN's rows and its browser items (4; 13 with every NAM block) byte for byte as stage_main.tables
      builds them from stage_full.configure's extras (Table 1 (sym, id, 0, cost); Table 2 Lite's row with the sym,
      the name and the knobs shown; an item Lite's item with the sym, the preset id and the name, right after it);
    - "title at the hole end": in each image the IR title sits at the end of its hole (FN's == the json's TABLES: FN's
      modules at its start, zeros after them; the other's all zeros), its sites point at it, and FN's seg0 ends there;
    - "mirror / info placement under FN": the screen mirror's bytes the same in both, after seg1 (first in the tail;
      FN's segment 1 ends with it) with FN and in the cave after the title without; the info module in its room in the
      tables' hole with FN (fullnam_route.info_place; the hole's zeros skip it) and after the mirror without, as
      unbound_info builds it (FN6c's variant with FN's blocks: the other's blocks + Full and the engine), REGALL's
      trampoline enters it.
    - "IR filter placement" (a mix with NAM_IR_FILTER=1): the filter's module is ir_filter.build with the Lite's id only
      in both images, in the hole's last bytes (fullnam_route.filter_place; the hole's zeros stop before it) with FN and
      in the cave right after the mirror without it, and its six patch sites point at it.
    Every other byte is equal."""
    stage, _rc, _log, _audit = fn6c_build(None, mix)
    tmp = os.path.dirname(stage)
    ref, _rlive = nofn_build(tuple(x for x in mix if x not in FULL_ONLY_EXTRA),
                             3600 if form_of(mix) == "full_only" else 3250)   # (the Lite row's cost in the image compared)
    r = run_child(_SAME, base_env(), os.path.join(stage, "floor2_s4.l6ia"), os.path.join(tmp, "fn6c.hxf.fn6c.json"),
                  os.path.join(tmp, "fn6c.hxf.live.json"), ref, ref + ".live.json", form_of(mix), timeout=900)
    assert r.returncode == 0 and "SAME " in r.stdout, f"{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
    d = json.loads(r.stdout.split("SAME ", 1)[1])
    assert d["nbad"] == 0, f"{d['nbad']} bytes differ outside every owned range: {d['bad']}"
    print(f"    same mix{' + ' + ' '.join(mix) if mix else ''}, FN zero: every differing byte owned {d['hit']}; filter {d['filter']}; settings {d['settings']}; FN rows {d['fn_rows']}, items {d['fn_items']}; "
          f"holes {d['holes']}; mirror {d['mirror']}; info {d['info']} (without FN {d['ref_info']}); tables end "
          f"{d['tables_end']}")


def test_same_mix_fn_zero():
    """same_mix() on the release's mix in the Full-only fallback (FULL_ONLY_EXTRA: the Full-only's owned classes and places); the release
    itself (the lite form) is test_lite_same_mix_fn_zero."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_same_mix_fn_zero: {why}")
        return
    same_mix(FULL_ONLY_EXTRA)


def test_same_mix_fn_zero_with_filter():
    """same_mix() with NAM_IR_FILTER=1 (FILTER_MIX): the filter is the one more owned class."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_same_mix_fn_zero_with_filter: {why}")
        return
    same_mix(FILTER_MIX + FULL_ONLY_EXTRA)        # (the Full-only fallback, as test_same_mix_fn_zero)


def test_lite_same_mix_fn_zero():
    """same_mix() on the release build itself (the lite form: the release profile's NAM_STORE_LITE / NAM_LITE_POOL): the
    title's caves name no id (the store title module names every block), the info module at the lite room's place
    (fullnam_route.info_place(.., lite=True)); every differing byte owned."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_lite_same_mix_fn_zero: {why}")
        return
    same_mix(())


def test_lite_same_mix_fn_zero_with_filter():
    """same_mix() on the release build with NAM_IR_FILTER=1 (the F+I mix) in the lite form: FN's filter is the lite
    variant (stage_full.lite_filter_build) in the lite room at the hole's end, with no Full words left for the FN6c step;
    the image without FN holds ir_filter.build([Lite's id])."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_lite_same_mix_fn_zero_with_filter: {why}")
        return
    same_mix(FILTER_MIX)


_HOLE = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
from upstream import TOOLS
sys.path.insert(0, TOOLS)
import build_floor2 as B, fn6c_checks as CK
for k in [k for k in os.environ if k.startswith("NAM_")]:
    del os.environ[k]
form = sys.argv[5]                                  # the form the caller asks for: "lite" (the release) or "full_only" (the fallback)
assert form in ("lite", "full_only")
LT = form == "lite"
SEL = {} if LT else {B.fn_profile.FULL_ONLY_ENV: "1"}      # (the release profile in that form)
os.environ.update(CK.build_env(B.full_switches(SEL)))   # (the release build's: LITES_WITH_FULL, the store's features, AFB's
os.environ.update(B.fn_profile.switches(SEL))           #  tables, the profile's switches)
import patch_amp as pa, stage_main as sm, stage_full as sf, arm_guards as AG, fullnam_guard as G, fullnam_cost as C
import fullnam_route as R, fullnam_lock as L, nam_store as NS, nam_afb as NA, unbound_info as U
import fn1_arm_facts as F
data = pa.load_l6ia_from_any(sys.argv[2])[0]
im = sm.Image(pa.get_entry_swapped(data, 0))
j = json.load(open(sys.argv[3]))
h = lambda v: int(v, 16) if isinstance(v, str) else v
A, RT, LK, ARM = j["FN6A_ARM"], j["ROUTE"], j["LOCK"], j["FN6C"]["ARM"]
assert bool(ARM.get("lite")) == LT, f"the image is not the {form} form (ARM lite {ARM.get('lite')!r})"
syms, ids = {k: h(v) for k, v in A["SYMS"].items()}, A["IDS"]
r4 = lambda n: (n + 3) & ~3
pl, sz = ARM["place"], ARM["sizes"]
listed = {"guard": (h(A["GUARD"]), h(A["GUARD"]) + r4(A["GUARD_BYTES"])), "PRE": (h(A["PRE"]), h(A["PRE"]) + r4(A["PRE_BYTES"])),
          "route": (RT["route"], RT["end"]), "lock": (LK["base"], LK["end"]),
          **{k: (pl[k], pl[k] + sz[k]) for k in pl},
          "info": (ARM["info_module"], ARM["info_module"] + ARM["info_size"])}
lo, hi = (h(x) for x in j["FN6C"]["TABLES"]["hole"])
import ir_filter as IFL
live = json.load(open(sys.argv[4]))
fcode = None
if "ir_cls" in live:                                    # NAM_IR_FILTER=1: the slot filter, in the hole's last bytes (the
    fcode, fsyms = sf.lite_filter_build() if LT else IFL.build([ids["lite"]], 0)   # lite variant in the lite form)
    fbase = h(live["ir_cls"]) - fsyms["if_cls"]
    listed["filter"] = (fbase, fbase + r4(len(fcode)))
scode = None
if "settings" in live and lo <= h(live["settings"]) < hi:   # a feature declares settings: the module in the hole
    import settings as ST
    IFL.ENABLED = "ir_cls" in live                          # (this mix's declarations: the filter's, not the meter's)
    sfeat = [IFL] if "ir_cls" in live else []
    assert "meter" not in live, "a mix with the meter: not this test's"
    sb = h(live["settings"])
    scode = ST.build(ST.collect(sfeat), 0, {}, ST.unbound_pages(sfeat), sb, list(ST.STOCK_COUNTS))[0]
    listed["settings"] = (sb, R.info_place(hi, LT))
inside = sorted((a, b, k) for k, (a, b) in listed.items() if a < hi and lo < b)
# the modules' bytes as their builders make them at the json's addresses (the route block: its place, zero-padded)
assert C.LITES_WITH_FULL == A["LITES_WITH_FULL"]
rel = R.release_profile()                               # the release's lock / route forms and AFB's C_SELM 1
assert (LK.get("release", False), RT.get("release", False), ARM["afb"].get("selm", 0)) == (rel, rel, int(rel)), \
    "the json's release keys are not this profile's"
lock = L.build(LK["base"], LK["wrap"], LK["pre"], LK["shadow"], LK["st_add"], LK["st_del"], LK["st_ins"], LK["st_rin"],
               nam_pid=LK["full_pid"], engine_pid=LK["engine_pid"], own=LK["own"], hold="hold" in LK, release=rel)
cmd, emmc = NS.build(pl["cmd"], pl["emmc"], dict(os.environ))
inits = {"nc_init": ARM["store"]["nc_init"], "afb_init": ARM["afb"]["init"]}
want = {"guard": G.build(listed["guard"][0], syms["full"], syms["engine"]).assemble(),
        "PRE": C.build_fn6a(listed["PRE"][0], AG.CAVE, syms["full"], syms["engine"], syms["lite"], **C.pre_kind(syms)).assemble(),
        "route": R.build(RT["route"], ids["full"], True, ids["engine"], h(A["OWN"]), release=rel).assemble(),
        "lock": lock.assemble(), "cmd": cmd, "emmc": emmc,
        "afb": NA.build({k: LK[k] for k in ("scan0", "cens1", "getm", "setm", "map", "hold", "shadow")},
                        template=sf.fn6c_template(data), selm=int(rel), lite=LT),
        "stub": sf._boot_stub(pl["stub"], [(n, inits[n]) for n in ARM["inits"]], sf.hide_engine(im, syms["engine"]))[1],
        "table": bytes.fromhex(ARM["table"]),
        "info": U.build_fn6c(ARM["info_module"], ARM["info_size"], ARM["ui_impl"], ARM["ui_more"], pl["table"],
                             bytes.fromhex(ARM["table"]))}
want["route"] += bytes(RT["end"] - RT["route"] - len(want["route"]))
if "title" in pl:                                       # NAM_STORE_TITLE: the store title module after the table's slot
    import nam_title as NT
    want["title"] = NT.load(LT)[0]
if fcode:
    want["filter"] = fcode
    assert ("filter_full" in ARM) == (not LT), "the FN6c step's Full words: the Full-only filter's only"
    if "filter_full" in ARM:                            # (the store title: the filter's two words for the Full)
        want["filter"] = IFL.build([ids["lite"]], 0, full_pid=ids["full"], sb=NS.SB)[0]
if scode:
    want["settings"] = scode
content = {k: im.rd(listed[k][0], len(b)) == b and r4(listed[k][1] - listed[k][0]) == r4(len(b)) for k, b in want.items()}
tail = [("lock", LK["end"] - LK["base"])] + [(k, ARM["table_slot"] if k == "table" else sz[k]) for k in pl]
place = R.fn6a_place(syms, ids["full"], ids["engine"], tail)
at, nonzero = lo, 0
for a, b, _k in inside + [(hi, hi, None)]:
    assert at <= a and b <= hi, ("not inside / overlapping", hex(at), hex(a), hex(b))
    nonzero += sum(1 for x in im.rd(at, a - at) if x)
    at = b
print("HOLE " + json.dumps(dict(hole=[hex(lo), hex(hi)], size=hi - lo, inside=[[hex(a), hex(b), k] for a, b, k in inside],
                                content=content, place={k: hex(v) for k, v in place.items()},
                                end=hex(ARM["end"]), left=ARM["left"], room=R.filter_room(LT),
                                filter_place=hex(R.filter_place(hi, LT)), info_room=R.info_room(),
                                info_place=hex(R.info_place(hi, LT)), slot=ARM["table_slot"], lite_slot=sf.table_slot(LT),
                                demo={k: syms[k] for k in F.FN6A_SYMBOLS} == F.FN6A_SYMBOLS and
                                ids in (F.FN6A_PIDS, F.FN_ALL_PIDS) and set(syms) == set(ids),
                                more={k: v for k, v in syms.items() if k not in F.FN6A_SYMBOLS},
                                nonzero=nonzero, home=j["FN6C"]["TABLES"]["home"])))
"""
# FN's modules in the release mix (the placement), back to back from the hole's start: the seg0 block (guard,
# PRE, route), the lock, then the FN6c ARM tail (the 0x13 command module, the store core, AFB, the boot stub, the FN6c
# 0x4f table: in its slot of stage_full.TABLE_SLOT bytes; then the store title module right after the slot, so the tail
# ends at the same place in both profiles). PRE is 784 B (its rules S1 / S2)
FN_HOLE = (("guard", 0x100119A4, 0x10011AE8), ("PRE", 0x10011AE8, 0x10011DF8), ("route", 0x10011DF8, 0x10012208),
           ("lock", 0x10012208, 0x10012898), ("cmd", 0x10012898, 0x100142F4), ("emmc", 0x100142F4, 0x10015104),
           ("afb", 0x10015104, 0x10015EBC), ("stub", 0x10015EBC, 0x10015EE8), ("table", 0x10015EE8, 0x10015F84),
           ("title", 0x10015FB0, 0x100160A0))
FN_HOLE_END = 0x100160A0
# The hole's end (fullnam_route.fn_hole): the editor info module's room (fullnam_route.info_room: the largest base module
# beside NAM Full) at 0x1001EE78, filled by the FN6c variant, then the IR filter's room (its last 728 B)
FN_INFO = ("info", 0x1001EE78, 0x1001F00C)
FILTER_MIX = ("NAM_IR_FILTER=1",)                          # the Lite-only slot filter (ir_filter.py)
FN_FILTER = ("filter", 0x1001F00C, 0x1001F2E4)             # beside FN: the tables' hole's last 728 B (the filter's size)
# With NAM_IR_FILTER=1 the 0x4f table lists the switch (9 B more), in the same slot: the tail ends where it does without
# the filter (the info module's room is the same)
FN_HOLE_FILTER = FN_HOLE[:-2] + (("table", 0x10015EE8, 0x10015F8D), FN_HOLE[-1])
FN_HOLE_FILTER_END = FN_HOLE_END
FN_INFO_FILTER = FN_INFO
FN_ROOM = 728                                              # the filter's room (fullnam_route.filter_room)
# The release itself (the lite form: NAM_STORE_LITE / NAM_LITE_POOL): the same seg0 block and lock, the tail's lite
# variants (the command module and store core with the Lite kinds, AFB's lite feed), the 0x4f table in its slot of
# stage_full.table_slot(True) bytes, the lite store title module after it; the filter's room is the lite variant's
# (752 B: ir_filter_lite.bin), so the info module's room sits 24 B lower
# It has every NAM block (fn1_arm_facts.FN_ALL_BLOCKS): PRE is 916 B (the Lite kind's three more symbols: + 132 B, and
# everything after it 132 B on), the 0x4f table lists six blocks, the info module's room is 428 B (24 B more)
FN_HOLE_LITE = FN_HOLE[:1] + (("PRE", 0x10011AE8, 0x10011E7C), ("route", 0x10011E7C, 0x1001228C),
                              ("lock", 0x1001228C, 0x1001291C), ("cmd", 0x1001291C, 0x10014674),
                              ("emmc", 0x10014674, 0x10015584), ("afb", 0x10015584, 0x10016F98),
                              ("stub", 0x10016F98, 0x10016FC4), ("table", 0x10016FC4, 0x1001707F),
                              ("title", 0x100170C4, 0x10017230))
FN_HOLE_LITE_END = 0x10017230                              # (18,708 B from the lock's end: the Full-only's 14,344 + 4,364)
FN_INFO_LITE = ("info", 0x1001EE48, 0x1001EFF4)
FN_MORE_LITE = {"pedal": 0x109B, "l16": 0x109D, "l14": 0x109F}    # the NAM Pedal's and the NAM Lite n blocks' symbols
FN_FILTER_LITE = ("filter", 0x1001EFF4, 0x1001F2E4)        # the lite filter (stage_full.lite_filter_build): the last 752 B
FN_HOLE_FILTER_LITE = FN_HOLE_LITE[:-2] + (("table", 0x10016FC4, 0x10017088), FN_HOLE_LITE[-1])
FN_ROOM_LITE = 752
HOLE_PINS = {"full_only": (FN_HOLE, FN_HOLE_END, FN_INFO, FN_HOLE_FILTER, FN_HOLE_FILTER_END, FN_INFO_FILTER, FN_FILTER, FN_ROOM),
             "lite": (FN_HOLE_LITE, FN_HOLE_LITE_END, FN_INFO_LITE, FN_HOLE_FILTER_LITE, FN_HOLE_LITE_END, FN_INFO_LITE,
                      FN_FILTER_LITE, FN_ROOM_LITE)}


def hole_contents(mix, filt):
    """test_hole_contents' build and checks; filt: the filter's block is expected (the build has NAM_IR_FILTER=1). The
    pins are the form's (form_of(mix), HOLE_PINS): the lite release's or the Full-only fallback's."""
    form = form_of(mix)
    hole, hole_end_, info_, hole_f, hole_f_end, info_f, filt_, room = HOLE_PINS[form]
    stage, _rc, _log, _audit = fn6c_build(None, mix)
    tmp = os.path.dirname(stage)
    r = run_child(_HOLE, base_env(), os.path.join(stage, "floor2_s4.l6ia"), os.path.join(tmp, "fn6c.hxf.fn6c.json"),
                  os.path.join(tmp, "fn6c.hxf.live.json"), form, timeout=900)
    assert r.returncode == 0 and "HOLE " in r.stdout, f"{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
    d = json.loads(r.stdout.split("HOLE ", 1)[1])
    assert d["home"] == "0x28001000" and d["size"] > 0 and d["nonzero"] == 0, d
    mods = (hole_f + (info_f, filt_)) if filt else hole + (info_,)
    tail_end = hole_f_end if filt else hole_end_
    # a mix whose features declare settings (the filter's ID 61) holds the settings module in the hole too, in its room
    # reserved from the top right below the info module's (stage_full.settings_place)
    sroom = [b for b in d["inside"] if b[2] == "settings"]
    if sroom:
        assert filt and sroom[0][1] == hex(info_f[1]) and int(sroom[0][0], 16) > tail_end, sroom
        mods = mods[:-2] + (("settings", int(sroom[0][0], 16), int(sroom[0][1], 16)),) + mods[-2:]
    block = [[hex(a), hex(b), k] for k, a, b in mods]
    assert d["inside"] == block and d["hole"][0] == block[0][0], (d["inside"], block)
    assert d["content"] == {k: True for k, _, _ in mods}, d["content"]
    fn = [b for b in block if b[2] not in ("info", "filter", "settings")]
    want = {"guard": fn[0][0], "pre": fn[1][0], "route": fn[2][0], "end": fn[2][1],
            **{k: a for a, _, k in fn[3:]}, "tail_end": hex(tail_end)}
    assert d["place"] == want, d["place"]
    # the hole's last d["room"] bytes are the filter's whether or not the build has it, the info module's room the
    # d["info_room"] bytes below them: FN's modules stop before both
    hole_end = int(d["hole"][1], 16)
    assert d["room"] == room and d["filter_place"] == hex(hole_end - d["room"]), (d["room"], d["filter_place"], d["hole"])
    assert d["slot"] == d["lite_slot"] == {"lite": 256, "full_only": 200}[form], (d["slot"], d["lite_slot"])
    info = [b for b in block if b[2] == "info"]
    assert d["info_room"] == {"lite": 428, "full_only": 404}[form] and [d["info_place"]] == [hex(hole_end - d["room"] - d["info_room"])] == \
        [b[0] for b in info], (d["info_room"], d["info_place"], d["hole"])
    sbytes = int(sroom[0][1], 16) - int(sroom[0][0], 16) if sroom else 0          # (the settings module's room)
    assert d["end"] == hex(tail_end) and d["left"] == hole_end - d["room"] - d["info_room"] - sbytes - tail_end, \
        (d["end"], d["left"])
    assert not filt or block[-1][:2] == [d["filter_place"], d["hole"][1]], (block[-1], d["hole"])
    assert d["demo"], "the build's symbols / ids are not fn1_arm_facts.FN6A_SYMBOLS / FN6A_PIDS (the listing demos')"
    assert d["more"] == ({k: v for k, v in FN_MORE_LITE.items()} if form == "lite" else {}), d["more"]   # (every NAM block)
    print(f"    hole {d['hole']} ({d['size']} B): FN's modules {d['inside']} as built, to {d['end']} ({d['left']} B "
          f"left before the filter's last {d['room']} B); zeros elsewhere")


def test_hole_contents():
    """The cave hole the tables leave (the json's FN6C.TABLES, NAM_TABLES_SDRAM): the FN modules' json ranges inside it
    are exactly FN's modules, back to back from the hole's start (FN_HOLE: the guard, PRE, route, lock, 0x13 command,
    store core, AFB, boot stub and FN6c 0x4f table, at the places fullnam_route.fn6a_place gives for their sizes), each
    holding its builder's bytes at that address (fullnam_guard.build, fullnam_cost.build_fn6a, fullnam_route.build with
    PRE's OWN, fullnam_lock.build with HOLD, nam_store.build, nam_afb.build on the image's Full table, the boot stub,
    the json's table; the route's place zero-padded); the editor info module (FN6c's variant, unbound_info.build_fn6c on
    the json's words) filling its room (FN_INFO: fullnam_route.info_place, the 404 B below the filter's room);
    every other byte of the hole is zero. The build's symbols and ids are fn1_arm_facts.FN6A_SYMBOLS / FN6A_PIDS (the
    modules' listing demos, fullnam_route.demo_place, list at these addresses)."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_hole_contents: {why}")
        return
    hole_contents(FULL_ONLY_EXTRA, False)         # (the Full-only fallback: FN_HOLE / FN_INFO are the Full-only's places, as test_same_mix_fn_zero)


def test_hole_contents_with_filter():
    """The same hole in a build with NAM_IR_FILTER=1 (FILTER_MIX): FN's modules as in test_hole_contents, and the filter's
    module (ir_filter.build with the Lite's id only: fn1_arm_facts.FN6A_PIDS["lite"]; with the store title the Full's id
    and nam_store.SB in its two Full words, stage_full.filter_full_words) at the hole's last 728 B
    (fullnam_route.filter_place; the json's live.json names it), its builder's bytes there; the settings module (the
    filter's ID 61) in its room below the info module's (stage_full.settings_place), settings.build's bytes; every other
    byte of the hole is zero. Nothing of the filter is in the cave outside the hole or after segment 1."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_hole_contents_with_filter: {why}")
        return
    hole_contents(FILTER_MIX + FULL_ONLY_EXTRA, True)    # (the Full-only fallback, as test_hole_contents)


def test_lite_hole_contents():
    """test_hole_contents on the release build itself (the lite form): FN_HOLE_LITE, the tail's lite variants
    (nam_store.build with NAM_STORE_LITE, nam_afb.build(lite=True), nam_title.load(True)) each its builder's bytes, the
    0x4f table's slot stage_full.table_slot(True), the info module in its room below the lite filter's 752 B
    (FN_INFO_LITE); every other byte of the hole is zero."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_lite_hole_contents: {why}")
        return
    hole_contents((), False)


def test_lite_hole_contents_with_filter():
    """test_lite_hole_contents in the F+I mix (NAM_IR_FILTER=1): the lite filter (stage_full.lite_filter_build, no Full
    words for the FN6c step) in the hole's last 752 B (FN_FILTER_LITE), the settings module in its room below the info
    module's; every other byte of the hole is zero."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_lite_hole_contents_with_filter: {why}")
        return
    hole_contents(FILTER_MIX, True)


_FPIDS = r"""
import json, os, struct, sys
sys.path.insert(0, sys.argv[1])
import build_floor2 as B
for k in [k for k in os.environ if k.startswith("NAM_")]:
    del os.environ[k]
os.environ.update(B.FN6B_ENV)
os.environ["NAM_IR_FILTER"] = "1"
import stage_main as sm, fn1_arm_facts as F, ir_filter as IFL
ids = F.FN6A_PIDS
nam, pedal = sm.filter_pids([ids["lite"], ids["full"], ids["engine"]], sm.EXTRAS)
code, syms = IFL.build(nam, pedal)
print("FPIDS " + json.dumps(dict(nam=nam, pedal=pedal, listed=struct.unpack_from("<8H", code, syms["if_pids"]),
                                 pedal_word=struct.unpack_from("<H", code, syms["if_pedal"])[0],
                                 extras=[x[2] for x in sm.EXTRAS], ids=ids)))
"""
_FILTER = r"""
import json, os, struct, sys
sys.path.insert(0, sys.argv[1])
from upstream import TOOLS
sys.path.insert(0, TOOLS)
import build_floor2 as B
for k in [k for k in os.environ if k.startswith("NAM_")]:
    del os.environ[k]
os.environ.update(B.FN6B_ENV)
_j = json.load(open(sys.argv[3]))
if len(_j["FN6A_ARM"]["IDS"]) > 3:                       # (a build with every NAM block: its profile, which the switch
    os.environ.update(_j["FN6C"]["profile"]["set"])      #  reads, fn1_arm_facts.fn_all_blocks: the lite filter's blocks)
import patch_amp as pa, stage_main as sm, stage_full as sf, ir_filter as IFL, fullnam_route as R
im = sm.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(sys.argv[2])[0], 0))
j, live = (json.load(open(p)) for p in sys.argv[3:5])
form = sys.argv[5]                                     # the form the caller asks for: "lite" (the release) or "full_only"
assert form in ("lite", "full_only")
LT = form == "lite"
h = lambda v: int(v, 16) if isinstance(v, str) else v
ids = j["FN6A_ARM"]["IDS"]
assert bool(j["FN6C"]["ARM"].get("lite")) == LT, f"the image is not the {form} form"
import nam_store as NS
lo, hi = (h(x) for x in j["FN6C"]["TABLES"]["hole"])
if LT:                                                 # the lite variant: the kinds table and the store's state block,
    code, syms = sf.lite_filter_build()                # all stage_main's; read back from the image's own bytes
    base = h(live["ir_cls"]) - syms["if_cls"]
    got = im.rd(base, len(code))
    ktab = []
    for k in range(IFL.MAX_KTAB + 1):
        p, kind, mask = struct.unpack_from("<HBB", got, syms["if_ktab"] + 4 * k)
        if not p:
            break
        ktab.append([p, kind, mask])
    patched = {hex(va): im.rd(va, len(b)) == b for va, b in IFL.site_patches(base, syms).items()}
    print("FILTER " + json.dumps(dict(ids=ids, base=hex(base), size=len(code), hole=[hex(lo), hex(hi)], same=got == code,
                                      ktab=ktab, KTAB={str(p): list(v) for p, v in IFL.KTAB.items()},
                                      sb=struct.unpack_from("<I", got, syms["if_sb"])[0], ns_sb=NS.SB,
                                      full_words=j["FN6C"]["ARM"].get("filter_full"),
                                      no_ids=not ({"if_pids", "if_pedal", "if_full"} & set(syms)),
                                      place=hex(R.filter_place(hi, True)), arm_end=j["FN6C"]["ARM"]["end"],
                                      patched=patched, seg1=hex(im.segs[1][3]))))
    sys.exit(0)
code, syms = IFL.build([ids["lite"]], 0)
base = h(live["ir_cls"]) - syms["if_cls"]
got = im.rd(base, len(code))
fwant = IFL.build([ids["lite"]], 0, full_pid=ids["full"], sb=NS.SB)[0]
patched = {hex(va): im.rd(va, len(b)) == b for va, b in IFL.site_patches(base, syms).items()}
print("FILTER " + json.dumps(dict(ids=ids, base=hex(base), size=len(code), hole=[hex(lo), hex(hi)], same=got == fwant,
                                  full=struct.unpack_from("<H", got, syms["if_full"])[0],
                                  sb=struct.unpack_from("<I", got, syms["if_sb"])[0], ns_sb=NS.SB,
                                  full_words=j["FN6C"]["ARM"].get("filter_full"),
                                  pids=struct.unpack_from("<8H", got, syms["if_pids"]),
                                  pedal=struct.unpack_from("<H", got, syms["if_pedal"])[0],
                                  place=hex(R.filter_place(hi, False)), arm_end=j["FN6C"]["ARM"]["end"], patched=patched,
                                  seg1=hex(im.segs[1][3]))))
"""


def test_ir_filter_refused_beside_a_full_main_row():
    """NAM_FULL=1 without NAM_FN6A has one NAM row, the Full block itself: NAM_IR_FILTER=1 with it is refused at import, by
    name. With NAM_FN6A (--full's three models) the stage loads."""
    line = mix_child("NAM_FN6A=", "NAM_FN6B=", "NAM_IR_FILTER=1")
    assert line.startswith("REFUSED NAM_IR_FILTER=1 with NAM_FULL=1 needs NAM_FN6A=1"), line
    assert mix_child("NAM_FN6A=", "NAM_FN6B=") == "BUILDS True True"
    assert mix_child("NAM_IR_FILTER=1") == "BUILDS True True"


def test_ir_filter_excludes_full():
    """NAM_IR_FILTER=1 beside NAM Full filters the NAM A2 Lite only by the slot classes. Full and the engine never are:
    their blocks take their model from the store, not from knob 1's slots of one kind (with the store title the Full's
    knob steps by the store's filled numbers instead: the module's two Full words).
    - stage_main.filter_pids on --full's own extras (stage_full.configure's Full and engine) and the build's ids
      (fn1_arm_facts.FN6A_PIDS): ([Lite's id], no pedal); the module built from it lists the Lite's id and nothing else.
    - the --full build with NAM_IR_FILTER=1 (needs the stock .hxf): the json's ids (FN6A_ARM.IDS) and the module in the
      image: its if_pids holds the Lite's id and zeros (no Full, no engine id), no pedal id, its bytes are
      ir_filter.build([Lite's id]) at the place live.json names, and its six patch sites point at it; the place is
      fullnam_route.filter_place (the tables' hole's last bytes, past FN's tail and below segment 1).
    The module's runtime (a Full or engine block's knob 1 passes unfiltered, the Lite's does not) is test_ir_filter.py's
    TestFullBesideLite."""
    r = run_child(_FPIDS, base_env(), timeout=300)
    assert r.returncode == 0 and "FPIDS " in r.stdout, f"{r.stdout[-1500:]}\n{r.stderr[-2500:]}"
    d = json.loads(r.stdout.split("FPIDS ", 1)[1])
    ids = d["ids"]
    assert d["extras"] == [ids["full"], ids["engine"]], d
    assert d["nam"] == [ids["lite"]] and d["pedal"] == 0, d
    assert d["listed"] == [ids["lite"]] + [0] * 7 and d["pedal_word"] == 0, d
    res, why = build_res()
    if res is None:
        print(f"SKIP test_ir_filter_excludes_full (the image half): {why}")
        return
    stage, _rc, _log, _audit = fn6c_build(None, FILTER_MIX + FULL_ONLY_EXTRA)    # (the Full-only fallback: the Full-only filter, Lite's id only;
    tmp = os.path.dirname(stage)                                            # the release's: test_lite_ir_filter_excludes_engine)
    r = run_child(_FILTER, base_env(), os.path.join(stage, "floor2_s4.l6ia"), os.path.join(tmp, "fn6c.hxf.fn6c.json"),
                  os.path.join(tmp, "fn6c.hxf.live.json"), "full_only", timeout=600)
    assert r.returncode == 0 and "FILTER " in r.stdout, f"{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
    f = json.loads(r.stdout.split("FILTER ", 1)[1])
    jid = f["ids"]
    assert jid == ids, (jid, ids)
    assert f["same"] and f["pedal"] == 0 and f["pids"] == [jid["lite"]] + [0] * 7, f
    assert f["full"] == jid["full"] and f["sb"] == f["ns_sb"] and len(f["full_words"]) == 2, f       # the Full's words
    assert jid["full"] not in f["pids"] and jid["engine"] not in f["pids"], f
    assert all(f["patched"].values()) and len(f["patched"]) == 6, f["patched"]
    base, end = int(f["base"], 16), int(f["base"], 16) + f["size"]
    assert f["base"] == f["place"] == hex(FN_FILTER[1]) and end == int(f["hole"][1], 16) == FN_FILTER[2], f
    assert int(f["hole"][0], 16) <= base and f["arm_end"] <= base and end <= int(f["hole"][1], 16), f
    assert base < int(f["seg1"], 16), f"the filter is not below segment 1: {f}"
    print(f"    filter {f['base']}..{hex(end)} ({f['size']} B) in the hole {f['hole']}, past FN's tail {hex(f['arm_end'])}; "
          f"ids {jid}; listed {f['pids']}")


def test_lite_ir_filter_excludes_engine():
    """The release build in the F+I mix (NAM_IR_FILTER=1, the lite form) holds the lite filter: its bytes are
    stage_full.lite_filter_build()'s (ir_filter's lite variant: no id list, no pedal / Full words), its kinds table lists
    every NAM block (the NAM A2 Lite, the Full, the NAM Pedal, the NAM Lite 16 and NAM Lite 14: the release rule,
    stage_full.filter_covers_every_block) with ir_filter.KTAB's kind and classes and nothing else (no engine), its state block word
    is nam_store.SB, the FN6c step has no Full words to write, and it sits in the tables' hole's last 752 B
    (FN_FILTER_LITE, fullnam_route.filter_place(.., lite=True)), past FN's tail and below segment 1, its six sites
    pointing at it."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_lite_ir_filter_excludes_engine: {why}")
        return
    stage, _rc, _log, _audit = fn6c_build(None, FILTER_MIX)
    tmp = os.path.dirname(stage)
    r = run_child(_FILTER, base_env(), os.path.join(stage, "floor2_s4.l6ia"), os.path.join(tmp, "fn6c.hxf.fn6c.json"),
                  os.path.join(tmp, "fn6c.hxf.live.json"), "lite", timeout=600)
    assert r.returncode == 0 and "FILTER " in r.stdout, f"{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
    f = json.loads(r.stdout.split("FILTER ", 1)[1])
    ids = f["ids"]
    assert f["same"] and f["no_ids"] and not f["full_words"], f
    want = [[p] + f["KTAB"][str(p)] for k, p in ids.items() if k != "engine"]
    assert [k[0] for k in want] == [380, 383, 768, 516, 572], want       # (every NAM block: the release rule)
    assert f["ktab"] == want and ids["engine"] not in [k[0] for k in f["ktab"]], (f["ktab"], want)
    assert f["sb"] == f["ns_sb"], f
    assert all(f["patched"].values()) and len(f["patched"]) == 6, f["patched"]
    base, end = int(f["base"], 16), int(f["base"], 16) + f["size"]
    assert f["base"] == f["place"] == hex(FN_FILTER_LITE[1]) and end == int(f["hole"][1], 16) == FN_FILTER_LITE[2], f
    assert f["size"] == FN_ROOM_LITE and f["arm_end"] <= base and base < int(f["seg1"], 16), f
    print(f"    lite filter {f['base']}..{hex(end)} ({f['size']} B) in the hole {f['hole']}, past FN's tail "
          f"{hex(f['arm_end'])}; kinds table {f['ktab']}")


_SEG1 = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
from upstream import TOOLS
sys.path.insert(0, TOOLS)
import patch_amp as pa, stage_main as sm, ir_filter as IFL, screen_mirror as SM, fullnam_route as R
im = sm.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(sys.argv[2])[0], 0))
j, live = (json.load(open(p)) for p in sys.argv[3:5])
h = lambda v: int(v, 16) if isinstance(v, str) else v
LK, ARM = j["LOCK"], j["FN6C"]["ARM"]
LT = bool(ARM.get("lite"))                     # the image's form (the lite release: its filter, its rooms)
EV = R.image_every(im)                         # the image's blocks (three, or six: its Table 1), not this process's switch
lo, hi = (h(x) for x in j["FN6C"]["TABLES"]["hole"])
d1, l1 = im.segs[1][3], im.segs[1][2]
fn = {"lock": (LK["base"], LK["end"]), **{k: (v, v + ARM["sizes"][k]) for k, v in ARM["place"].items()},
      "info": (ARM["info_module"], ARM["info_module"] + ARM["info_size"])}
look = json.load(open(os.path.join(sys.argv[1], "m4", "look_a.json")))
mend = h(live["mirror"]) + ((len(SM.load()[0]) + 3) & ~3)
sett = h(live["settings"]) if h(live.get("settings", 0)) >= sm.RESERVE else None    # (a settings module in the reserve)
print("SEG1 " + json.dumps(dict(seg1=[hex(d1), hex(d1 + l1)], header=look["parts"]["header"]["at"],
                                settings=[hex(sett), hex(d1 + l1)] if sett else None,
                                gap_zero=not any(im.rd(mend, sett - mend)) if sett else None,
                                info=[hex(ARM["info_module"]), hex(ARM["info_module"] + ARM["info_size"])],
                                info_place=hex(R.info_place(hi, lite=LT, every=EV)), info_room=R.info_room(EV),
                                mirror=[live["mirror"], hex(h(live["mirror"]) + ((len(SM.load()[0]) + 3) & ~3))],
                                hole=[hex(lo), hex(hi)],
                                in_seg1=sorted(k for k, (a, b) in fn.items() if a < d1 + l1 and d1 < b),
                                in_hole=all(lo <= a and b <= hi for a, b in fn.values()),
                                filter=[hex(h(live["ir_cls"]) - IFL.load(LT)[1]["if_cls"]), R.filter_room(LT)]
                                if "ir_cls" in live else None)))
"""


def store_mix():
    """build_floor2.store_env() (asked in a child, `build_floor2.py --store-env`: the test process never imports the build) as
    fn6c_build's extra ("NAM_X=V", ...): STORE_MIX with the repo's names/real_names.csv."""
    r = subprocess.run([PY, os.path.join(HERE, "build_floor2.py"), "--store-env"], env=base_env(), cwd=HERE,
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-1500:]
    return tuple(f"{k}={v}" for k, v in json.loads(r.stdout.strip().splitlines()[-1]).items())


# Look A's widest mix with NAM Full: the Full-only mix (the screen mirror, the DSP meter, the Focus View pictures, the real-gear
# names, the clock-stop wrappers, the IR filter, and the faster DSP code: stage_dsp_opt on the final s4, Entry 2 only)
LOOK_A_MIX = store_mix()
# Pinned: FN's changes never grow segment 1, and the editor info module is in the tables' hole, so segment 1 ends with
# the screen mirror (the release: stock + the mirror; Look A's mix: + the Focus View reader and the clock-stop wrappers
# before it); the info module's size does not move it
SEG1_END = {"release": 0x1008C05C, "Look A": 0x1008CB68}


def test_seg1_below_look_a():
    """No FN module in segment 1: the json's lock and FN6c ARM places (cmd, emmc, afb, stub, table) and the editor info
    module all lie in the tables' hole (FN6C.TABLES), the info module at its room's start (fullnam_route.info_place).
    Segment 1 ends with the screen mirror, at or below Look A's header module (m4/look_a.json parts.header, 0x1008cd00:
    stage_look refuses a build whose segment 1 ends past it; the DSP meter's settings module is in the tables' hole,
    test_settings_in_hole; a module in the reserve, stage_main.RESERVE, would end segment 1 with zeros below it, and the
    end below Look A is the mirror's), in the release mix and in Look A's widest
    mix with NAM
    Full: the screen mirror (--full), the DSP meter, the Focus View pictures, the clock-stop wrappers after segment 1,
    the IR filter (its code in the hole) and the real-gear names: LOOK_A_MIX. The end is observed in the build and
    pinned (SEG1_END)."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_seg1_below_look_a: {why}")
        return
    for name, mix in (("release", ()), ("Look A", LOOK_A_MIX)):
        stage, rc, _log, _audit = fn6c_build(None, mix)
        assert rc == 0, rc
        tmp = os.path.dirname(stage)
        r = run_child(_SEG1, base_env(), os.path.join(stage, "floor2_s4.l6ia"), os.path.join(tmp, "fn6c.hxf.fn6c.json"),
                      os.path.join(tmp, "fn6c.hxf.live.json"), timeout=600)
        assert r.returncode == 0 and "SEG1 " in r.stdout, f"{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
        d = json.loads(r.stdout.split("SEG1 ", 1)[1])
        assert d["in_seg1"] == [] and d["in_hole"], (name, d)
        i0, i1 = (int(x, 16) for x in d["info"])
        assert d["info"][0] == d["info_place"] and i1 - i0 == d["info_room"] == 428, (name, d)   # (six blocks: 404 + 24)
        if "NAM_IR_FILTER=1" in mix:                   # the filter in the hole too: nothing of it after segment 1
            fb, fn = int(d["filter"][0], 16), d["filter"][1]
            hole = [int(x, 16) for x in d["hole"]]
            assert hole[0] <= fb and fb + fn == hole[1] and i0 + d["info_room"] == fb, (name, d)   # in seg0's hole
        below = d["seg1"][1]                           # (segment 1 below Look A's place)
        if d["settings"]:                              # the settings module in the reserve (stage_main.RESERVE) ends
            assert d["settings"][0] == hex(RESERVE) and d["gap_zero"], f"{name}: {d}"   # segment 1, zeros below it
            assert mix == LOOK_A_MIX and d["seg1"][1] == hex(RESERVE + addrs_facts()["sett"][1]), (
                f"{name}: segment 1 does not end with the settings module (RESERVE + its size): {d}")
            below = d["mirror"][1]                     # (the mirror's end: what has to fit below Look A)
        else:
            assert below == d["mirror"][1], f"{name}: segment 1 does not end with the screen mirror: {d}"
        assert int(below, 16) <= int(d["header"], 16), f"{name}: segment 1 ends past Look A's header: {d}"
        assert int(below, 16) == SEG1_END[name], f"{name}: segment 1 ends {below} below Look A, pinned {SEG1_END[name]:#x}"
        print(f"    {name}{' + ' + ' '.join(mix) if mix else ''}: segment 1 {d['seg1'][0]}..{d['seg1'][1]} (mirror "
              f"{d['mirror'][0]}..{d['mirror'][1]}), {int(d['header'], 16) - int(below, 16)} B below Look A's "
              f"header {d['header']}" + (f"; the settings module {d['settings'][0]}..{d['settings'][1]} in the reserve, "
                                         f"zeros below it" if d["settings"] else "")
              + f"; FN's modules and the info module {d['info'][0]}..{d['info'][1]} in the hole {d['hole']}")


_LOOK = r"""
import json, os, struct, sys
sys.path.insert(0, sys.argv[1])
from upstream import TOOLS
sys.path.insert(0, TOOLS)
import l6ia, patch_amp as pa, stage_main as sm, stage_look as SL, look_layout as LL, unbound_info as U
base, look, live_p = sys.argv[2:5]
a, b = pa.load_l6ia_from_any(base)[0], pa.load_l6ia_from_any(look)[0]
n = len(l6ia.parse(a))
assert len(l6ia.parse(b)) == n
e0, e1 = pa.get_entry_swapped(a, 0), pa.get_entry_swapped(b, 0)
live = json.load(open(live_p))
meter, dm = int(live["meter"], 16), int(live["dm_cfg"], 16)
lay = LL.find(e0, meter, dm)                             # (every pattern Look A's boot code changes, found exactly once)
man = json.load(open(os.path.join(sys.argv[1], "m4", "look_a.json")))
X, Y = sm.Image(e0), sm.Image(e1)
swaps = [SL.RESET_CALL[0], SL.DELAY_SLOT, SL.M0_START_CALL, SL.M0_STOP_LITERAL, SL.M0_END_AT]
hdr = int(man["parts"]["header"]["at"], 16)
sett = int(live["settings"], 16) if int(live.get("settings", "0"), 16) >= SL.RESERVE else None   # (a module in the reserve)
grow, other, filled = [], [], 0
for k, ((_, px, lx, dx, _), (_, py, ly, dy, _)) in enumerate(zip(X.segs, Y.segs)):
    assert dx == dy and ly >= lx, (hex(dx), hex(dy), lx, ly)
    xs, ys = bytes(X.b[px:px + lx]), bytes(Y.b[py:py + ly])
    for i in range(lx):
        if xs[i] == ys[i] or any(w <= dx + i < w + 4 for w in swaps):
            continue
        if k == 1 and sett and hdr <= dx + i < SL.RESERVE and xs[i] == 0:   # Look A's parts in the build's zeros
            filled += 1
        else:
            other.append(hex(dx + i))
    grow.append([hex(dx + lx), hex(dy + ly)])
reserve = dict(at=hex(sett), zeros=not any(X.rd(hdr, sett - hdr)), filled=filled) if sett else None
print("LOOK " + json.dumps(dict(dm_cfg=hex(dm), layout={k: hex(v) for k, v in lay.items()},
                                prebuilt=man["boot"].get(hex(dm), {}).get("layout"), header=man["parts"]["header"]["at"],
                                seg1_end=hex(X.segs[1][3] + X.segs[1][2]), grow=grow, other=other[:20], nother=len(other),
                                reserve=reserve,
                                entries_same=[i for i in range(1, n) if pa.get_entry_swapped(a, i) == pa.get_entry_swapped(b, i)],
                                n=n, regall=[X.rd(U.REGALL, 8).hex(), Y.rd(U.REGALL, 8).hex()],
                                swapped=[hex(w) for w in swaps if X.rd(w, 4) != Y.rd(w, 4)])))
"""


_STOREDOC = r"""
import json, os, re, sys
sys.path.insert(0, sys.argv[1])
from upstream import TOOLS
sys.path.insert(0, TOOLS)
import patch_amp as pa, stage_main as sm, arm_guards as AG, ir_title as IT, ir_filter as IFL, dsp_meter as DM
import focus_emmc as FE, clk_stop as CK, screen_mirror as SM, nam_store as NS, fullnam_route as R
im = sm.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(sys.argv[2])[0], 0))
j, live = (json.load(open(p)) for p in sys.argv[3:5])
form = sys.argv[5]                                      # "lite": the release's table (LITE PLACEMENTS), "full_only": the fallback's
assert form in ("lite", "full_only")
LT = form == "lite"
mark = "LITE PLACEMENTS" if LT else "STORE PLACEMENTS"
assert bool(j["FN6C"]["ARM"].get("lite")) == LT, f"the image is not the {form} form"
h = lambda v: int(v, 16) if isinstance(v, str) else v
r4 = lambda n: (n + 3) & ~3
A, RT, LK, ARM = j["FN6A_ARM"], j["ROUTE"], j["LOCK"], j["FN6C"]["ARM"]
lo, hi = (h(x) for x in j["FN6C"]["TABLES"]["hole"])
pl, sz = ARM["place"], ARM["sizes"]
look = json.load(open(os.path.join(sys.argv[1], "m4", "look_a.json")))
lp = {k: h(v["at"]) for k, v in look["parts"].items()}
fb = h(live["ir_cls"]) - IFL.load(LT)[1]["if_cls"]
tlen = len(IT.build(hi, [] if LT else [A["IDS"]["lite"]])[0])
meter, mlen = h(live["meter"]), len(DM.load()[0])
mirror = h(live["mirror"])
ck = FE.VA + r4(len(FE.load()))
s0 = im.segs[0][3] + im.segs[0][2]
want = {"guard hook": (AG.CAVE, lo), "FN guard": (h(A["GUARD"]), h(A["GUARD"]) + r4(A["GUARD_BYTES"])),
        "FN PRE": (h(A["PRE"]), RT["route"]), "FN route block": (RT["route"], RT["end"]), "engine lock": (LK["base"], LK["end"]),
        "0x13 command module": (pl["cmd"], pl["cmd"] + sz["cmd"]), "store core": (pl["emmc"], pl["emmc"] + sz["emmc"]),
        "AFB": (pl["afb"], pl["afb"] + sz["afb"]), "boot stub": (pl["stub"], pl["stub"] + sz["stub"]),
        "FN6c 0x4f table": (pl["table"], ARM["end"]), "free (tables' hole)": (ARM["end"], h(live["settings"])),
        "settings module": (h(live["settings"]), ARM["info_module"]),
        "editor info module": (ARM["info_module"], ARM["info_module"] + ARM["info_size"]),
        "IR filter": (fb, fb + len(IFL.load(LT)[0])), "IR title": (hi, hi + tlen), "zeros (meter pad)": (hi + tlen, meter),
        "DSP meter": (meter, meter + mlen), "free (seg0 cave)": (s0, sm.CAVE_END),
        "Focus View reader": (FE.VA, FE.VA + len(FE.load())), "clock-stop wrappers": (ck, ck + len(CK.build(ck)[0])),
        "screen mirror": (mirror, mirror + len(SM.load()[0])), "free (before Look A)": (mirror + len(SM.load()[0]), lp["header"]),
        "Look A header": (lp["header"], h(look["reset"]["at"])), "Look A reset copy": (h(look["reset"]["at"]), h(look["reset"]["end"])),
        "Look A panel": (lp["panel"], lp["panel"] + os.path.getsize(os.path.join(sys.argv[1], "m4", look["parts"]["panel"]["file"]))),
        "model tables (Entry 2 copy)": (h(j["FN6C"]["TABLES"]["home"]), h(j["FN6C"]["TABLES"]["home"]) + hi - lo),
        "free (after Look A)": (lp["panel"] + os.path.getsize(os.path.join(sys.argv[1], "m4", look["parts"]["panel"]["file"])),
                                sm.RESERVE),
        "free (reserve)": (sm.RESERVE, FE.END),
        "FN SDRAM block": (NS.SB, NS.SB + NS.FN_SPAN)}
if "title" in pl:                                       # the store title module right after the 0x4f table's slot
    want["FN6c 0x4f table"] = (pl["table"], pl["table"] + ARM["table_slot"])
    want["store title module"] = (pl["title"], pl["title"] + sz["title"])
doc = open(os.path.join(sys.argv[1], "..", "docs", "FIRMWARE_MAP.md"), encoding="utf-8").read()
body = doc.split(f"<!-- {mark} -->", 1)[1].split(f"<!-- END {mark} -->", 1)[0] if f"<!-- {mark} -->" in doc else ""
rows = {m.group(1): (int(m.group(2), 16), int(m.group(3), 16), int(m.group(4).replace(",", "")))
        for m in re.finditer(r"^\| ([^|]+?) \| `(0x[0-9a-f]+)\.\.(0x[0-9a-f]+)` \| ([0-9,]+) \|$", body, re.M)}
print("STOREDOC " + json.dumps(dict(want={k: [hex(a), hex(b)] for k, (a, b) in want.items()},
                                  rows={k: [hex(a), hex(b), n] for k, (a, b, n) in rows.items()},
                                  lines=len([x for x in body.splitlines() if x.startswith("| ")]) - 1)))
"""


def look_a(stage, tag):
    """stage_look.py (Look A, the prebuilt parts: LOOK_COMPILE unset) on the build's .hxf -> (its path, the _LOOK
    facts, the l6ia_verify text of its unpacked image)."""
    tmp = os.path.dirname(stage)
    base, out = os.path.join(tmp, "fn6c.hxf"), os.path.join(tmp, f"{tag}_look.hxf")
    env = {k: v for k, v in base_env().items() if not k.startswith("LOOK_") and k != "HX_LIVE_JSON"}
    if not os.path.isfile(out):
        r = subprocess.run([PY, os.path.join(HERE, "stage_look.py"), base, out, "--donor", build_res()[0][0]], env=env,
                           cwd=HERE, capture_output=True, text=True, timeout=1800)
        assert r.returncode == 0, f"stage_look refused the {tag} build (rc {r.returncode}):\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}"
    r = run_child(_LOOK, env, base, out, base + ".live.json", timeout=900)
    assert r.returncode == 0 and "LOOK " in r.stdout, f"{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
    d = json.loads(r.stdout.split("LOOK ", 1)[1])
    tools = os.path.normpath(os.path.join(HERE, "..", "..", "tools"))
    l6 = out + ".l6ia"
    r = subprocess.run([PY, os.path.join(tools, "hxf.py"), "unpack", out, l6], env=env, cwd=HERE, capture_output=True,
                       text=True, timeout=900)
    assert r.returncode == 0, r.stderr[-2000:]
    v = subprocess.run([PY, os.path.join(tools, "l6ia_verify.py"), l6], env=env, cwd=HERE, capture_output=True, text=True,
                       timeout=900)
    assert v.returncode == 0 and "ALL OK" in v.stdout, f"l6ia_verify on the {tag} image with Look A:\n{v.stdout[-2000:]}"
    return out, d, v.stdout


# A child: argv <floor> <s4> <that build's .fn6c.json> ...; prints "STORETABLES <json>": each build's decoded FN6c 0x4f table
# (without "mf") from Entry 0 as the image holds it, at the table's place from the build json, ui_len bytes long.
_STORETABLES = r"""
import json, struct, sys
sys.path.insert(0, sys.argv[1])
from upstream import TOOLS
sys.path.insert(0, TOOLS)
import msgpack
import patch_amp as pa, stage_main as sm, nam_store as NS, unbound_info as U
out = []
for s4, js in zip(sys.argv[2::2], sys.argv[3::2]):
    arm = json.load(open(js))["FN6C"]["ARM"]
    im = sm.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(s4)[0], 0))
    n = im.u32(arm["info_module"] + U.load(fn6c=True)[1]["ui_len"])
    out.append({k: v for k, v in msgpack.unpackb(im.rd(arm["place"]["table"], n) + bytes(4096)).items() if k != "mf"})
print("STORETABLES " + json.dumps(out))
"""


def check_look(d, tag):
    """Look A on a Full-only build, as stage_look added it: the meter at the prebuilt place (dm_cfg 0x1001FB34), the build's
    layout found once per pattern and equal to look_a.json's for that dm_cfg, segment 1 ends at or below its header (or,
    with the settings module in the reserve above Look A's place, stage_main.RESERVE: the build's segment 1 holds zeros
    from the header to the module, and Look A writes its parts into those zeros, segment 1 keeping its length);
    Entry 0 only grows (every segment at its address, its bytes a prefix of the new one) but at the five words stage_look
    swaps (the reset call, the system delay, the three audio-core sites) and those zeros, the info trampoline untouched
    (ldr.w pc, [pc, #-0]: 5ff800f0); every other entry identical."""
    assert d["dm_cfg"] == "0x1001fb34" and d["layout"] == d["prebuilt"], (tag, d["layout"], d["prebuilt"])
    if d["reserve"]:
        r = d["reserve"]
        assert r["at"] == hex(RESERVE) and r["zeros"] and r["filled"] > 0, (tag, r)
        assert d["grow"][1][0] == d["grow"][1][1] == d["seg1_end"], (tag, d["grow"])
    else:
        assert int(d["seg1_end"], 16) <= int(d["header"], 16), (tag, d["seg1_end"])
    assert d["nother"] == 0 and len(d["swapped"]) == 5, (tag, d["other"], d["swapped"])
    assert d["regall"][0] == d["regall"][1] and d["regall"][0].startswith("5ff800f0"), (tag, d["regall"])
    assert d["entries_same"] == list(range(1, d["n"])), (tag, d["entries_same"])


def store_tables(pairs):
    """The decoded FN6c 0x4f tables (without "mf") of the Full-only builds given as (s4, build json) pairs flattened -> [dict]."""
    r = run_child(_STORETABLES, base_env(), *pairs, timeout=600)
    assert r.returncode == 0 and "STORETABLES " in r.stdout, f"{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
    return json.loads(r.stdout.split("STORETABLES ", 1)[1])


def test_store_look_a():
    """The Full-only mix (build_floor2.STORE_MIX) with Look A, the Full-only fallback release (FULL_ONLY_EXTRA: NAM_FN_FULL_ONLY, NAM_FN_OVERLAY
    unset): full_only_look_a with the Full-only's pins (FULL_ONLY_RELEASE_S4_MD5, FULL_ONLY_RELEASE_MD5), FIRMWARE_MAP.md's Full-only placement table, and
    the Full-only twin (the same selector)."""
    full_only_look_a(FULL_ONLY_EXTRA, FULL_ONLY_RELEASE_S4_MD5, FULL_ONLY_RELEASE_MD5, "Full-only release (fallback)")


def test_lite_release_look_a():
    """The same for the release the profile builds (the Lite store in it: NAM_STORE_LITE, NAM_LITE_POOL):
    full_only_look_a with LITE_RELEASE_S4_MD5 / LITE_RELEASE_MD5; the lite twin's segments are the lite release's and the two
    0x4f tables pass profile_table_problems, both with the store's kinds [1, 2, 3]."""
    full_only_look_a((), LITE_RELEASE_S4_MD5, LITE_RELEASE_MD5, "lite release")


def full_only_look_a(extra, s4_md5, hxf_md5, tag):
    """The Full-only mix (build_floor2.STORE_MIX) + extra with Look A, the release (NAM_FN_OVERLAY unset): s4 == s4_md5,
    stage_look.py accepts it with its prebuilt parts (check_look), l6ia_verify passes on the final image, whose md5 is
    hxf_md5. The Full-only fallback (extra FULL_ONLY_EXTRA): FIRMWARE_MAP.md's Full-only placement table is the build's. With
    NAM_FN_OVERLAY set the debug twin too, with the same extra (the overlay, the blank table: NAM_FULL_A2 unset; the
    installed form): Look A accepted the same way, l6ia_verify passes, and its Entry 0 has the release's placement
    (every segment at the same address and of the same length; the overlay's md5 pins are the overlay's own); the two
    builds' decoded 0x4f tables pass profile_table_problems (the release's alone: no store_debug in its feat)."""
    res, why = build_res()
    if res is None:
        print(f"SKIP {tag} with Look A: {why}")
        return
    full_only = tuple(extra) == FULL_ONLY_EXTRA
    mix = LOOK_A_MIX + tuple(extra)
    stage, rc, _log, _audit = fn6c_build(None, mix)
    assert rc == 0 and md5(os.path.join(stage, "floor2_s4.l6ia")) == s4_md5, \
        (rc, md5(os.path.join(stage, "floor2_s4.l6ia")), s4_md5)
    out, d, _v = look_a(stage, "release")
    check_look(d, "release")
    assert md5(out) == hxf_md5, (md5(out), hxf_md5)
    tmp = os.path.dirname(stage)
    sj = lambda st: (os.path.join(st, "floor2_s4.l6ia"), os.path.join(os.path.dirname(st), "fn6c.hxf.fn6c.json"))  # noqa: E731
    ov = os.environ.get(OVERLAY_ENV)
    # FIRMWARE_MAP.md's placement table of this form (LITE PLACEMENTS for the release, STORE PLACEMENTS for the fallback)
    r = run_child(_STOREDOC, base_env(), os.path.join(stage, "floor2_s4.l6ia"), os.path.join(tmp, "fn6c.hxf.fn6c.json"),
                  os.path.join(tmp, "fn6c.hxf.live.json"), "full_only" if full_only else "lite", timeout=600)
    assert r.returncode == 0 and "STOREDOC " in r.stdout, f"{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
    t = json.loads(r.stdout.split("STOREDOC ", 1)[1])
    assert t["lines"] == len(t["rows"]) and set(t["rows"]) == set(t["want"]), \
        (sorted(t["rows"]), sorted(t["want"]), {k: [a, b, int(b, 16) - int(a, 16)] for k, (a, b) in t["want"].items()})
    bad = {k: (t["rows"][k], v) for k, v in t["want"].items()
           if t["rows"][k][:2] != v or t["rows"][k][2] != int(v[1], 16) - int(v[0], 16)}
    assert not bad, f"FIRMWARE_MAP.md's {'Full-only' if full_only else 'lite'} placement table differs from the build: {bad}"
    if not full_only:
        rt = store_tables(sj(stage))[0]
        assert rt.get("feat") and "store_debug" not in rt["feat"] and rt["store"].get("kinds") == [1, 2, 3], rt
        print(f"    {tag}: s4 {s4_md5}; with Look A {md5(out)} (dm_cfg {d['dm_cfg']}, segments {d['grow']}), l6ia_verify ALL OK")
        if not ov:
            print(f"SKIP {tag} with Look A (debug twin half): {OVERLAY_ENV} (the local overlay) is not set")
            return
        full_only_look_a_twin(ov, mix, stage, sj, lite=True)
        return
    print(f"    {tag}: s4 {s4_md5}; with Look A {md5(out)} (dm_cfg {d['dm_cfg']}, segments "
          f"{d['grow']}), l6ia_verify ALL OK")
    if not ov:
        rt = store_tables(sj(stage))[0]
        assert rt.get("feat") and "store_debug" not in rt["feat"] and "kinds" not in rt["store"], rt
        print(f"SKIP {tag} with Look A (debug twin half): {OVERLAY_ENV} (the local overlay) is not set")
        return
    full_only_look_a_twin(ov, mix, stage, sj, lite=False)


def full_only_look_a_twin(ov, mix, stage, sj, lite):
    """full_only_look_a's debug twin half: the twin of the same mix (the same selector), its 0x4f table against the release's
    (lite: both with the store's kinds), Look A on it, and its segments the release's."""
    tstage, rc, _log, _audit = fn6c_build(ov, mix, a2=False)
    assert rc == 0, rc
    rt, tt = store_tables(sj(stage) + sj(tstage))
    bad = profile_table_problems(rt, tt)
    assert not bad, (bad, rt, tt)
    assert [(t.get("store") or {}).get("kinds") for t in (rt, tt)] == [[1, 2, 3] if lite else None] * 2, (rt, tt)
    tout, td, _v = look_a(tstage, "twin")
    check_look(td, "twin")
    code = ("import sys; sys.path.insert(0, sys.argv[1]); from upstream import TOOLS; sys.path.insert(0, TOOLS); "
            "import patch_amp as pa, stage_main as sm; print([[s[3], s[2]] for s in "
            "sm.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(sys.argv[2])[0], 0)).segs])")
    segs = [run_child(code, base_env(), os.path.join(x, "floor2_s4.l6ia"), timeout=300).stdout for x in (stage, tstage)]
    assert segs[0] == segs[1] and segs[0], f"the twin's segments are not the release's: {segs}"
    print(f"    Full-only debug twin (blank table): s4 {md5(os.path.join(tstage, 'floor2_s4.l6ia'))}; with Look A {md5(tout)}; "
          f"l6ia_verify ALL OK; the release's segments {segs[0].strip()}")


# ------------------------------------------------------------------ the settings framework beside NAM Full
_ADDRS = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
from upstream import TOOLS
sys.path.insert(0, TOOLS)
import build_floor2 as B, fn6c_checks as CK
for k in [k for k in os.environ if k.startswith("NAM_")]:
    del os.environ[k]
os.environ.update(CK.build_env(B.FN6C_SWITCHES))        # (the build's: the FN switches, NAM_TABLES_SDRAM)
os.environ.update(json.loads(sys.argv[4]))              # (the mix)
import csv
import patch_amp as pa, stage_main as sm
data = pa.load_l6ia_from_any(sys.argv[2])[0]
live = json.load(open(sys.argv[3]))
db = pa.parse_entry3_full(pa.get_entry_swapped(data, sm.E_DB))
src_ni = pa.find_model(db, "HD2_AmpLine6Clarity")["words"][2]
nam = pa.find_model(db, sm.NAME)
extras = [(pa.find_model(db, x[0])["words"][2], *x[1:]) for x in sm.EXTRAS]
names = {pa.find_model(db, r["internal"])["words"][2]: r["real_name"]
         for r in csv.DictReader(open(os.environ["NAM_NAMES"], encoding="utf-8"))} if os.environ.get("NAM_NAMES") else None
e0 = pa.get_entry_swapped(data, sm.E_COPY)              # (Entry 1: the stock copy stage_main builds from)
new0, _pid, _log, addrs = sm.build_e0(e0, src_ni, nam["words"][2], len(nam["params"]), None, names, extras)
sm.verify(new0, src_ni, nam["words"][2], addrs, None, extras)
im, built = sm.Image(new0), sm.Image(pa.get_entry_swapped(data, sm.E_MAIN))
sbase, scode, ssyms, decl, placement = addrs.sett
d1, l1 = im.segs[1][3], im.segs[1][2]
mirror = addrs.mirror[0] + len(addrs.mirror[1])          # (segment 1's modules below Look A: the screen mirror last)
lo, hi = addrs.hole[:2]
used = addrs.fx.hole.used()
at, nonzero = lo, 0
for _n, a, b in used + [(None, hi, hi)]:
    nonzero += sum(1 for x in im.rd(at, max(0, min(a, hi) - at)) if x)
    at = max(at, b)
import settings as S, fullnam_route as FR, fullnam_lock as FL, fullnam_guard as G, arm_guards as AG
import stage_full as SF, unbound_info as U, look_layout as LL
ARM = json.load(open(sys.argv[5]))["FN6C"]["ARM"] if len(sys.argv) > 5 else None
fhole = FR.image_fn_hole(built)                         # (the allocator replayed from the final image)
hooks = {S.LIMITS: "fs_limits", S.RESET: "fs_keep", S.TEXT: "fs_text", S.SAVED: "fs_saved", **S.TAB_HOOKS}
fn_sites = [(AG.TRAMP, 8), (G.PATCH_SITE, 8), (FR.SITE, 8), (SF.BOOT_SITE, 8)] + \
    [(va, len(FL.patch_bytes(0x1001))) for va, _, _ in FL.SITES] + [(U.REGALL, 8)]
sranges = [(va, len(b)) for va, b in S.patches(sbase, ssyms, decl, placement).items()]
words = [0x1001FB34, 0x1001FEDC, LL.PROBE_OLD]          # (dm_cfg and the meter's other word; fe_pre's PROBE0)
import struct
print("ADDRS " + json.dumps(dict(
    kind=type(addrs).__name__, fields=list(type(addrs)._fields),
    sett=[hex(sbase), len(scode)], fs_next=im.u32(sbase + ssyms["fs_next"]),
    same=im.rd(sbase, len(scode)) == scode, final_same=built.rd(sbase, len(scode)) == scode,
    tramps={hex(va): [built.rd(va, 4).hex(), hex(built.u32(va + 4)), hex((sbase + ssyms[sym]) | 1)]
            for va, sym in hooks.items()},
    lits={hex(va): [hex(built.u32(va)), hex(sbase + ssyms[sym])] for va, (sym, _) in S.TAB_LITERALS.items()},
    replay=dict(at=hex(fhole.at("settings")) if "settings" in dict((n, a) for n, a, _ in fhole.used()) else None,
                used=[[n, hex(a), hex(b)] for n, a, b in fhole.used()], free=fhole.free(),
                room=FR.settings_room(built, FR.image_hole_end(built)), info=hex(fhole.at("info")),
                filter=hex(fhole.at("filter")), top=hex(fhole.top())),
    arm_end=hex(ARM["end"]) if ARM else None, arm_left=ARM["left"] if ARM else None,
    fn_sites=[[hex(a), n] for a, n in fn_sites], sranges=[[hex(a), n] for a, n in sranges],
    overlap=[[hex(a), hex(b)] for a, n in fn_sites for b, m in sranges if a < b + m and b < a + n],
    look_hits=[p.hex() for p in (LL.FILL_OLD, LL.WIPE_OLD, LL.PICTURE_OLD) if p in scode] +
              [hex(w) for w in words if struct.pack("<I", w) in scode],
    live={k: live.get(k) for k in ("settings", "fs_tab")}, own_live=sm.live_addresses(addrs),
    reserve=hex(sm.RESERVE), look_a=hex(sm.LOOK_A), seg1=[hex(d1), hex(d1 + l1)], mirror_end=hex(mirror),
    gap_zero=not any(im.rd(mirror, sbase - mirror)) if sbase > mirror else None, seg1_built=[hex(built.segs[1][3]), hex(built.segs[1][3] + built.segs[1][2])],
    seg1_same=im.rd(d1, l1) == built.rd(d1, l1),
    hole=[hex(lo), hex(hi)], used=[[n, hex(a), hex(b)] for n, a, b in used], hole_nonzero=nonzero,
    in_hole=lo <= sbase < hi)))
"""
ADDRS_FILES = ("stage_main.py", "stage_full.py", os.path.join("..", "scripts", "firmware_map.py"))
RESERVE = 0x10091000                                       # stage_main.RESERVE: the top 4 KB Look A leaves free


def addrs_facts():
    """The _ADDRS child on the Full-only release (LOOK_A_MIX): stage_main.build_e0 run again in the build's environment on the
    built image's Entries 1 and 4 (as stage_main.main), its Addrs read by name; cached."""
    if "addrs" not in _CACHE:
        stage, rc, _log, _audit = fn6c_build(None, LOOK_A_MIX)
        assert rc == 0, rc
        tmp = os.path.dirname(stage)
        r = run_child(_ADDRS, base_env(), os.path.join(stage, "floor2_s4.l6ia"), os.path.join(tmp, "fn6c.hxf.live.json"),
                      json.dumps(dict(a.split("=", 1) for a in LOOK_A_MIX)), os.path.join(tmp, "fn6c.hxf.fn6c.json"),
                      timeout=900)
        assert r.returncode == 0 and "ADDRS " in r.stdout, f"{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
        _CACHE["addrs"] = json.loads(r.stdout.split("ADDRS ", 1)[1])
    return _CACHE["addrs"]


def test_addrs_by_name():
    """stage_main.build_e0's places are an Addrs namedtuple, read by name: no reader in stage_main.py, stage_full.py or
    scripts/firmware_map.py indexes `addrs` by position or unpacks it as a tuple. On the Full-only release (LOOK_A_MIX, the
    meter declares settings) live.json's "settings" is Addrs.sett's base and "fs_tab" its table, as live_addresses gives
    them, and the module's value text goes on to the stock code (fs_next 0). (sh / st: the store's hole and placement
    without NAM Full, stage_store; None here.)"""
    pos = re.compile(r"addrs\[|^\s*\w+(\s*,\s*\w+)+\s*=\s*addrs\s*(#.*)?$")
    hits = [f"{f}:{i}: {x.strip()}" for f in ADDRS_FILES
            for i, x in enumerate(open(os.path.join(HERE, f), encoding="utf-8").read().splitlines(), 1) if pos.search(x)]
    assert not hits, f"positional reads of build_e0's addrs: {hits}"
    res, why = build_res()
    if res is None:
        print(f"SKIP test_addrs_by_name (the build half): {why}")
        return
    d = addrs_facts()
    assert d["kind"] == "Addrs" and d["fields"][:12] == ["a1", "a2", "la", "ca", "cb", "tcode", "mirror", "meter", "fe",
                                                         "ck", "ui", "filt"] and d["fields"][12:] == ["hole", "fx", "sett", "sh", "st", "blk"], d
    assert d["live"]["settings"] == d["sett"][0] == d["own_live"]["settings"], d
    assert d["live"]["fs_tab"] == d["own_live"]["fs_tab"] and d["fs_next"] == 0, d
    print(f"    Addrs {d['fields']}; live.json settings {d['live']['settings']}, fs_tab {d['live']['fs_tab']}")


def test_settings_in_hole():
    """The Full-only release (LOOK_A_MIX): NAM Full's settings module (the DSP meter declares settings) is in the tables' hole,
    in the allocator's room reserved from the top right below the editor info module's (stage_full.settings_place,
    fn_hole's "settings"; its size the module's built size), not in the cave, not after segment 1, not in the reserve
    (stage_main.RESERVE): segment 1 ends with the screen mirror (SEG1_END["Look A"], below Look A's header, as without
    settings), and nothing of segment 1 reaches the reserve. The module's bytes are settings.build's at that base, in
    stage_main's Entry 0 and in the final image (the lock and FN6c's ARM step keep them); its 13 trampolines' literal
    words (the four value hooks and the Unbound category's nine) are base + the symbols' offsets, and so are the five
    re-pointed literals (settings.TAB_LITERALS: page counts, titles, icons) in the final image; the allocator replayed
    from the final image (fullnam_route.image_fn_hole, the room from the LIMITS trampoline) gives the same room; FN's
    tail (the FN6c json's end) stays below it, the free bytes between them the json's "left";
    the hole holds zeros but in Addrs.fx.hole.used() (guard, PRE, route, settings, info, filter); build_e0 run again
    gives the built segment 1. Look A accepts the image (check_look)."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_settings_in_hole: {why}")
        return
    d = addrs_facts()
    base, size = int(d["sett"][0], 16), d["sett"][1]
    rp = d["replay"]
    lo, hi = (int(x, 16) for x in d["hole"])
    assert d["in_hole"] and lo <= base and base + size <= int(rp["info"], 16) < int(rp["filter"], 16) <= hi, d
    assert rp["at"] == d["sett"][0] and rp["room"] == int(rp["info"], 16) - base and rp["room"] - size < 4, rp
    assert [u[0] for u in d["used"]] == ["guard", "pre", "route", "settings", "info", "filter"], d["used"]
    assert dict((n, a) for n, a, _ in d["used"])["settings"] == d["sett"][0], d["used"]
    assert d["same"] and d["final_same"] and d["hole_nonzero"] == 0, d
    assert d["seg1_same"] and d["seg1"] == d["seg1_built"], d
    assert d["seg1"][1] == d["mirror_end"] == hex(SEG1_END["Look A"]) and SEG1_END["Look A"] <= int(d["look_a"], 16), d
    assert int(d["seg1"][1], 16) <= RESERVE == int(d["reserve"], 16), d
    bad = {va: t for va, t in d["tramps"].items() if t[0] != "5ff800f0" or t[1] != t[2]}
    assert len(d["tramps"]) == 13 and not bad, bad
    bad = {va: t for va, t in d["lits"].items() if t[0] != t[1]}       # settings.TAB_LITERALS: the page count / title /
    assert len(d["lits"]) == 5 and not bad, (d["lits"], bad)           # icon literals = base + their symbols' offsets
    arm_end = int(d["arm_end"], 16)
    assert arm_end <= base and rp["top"] == d["sett"][0], (d["arm_end"], rp)      # (the replay's top: the module)
    assert d["arm_left"] == base - arm_end, (d["arm_left"], d["arm_end"], d["sett"])
    assert d["live"]["settings"] == d["sett"][0] and d["live"]["fs_tab"] == d["own_live"]["fs_tab"], d["live"]
    stage, _rc, _log, _audit = fn6c_build(None, LOOK_A_MIX)
    _out, look, _v = look_a(stage, "release")
    check_look(look, "release")
    print(f"    settings module {d['sett'][0]} ({size} B) in the tables' hole below the info module {rp['info']}; FN's "
          f"tail ends {d['arm_end']}, {d['arm_left']} B free between; segment 1 {d['seg1'][0]}..{d['seg1'][1]}; the "
          f"hole's rooms {d['used']}; Look A accepted")


def test_hook_sites_disjoint():
    """On the Full-only release: FN's 10 hook sites (the budget check 0x28135070, the allocator call, the notice fan-out, the
    lock's six sites, the boot site) and the editor info trampoline 0x280ee594 against every range settings.patches
    writes: no byte in common. The settings module's bytes hold none of the patterns Look A's boot code finds once
    (look_layout: FILL_OLD, WIPE_OLD, PICTURE_OLD, PROBE_OLD) nor the meter's words 0x1001FB34 / 0x1001FEDC: in seg0
    now, it would be a second match."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_hook_sites_disjoint: {why}")
        return
    d = addrs_facts()
    assert len(d["fn_sites"]) == 11 and d["sranges"] and d["overlap"] == [], (d["fn_sites"], d["overlap"])
    assert d["look_hits"] == [], d["look_hits"]
    print(f"    {len(d['fn_sites'])} FN / info hook sites, {len(d['sranges'])} settings patch ranges: disjoint; the module "
          f"holds none of Look A's patterns")


def test_store_look_a_fits():
    """stage_look.py accepts the Full-only release with the settings module in the tables' hole (check_look: the meter at
    0x1001F484, dm_cfg 0x1001FB34, the five look_layout patterns found once, segment 1 ending at or below Look A's
    header, Look A's parts appended, nothing else changed); with NAM_FN_OVERLAY set the debug twin too. Segment 1 of
    both builds ends below the header (no reserve: d["reserve"] is None)."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_store_look_a_fits: {why}")
        return
    stage, rc, _log, _audit = fn6c_build(None, LOOK_A_MIX)
    assert rc == 0, rc
    builds = [("release", stage)]
    ov = os.environ.get(OVERLAY_ENV)
    if ov:
        tstage, rc, _log, _audit = fn6c_build(ov, LOOK_A_MIX, a2=False)
        assert rc == 0, rc
        builds.append(("twin", tstage))
    for tag, st in builds:
        _out, look, _v = look_a(st, tag)
        check_look(look, tag)
        assert look["reserve"] is None and int(look["seg1_end"], 16) == SEG1_END["Look A"], (tag, look["seg1_end"])
        print(f"    {tag}: Look A accepted, segment 1 ends {look['seg1_end']} "
              f"({int(look['header'], 16) - int(look['seg1_end'], 16)} B below its header)")
    if not ov:
        print(f"SKIP test_store_look_a_fits (debug twin half): {OVERLAY_ENV} (the local overlay) is not set")


NON_FULL_MIXES = ("MC", "MLC")                             # the meter's settings without NAM Full: in the store's hole


def non_full_run():
    """build_floor2.py --mix MC,MLC in a temporary folder (removed after: the firmware images are not kept) -> the
    CompletedProcess; run once (the prebuild's, or the test's own)."""
    key = ("nonfull",)
    if key not in _CACHE:
        _raise_prebuilt(key)
        if _PRE["ran"]:
            print("    NOTE: the non-Full mixes were not in the prebuild's plan: built here")
        _CACHE[key] = _non_full_run()
    return _CACHE[key]


def _non_full_run():
    tmp = tempfile.mkdtemp(prefix="fn_mixes_")
    try:
        return subprocess.run([PY, os.path.join(HERE, "build_floor2.py"), os.environ["HX_FLOOR_HXF"], "--mix",
                               ",".join(NON_FULL_MIXES), "-o", tmp], env=base_env(), cwd=HERE, capture_output=True,
                              text=True, timeout=5400)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)                # (the firmware images: not kept)


def test_non_full_mix_unchanged():
    """The web builder's store mixes without F (C) place the store and the settings module in the tables' hole
    (stage_store), as NAM Full's do. build_floor2.py --mix MC,MLC gives the worker's REFERENCE for both, and the store
    mix with no other option's (C) REFERENCE is the Lite build (MAIN_LITE_MD5; test_two_builds_one_process builds it)."""
    if not os.environ.get("HX_FLOOR_HXF"):
        print("SKIP test_non_full_mix_unchanged: HX_FLOOR_HXF (the stock .hxf) is not set")
        return
    src = open(os.path.join(WORKTREE, "floor-web", "floor-worker.js"), encoding="utf-8").read()
    ref = dict(re.findall(r'"([SPMNLCFIV]*)": "([0-9a-f]{32})"', src.split("var REFERENCE = {")[1].split("};")[0]))
    assert ref["C"] == MAIN_LITE_MD5, (ref["C"], MAIN_LITE_MD5)
    r = non_full_run()
    assert r.returncode == 0, f"{r.stdout[-2000:]}\n{r.stderr[-2000:]}"
    got = dict(re.findall(r'^  "([SPMNLCFIV]*)": "([0-9a-f]{32})"', r.stdout, re.M))
    assert set(got) == set(NON_FULL_MIXES) and all(got[m] == ref[m] for m in NON_FULL_MIXES), (got, ref)
    print(f"    {', '.join(f'{m} {got[m]}' for m in NON_FULL_MIXES)}: the worker's REFERENCE")


def test_hole_take_never_overlaps_reserves():
    """fn_hole.Hole: a module taken from the bottom never overlaps the rooms reserved from the top (the settings, info
    and filter rooms of fullnam_route.fn_hole), and a reserve never reaches below what is taken; either refusal names
    the free bytes between them. A take of exactly free() bytes fits: it ends where the reserved rooms start (the two
    meet, nothing overlaps); 4 bytes more are refused. (The Full-only build's own gap: test_settings_in_hole.)"""
    import fn_hole as FH
    h = FH.Hole(0x1000, 0x1100)
    h.reserve("info", 0x40)
    h.reserve("settings", 0x20)
    assert h.top() == 0x10A0 and h.free() == 0xA0
    h.take("a", 0x80)
    assert h.free() == 0x20
    for f, a in ((h.take, ("b", 0x24)), (h.reserve, ("c", 0x24))):
        try:
            f(*a)
        except AssertionError as e:
            assert "32 B free between" in str(e), str(e)
        else:
            raise AssertionError(f"{f.__name__}{a} did not refuse")
    h.take("b", 0x20)                                   # (exactly the gap: it meets the reserved room, no overlap)
    assert h.free() == 0 and h.used()[-3][0] == "b"


_DSPOPT = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
from upstream import TOOLS
sys.path.insert(0, TOOLS)
import l6ia, patch_amp as pa, stage_dsp_opt as SD, dsp_opt_port as DP
pre_p, post_p, hxf_p = sys.argv[2:5]
pre, post = open(pre_p, "rb").read(), open(post_p, "rb").read()
port = json.load(open(os.path.join(sys.argv[1], "dsp_opt_floor.json"), encoding="utf-8"))
c = SD.check(pre, post, port)
hx = pa.load_l6ia_from_any(hxf_p)[0]                    # (the packed .hxf carries the s4's entries)
n = len(l6ia.parse(post))
entry = lambda d, k: SD._payload(d, l6ia.parse(d)[k])
packed = len(l6ia.parse(hx)) == n and all(entry(hx, k) == entry(post, k) for k in range(n))
e2 = l6ia.parse(post)[2]["payload_off"]
o0 = l6ia.parse(post)[0]["payload_off"] + 0x100
parcel = DP.Ldr(entry(pre, 2)).where[port["groups"][0]["set"][0][0]]
bites = {}
for name, at in (("an Entry 0 byte", o0), ("an Entry 2 byte outside the parcels", e2 + 16),
                 ("a rewritten parcel's byte", e2 + parcel)):
    m = bytearray(post)
    m[at] ^= 0x01
    try:
        SD.check(pre, bytes(m), port)
        bites[name] = "MISSED"
    except AssertionError as e:
        bites[name] = str(e)[:100]
print("DSPOPT " + json.dumps(dict(check=c, packed=packed, bites=bites)))
"""


def dsp_opt_tie(stage, tag):
    """The build's final s4 is the s4 FN's checks read (kept: s4 + stage_dsp_opt.PREOPT) with the DSP rewrites and nothing
    else (stage_dsp_opt.check), its .hxf carries those entries, and the check bites (one stray byte in Entry 0, in Entry 2
    outside the parcels, in a rewritten parcel)."""
    tmp = os.path.dirname(stage)
    s4 = os.path.join(stage, "floor2_s4.l6ia")
    r = run_child(_DSPOPT, base_env(), s4 + ".preopt", s4, os.path.join(tmp, "fn6c.hxf"), timeout=900)
    assert r.returncode == 0 and "DSPOPT " in r.stdout, f"{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
    d = json.loads(r.stdout.split("DSPOPT ", 1)[1])
    assert d["packed"] and d["check"]["parcels"] > 0, (tag, d)
    assert all(v != "MISSED" for v in d["bites"].values()), (tag, d["bites"])
    log = open(os.path.join(tmp, "build.log"), encoding="utf-8").read()
    checked = [x.split()[-1] for x in log.splitlines() if x.startswith("build_floor2: FN6c checked s4 md5 ")]
    assert checked == [md5(s4 + ".preopt")], (tag, checked)
    return d


def test_store_dsp_opt():
    """NAM_DSP_OPT in the Full-only mix (release, and with NAM_FN_OVERLAY the blank debug twin): dsp_opt_tie (the final image is
    the checked one + exactly the rewritten parcels at the groups' values; its md5 is the one the build printed after FN's
    checks; three stray bytes are caught). Look A on top changes Entry 0 only (test_store_look_a's check_look)."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_store_dsp_opt: {why}")
        return
    stage, rc, _log, _audit = fn6c_build(None, LOOK_A_MIX)
    assert rc == 0, rc
    d = dsp_opt_tie(stage, "release")
    print(f"    Full-only release: {d['check']['parcels']} parcels rewritten ({d['check']['bytes_changed']} bytes), nothing else; "
          f"bites {sorted(d['bites'])}")
    ov = os.environ.get(OVERLAY_ENV)
    if not ov:
        print(f"SKIP test_store_dsp_opt (debug twin half): {OVERLAY_ENV} (the local overlay) is not set")
        return
    tstage, rc, _log, _audit = fn6c_build(ov, LOOK_A_MIX, a2=False)
    assert rc == 0, rc
    d = dsp_opt_tie(tstage, "twin")
    print(f"    Full-only debug twin: {d['check']['parcels']} parcels rewritten, nothing else")


_FILTER_OFF = r"""
import json, os, struct, sys
sys.path.insert(0, sys.argv[1])
from upstream import TOOLS
sys.path.insert(0, TOOLS)
import patch_amp as pa, stage_main as sm, settings as S, fullnam_route as R
im = sm.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(sys.argv[2])[0], 0))
live = json.load(open(sys.argv[3]))
LT = sys.argv[4] == "lite"                     # the image's form (NAM_STORE_LITE: the lite filter's room and the rooms below it)
hend = R.image_hole_end(im)
fp, room = R.filter_place(hend, lite=LT), R.filter_room(LT)
sett = int(live["settings"], 16)
if sett >= sm.RESERVE:          # the reserve: the module ends segment 1
    mod = im.rd(sett, im.segs[1][3] + im.segs[1][2] - sett)
else:                           # the tables' hole (NAM Full): reserved right below the info module's room
    mod = im.rd(sett, R.image_fn_hole(im, lite=LT).at("info") - sett)
def has(m):
    return struct.pack("<3i", m, m, m) in mod
print("FILTEROFF " + json.dumps(dict(filter_place=hex(fp), room=room, room_zero=not any(im.rd(fp, room)),
                                     ir_cls="ir_cls" in live, m_meter=has(S.marker([x for x in S.collect([__import__("dsp_meter")])])),
                                     size=len(mod), info=hex(R.image_fn_hole(im, lite=LT).at("info")),
                                     seg0_end=hex(im.segs[0][3] + im.segs[0][2]))))
"""


NOFILTER_MIX = tuple(x for x in LOOK_A_MIX if not x.startswith("NAM_IR_FILTER="))
# the filter's room and the info module's per profile: the lite release's filter is 24 B bigger (ir_filter's lite variant),
# its room and every place below it 24 B lower (fullnam_route.filter_room(lite))
FILTER_OFF = {"lite": (LITE_NOFILTER_S4_MD5, 752, "0x1001eff4", "0x1001ee48"),   # (six blocks: the info room is 24 B bigger)
              "full_only": (FULL_ONLY_NOFILTER_S4_MD5, 728, "0x1001f00c", "0x1001ee78")}


def test_filter_off_mix():
    """The Full-only mix without NAM_IR_FILTER (the page's MNLF, the filter option unticked), in the release (the lite one:
    its store holds Lites, no filter steps the knob: stock stepping, the store title names by kind) and in the Full-only
    fallback (FULL_ONLY_EXTRA): the filter's room is zeros, the live.json names no class table, the settings module is the
    meter's alone (no IR/NAM Filter page: the marker has no POOL bit 4, the module is 1,840 B), and the editor info
    module is where every FN mix of that profile puts it (the rooms do not depend on the switch). s4 == FILTER_OFF's
    pin. With the filter (test_store_look_a, test_lite_release_look_a) the room is the filter's."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_filter_off_mix: {why}")
        return
    assert len(NOFILTER_MIX) == len(LOOK_A_MIX) - 1
    for prof, extra in (("lite", ()), ("full_only", FULL_ONLY_EXTRA)):
        pin, room, place, info = FILTER_OFF[prof]
        stage, rc, _log, _audit = fn6c_build(None, NOFILTER_MIX + extra)
        assert rc == 0, rc
        s4 = os.path.join(stage, "floor2_s4.l6ia")
        assert md5(s4) == pin, (prof, md5(s4), pin)
        tmp = os.path.dirname(stage)
        env = dict(base_env(), NAM_DSP_METER="1")
        r = run_child(_FILTER_OFF, env, s4, os.path.join(tmp, "fn6c.hxf.live.json"), prof, timeout=600)
        assert r.returncode == 0 and "FILTEROFF " in r.stdout, f"{r.stdout[-2000:]}" + chr(10) + r.stderr[-3000:]
        d = json.loads(r.stdout.split("FILTEROFF ", 1)[1])
        assert d["room_zero"] and d["room"] == room and d["filter_place"] == place and not d["ir_cls"], (prof, d)
        assert d["info"] == info and d["size"] == 1840 and d["m_meter"], (prof, d)
        print(f"    {prof}: the Full-only mix without the filter: s4 {md5(s4)}; the filter's room {d['filter_place']}+{d['room']} is "
              f"zeros, the settings module {d['size']} B (the meter's page alone), the info module at {d['info']}")


# ------------------------------------------------------------------ the DSP rewrites (stage_dsp_opt) beside NAM Full
# A child: argv <floor> <stock s0 .l6ia> <release s4> <release + NAM_DSP_OPT=1 s4> <the release's .fn6c.json>; prints
# "DSPOPT <json>" with what test_dsp_opt_beside_fn asserts.
_DSPOPT_BESIDE = r'''
import json, os, sys
sys.path.insert(0, sys.argv[1])
from upstream import TOOLS
sys.path.insert(0, TOOLS)
import l6ia
import dsp_opt_port as D
import fn1_layout as L1
import fn6_relink as R
s0, rel, opt, jp = sys.argv[2:6]
port = json.load(open(os.path.join(sys.argv[1], "dsp_opt_floor.json"), encoding="utf-8"))
J = json.load(open(jp))


def load(p):
    d = open(p, "rb").read()
    return [d[e["payload_off"]: e["payload_off"] + e["payload_len"]] for e in l6ia.parse(d)]


Es, Ef, Eo = load(s0), load(rel), load(opt)
res = dict(n=len(Ef), same=[i for i in range(len(Ef)) if Ef[i] == Eo[i]])
Ls, Lf, Lo = D.Ldr(Es[2]), D.Ldr(Ef[2]), D.Ldr(Eo[2])
Ss, Sf, So = Ls.snapshot(), Lf.snapshot(), Lo.snapshot()
want = {p: v for g in port["groups"] for p, v in g["set"]}
d_opt = {p for p in So if Sf.get(p) != So[p]}
res["loaded_same"] = set(So) == set(Sf)
res["opt_exact"] = d_opt == {p for p, v in want.items() if Sf[p] != v} and all(So[p] == v for p, v in want.items())
res["opt_parcels"] = len(d_opt)
inside = {o + k for p in d_opt for k in (0, 1) for o in (Lf.where[p],)}
res["bytes_outside"] = [i for i in range(len(Ef[2])) if Ef[2][i] != Eo[2][i] and i not in inside][:6]
res["hash_bad"] = [g["name"] for g in port["groups"] if D.sha(Lf.span(g["first"], g["end"])) != g["stock_sha256"]]
rng = [(g["name"], g["first"], g["end"]) for g in port["groups"]]
d_fn = {p for p in Sf if Ss.get(p) != Sf[p]} | (set(Ss) - set(Sf))
res["fn_parcels"] = len(d_fn)
res["fn_in_group"] = sorted(n for n, a, b in rng if any(a <= p < b for p in d_fn))
reg = [(why, int(lo, 16), int(hi, 16)) for lo, hi, why in J["HOST_NO_WRITE"]]
for k, rr in list(J["FN6A"]["CHAINS"]["runs"].items()) + list(J["FN6B"]["GROW"].items()):
    reg += [(f"{k} {nm}", int(dst, 16), int(dst, 16) + n) for nm, dst, n, _src in rr]
reg += [("swap run " + k, a, b) for k, (a, b) in R.RUNS.items()]
for bank in (L1.B0_REGIONS, L1.B1_REGIONS, L1.B3_REGIONS):
    reg += [(f"{row[0]} DSP {dsp}", row[1] - sh, row[2] - sh) for row in bank for dsp, sh in ((1, 0), (0, 32))]
reg.append(("island span", *(int(x, 16) for x in J["FN6A"]["ISLAND"]["span"])))
reg = [r for r in reg if r[1] < 0x200000]                   # internal memory (normal words); Blob 0 is DDR2
res["regions"] = len(reg)
res["group_in_region"] = sorted({(n, why) for n, a, b in rng for why, lo, hi in reg if a // 2 < hi and lo < (b + 1) // 2})
res["jump_faults"] = [f[0] for f in D.jump_faults(port, Ef[2])]


def pm_of(p):
    for base in range(0x80000, 0x100000, 0x20000):
        q = 0x100000 + 2 * (base - 0x80000)
        if q <= p < q + 0x60000 and (p - q) % 3 == 0:
            return base + (p - q) // 3


def flow(L, p):
    v = [L.get(p + k) for k in range(3)]
    w = v[0] | v[1] << 16 | v[2] << 32
    op8, pc = w >> 40, pm_of(p)
    if pc is None or w >> 45 or op8 not in (0x06, 0x07, 0x09, 0x0C, 0x0D, 0x18):
        return None
    sx = lambda x, b: x - (1 << b) if x >> (b - 1) & 1 else x  # noqa: E731
    if op8 == 0x09:
        t = pc + sx(w >> 27 & 0x3F, 6)
    elif op8 in (0x07, 0x0C, 0x0D) or (op8 == 0x18 and w >> 39 & 1):
        t = (pc + sx(w & 0xFFFFFF, 24)) & 0xFFFFFF
    else:
        t = w & 0xFFFFFF
    return D.pm_parcel(t) if 0x80000 <= t < 0x100000 else t


fn_ins = [p for p in Lf.start48 if {p, p + 1, p + 2} & d_fn]
fn_t = [t for t in (flow(Lf, p) for p in fn_ins) if t is not None]
res["fn_flows"] = len(fn_t)
res["fn_into_group"] = sorted({n for t in fn_t for n, a, b in rng if a <= t <= b})
g_t = [(n, t) for n, a, b in rng for p in range(a, b) if p in Lo.start48 for t in (flow(Lo, p),) if t is not None]
res["group_flows"] = len(g_t)
res["group_leaves"] = [(n, hex(t)) for n, t in g_t if not any(a <= t <= b for _n, a, b in rng)][:6]
print("DSPOPT " + json.dumps(res))
'''


def test_dsp_opt_beside_fn():
    """NAM_DSP_OPT=1 with --full (the release): stage_dsp_opt applies every listed group (each group's stock hash holds
    on FN's Entry 2: the stage refuses a mismatch) and the image is the release's with exactly the listed parcels
    changed: every other entry identical, Entry 2 differs only at those parcels' bytes, the stream loads the same
    parcels. No FN change against stock lies in a group's range; no group lies in an FN region (the json's
    HOST_NO_WRITE, chain and grow runs and island span, fn6_relink's swap runs, fn1_layout's borrowed records on both
    DSPs); no FN instruction's static jump / call / loop target is in a group, and the groups' own targets stay in the
    groups; dsp_opt_port.jump_faults finds nothing on FN's Entry 2."""
    res, why = build_res()
    if res is None:
        print(f"SKIP test_dsp_opt_beside_fn: {why}")
        return
    stage, rc, _log, _audit = fn6c_build(None)
    stage_o, rc_o, _log_o, _audit_o = fn6c_build(None, DSP_OPT_MIX)
    assert rc == 0 and rc_o == 0, (rc, rc_o)
    r = run_child(_DSPOPT_BESIDE, base_env(), os.path.join(stage, "floor2_stock.l6ia"), os.path.join(stage, "floor2_s4.l6ia"),
                  os.path.join(stage_o, "floor2_s4.l6ia"),
                  os.path.join(os.path.dirname(stage), "fn6c.hxf.fn6c.json"))
    line = [x for x in r.stdout.splitlines() if x.startswith("DSPOPT ")]
    assert r.returncode == 0 and line, r.stderr[-3000:]
    d = json.loads(line[-1][7:])
    assert d["same"] == [i for i in range(d["n"]) if i != 2], d["same"]
    assert d["loaded_same"] and d["opt_exact"] and d["bytes_outside"] == [], d["bytes_outside"]
    assert d["hash_bad"] == [] and d["jump_faults"] == [], (d["hash_bad"], d["jump_faults"])
    assert d["fn_in_group"] == [] and d["group_in_region"] == [], (d["fn_in_group"], d["group_in_region"][:6])
    assert d["fn_into_group"] == [] and d["group_leaves"] == [], (d["fn_into_group"], d["group_leaves"])
    assert d["fn_flows"] > 0 and d["group_flows"] > 0 and d["regions"] > 0, d
    print(f"    --full + NAM_DSP_OPT=1: {d['opt_parcels']} parcels rewritten, {d['fn_parcels']} FN-changed parcels and "
          f"{d['regions']} FN regions apart; {d['fn_flows']} FN / {d['group_flows']} group flow targets checked")


# ------------------------------------------------------------------ the prebuild (FN_RELEASE_JOBS)
# The suite's time is its builds (a few minutes each, one core each), run one after another by the tests that read them.
# prebuild() runs the distinct builds the selected tests will ask for in a bounded pool of threads, each build being what it
# is today (its own child process and temporary folder: fn6c_build's _fn6c_run, the worker process's _worker_run, the
# non-Full mixes' _non_full_run), then the tests run one after another as before and find the results in _CACHE: their
# assertions, their order and the commands that build are unchanged. FN_RELEASE_JOBS=1 skips the prebuild (every build runs
# where its test first asks, as it always did). Default: min(8, cpu_count // 2).
# Shared state a parallel build must not touch, as found: (1) helix-floor/build's earlier images, which each build moves
# aside and back (hide_refs / restore_refs): the pool moves them once for all its builds and back after the last; (2) the
# temporary folders, NAM_STAGE_DIR, -o, the audit log and sitecustomize: all per build (mkdtemp); (3) _CACHE and the globals:
# written by this thread only, from the finished futures; the builds' environment is built from os.environ (read only) in
# the build's own copy; no cwd, sys.path or os.environ change is made in this process. The worker process
# (test_two_builds_one_process: two builds in ONE process) stays one process running its four builds in order.
# A planned build no test asks for costs time only; a build a test asks for that is not planned runs where it is asked for
# and prints a NOTE (add it to prebuild_plan).


def release_jobs():
    """The pool size: FN_RELEASE_JOBS, default min(8, cpu_count // 2); 1 = no prebuild."""
    v = os.environ.get(JOBS_ENV, "").strip()
    if not v:
        return max(1, min(8, (os.cpu_count() or 2) // 2))
    if not v.isdigit() or int(v) < 1:
        raise SystemExit(f"{JOBS_ENV} must be a whole number of at least 1, not {v!r}")
    return int(v)


def prebuild_plan(names):
    """The builds the tests `names` will ask for -> [job]: ("fn6c", overlay, extra, a2), ("worker",) or ("nonfull",), each
    once, the slowest first. Mirrors what each test asks fn6c_build / worker_builds / non_full_run for, under the same
    skip conditions (a test that prints SKIP builds nothing)."""
    res, _why = build_res()
    stock = bool(os.environ.get("HX_FLOOR_HXF"))
    ov = res[1] if res else None            # the overlay-on build's overlay (needs NAM_FULL_A2 too)
    twin = os.environ.get(OVERLAY_ENV)      # the debug twin's (blank table: no NAM_FULL_A2 needed)
    rel, look = (None, (), True), (None, LOOK_A_MIX, True)
    twin_job = (twin, LOOK_A_MIX, False)
    full_only_look, full_only_twin_job = (None, LOOK_A_MIX + FULL_ONLY_EXTRA, True), (twin, LOOK_A_MIX + FULL_ONLY_EXTRA, False)
    full_only_rel, full_only_filt = (None, FULL_ONLY_EXTRA, True), (None, FILTER_MIX + FULL_ONLY_EXTRA, True)   # (the Full-only fallback's layout tests)
    want = {
        "test_build_needs_only_stock": [rel, full_only_rel] + ([(ov, (), True)] if ov else []),
        "test_diag_does_not_change_bytes": [rel, ("worker",)],
        "test_no_subprocess_on_build_path": [("worker",)],
        "test_worker_mix_no_subprocess": [("worker",)],
        "test_two_builds_one_process": [("worker",)],
        "test_release_diff_budget": [rel] + ([(ov, (), True)] if ov and not os.environ.get("FN_STAGE_A_S4") else []),
        "test_blank_build_diff_budget": [rel] + ([(ov, (), True)] if ov and not os.environ.get("FN_STAGE_A_S4") else []),
        "test_meter_at_prebuilt": [rel, (None, METER_MIX, True)],
        "test_meter_without_fn_at_main_place": [rel],
        "test_same_mix_fn_zero": [full_only_rel],
        "test_same_mix_fn_zero_with_filter": [full_only_filt],
        "test_lite_same_mix_fn_zero": [rel],
        "test_lite_same_mix_fn_zero_with_filter": [(None, FILTER_MIX, True)],
        "test_hole_contents": [full_only_rel],
        "test_hole_contents_with_filter": [full_only_filt],
        "test_lite_hole_contents": [rel],
        "test_lite_hole_contents_with_filter": [(None, FILTER_MIX, True)],
        "test_lite_ir_filter_excludes_engine": [(None, FILTER_MIX, True)],
        "test_ir_filter_excludes_full": [full_only_filt],
        "test_seg1_below_look_a": [rel, look],
        "test_store_look_a": [full_only_look] + ([full_only_twin_job] if twin else []),
        "test_addrs_by_name": [look],
        "test_settings_in_hole": [look],
        "test_hook_sites_disjoint": [look],
        "test_store_look_a_fits": [look] + ([twin_job] if twin else []),
        "test_store_dsp_opt": [look] + ([twin_job] if twin else []),
        "test_non_full_mix_unchanged": [("nonfull",)],
        "test_dsp_opt_beside_fn": [rel, (None, DSP_OPT_MIX, True)],
        "test_ep0_release_word": [rel] + ([(ov, (), True)] if ov and not os.environ.get("FN_STAGE_A_S4") else []),
        "test_twin_poll_record": [rel] + ([(ov, (), True)] if ov and not os.environ.get("FN_STAGE_A_S4") else []),
        "test_selm_needs_release_decode": [look] + ([twin_job] if twin else []),
        "test_no_store_debug_ops_in_user_builds": [look, ("worker",)],
        "test_filter_off_mix": [(None, NOFILTER_MIX, True), (None, NOFILTER_MIX + FULL_ONLY_EXTRA, True)],
        "test_lite_release_look_a": [look] + ([twin_job] if twin else []),
    }
    jobs = []
    for n in names:
        for j in want.get(n, ()):
            j = j if j[0] in ("worker", "nonfull") else ("fn6c",) + tuple(j)
            if j[0] == "fn6c" and res is None or j[0] == "worker" and not stock:
                continue
            if j[0] == "nonfull" and not stock:
                continue
            if j not in jobs:
                jobs.append(j)
    rank = lambda j: (0 if j[0] == "worker" else 1 if j[0] == "nonfull" else 2 if j[2] == LOOK_A_MIX else 3)  # noqa: E731
    return sorted(jobs, key=rank)


def _job_key(j):
    return ("build", "worker", WORKTREE) if j[0] == "worker" else ("nonfull",) if j[0] == "nonfull" else \
        build_key(j[1], j[2], j[3])


def prebuild(names):
    """Run the planned builds in a pool of release_jobs() threads (nothing with 1); results to _CACHE / _PENDING, a failure
    to _PRE["failed"] (raised where a test asks for that build)."""
    n = release_jobs()
    jobs = prebuild_plan(names) if n > 1 else []
    jobs = [j for j in jobs if _job_key(j) not in _CACHE]
    if not jobs:
        return
    import time
    from concurrent.futures import ThreadPoolExecutor, as_completed
    hidden = hide_refs()                    # once for the pool: restored when the last build is done
    t0 = time.time()
    print(f"PREBUILD {len(jobs)} builds, {min(n, len(jobs))} at a time ({JOBS_ENV}={n})")
    try:
        with ThreadPoolExecutor(max_workers=min(n, len(jobs))) as pool:
            def run(j):
                if j[0] == "worker":
                    return _worker_run(WORKTREE)
                if j[0] == "nonfull":
                    return _non_full_run(), []
                return _fn6c_run(j[1], j[2], j[3], len(hidden))
            futs = {pool.submit(run, j): j for j in jobs}
            try:
                for f in as_completed(futs):
                    j, key = futs[f], _job_key(futs[f])
                    try:
                        _CACHE[key], _PENDING[key] = f.result()
                        state = "done"
                    except Exception as e:      # noqa: BLE001  (raised again where a test asks for it)
                        _PRE["failed"][key] = e
                        state = f"FAILED {e!r}"[:200]
                    print(f"PREBUILD {int(time.time() - t0)} s: {j[0]} {j[1:] if j[0] == 'fn6c' else ''} {state}")
            except BaseException:               # (an interrupt: no queued build starts; the running ones end before
                pool.shutdown(wait=True, cancel_futures=True)   # the earlier images are put back)
                raise
    finally:
        restore_refs()
        _PRE["ran"] = True
    print(f"PREBUILD all {len(jobs)} builds in {int(time.time() - t0)} s")


TESTS = [v for k, v in list(globals().items()) if k.startswith("test_")]


def main():
    import time
    sel = sys.argv[sys.argv.index("-k") + 1] if "-k" in sys.argv else None
    ok = bad = 0
    chosen = [t for t in TESTS if not (sel and sel not in t.__name__)]
    t_all = time.time()
    prebuild([t.__name__ for t in chosen])
    for t in chosen:
        t0 = time.time()
        try:
            t()
            print(f"PASS {t.__name__}")
            ok += 1
        except Exception as e:                       # noqa: BLE001
            import traceback
            traceback.print_exc()
            print(f"FAIL {t.__name__}: {e!r}")
            bad += 1
        print(f"TIME {t.__name__} {time.time() - t0:.1f} s")
    for k, v in _CACHE.items():                      # the builds' temporary folders (firmware images: not kept)
        if isinstance(k, tuple) and k[0] == "build":
            shutil.rmtree(os.path.dirname(v[0]), ignore_errors=True)
    print(f"TIME total {time.time() - t_all:.0f} s ({JOBS_ENV}={release_jobs()})")
    print(f"{ok} passed, {bad} failed")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
