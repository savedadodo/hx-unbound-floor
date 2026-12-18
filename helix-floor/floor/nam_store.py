"""The FN6c captures store module (A1 + A2): editor command 0x13 on the librarian service and the eMMC store core.

Two position-independent Thumb modules, assembled with zig's clang like the screen mirror and unbound_info:

  m4/nam_store_cmd.s   (NAM_STORE_CMD)   the 0x13 validator and sync handler (every op and debug op), the MessagePack
                                         replies, the arm token, store_read_capture and store_idle (the functions AFB
                                         calls), the boot init and the registration. It calls the store core through a
                                         jump table whose address the build writes into the word nc_core.
  m4/nam_store_emmc.s  (NAM_STORE_EMMC)  the store core: the raw header check (V / Z / G, emmc_read_blocks only), the
                                         lazy mount, the stale-record fix, COMMIT (+ REPLACE) with a raw read-back CRC,
                                         DELETE, READ, the capture read, and the write wrappers that check the runtime
                                         write gate (WGATE) before every call that can write the card. Its first bytes
                                         are the jump table (CE_* entries, 4 bytes each).

Without NAM_STORE_EMMC the command module's nc_core points at its own stub table (every store call: not mounted),
so BEGIN / PUT / ABORT / STAGED_CRC / SELECT_STAGED keep working on the RAM staging (B probes). Every address,
the store geometry and the SDRAM layout are constants here; nam_store.py writes them as `.equ` lines in front of
both sources (preamble()) and asserts them. Usage:

  python nam_store.py --assemble [--update-symbols]   write m4/nam_store_{cmd,emmc}.bin and check their .json (and the
                                                      NAM_STORE_LITE variant's m4/nam_store_{cmd,emmc}_lite.bin / .json)
  python nam_store.py --check                         verify all four without changing them

NAM_STORE_LITE=1 (off by default) builds the variant that also stores kind 2 (NAM Lite,
the layer byte 0 / 16 / 14 in the header's flags byte) and kind 3 (NAM Pedal) captures: 8,192-byte payloads in WAV
order in the same 1..128 number space. Both sources hold it as `.if LITE` blocks (preamble(lite)); with the switch off
the committed Full store bins are used unchanged (byte-identical: `--check`). See KINDS.

Entries for the integration (A5): see entries(). The boot hook calls nc_init (state block header, FN_READ, the rest
zeroed, rjfs_init_buffered: no card access) before anything else; the `ui_more` chain calls nc_register (REGISTER 0x13
with {nc_valid, nc_sync, 0}). store_table() is the 0x4f `store` map.
"""
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
M4 = os.path.join(HERE, "m4")
PARTS = {
    "cmd": dict(src=os.path.join(M4, "nam_store_cmd.s"), bin=os.path.join(M4, "nam_store_cmd.bin"),
                syms=os.path.join(M4, "nam_store_cmd.json"),
                prefixes=("nc_", "op_", "store_read_capture", "store_idle", "store_read_lite")),
    "emmc": dict(src=os.path.join(M4, "nam_store_emmc.s"), bin=os.path.join(M4, "nam_store_emmc.bin"),
                 syms=os.path.join(M4, "nam_store_emmc.json"), prefixes=("ce_", "w_")),
}
for _p in PARTS.values():                   # the NAM_STORE_LITE variant's committed bin and map
    _p["bin_lite"], _p["syms_lite"] = _p["bin"][:-4] + "_lite.bin", _p["syms"][:-5] + "_lite.json"

CMD = 0x13                              # free in stock; librarian service (svc 2), replies pick the service themselves

# --- the switches ------------------------------------------------------------------------------
FEAT_EMMC, FEAT_DEBUG, FEAT_AFB = 1, 2, 4
FEAT_HOST = 8                           # the Lite feed runs in the feed host (nam_afb.HOST_DOC): a build without NAM Full


def switches(env=None):
    """{cmd, emmc, debug, afb, lite} from the environment; each switch's Needs are asserted."""
    env = os.environ if env is None else env
    on = {k: env.get(v) == "1" for k, v in (("cmd", "NAM_STORE_CMD"), ("emmc", "NAM_STORE_EMMC"),
                                             ("debug", "NAM_STORE_DEBUG"), ("afb", "NAM_AFB"),
                                             ("lite", "NAM_STORE_LITE"))}
    assert not on["emmc"] or on["cmd"], "NAM_STORE_EMMC needs NAM_STORE_CMD"
    assert not on["lite"] or on["cmd"], "NAM_STORE_LITE needs NAM_STORE_CMD"
    assert not on["debug"] or on["cmd"], "NAM_STORE_DEBUG needs NAM_STORE_CMD"
    assert not (on["debug"] and env.get("NAM_RELEASE") == "1"), "NAM_STORE_DEBUG is refused in a release build"
    return on


def feed_host(env=None):
    """The build's Lite feed is the feed host's (nam_afb.HOST_DOC): the lite store without AFB, which is every store
    build without NAM Full (stage_store). The one place the `host` of features() / build() is derived from."""
    s = switches(env)
    return s["cmd"] and s["lite"] and not s["afb"]


def features(env=None, host=False):
    """nc_feat's bits. host: the build's Lite feed is the feed host's (the lite store without NAM_AFB): FEAT_HOST."""
    s = switches(env)
    assert not host or (s["lite"] and not s["afb"]), "the feed host needs NAM_STORE_LITE and no NAM_AFB"
    return (FEAT_EMMC if s["emmc"] else 0) | (FEAT_DEBUG if s["debug"] else 0) | (FEAT_AFB if s["afb"] else 0) | \
        (FEAT_HOST if host else 0)


# --- the store ----------------------------------------------
BASE_SEC = 0x3C0000                     # rJFS store base sector
SPF = 0x100                             # sectors per file
NF = 129                                # files: f 0 = descriptor, f 1..128 = user numbers 1..128 (Model N = number N)
END_SEC = BASE_SEC + NF * SPF
LO, HI = 1, 128                         # f = idx - (LO - 1)
NCAP = HI - LO + 1
COPY_BYTES = (SPF * 512 - 0x18) // 2    # one copy's bytes (rJFS: fs+0x10)
DATA0 = 0x18                            # copy 0's data starts here in the slot (after both 12-byte records)
SLOT_BYTES = SPF * 512
CACHE_LOG2 = 2                          # rjfs_init_buffered's window: 4 sectors (the store's own 2 KB cache)
assert BASE_SEC >= 0x3B7607 + 0x800, "the store must clear the referenced area below 0x3b7607"
assert END_SEC <= 0x400000, "the store must end before the picture store at 0x400000"
assert END_SEC == 0x3C8100 and NCAP == NF - 1

