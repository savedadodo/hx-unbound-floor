"""Boss TU-3 style honest trend-gated tuner stabilizer for Helix Floor (RAM-only, zero flashing).

Compiles tuner_tu3.c to spare SDRAM (0x29F08000), sets stock EMA weights at 0x280DF548
to (-1.0f, 0.0f) so stock displays our exact filtered offset at 0.1-cent resolution,
and atomically swaps the single report-handler pointer at 0x2818F790.

Usage:
  python tuner_tu3.py emulate IMAGE.hxf          full Unicorn simulation + stock comparison
  python tuner_tu3.py on [tu3|tight|mild|ultra]  load into Floor RAM and switch on
  python tuner_tu3.py preset <name>              switch feel preset live (0.5 s)
  python tuner_tu3.py state                      print live telemetry & active preset
  python tuner_tu3.py dump                       dump last ~113 s (2048 samples) of raw vs filtered pitch
  python tuner_tu3.py off                        revert to stock tuner immediately
"""
import argparse
import json
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "m4", "tuner_tu3.c")

VA = 0x29F08000                 # spare SDRAM (well below look_reload 0x29F0E000 / 0x29F10000)
CFG_VA = 0x29F08800             # fixed config/telemetry block address
LIMIT = 0x1000

STATE = 0x2818F73C
LISTENER = STATE + 0x4C         # 0x2818F788
HANDLER_AT = STATE + 0x54       # 0x2818F790
STOCK_HANDLER = 0x280DF99D
SMOOTH_AT = 0x280DF548
STOCK_SMOOTH = struct.pack("<2I", 0xBF3C84B6, 0x3E86F694)   # -0.7364f, +0.2636f
PASS_SMOOTH = struct.pack("<2f", -1.0, 0.0)                 # 1.0 * LAST_OUT_F + 0.0 * med
LOG_AT = 0x29F09000
LOG_N = 2048
MAGIC = 0x33555448              # "HTU3"

# (note_confirm, start_confirm, silence_hold, alpha_slow, alpha_fast, trend_thresh, slew_steady, knee_k, trend_engage, med_len)
# V6: pitch-class lock (ignores octave flips!) + confirming-frame median init + 7..11 sample median + smooth center ease
PRESETS = {
    "mild":  (2, 1, 5,  14, 140, 6, 3,  5, 32,  7),  # quick + steady + whisper-light 0.5c center ease
    "tu3":   (3, 2, 6,   8, 128, 8, 2,  5, 32,  9),  # Boss TU-3 rock-solid + whisper-light 0.5c center ease
    "tight": (3, 2, 7,   6, 115, 9, 2,  6, 32, 11),  # ultra-calm stage mode + gentle 0.6c center ease
    "nosnap":(3, 2, 6,   8, 128, 8, 2,  0, 32,  9),  # V6 tu3 pure 1:1 linear (0 center ease)
}

LD = """ENTRY(tu3_handler)
SECTIONS {
  . = %#x;
  .text : { KEEP(*(.text.entry)) *(.text*) *(.rodata*) }
  .data : { *(.data*) *(.bss*) *(COMMON) }
  . = %#x;
  .cfg  : { KEEP(*(.cfg)) }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.note*) }
}
"""


def compile_tu3():
    with tempfile.TemporaryDirectory() as d:
        ld, elf, binf = (os.path.join(d, n) for n in ("m.ld", "m.elf", "m.bin"))
        open(ld, "w").write(LD % (VA, CFG_VA))
        env = dict(os.environ, ZIG_LOCAL_CACHE_DIR=os.path.join(d, "l"),
                   ZIG_GLOBAL_CACHE_DIR=os.path.join(d, "g"))
        zig = [sys.executable, "-m", "ziglang"]
        subprocess.run(
            zig + ["cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4", "-mfloat-abi=soft",
                   "-Os", "-ffreestanding", "-fno-builtin", "-fno-sanitize=undefined",
                   "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", "-nostdlib",
                   "-Wall", "-Werror", "-Wl,-T," + ld, "-Wl,-e,tu3_handler", SRC, "-o", elf],
            check=True, env=env, timeout=120,
        )
        subprocess.run(zig + ["objcopy", "-O", "binary", elf, binf], check=True, env=env, timeout=120)
        blob = open(binf, "rb").read()
    blob += bytes(-len(blob) % 4)
    assert len(blob) <= LIMIT, f"tuner_tu3 blob {len(blob)} > {LIMIT}"
    assert struct.unpack_from("<I", blob, CFG_VA - VA)[0] == MAGIC, "cfg magic missing at CFG_VA"
    return blob