LAYOUT = 0x558F6EB3                     # the image's layout id (FN6b .. FN6c)
VMAP = 0x8C35131C                       # value map v1
PLEN = 48428                            # raw values v1: 12,107 words
NFLOAT = 12075                          # the float words come first
HDR_LEN = 128
FLEN = HDR_LEN + PLEN                   # one file
KIND_FULL = 1
STORE_FMT = 2                           # numbers 1..128; format 1 (FN6c's, numbers 8..71) is not ours: never mounted
# NAM_STORE_LITE: kinds 2 (NAM Lite) and 3 (NAM Pedal) share the header, fmt 2 and the number
# space. Their payload is the old IR slot's 8,192-byte data chunk in WAV order (sample 0 first); FMTKIND's flags byte is
# the layer byte (kind 2: 0 = the original 23 layers, 16, 14; kind 1 / 3: 0), mirrored from payload word 7. The Full store's
# modules (and this build without the switch) classify such a file FOREIGN.
KIND_LITE, KIND_PEDAL = 2, 3
LITE_PLEN = 8192
LITE_NW = LITE_PLEN // 4
LITE_FLEN = HDR_LEN + LITE_PLEN
KINDS = {KIND_FULL: (PLEN, FLEN, LAYOUT, VMAP),   # kind: (PLEN, FLEN, LAYOUT, VMAP)
         KIND_LITE: (LITE_PLEN, LITE_FLEN, 0, 0), KIND_PEDAL: (LITE_PLEN, LITE_FLEN, 0, 0)}
LAYERS = {KIND_FULL: (0,), KIND_LITE: (0, 16, 14), KIND_PEDAL: (0,)}   # the layer bytes each kind may carry
# The kinds 2 / 3 validator (BEGIN's kind, PUT's last piece and COMMIT; the editor's floor_capture checks): words 0..2
# the signature, word 3 the scale (a power of two 2^0..2^6), word 4 the kind's word count, kind 3: words 6 and 7 zero,
# kind 2: word 7 mirrors the layer byte (layer 0: +-0 or 23/32); every one of the 2,048 words finite, |w| <= FLOAT_BOUND.
_F = lambda v: struct.unpack("<I", struct.pack("<f", v))[0]   # noqa: E731
LITE_SIG = (_F(0.5), _F(-0.5), _F(3.0))
LITE_SCALE = (_F(1.0), _F(64.0))
LITE_W4 = {KIND_LITE: _F(1871 / 1024), KIND_PEDAL: _F(627 / 1024)}
LITE_W7 = {0: (0, _F(23 / 32)), 16: (_F(16 / 32),), 14: (_F(14 / 32),)}
assert LITE_SIG == (0x3F000000, 0xBF000000, 0x40400000) and LITE_W4 == {2: 0x3FE9E000, 3: 0x3F1CC000}
assert LITE_W7 == {0: (0, 0x3F380000), 16: (0x3F000000,), 14: (0x3EE00000,)}


def kind_word(kind, layer=0):
    """The header's FMTKIND word (fmt u16, kind u8, flags u8 = the layer byte)."""
    assert layer in LAYERS[kind]
    return STORE_FMT | kind << 16 | layer << 24
PUT_MAX = 960                           # librarian pieces are 1 KB: 960 B of data plus the request around it
PAGE = 16                               # LIST entries per reply
UPTIME_US = 120_000_000                 # BEGIN / COMMIT wait 2 minutes after power-on
ARM_MAGIC = 0x57524954                  # "WRIT"
# The write gate locks itself (C3): after every COMMIT / DELETE / ABORT and every error the sync handler answers, and
# ARM_TTL_US after the arm (unsigned micros, checked at the head of every request): one healthy write is at most the
# client's UPLOAD_WORST 6 s plus one REQUEST_TIMEOUT 5 s, so 20 s is about twice that. Never while a split COMMIT runs
# (its writer needs the gate until the INFO that ends it, which locks it).
ARM_TTL_US = 20_000_000
# The per-boot words: nc_boot (cmd module) and ce_boot (core) are 0 in the module images. The modules sit in the tables'
# hole in seg0 (local SRAM, stage_full.fn6c_apply_e0), which the image load writes at every boot; the SDRAM state block
# may survive a warm reset.
# nc_init writes BOOT_MAGIC into both (ce_boot from the core's init) after the state block; until then nc_valid answers
# -32 (not initialised, as with a cold SDRAM), nc_sync replies nothing and the core's gate refuses every write.
BOOT_MAGIC = 0x544F4F42                 # "BOOT"
# The float bound (every float position finite and within the generator's bound):
# |w| <= 1e4 and finite (the generator's bound). Real captures peak near |w| 1.5 (the A2 template's raw
# values: 3.59), so 1e4 leaves a wide margin and stops garbage that would drive DSP 1's float math to inf / NaN audio.
# nam_full_raw itself refuses only weights that are not finite or do not fit float32.
FLOAT_BOUND = 1e4
FLOAT_BOUND_BITS = struct.unpack("<I", struct.pack("<f", FLOAT_BOUND))[0]
STEP_SECTORS = 16                       # a split COMMIT writes 8 KB per INFO (1 sector after SLOW_COMMIT)
assert PLEN == (NFLOAT + 32) * 4
assert FLEN <= COPY_BYTES
# the cache window never reaches past the file's own slot: the last data sector of copy 1 plus the window
assert (DATA0 + COPY_BYTES + FLEN - 1) // 512 + (1 << CACHE_LOG2) - 1 < SPF

# The 128-byte file header (little-endian)
H = dict(MAGIC=0x00, FMTKIND=0x04, IDX=0x08, LAYOUT=0x0C, VMAP=0x10, PLEN=0x14, PCRC=0x18, CID=0x20, NAME=0x30,
         HCRC=0x7C, KIND=0x06)
NAMC = struct.unpack("<I", b"NAMC")[0]
HW1 = STORE_FMT | (KIND_FULL << 16)     # fmt u16, kind u8, flags u8 (0)