def pack_preset(name, enabled=1):
    return struct.pack("<12I", MAGIC, enabled, *PRESETS[name])


def emulate(image_path):
    """Run stock vs V3 trend-gated presets in Unicorn Cortex-M4 with real PRIMASK lock/unlock."""
    wt_floor = os.path.dirname(HERE)
    sys.path.insert(0, wt_floor)
    import test_look_panel as tlp
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
    from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_SP, UC_ARM_REG_LR,
                                   UC_ARM_REG_PC, UC_ARM_REG_PRIMASK, UC_CPU_ARM_CORTEX_M4)

    blob = compile_tu3()
    print(f"compiled tuner_tu3.c: {len(blob)} bytes at {VA:#x}, cfg at {CFG_VA:#x}")

    def make_emu():
        mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        mu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
        for b, s in ((0x10000000, 0x100000), (0x28000000, 0x2000000), (0x20000000, 0x10000), (0xE000E000, 0x1000)):
            mu.mem_map(b, s)
        for dst, seg in tlp.segments(image_path):
            mu.mem_write(dst, bytes(seg))
        mu.mem_write(0xE000ED88, struct.pack("<I", 0xF << 20))
        # DO NOT stub LOCK (0x28156B00) or UNLOCK (0x28156958): run real PRIMASK code!
        for a in (0x2808E4C4, 0x2808E4E0, 0x2808E56C, 0x2808E604, 0x2808E744, 0x2808E78C,
                  0x2808A060, 0x28156C78):
            mu.mem_write(a, bytes.fromhex("00207047"))
        mu.mem_write(0x2808E788, bytes.fromhex("01207047"))
        for a in tlp.STUBS:
            if a not in (0x28156B00, 0x28156958):
                mu.mem_write(a, bytes.fromhex("00207047"))
        RET, SP = 0x20000100, 0x20008000

        def call(addr, r0):
            mu.ctl_flush_tb()
            mu.reg_write(UC_ARM_REG_PRIMASK, 0)
            mu.reg_write(UC_ARM_REG_R0, r0)
            mu.reg_write(UC_ARM_REG_SP, SP)
            mu.reg_write(UC_ARM_REG_LR, RET | 1)
            mu.emu_start(addr | 1, RET, count=5_000_000)
            assert mu.reg_read(UC_ARM_REG_PC) == RET, hex(mu.reg_read(UC_ARM_REG_PC))
            assert mu.reg_read(UC_ARM_REG_PRIMASK) == 0, "PRIMASK left masked!"

        mu.mem_write(STATE, struct.pack("<III", 0x80, 0, 0))
        call(0x280DEE9C, STATE)
        return mu, call

    def run_stream(mode, stream):
        mu, call = make_emu()
        handler = STOCK_HANDLER
        if mode != "stock":
            mu.mem_write(VA, blob)
            mu.mem_write(CFG_VA, pack_preset(mode, 1))
            mu.mem_write(SMOOTH_AT, PASS_SMOOTH)
            mu.mem_write(HANDLER_AT, struct.pack("<I", VA | 1))
            handler = VA | 1
        out = []
        for note, off in stream:
            mu.mem_write(STATE, struct.pack("<Ii", note, off))
            mu.mem_write(LISTENER + 0x10, struct.pack("<I", 1))
            call(handler, LISTENER)
            shown_note = struct.unpack("<I", mu.mem_read(0x280DFF48, 4))[0]
            bar_c, bar_x = struct.unpack("<Ii", mu.mem_read(0x2971D7E4 + 0x1C * 16, 8))
            shown_f = struct.unpack("<f", mu.mem_read(0x281B9F84, 4))[0]
            out.append((shown_note, round(shown_f, 1), bar_x, bar_c))
        return out

    # Test 1: Steady ringing note with wobble + 2-frame -10c burst glitch (like real Helix seq 3507..3508!) + dropout
    ringing = ([(52, 0)] * 10
               + [(52, 20), (52, -20), (52, -100), (52, -100), (52, 15), (52, -15),
                  (57, 120), (52, 18), (0x80, 0), (52, -12), (52, 10), (52, -8), (52, 6), (52, -5)])

    # Test 2: Slow steady peg turn (+1.5c/frame from -15c up to 0c, then hold at 0c)
    slow_peg = [(52, -150)] * 10 + [(52, -150 + 15 * i) for i in range(1, 11)] + [(52, 0)] * 10

    # Test 3: Fast peg turn (-15c -> 0c step)
    fast_peg = [(52, -150)] * 10 + [(52, 0)] * 15

    # Test 4: Honest small-offset accuracy (-12 tenths = -1.2c, must NOT snap to 0!)
    small_flat = [(52, -12)] * 25

    for name in ("stock", "mild", "tu3", "tight"):
        r1 = run_stream(name, ringing)
        flashes = sum(1 for n, _, _, _ in r1[10:] if n != 52)
        xs = [x for _, _, x, _ in r1[10:]]
        wobble_px = max(xs) - min(xs)
        r2 = run_stream(name, slow_peg)
        # Lag at end of slow ramp (frame 20 = 0c reached): how many tenths behind 0?
        ramp_lag = abs(r2[20][1])
        r3 = run_stream(name, fast_peg)
        settle = next((i for i, (_, o, x, _) in enumerate(r3[10:]) if abs(o) <= 15), 99)
        r4 = run_stream(name, small_flat)
        shown_small = r4[-1][1]
        print(f"{name:6s} | glitch={flashes} | burst_wob={wobble_px:3d}px | slow_peg_lag={ramp_lag:4.1f} | fast_settle={settle:2d}f | -1.2c={shown_small:+.1f}")
        if name != "stock":
            assert flashes == 0, f"{name} let a glitch flash through"
            assert abs(shown_small - (-12.0)) <= 1.5, f"{name} biased -1.2c to {shown_small}"
            assert wobble_px <= 15, f"{name} burst wobble too large ({wobble_px}px)"
            assert settle <= 14, f"{name} sluggish on fast peg turn ({settle}f)"
    print("EMULATION PASSED!")