# The descriptor (file 0, 32 bytes, written once by the first armed mount of a blank range)
DESC = b"NAMS" + struct.pack("<HHIIIHHI", STORE_FMT, 0, NF, SPF, BASE_SEC, LO, HI, 0)
DESC += struct.pack("<I", zlib.crc32(DESC) & 0xFFFFFFFF)
assert len(DESC) == 32
ZREC_CRC = zlib.crc32(bytes(8)) & 0xFFFFFFFF        # crc32 of {len 0, seq 0}: the stale-record fix's record

# FN6c's store (format 1: 65 files, numbers 8..71, at the same base and file size) is not ours: desc_check never mounts
# it, and no release op writes it. The debug op CLEAR_OLD (0x4B, armed, key 12 CLEAR_MAGIC) clears it only when file 0
# holds exactly OLD_DESC: the first sector of each of its OLD_NF files zeroed, file 0 last.
OLD_DESC = b"NAMS" + struct.pack("<HHIIIHHI", 1, 0, 65, 0x100, 0x3C0000, 8, 71, 0)
OLD_DESC += struct.pack("<I", zlib.crc32(OLD_DESC) & 0xFFFFFFFF)
OLD_NF = struct.unpack_from("<I", OLD_DESC, 8)[0]   # the clear's file count, from the descriptor itself
assert len(OLD_DESC) == 32 and OLD_DESC != DESC and 1 < OLD_NF <= NF
assert struct.unpack_from("<II", OLD_DESC, 12) == (SPF, BASE_SEC), "the old store's file f must be file f here"
CLEAR_MAGIC = 0x434C524F                # "CLRO": CLEAR_OLD's own word (not ARM_MAGIC)

# --- SDRAM ----------------------------------------------------------------------------------
# FN's SDRAM block is FN_SPAN bytes from SB: the shared state block, the store, the RAM staging, and AFB's capture /
# template / merge buffers (nam_afb.py). It lies in SDRAM_USE, one of two candidate ranges (tests/test_fn_sdram.py proves
# each disjoint from every other SDRAM user): the last 256 KB of the chip, or, if that is not free on a unit, 224 KB
# below 0x29FE0000. Switching is SDRAM_USE below plus these steps, every other address (the .equ lines of the three m4
# sources included) following from SB:
#   1. edit SDRAM_USE here (SDRAM_TOP -> SDRAM_FALLBACK);
#   2. `python nam_store.py --assemble --update-symbols` and `python nam_afb.py --assemble --update-symbols`: the committed
#      bins (cmd, emmc, AFB) and their symbol maps; `--check` confirms them;
#   3. the map: docs/firmware_map.json's in-use rows (nam-store-sdram and its -sb / -store / -staging / -afb-* parts) to the
#      new base and the fallback row to the range given up, its code_check regexes and "what" text with them, then
#      `python helix-floor/scripts/firmware_map.py doc` for FIRMWARE_MAP.md (tests/test_fn_sdram.py test_map_rows_start_at_sb
#      fails until the rows follow SB; test_committed_bins_name_the_block until the bins do);
#   4. re-pin test_fn_release's RELEASE_S4_MD5 (and its FN_HOLE places if a module's size changed), the overlay's SDRAM
#      reference, and the digests of the other pinned mixes.
# [not checked at the unit: The Full store's own run covers the range]
SDRAM_TOP = (0x29FC0000, 0x2A000000)
SDRAM_FALLBACK = (0x29FA8000, 0x29FE0000)
SDRAM_USE = SDRAM_TOP
FN_SPAN = 0x38000                       # the block's extent (224 KB)
SB = SDRAM_USE[0]                       # the shared state block (256 B)
SB_OFF = dict(MAGIC=0x00, VERSION=0x04, WGATE=0x08, SEL=0x0C, SELST=0x10, STAGED=0x14, FLIP=0x18, CMODE=0x1C,
              MOUNT=0x20, FN_READ=0x24, AFB_STATE=0x28, AFB_REASON=0x2C, CAP=0x30, TEMPLATE_OK=0x34, HAVE=0x38,
              PUSH_US=0x3C, PUSHES=0x40, PUSH_FAILS=0x44, REPAIRS=0x48, GEN=0x4C,
              FN_IDLE=0x50, IDLE_ST=0x54, LASTRD=0x58, TREADY=0x5C, DIRTY=0x60, IDLE_N=0x70, IDLE_T=0x74,
              FN_LITE=0x78, LDIRTY=0xA0, LMIR0=0x80, LMIR1=0x90, LSTEP=0xB0, LREQ=0xB4, LRES=0xB8, LCNT=0xBC,
              LSTALE0=0xC0, LSTALE1=0xD0, LFAIL=0xE0, LDSP=0xE4)
SB_LEN = 0x100
# The idle mount and the shared view (one mount for AFB, the idle tick and every host op):
#   FN_IDLE  store_idle | 1 (nc_init writes it, as FN_READ): AFB's tick calls it in IDLE and OFF only
#   IDLE_ST  the idle mount's state (IDLE below) in bits 0..7, the not-ours answers so far in bits 8..15 (INFO key 35)
#   LASTRD   the number store_read_capture was last asked for (AFB's capture in flight or in DSP 1)
#   TREADY   1 once the name cache holds every number of the mount (no dirty bit left); 0 at boot and when the mount
#            comes or goes (nc_moved)
#   DIRTY    128 bits, bit i = number LO + i: the file at that number changed (the name cache reads it again)
#   IDLE_N   the idle mount's busy tries while pending (AFB waits for the mount for at most IDLE_GATE of them)
#   IDLE_T   micros at the idle mount's last try (a not-ours answer is tried again IDLE_RETRY_US later)
#   FN_LITE  store_read_lite | 1 (NAM_STORE_LITE: nc_init writes it; 0 without the switch): the Lite feed's read
#   LDIRTY   128 bits as DIRTY (NAM_STORE_LITE): set wherever DIRTY is (gen_if_sel, fx_view, nc_moved: all), never
#            cleared by the name cache; the Lite feed's change signal, cleared by the feed
# The Lite feed's words (NAM_STORE_LITE with NAM_AFB: AFB's lite variant, nam_afb.py FEED_DOC; nc_init zeroes them, the
# feed alone writes them but LREQ, which op 0x4C POOL writes while its bit 31 is clear):
#   LMIR0 / LMIR1      128 bits a DSP (DSP 0 / DSP 1), bit i = number LO + i: flag 1 pushed for that number
#   LSTEP              the step in progress: n (bits 0..7), phase (8..10: 0 idle, 1 READ, 2 COPY, 3 WORK), DSP (11),
#                      sub-step (12..13: 0 flag off, 1 data, 2 flag on), request (14), data (15: 0 flag off only), the
#                      kind / layer read (16..31: store_read_lite's r1, or the staging's S_KIND)
#   LREQ / LRES        op 0x4C POOL's request (n | mask << 8 | action << 12 | 1 << 31; the feed clears bit 31 when done)
#                      and result (a byte a DSP, DSP 0 low: cap state bits 0..1 (0 waiting, 1 capped, 2 off), result
#                      bits 2..3 (0 not asked, 1 done, 2 refused, 3 a push failed), pushes bits 4..7; bit 31 done)
#   LCNT / LFAIL       the feed's 0x11 sends that returned >= 0 / its failures (a send < 0, a refused read)
#   LSTALE0 / LSTALE1  128 bits a DSP: that DSP's copy of the number may differ from the store (LDIRTY folded in under
#                      IR mutex A; all set when the DSP's flag table is cleared)
#   LDSP               bits 0..1 DSP 0's cap (0 waiting, 1 capped by the feed, 2 off), 2 DSP 0's flags cleared, 3 its
#                      off pass done (its pool invalidated), 4..7 DSP 0's off reason (nam_afb.FEED_OFF); bits 8..9
#                      DSP 1's feed (0 follows AFB's cap, 2 off), 10 cleared, 11 off pass done, 12..15 DSP 1's off
#                      reason; bit 16 / 24: DSP 0's / DSP 1's off pass ended on failed sends (guards may be left);
#                      bit 17 / 25: the DSP's record not usable now (INFO 37 word 3)
# IDLE_ST, LASTRD, TREADY, DIRTY and LDIRTY change only under IR mutex A; IDLE_N / IDLE_T only in store_idle (AFB's tick: one
# caller).
IDLE = dict(PENDING=0, MOUNTED=1, BLANK=2, FOREIGN=3, GIVEN_UP=4, HOST=5)   # MOUNTED: by the idle path; HOST: by an op
IDLE_GATE = 100                         # busy tries (about 1 s of ticks) before AFB stops waiting for the idle mount
IDLE_RETRY_US = 1_000_000               # a not-ours answer (or a card read error) is tried again 1 s later ...
IDLE_RETRIES = 5                        # ... at most 5 times, then the idle path gives up (a host op still mounts)
FN6C_MAGIC = 0x43364E46                 # "FN6C"
ST = SB + 0x1000                        # the store's own 4 KB
REGION = dict(CACHE=(ST + 0x000, 0x800), SECT=(ST + 0x800, 0x200), FS=(ST + 0xA00, 0x7C), LOCKS=(ST + 0xA80, 0x108),
              HANDLE=(ST + 0xB88, 0x58), VARS=(ST + 0xBE0, 0x20), HDR=(ST + 0xC00, 0x80), META=(ST + 0xC80, 0x80),
              SESS=(ST + 0xD00, 0x80), REPLY=(ST + 0xD80, 0x200))      # to ST + 0xF80
LOCKS_N = 2 * NF                        # rJFS needs 2 lock bytes per file
VARS = dict(TOKEN=0x00, UPLATCH=0x04, RDCRC=0x08, KA=0x0C, KB=0x10, COPY=0x14, LEN=0x18,
            ARMT=0x1C)                  # ARMT: the arm's time (micros, when its rescan ended), for ARM_TTL_US
SESS = dict(S_ACTIVE=0x00, S_TOKEN=0x04, S_TOTAL=0x08, S_RECV=0x0C, S_LASTOFF=0x10, S_LASTLEN=0x14, S_F=0x18,
            S_REPLACE=0x1C, S_CRC=0x20, C_PHASE=0x24, C_DONE=0x28, C_RESULT=0x2C, C_F=0x30, C_SLOW=0x34,
            SLOW_REQ=0x38, S_KIND=0x3C,    # S_KIND (NAM_STORE_LITE): BEGIN's key 5, kind | layer << 8
            S_VOL=0x40, S_N=0x44, S_AMP=0x48)  # a version session (BEGIN key 15): volume 1, its number and amp id
STAGING = SB + 0x2000                   # RAM staging (48 KB, interface)
STAGING_END = SB + 0xE000
# The name cache (after AFB's buffers, which end at SB + TITLE_OFF): one TITLE_ENTRY-byte entry per number, entry i for
# number LO + i: word 0 = TITLE_TAG << 24 | gen << 8 | state (TITLE_STATE; a word without the tag: not read yet), then
# the name, NUL-terminated (TITLE_NAME bytes: at most TITLE_NAME - 1 of the header's name bytes 0x20..0x7a but the
# backquote, the title font's glyphs). The command module writes it under IR mutex A (nc_names: the word cleared to its
# gen, the name, the new word with gen + 1); the store title module (nam_title.py) reads it lock-free.
# NAMED / NONAME: the number holds an OK capture (it plays); EMPTY: nothing that plays (empty, damaged, needs-fix, foreign,
# re-send). nc_init zeroes it; store_idle reads TITLE_IDLE numbers a call.
TITLE_OFF = 0x36000
TITLE = SB + TITLE_OFF
TITLE_ENTRY = 64
TITLE_LEN = NCAP * TITLE_ENTRY
TITLE_NAME = TITLE_ENTRY - 4
TITLE_TAG = 0x4E
TITLE_STATE = dict(NAMED=1, EMPTY=2, NONAME=3)
# NAM_STORE_LITE: an OK capture's state byte also carries (kind - 1) << 2 and its layer class << 4 (class 0: layer byte 0,
# 1: 16, 2: 14), so a Full entry is the Full store's byte for byte; EMPTY stays 2
TITLE_KIND_SHIFT, TITLE_CLASS_SHIFT = 2, 4
TITLE_CLASS = {0: 0, 16: 1, 14: 2}
TITLE_IDLE = 8
assert TITLE_OFF + TITLE_LEN == FN_SPAN and TITLE_ENTRY == 1 << (TITLE_ENTRY.bit_length() - 1)
assert SDRAM_USE in (SDRAM_TOP, SDRAM_FALLBACK) and SB + FN_SPAN <= SDRAM_USE[1]
assert LOCKS_N <= REGION["LOCKS"][1] and REGION["CACHE"][1] == 512 << CACHE_LOG2
assert STAGING + PLEN <= STAGING_END
_spans = sorted(REGION.values())
assert all(a + n <= b for (a, n), (b, _) in zip(_spans, _spans[1:])), "store regions overlap"
assert _spans[0][0] >= ST and _spans[-1][0] + _spans[-1][1] <= ST + 0x1000, "store regions leave the store's 4 KB"
assert max(VARS.values()) + 4 <= REGION["VARS"][1] and max(SESS.values()) + 4 <= REGION["SESS"][1]