def live_cmd(cmd, preset="tu3"):
    import floor_peek
    import floor_poke
    precompiled = None
    if cmd == "on":
        blob = bytearray(compile_tu3())
        blob[CFG_VA - VA:CFG_VA - VA + 48] = pack_preset(preset, 1)
        precompiled = bytes(blob)
    with floor_poke.Poke() as p:
        pk = floor_peek.Peek(p.ctl)
        try:
            cur_h = struct.unpack("<I", pk.read(HANDLER_AT, 4))[0]
            cur_s = pk.read(SMOOTH_AT, 8)
            if cmd == "state":
                active = (cur_h == (VA | 1))
                info = {"active": active, "handler": hex(cur_h), "smooth_hex": cur_s.hex()}
                if active:
                    raw = pk.read(CFG_VA, 19 * 4)
                    vals = struct.unpack("<16IiIi", raw)
                    keys = ("magic", "enabled", "note_confirm", "start_confirm", "silence_hold",
                            "alpha_slow", "alpha_fast", "trend_thresh", "slew_steady", "deadband",
                            "trend_engage", "trend_full", "calls", "last_tick", "avg_dt",
                            "last_raw_note", "last_raw_off", "last_out_note", "last_out_off")
                    info["cfg"] = dict(zip(keys, vals))
                    if vals[14] > 0:
                        info["report_hz"] = round(100000.0 / vals[14], 1)
                print(json.dumps(info, indent=2))
                return

            if cmd == "dump":
                assert cur_h == (VA | 1), "TU-3 handler not active"
                calls = struct.unpack("<I", pk.read(CFG_VA + 0x30, 4))[0]
                raw = pk.read(LOG_AT, LOG_N * 8)
                entries = []
                start = max(0, calls - LOG_N)
                for c in range(start, calls):
                    idx = c & (LOG_N - 1)
                    raw_off, out_off, raw_note, out_note, flags, tr = struct.unpack_from("<hhBBBb", raw, idx * 8)
                    entries.append({"seq": c, "raw_note": raw_note, "raw_off": raw_off,
                                    "out_note": out_note, "out_off": out_off, "flags": flags, "trend": tr})
                out_path = os.path.join(HERE, "..", "..", "..", "build", "tuner", "guitar_trace.json")
                with open(out_path, "w") as f:
                    json.dump(entries, f, indent=1)
                active_e = [e for e in entries if e["raw_note"] != 0x80]
                print(f"dumped {len(entries)} samples ({len(active_e)} with note) -> {out_path}")
                for e in active_e[-40:]:
                    print(f"  seq={e['seq']:4d} rn={e['raw_note']:3d} raw={e['raw_off']:+5d} -> on={e['out_note']:3d} out={e['out_off']:+5d} tr={e['trend']:+3d}")
                return

            if cmd == "off":
                assert cur_h in (STOCK_HANDLER, VA | 1), f"unexpected handler {cur_h:#x}"
                pk.screen()
                p.patch_atomic(HANDLER_AT, struct.pack("<I", STOCK_HANDLER))
                p.patch_atomic(SMOOTH_AT, STOCK_SMOOTH)
                assert struct.unpack("<I", pk.read(HANDLER_AT, 4))[0] == STOCK_HANDLER
                assert pk.read(SMOOTH_AT, 8) == STOCK_SMOOTH
                print("TU-3 stabilizer OFF (stock handler & smoothing restored)")
                return

            if cmd == "preset":
                assert cur_h == (VA | 1), "TU-3 stabilizer not loaded yet (run `on` first)"
                cfg_bytes = pack_preset(preset, 1)
                pk.screen()
                p.write(CFG_VA, cfg_bytes)
                assert pk.read(CFG_VA, len(cfg_bytes)) == cfg_bytes
                print(f"switched live to preset '{preset}': {PRESETS[preset]}")
                return

            if cmd == "on":
                assert cur_h in (STOCK_HANDLER, VA | 1), f"unexpected handler {cur_h:#x}"
                blob = precompiled
                if cur_h == (VA | 1):
                    pk.screen()
                    p.patch_atomic(HANDLER_AT, struct.pack("<I", STOCK_HANDLER))
                if not p.bulk:
                    p.enable_bulk()
                pk.screen()
                p.write_bulk(VA, blob)
                assert pk.read(VA, len(blob)) == blob, "readback mismatch: aborted before hook"
                pk.screen()
                p.patch_atomic(SMOOTH_AT, PASS_SMOOTH)
                p.patch_atomic(HANDLER_AT, struct.pack("<I", VA | 1))
                assert struct.unpack("<I", pk.read(HANDLER_AT, 4))[0] == (VA | 1)
                print(f"TU-3 V3 stabilizer ON (preset '{preset}', {len(blob)} B at {VA:#x})")
        finally:
            pk.screen()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("emulate", "on", "off", "preset", "state", "dump"))
    ap.add_argument("arg", nargs="?", default="tu3")
    args = ap.parse_args()
    if args.cmd == "emulate":
        emulate(args.arg)
    else:
        live_cmd(args.cmd, args.arg)


if __name__ == "__main__":
    main()