# --- the version region (#76 part 3: one amp, one number; contract settled with hx-edit-unbound#81) -----------------
# A second rJFS volume right after the store: file 0 its own descriptor ("NAMV"), then number n's version in place k
# (1..5) at file 1 + (n - LO) * VPLACES + (k - 1). File n of the store above keeps the v0.10.0 captures; a v0.10.0
# firmware never reads this range. Places, in the editor's order (VERSION_PLACES): 1 A2 Lite (kind 2, layer 0),
# 2 Lite 16 (kind 2, layer 16), 3 Lite 14 (kind 2, layer 14), 4 Pedal (kind 3), 5 Full (kind 1).
# Every version file carries the amp id (32 bits, never 0) at header bytes 0x1C..0x1F, inside the header CRC: a version
# whose readable amp id differs from the one at that number is refused with AMP_OTHER (-69).
# Read-only read of the whole range on one Floor, 2026-12-16: all 164,096 sectors zero.
VBASE_SEC = END_SEC                     # 0x3C8100
VPLACES = 5
VNF = 1 + NCAP * VPLACES                # 641
VEND_SEC = VBASE_SEC + VNF * SPF        # 0x3F0200
VSTORE_FMT = 1
VPLACE_KIND = {1: (2, 0), 2: (2, 16), 3: (2, 14), 4: (3, 0), 5: (1, 0)}     # place -> (kind, layer byte)
H["AMP"] = 0x1C
AMP_OTHER = -69
VDESC = b"NAMV" + struct.pack("<HHIIIHHI", VSTORE_FMT, VPLACES, VNF, SPF, VBASE_SEC, LO, HI, 0)
VDESC += struct.pack("<I", zlib.crc32(VDESC) & 0xFFFFFFFF)
assert len(VDESC) == len(DESC) == 32 and VDESC[:4] != DESC[:4]
assert VBASE_SEC == 0x3C8100 and VNF == 641 and VEND_SEC == 0x3F0200 and VEND_SEC <= 0x400000
assert H["CID"] - H["AMP"] == 4 and H["AMP"] >= H["PCRC"] + 4 and H["AMP"] + 4 <= H["HCRC"]


def vfile(n, place):
    """The version region's file for number n (LO..HI) in place 1..VPLACES."""
    assert LO <= n <= HI and 1 <= place <= VPLACES, (n, place)
    return 1 + (n - LO) * VPLACES + (place - 1)


def vsector(n, place):
    """The first sector of that file."""
    return VBASE_SEC + vfile(n, place) * SPF


assert vfile(LO, 1) == 1 and vfile(HI, VPLACES) == VNF - 1 and vsector(HI, VPLACES) + SPF == VEND_SEC

# The version volume's own SDRAM, in FN's block below the store's 4 KB (SB + SB_LEN .. ST was unused): its own rJFS fs
# object, 2 KB cache, two lock bytes a file and handle, so the store's volume and this one never share rJFS state.
VREGION = dict(VCACHE=(SB + 0x200, 0x800), VFS=(SB + 0xA00, 0x7C), VLOCKS=(SB + 0xA80, 0x508),
               VHANDLE=(SB + 0xF88, 0x58))                              # to SB + 0xFE0
VLOCKS_N = 2 * VNF
# The volume tables (ce_init writes both at boot; no store or AFB word lives in SB + SB_LEN .. SB + 0x200): the eMMC
# core reads the current volume's words from VCUR only (VOLW), and a version op copies VTAB1 there after taking IR mutex
# A and VTAB0 back before it lets go, so AFB, the idle path and every v0.10.0 op always see volume 0. VMOUNT is the
# version volume's mount (0 none, 1 read-only, 2 read-write: SB_MOUNT's meaning); VO_MOUNT points at the volume's word.
VO = dict(FS=0x00, LOCKS=0x04, HANDLE=0x08, BASE=0x0C, NF=0x10, CACHE=0x14, DESC=0x18, MOUNT=0x1C, LOCKSN=0x20,
          TOTAL=0x24, ID=0x28, LOCKSZ=0x2C)    # LOCKSZ: the lock region's whole length (zeroed by fs_init)
VO_SIZE = 0x30
VTAB0, VTAB1, VCUR, VMOUNT = SB + 0x100, SB + 0x130, SB + 0x160, SB + 0x190
assert max(VO.values()) + 4 <= VO_SIZE and VTAB1 == VTAB0 + VO_SIZE and VCUR == VTAB1 + VO_SIZE
assert VMOUNT == VCUR + VO_SIZE and VMOUNT + 4 <= VREGION["VCACHE"][0]
_vspans = sorted(VREGION.values())
assert VLOCKS_N <= VREGION["VLOCKS"][1] and VREGION["VCACHE"][1] == 512 << CACHE_LOG2
assert VREGION["VFS"][1] == REGION["FS"][1] and VREGION["VHANDLE"][1] == REGION["HANDLE"][1]
assert all(a + n <= b for (a, n), (b, _) in zip(_vspans, _vspans[1:])), "version regions overlap"
assert _vspans[0][0] >= SB + SB_LEN and _vspans[-1][0] + _vspans[-1][1] <= ST, "version regions leave SB_LEN .. ST"

# --- the parse record in the dispatcher's request context (ctx + 0x10 .. 0x170) ------------------
PR_SEEN, PR_OP, PR_VALS = 0x10, 0x14, 0x20      # key k: value / pointer at PR_VALS + 8k, length (or -1: int) at +4
PR_KEYS = 24                                    # keys 0..23 are parsed (16 and 17 for the version region: #76 part 3); 24 up: ignored
assert PR_VALS + 8 * PR_KEYS <= 0x170
assert PR_VALS + 8 * PR_KEYS - PR_SEEN < 256    # the parse record's clear is one `movs r1, #imm8`

# The file states (LIST key 16 = the client's STATES numbering; EMPTY is never listed)
ST_OK, ST_DAMAGED, ST_FOREIGN, ST_RESEND, ST_FIX, ST_EMPTY = 0, 1, 2, 3, 4, 0xFF

# --- the DSPs' resource-cache records (the bring-up passes both to 0x1001130c: literals 0x1000E2C8 / 0x1000E2CC, nam_afb
# STOCK): +0 ctx, +4 capacity, +8 room, +0xc entries {key, key, offset, size}, +0x500c count, +0x5010 valid byte, +0x5014
# the record's mutex. INFO key 36 reads both capacity words and every entry's end (NAM_STORE_LITE).
RC_DSP = (0x2815C1AC, 0x28166654)
RC_MAX_ENTRIES = 1280

# --- firmware (Thumb bit set) ---------------------------------------------------------------------
FW = dict(RJFS_INIT_BUF=0x281125ED, RJFS_OPEN=0x28112021, RJFS_WRITE=0x28112499, RJFS_CLOSE=0x28112291,
          RJFS_ABORT=0x28112569, RJFS_DELETE=0x281127FD, EMMC_READ=0x1000504D, EMMC_WRITE=0x10005195,
          CRC_UPDATE=0x28112ABD, MEMCPY=0x281564A5, MEMSET=0x28155F35, MUTEX_LOCK=0x281567E1,
          MUTEX_UNLOCK=0x281569F9, MUTEX_TRY=0x28156C91, MICROS=0x10009BCD, REGISTER=0x280EE19D,
          REPLY_OK=0x280ED961, REPLY_ERR=0x280EDAC1)
IR_MUTEX_A = 0x2818F8B8
CARD_MUTEX = 0x10080000                 # emmc_read_blocks / emmc_write_blocks lock it (0x10089148 at 0x1000509c);
                                        # recursive {owner, count} like IR mutex A (0x100891e8 / 0x10089258)
REPAIR_BLOCK = 0x28111E80               # counted by the tests: never runs
STOCK = (
    (0x281125EC, "2de9f04385b01746", "rjfs_init_buffered"),
    (0x28112020, "2de9f04f83b0022a", "rjfs_open"),
    (0x28112498, "f8b590f82030002b", "rjfs_write"),
    (0x28112290, "002843d070b590f8", "rjfs_close"),
    (0x28112568, "78b310b590f82030", "rjfs_abort"),
    (0x281127FC, "30b599b001220092", "rjfs_delete"),
    # the two card calls share their first 34 bytes: 48 bytes reach their own error-line immediates (0x64f / 0x6d6);
    # a (length, sha256) pair stands for those 48 stock bytes (no Line 6 code is kept here)
    (0x1000504C, (48, "cfd9c86d77fa3a860f99528caf7ee7590412035b206f211a528edbb4ab56a853"),
     "emmc_read_blocks"),
    (0x10005194, (48, "9d9a3924ec49184a5da8e883b6e4d57107f9889550576679917c3bd005c06a1c"),
     "emmc_write_blocks"),
    (0x28112ABC, "0368aab110b40b4c", "crc32_update"),
    (0x281564A4, "844641ea000313f0", "memcpy"),
    (0x28155F34, "830730b548d0541e", "memset"),
    (0x281567E0, "5ff800f049910810", "mutex lock veneer"),
    (0x281569F8, "5ff800f069910810", "mutex unlock veneer"),
    (0x28156C90, "5ff800f059920810", "mutex try-lock veneer"),
    (0x10009BCC, "0120fff77fbf00bf", "micros"),
    (0x280EE19C, "7b280dd870b500eb", "the editor's command table setter"),
    (0x280ED960, "2de9f04fb0f80075", "the reply writer (ok)"),
    (0x280EDAC0, "2de9f0418cb00a23", "the reply writer (error)"),
)
assert all(FW[k] & ~1 in {va for va, _, _ in STOCK} for k in FW)

# The core's jump table (nam_store_emmc.s ce_table; the stub table nc_stub in nam_store_cmd.s has the same order)
CE = ("INIT", "MOUNT", "CLASSIFY", "CSTART", "STEP", "DELETE", "READ", "RCAP", "RESCAN", "TORN", "CRAFT", "FREE",
      "FINDCID", "CLEAR_OLD")
CE_LITE = CE + ("RLITE",)               # NAM_STORE_LITE's table: one more entry at the end (the same order before it)


def ce_names(lite=False):
    return CE_LITE if lite else CE


def preamble(lite=False):
    """The `.equ` lines both sources are assembled with (lite: LITE 1, the NAM_STORE_LITE variant)."""
    eq = {"LITE": int(bool(lite)), "CMD": CMD, "BASE_SEC": BASE_SEC, "SPF": SPF, "NF": NF, "LO": LO, "HI": HI, "NCAP": NCAP,
          "TOTAL_SEC": NF * SPF, "COPY_BYTES": COPY_BYTES, "DATA0": DATA0, "SLOT_BYTES": SLOT_BYTES,
          "CACHE_LOG2": CACHE_LOG2, "LAYOUT": LAYOUT, "VMAP": VMAP, "PLEN": PLEN, "NFLOAT": NFLOAT,
          "HDR_LEN": HDR_LEN, "FLEN": FLEN, "KIND_FULL": KIND_FULL, "STORE_FMT": STORE_FMT, "PUT_MAX": PUT_MAX,
          "PAGE": PAGE, "UPTIME_US": UPTIME_US, "ARM_MAGIC": ARM_MAGIC, "CLEAR_MAGIC": CLEAR_MAGIC, "OLD_NF": OLD_NF,
          "ARM_TTL_US": ARM_TTL_US, "STEP_SECTORS": STEP_SECTORS,
          "NAMC": NAMC, "HW1": HW1, "ZREC_CRC": ZREC_CRC, "DESC_LEN": len(DESC), "SB": SB, "SB_LEN": SB_LEN,
          "FN6C_MAGIC": FN6C_MAGIC, "LOCKS_N": LOCKS_N, "STAGING": STAGING, "IR_MUTEX_A": IR_MUTEX_A,
          "CARD_MUTEX": CARD_MUTEX, "FLOAT_BOUND_BITS": FLOAT_BOUND_BITS, "BOOT_MAGIC": BOOT_MAGIC,
          "PR_SEEN": PR_SEEN, "PR_OP": PR_OP, "PR_VALS": PR_VALS, "PR_KEYS": PR_KEYS,
          "ST_OK": ST_OK, "ST_DAMAGED": ST_DAMAGED, "ST_FOREIGN": ST_FOREIGN, "ST_RESEND": ST_RESEND,
          "ST_FIX": ST_FIX, "ST_EMPTY": ST_EMPTY, "K_V": 0, "K_Z": 1, "K_G": 2,
          "FEAT_EMMC": FEAT_EMMC, "FEAT_DEBUG": FEAT_DEBUG, "FEAT_AFB": FEAT_AFB,
          "IDLE_GATE": IDLE_GATE, "IDLE_RETRY_US": IDLE_RETRY_US, "IDLE_RETRIES": IDLE_RETRIES,
          "T_OFF": TITLE_OFF, "T_LEN": TITLE_LEN, "T_SHIFT": TITLE_ENTRY.bit_length() - 1, "T_NAME": TITLE_NAME,
          "T_TAG": TITLE_TAG, "T_IDLE": TITLE_IDLE,
          "KIND_LITE": KIND_LITE, "KIND_PEDAL": KIND_PEDAL, "LITE_PLEN": LITE_PLEN, "LITE_FLEN": LITE_FLEN,
          "LITE_NW": LITE_NW, "W_SIG0": LITE_SIG[0], "W_SIG1": LITE_SIG[1], "W_SIG2": LITE_SIG[2],
          "W_SCALE_LO": LITE_SCALE[0], "W_SCALE_HI": LITE_SCALE[1], "W4_LITE": LITE_W4[KIND_LITE],
          "W4_PEDAL": LITE_W4[KIND_PEDAL], "W7_23": LITE_W7[0][1], "W7_16": LITE_W7[16][0], "W7_14": LITE_W7[14][0],
          "T_KSHIFT": TITLE_KIND_SHIFT, "T_CSHIFT": TITLE_CLASS_SHIFT, "RC_DSP0": RC_DSP[0], "RC_DSP1": RC_DSP[1],
          "RC_MAXE": RC_MAX_ENTRIES}
    eq.update({f"T_{k}": v for k, v in TITLE_STATE.items()})
    eq.update({f"IDLE_{k}": v for k, v in IDLE.items()})
    eq.update({f"H_{k}": v for k, v in H.items()})
    eq.update({f"SB_{k}": v for k, v in SB_OFF.items()})
    for k, (a, n) in REGION.items():
        eq[k], eq[k + "_LEN"] = a, n
    for k, (a, n) in VREGION.items():
        eq[k], eq[k + "_LEN"] = a, n
    eq.update({f"VO_{k}": v for k, v in VO.items()})
    eq.update({"VO_SIZE": VO_SIZE, "VTAB0": VTAB0, "VTAB1": VTAB1, "VCUR": VCUR, "VMOUNT": VMOUNT, "VBASE_SEC": VBASE_SEC,
               "VNF": VNF, "VLOCKS_N": VLOCKS_N, "VTOTAL_SEC": VNF * SPF, "VPLACES": VPLACES})
    eq.update({f"V_{k}": v for k, v in VARS.items()})
    eq.update(SESS)
    eq.update(FW)
    eq.update({f"CE_{k}": i for i, k in enumerate(CE_LITE)})
    eq.update({f"DESC_W{i}": w for i, w in enumerate(struct.unpack("<8I", DESC))})
    eq.update({f"OLD_DESC_W{i}": w for i, w in enumerate(struct.unpack("<8I", OLD_DESC))})
    eq.update({f"VDESC_W{i}": w for i, w in enumerate(struct.unpack("<8I", VDESC))})
    eq.update({f"VPK{k}": kind | layer << 8 for k, (kind, layer) in VPLACE_KIND.items()})
    lines = [".syntax unified", ".thumb", ".text"] + [f".equ {k}, {v:#x}" for k, v in eq.items()]
    return "\n".join(lines) + "\n"


def _zig(source_text, d):
    source, obj, binary = (os.path.join(d, n) for n in ("m.s", "m.o", "m.bin"))
    with open(source, "w", encoding="ascii") as f:
        f.write(source_text)
    zig = [sys.executable, "-m", "ziglang"]
    import zig_env
    env = zig_env.zig_env(os.path.join(d, "local-cache"))
    subprocess.run(zig + ["cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4", "-c", source, "-o", obj],
                   check=True, timeout=300, env=env)
    subprocess.run(zig + ["objcopy", "-O", "binary", "-j", ".text", obj, binary], check=True, timeout=300, env=env)
    with open(obj, "rb") as f:
        b = f.read()
    with open(binary, "rb") as f:
        code = f.read()
    return b, code


def _symbols(b, prefixes):
    shoff, = struct.unpack_from("<I", b, 0x20)
    ent, num, _ = struct.unpack_from("<HHH", b, 0x2e)
    secs = [struct.unpack_from("<10I", b, shoff + i * ent) for i in range(num)]
    syms = {}
    for s in secs:
        if s[1] == 2:                                   # SHT_SYMTAB
            st = secs[s[6]]
            for i in range(s[5] // 16):
                nm, val, *_ = struct.unpack_from("<IIIBBH", b, s[4] + 16 * i)
                name = b[st[4] + nm:].split(b"\0")[0].decode()
                if name.startswith(prefixes):
                    syms[name] = val & ~1
    return dict(sorted(syms.items()))


def assemble(part, *, check=False, update_symbols=False, source=None, lite=False):
    """Assemble one part (lite: the NAM_STORE_LITE variant, its own bin and map). source: the .s text to use instead
    of the file (mutation tests); then nothing is written and nothing is compared. Returns (code, symbols)."""
    p = PARTS[part]
    pbin, psyms = (p["bin_lite"], p["syms_lite"]) if lite else (p["bin"], p["syms"])
    text = source if source is not None else open(p["src"], encoding="ascii").read()
    with tempfile.TemporaryDirectory() as d:
        b, code = _zig(preamble(lite) + text, d)
    syms = _symbols(b, p["prefixes"])
    if source is not None:
        return code, syms
    expected = json.load(open(psyms)) if os.path.isfile(psyms) else None
    if syms != expected and (check or (expected is not None and not update_symbols)):
        raise ValueError(f"Assembled nam_store {part} symbols differ from the committed map; review before "
                         "--update-symbols.")
    if check:
        with open(pbin, "rb") as f:
            if f.read() != code:
                raise ValueError(f"Assembled nam_store {part} bytes differ from the committed binary.")
    else:
        with open(pbin, "wb") as f:
            f.write(code)
        if syms != expected:
            with open(psyms, "w") as f:
                json.dump(syms, f, indent=1)
    return code, syms


def load(part, lite=False):
    """The committed (code, symbols) of one part; lite: the NAM_STORE_LITE variant's."""
    p = PARTS[part]
    pbin, psyms = (p["bin_lite"], p["syms_lite"]) if lite else (p["bin"], p["syms"])
    return open(pbin, "rb").read(), json.load(open(psyms))


def build(cmd_va, emmc_va=None, env=None, cmd=None, emmc=None, host=False):
    """The two modules' bytes at their addresses: (command module, core module or b"" without NAM_STORE_EMMC).
    The build writes nc_core (the core's jump table | 1, or the command module's own stub table) and nc_feat.
    cmd / emmc: (code, syms) to use instead of the committed binaries (tests). NAM_STORE_LITE picks the lite variant.
    host: a build without NAM Full whose Lite feed is the feed host's (nam_afb.build_host): nc_feat gets FEAT_HOST, and
    with NAM_STORE_DEBUG the op table's switch byte of op 0x4C POOL is written FEAT_DEBUG | FEAT_HOST (the committed
    module has FEAT_DEBUG | FEAT_AFB there), so the debug twin of such a build answers the op and its release never
    does. Without host the bytes are the committed module's but nc_core / nc_feat.
    """
    s = switches(env)
    assert s["cmd"], "NAM_STORE_CMD is off: the store module is not built"
    code, syms = cmd or load("cmd", s["lite"])
    assert cmd_va % 4 == 0
    if s["emmc"]:
        assert emmc_va is not None and emmc_va % 4 == 0
        ecode, esyms = emmc or load("emmc", s["lite"])
        assert esyms["ce_table"] == 0, "the core's jump table must come first"
        core = emmc_va
    else:
        ecode, core = b"", cmd_va + syms["nc_stub"]
    out = bytearray(code)
    struct.pack_into("<II", out, syms["nc_core"], core | 1, features(env, host))
    assert syms["nc_feat"] == syms["nc_core"] + 4
    if host and s["debug"]:
        at = syms["op_table"]                   # 4-byte entries (op, the switches it needs, its keys), 0xFF ends
        while out[at] not in (0x4C, 0xFF):
            at += 4
        assert (out[at], out[at + 1]) == (0x4C, FEAT_DEBUG | FEAT_AFB), "op 0x4C is not in the op table"
        out[at + 1] = FEAT_DEBUG | FEAT_HOST
    return bytes(out), bytes(ecode)


def entries(cmd_va, emmc_va=None, lite=False):
    """What A5 calls or places: the boot init, the registration, the AFB read function and the core's base (lite: also
    the Lite feed's read, store_read_lite, which nc_init also writes into SB_FN_LITE)."""
    syms = load("cmd", lite)[1]
    names = ("nc_init", "nc_register", "store_read_capture") + (("store_read_lite",) if lite else ())
    out = {name: (cmd_va + syms[name]) | 1 for name in names}
    if emmc_va is not None:
        out["core_table"] = emmc_va
    return out


# The 0x4f `store` map's kinds marker (NAM_STORE_LITE): the key and its encoding are defined here only. The value is a
# MessagePack array of the kind codes the store takes, ascending (KINDS: [1, 2, 3]); the Full store's map has no such key (the
# Full only). The editor reads it as its store-kinds contract and
# checks each variant's block in the 0x4f block list itself. 10 bytes (fixstr 5 + fixarray 3), so the lite table has
# its own limit (unbound_info.MAX_TABLE_LITE: 256 B) and slot (stage_full.table_slot).
STORE_KINDS = "kinds"
STORE_VERSIONS = "versions"     # the version region's format (#76 part 3; hx-edit-unbound#81 STORE_VERSIONS / VERSIONS_FMT)
VERSIONS_FMT = 1


def store_table(lite=False):
    """0x4f's `store` map (hx-edit-unbound floor_firmware._store_from); the ids as hex text so unbound_info.pack takes
    them. Every store build has the version region (versions 1). lite (NAM_STORE_LITE): the kinds marker (STORE_KINDS)
    last."""
    t = {"fmt": STORE_FMT, "n": NCAP, "lo": LO, "hi": HI, "layout": f"{LAYOUT:08x}", "vmap": f"{VMAP:08x}",
         "put_max": PUT_MAX, STORE_VERSIONS: VERSIONS_FMT}
    if lite:
        t[STORE_KINDS] = sorted(KINDS)
    return t


def stock_len(want):
    """Bytes a STOCK entry covers: hex text (the bytes themselves) or a (length, sha256 hex) pair."""
    return len(want) // 2 if isinstance(want, str) else want[0]


def stock_matches(got, want):
    """Do the bytes `got` equal the STOCK entry `want` (hex text, or a (length, sha256 hex) pair)?"""
    if isinstance(want, str):
        return got.hex() == want
    return len(got) == want[0] and hashlib.sha256(got).hexdigest() == want[1]


def check_stock(im):
    import bridge_port                  # (NAM_BRIDGE_PORT: the reply writer's entry is the reply lock's b.w, its code stock)
    for va, want, what in STOCK:
        got = bridge_port.as_stock(im, va, stock_len(want))
        assert stock_matches(got, want), f"{va:#x} ({what}) is not stock: {got[:8].hex()}..."


if __name__ == "__main__":
    if "--assemble" in sys.argv or "--check" in sys.argv:
        for lite in (False, True):
            for part in PARTS:
                code, syms = assemble(part, check="--check" in sys.argv, update_symbols="--update-symbols" in sys.argv,
                                      lite=lite)
                print(f"{part}{' (lite)' if lite else ''}: {len(code)} bytes; {len(syms)} symbols")
    else:
        print(__doc__)
