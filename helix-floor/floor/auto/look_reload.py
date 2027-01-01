"""Hot-reload Look A's screen module (m4/look_panel.c) in RAM on an already-installed Look A Floor.

No flashing, gone on restart. Compiles look_panel.c for an inactive spare SDRAM slot, copies
running state (saved pointers, lifted flags, known widget positions, full_note, violet hooks,
amp_list pointers), verifies readback, and swaps every hook/pointer in one atomic interrupts-off
Cortex-M4 stub (~3 us).

Usage:
  python look_reload.py state [--worktree PATH]
  python look_reload.py on    [--worktree PATH] [--tag TAG] [--base-hxf PATH]
  python look_reload.py off   [--worktree PATH]
"""
import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile

# Spare SDRAM layout (all verified 0x55555555 boot-pattern on installed Look A Floor;
# well below look_boot 0x29F60000 and clear of read_local's 0x29F40000 buffer):
SLOTS = (
    (0x29F10000, 0x29F14000),  # Slot A: near 16 KB (..29F13FFF), far 64 KB (..29F23FFF)
    (0x29F28000, 0x29F2C000),  # Slot B: near 16 KB (..29F2BFFF), far 64 KB (..29F3BFFF)
)
NEAR_LIMIT = 0x4000
FAR_LIMIT = 0x10000
SWAP_STUB = 0x29F02500         # atomic swap code (<= 0x40 bytes)
SWAP_TABLE = 0x29F02540        # (addr, val) pairs (up to 64 pairs -> 0x200 bytes)
META_AT = 0x29F0E000           # backup metadata in spare SDRAM (cleared on reboot)
META_MAGIC = b"LRBK0001"

LDR_PC = bytes.fromhex("5ff800f0")      # ldr.w pc, [pc] (look_panel_live)
LDR_PC_PC = bytes.fromhex("dff800f0")   # ldr.w pc, [pc, #0] (violet_hooks)

# Header words inside look_panel (VA + off) to carry over across swaps
STATE_OFFSETS = (24, 28, 44, 48, 64, 72, 80, 88, 92, 100, 104, 112, 120, 124, 148, 152, 160)

# Violet colour setter hook addresses (look_panel.c violet_setter)
VIOLET_SETTERS = (
    ("violet_text", 0x2808E080),
    ("violet_slider", 0x2808DD50),
    ("violet_slider_dim", 0x2808DC90),
    ("violet_slider_mid", 0x2808DCC0),
    ("violet_rect", 0x2808EA84),
)

AL_VENEER = 0x29FA1800

SWAP_ASM = """
.syntax unified
.thumb
.global swap_stub
swap_stub:
    mrs     r3, primask
    cpsid   i
    ldr     r0, 2f
    ldr     r1, 3f
1:
    cbz     r1, 4f
    ldmia   r0!, {r2, r12}
    str     r12, [r2]
    subs    r1, #1
    b       1b
4:
    dsb     sy
    isb     sy
    msr     primask, r3
    bx      lr
.p2align 2
2:  .word %#x
3:  .word %d
"""


_SWAP_TEMPLATE = None


def assemble_swap_stub(table_addr, count):
    """Assemble the atomic swap stub once via zig cc, then fill its trailing (table_addr, count) literals."""
    global _SWAP_TEMPLATE
    if _SWAP_TEMPLATE is None:
        with tempfile.TemporaryDirectory() as d:
            s_path = os.path.join(d, "swap.s")
            o_path = os.path.join(d, "swap.o")
            b_path = os.path.join(d, "swap.bin")
            with open(s_path, "w") as f:
                f.write(SWAP_ASM % (0xDEADBEEF, 0xCAFEBABE))
            env = dict(os.environ, ZIG_LOCAL_CACHE_DIR=os.path.join(d, "l"),
                       ZIG_GLOBAL_CACHE_DIR=os.path.join(d, "g"))
            zig = [sys.executable, "-m", "ziglang"]
            subprocess.run(zig + ["cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4",
                                  "-c", s_path, "-o", o_path], check=True, env=env, timeout=120)
            subprocess.run(zig + ["objcopy", "-O", "binary", "-j", ".text", o_path, b_path],
                           check=True, env=env, timeout=120)
            raw = open(b_path, "rb").read()
        marker = struct.pack("<2I", 0xDEADBEEF, 0xCAFEBABE)
        assert raw.endswith(marker), f"unexpected swap stub layout: {raw.hex()}"
        _SWAP_TEMPLATE = raw[:-8]
    code = _SWAP_TEMPLATE + struct.pack("<2I", table_addr, count)
    assert len(code) <= SWAP_TABLE - SWAP_STUB, f"swap stub too big: {len(code)}"
    return code


def load_floor_modules(worktree):
    floor_dir = os.path.join(worktree, "helix-floor", "floor")
    auto_dir = os.path.join(floor_dir, "auto")
    for p in (floor_dir, auto_dir):
        if p not in sys.path:
            sys.path.insert(0, p)
    import look_panel as lp
    import amp_list as al
    return lp, al


def compile_look_panel(lp, va, far_va, tag="nam_note_violet_browse"):
    """Compile look_panel.c linked at arbitrary (va, far_va) -> (near_bytes, far_bytes, syms)."""
    browsing_too = bool(tag) and tag.endswith(lp.BROWSE_SUFFIX)
    base_tag = tag[:-len(lp.BROWSE_SUFFIX)] if browsing_too else tag
    defines = lp.VARIANTS[base_tag] if base_tag else ()
    defs = [f"-D{x}=1" for x in defines] + (lp.browsing_defs() if browsing_too else [])

    want_syms = ["known"]
    if "NAM_RAIL" in defines:
        want_syms += list(lp.AMP_LIST_PLACES)
    if "FULL_NOTE" in defines:
        want_syms += ["note_locked"]
    if "NAM_VIOLET" in defines:
        want_syms += ["violet_text", "violet_slider", "violet_slider_dim",
                      "violet_slider_mid", "violet_rect", "violet_hooked"]

    with tempfile.TemporaryDirectory() as d:
        ld, elf = os.path.join(d, "m.ld"), os.path.join(d, "m.elf")
        open(ld, "w").write(lp.LD % (va, far_va))
        open(os.path.join(d, "look_dial.h"), "w").write(lp.header(lp.prebuilt_tables()))
        open(os.path.join(d, "look_violet.h"), "w").write(lp.violet_header())
        env = dict(os.environ, ZIG_LOCAL_CACHE_DIR=os.path.join(d, "l"),
                   ZIG_GLOBAL_CACHE_DIR=os.path.join(d, "g"))
        zig = [sys.executable, "-m", "ziglang"]
        subprocess.run(
            zig + ["cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4", "-Os",
                   "-ffreestanding", "-fno-builtin", "-fno-sanitize=undefined",
                   "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", "-nostdlib",
                   "-g", f"-DVA={va:#x}", "-Wall", "-Werror", *defs,
                   "-I", d, "-Wl,-T," + ld, "-Wl,-e,entry", lp.SRC, "-o", elf],
            check=True, timeout=180, env=env,
        )
        raw = open(elf, "rb").read()
        near, far = _extract_parts(raw, va, far_va)
        syms = lp.elf_symbols(raw, want_syms)

    near += bytes(-len(near) % 4)
    far += bytes(-len(far) % 4)
    assert 0 < len(near) <= NEAR_LIMIT, f"near {len(near)} > {NEAR_LIMIT}"
    assert 0 < len(far) <= FAR_LIMIT, f"far {len(far)} > {FAR_LIMIT}"
    return near, far, syms


def _extract_parts(elf, va, far_va):
    shoff, = struct.unpack_from("<I", elf, 32)
    size, num = struct.unpack_from("<2H", elf, 46)
    out = {va: bytearray(), far_va: bytearray()}
    for i in range(num):
        _, kind, flags, addr, offset, length = struct.unpack_from("<6I", elf, shoff + size * i)
        if not (flags & 2) or not length:
            continue
        base = far_va if addr >= far_va else va
        assert addr >= base and kind in (1, 8), (hex(addr), kind)
        image = out[base]
        end = addr - base + length
        image.extend(bytes(max(0, end - len(image))))
        if kind == 1:
            image[addr - base:end] = elf[offset:offset + length]
    return bytes(out[va]), bytes(out[far_va])


def _is_known_entry(w):
    return w != 0 and (w & 0xFFFF) < 0xEC0 and 340 <= ((w >> 16) & 0x3FFF) <= 440


def find_known_in_near(near_bytes, base_va):
    """Find known[64] in a running look_panel near image by its distinctive widget entry format.
    Each nonzero entry: bits 0..15 offset < 0xEC0, bits 16..29 stock y in 340..440."""
    best = None
    for off in range(0x1800, len(near_bytes) - 256 + 1, 4):
        if off >= 4 and _is_known_entry(struct.unpack_from("<I", near_bytes, off - 4)[0]):
            continue  # inside an already-seen run, not its start
        words = struct.unpack_from("<64I", near_bytes, off)
        nz = [w for w in words if w != 0]
        if len(nz) < 12 or not all(_is_known_entry(w) for w in words[:10]):
            continue
        if all(_is_known_entry(w) for w in nz):
            assert best is None, f"ambiguous known[] match at {best:#x} and {base_va + off:#x}"
            best = base_va + off
    return best


def read_u32(reader, addr):
    return struct.unpack("<I", reader(addr, 4))[0]


LOCKED_PROLOGUE = bytes.fromhex("16b50020")  # fullnam_lock.py LOCKED: push {r1, r2, r4, lr}; movs r0, #0


def _find_note_locked_in_far(far_bytes, far_va, read_code_fn):
    """Locate note_locked (the single pointer to fullnam_lock's LOCKED in .far.data before note_text)."""
    end = far_bytes.find(b"Used by NAM Full\x00")
    assert end > 0, "note_text not found in far part (not a FULL_NOTE build?)"
    start = max(0, (end - 0x1000) & ~3)
    hits = []
    for o in range(start, end - 3, 4):
        w = struct.unpack_from("<I", far_bytes, o)[0]
        if 0x10000000 <= w < 0x10020000 and (w & 1):
            if read_code_fn(w & ~1, 4) == LOCKED_PROLOGUE:
                hits.append((far_va + o, w))
    assert len(hits) == 1, f"expected 1 note_locked pointer in far {start:#x}..{end:#x}, found {hits}"
    return hits[0][1]


def find_note_locked_in_hxf(hxf_path, far_va=0x29F90000):
    """Read the patched note_locked value (LOCKED | 1) from an installed .hxf image."""
    import test_look_panel as tlp
    segs = dict(tlp.segments(hxf_path))
    s0, s2 = segs[0x10000000], segs[0x28000000]
    off = 0x28156D20 - 0x28000000
    magic, cnt = struct.unpack_from("<2I", s2, off)
    assert magic == 0x3141414C, f"no Look A blob in {hxf_path}"
    p = off + 8
    for _ in range(cnt):
        a, wn = struct.unpack_from("<2I", s2, p)
        p += 8
        d = s2[p:p + wn * 4]
        p += wn * 4
        if a == far_va:
            return _find_note_locked_in_far(d, far_va, lambda addr, n: bytes(s0[addr - 0x10000000:addr - 0x10000000 + n]))
    raise RuntimeError(f"far part {far_va:#x} not found in {hxf_path}")


class Target:
    """Abstract memory/call interface shared by live Floor and Unicorn emulator."""

    def read_sdram(self, addr, n):
        raise NotImplementedError

    def read_local(self, addr, n):
        raise NotImplementedError

    def write(self, addr, data):
        raise NotImplementedError

    def call(self, addr, arg=0):
        raise NotImplementedError

    def read_any(self, addr, n):
        if 0x10000000 <= addr < 0x10100000:
            out = bytearray()
            for o in range(0, n, 0x1000):
                out += self.read_local(addr + o, min(0x1000, n - o))
            return bytes(out)
        return self.read_sdram(addr, n)


def inspect_active(tgt, lp, pl, al):
    """Inspect every Look A hook/pointer slot on tgt -> dict of current active state."""
    present = read_u32(tgt.read_sdram, pl.PRESENT_LITERAL)
    assert tgt.read_sdram(pl.PRESENT_LITERAL - 4, 4) == LDR_PC, "present trampoline missing"
    cur_va = (present & ~1) - lp.PRESENT_AT
    known_vas = {lp.VA: ("installed", lp.FAR_VA),
                 SLOTS[0][0]: ("slotA", SLOTS[0][1]),
                 SLOTS[1][0]: ("slotB", SLOTS[1][1])}
    assert cur_va in known_vas, f"present {present:#x} -> unexpected VA {cur_va:#x}"
    slot_name, cur_far = known_vas[cur_va]

    # Verify all 8 setter hooks
    hooks = {}
    for name, (at, off) in lp.HOOKS.items():
        head = tgt.read_sdram(at, 8)
        assert head[:4] == LDR_PC, f"setter {name} at {at:#x} not hooked: {head[:4].hex()}"
        got = struct.unpack_from("<I", head, 4)[0]
        want = (cur_va + off) | 1
        assert got == want, f"setter {name} target {got:#x} != expected {want:#x}"
        hooks[name] = (at + 4, off)

    # Verify node + fixed pointer slots
    node = read_u32(tgt.read_sdram, pl.NODE_AT)
    assert 0x28100000 <= node < 0x28200000 and node % 4 == 0 and read_u32(tgt.read_sdram, node + 12) == pl.HOME_VIEW
    fixed_slots = [
        ("present", pl.PRESENT_LITERAL, lp.PRESENT_AT),
        ("home_handler", node + 8, lp.HANDLER_AT),
        ("home_paint", node + 4, lp.HOME_AT),
        ("post", pl.POST_LITERAL, lp.POST_AT),
        ("text_val", pl.TEXT_LITERAL, lp.TEXT_AT),
    ]
    for idx, (at, _stock, view, mine_at, _old_at) in enumerate(pl.PAINTS):
        if view is not None:
            assert read_u32(tgt.read_sdram, at + 8) == view, f"PAINTS[{idx}] view mismatch"
        fixed_slots.append((f"paint_{idx}", at, mine_at))

    for label, at, off in fixed_slots:
        got = read_u32(tgt.read_sdram, at)
        want = (cur_va + off) | 1
        assert got == want, f"slot {label} at {at:#x} is {got:#x}, expected {want:#x}"

    # Active KEY_SLOTS (only swap those currently pointing at cur_va; 0 = view not opened yet)
    active_keys = []
    for at, stock, off in pl.KEY_SLOTS:
        got = read_u32(tgt.read_sdram, at)
        want = (cur_va + off) | 1
        assert got in (0, stock, want), f"key slot {at:#x} holds unexpected {got:#x}"
        if got == want:
            active_keys.append((at, off))

    # Violet setter hooks (optional: present if NAM_VIOLET)
    violet = {}
    if tgt.read_sdram(VIOLET_SETTERS[0][1], 4) == LDR_PC_PC:
        for name, at in VIOLET_SETTERS:
            head = tgt.read_sdram(at, 8)
            assert head[:4] == LDR_PC_PC, f"violet {name} at {at:#x} not LDR_PC_PC"
            got = struct.unpack_from("<I", head, 4)[0]
            assert cur_far <= (got & ~1) < cur_far + FAR_LIMIT and (got & 1), \
                f"violet {name} target {got:#x} outside {cur_far:#x}"
            violet[name] = (at + 4, got)

    # amp_list pointers (optional: present if AL_VENEER has LDR_PC_PC)
    al_info = None
    if tgt.read_sdram(AL_VENEER, 4) == LDR_PC_PC:
        al_pic_r4 = read_u32(tgt.read_sdram, AL_VENEER + 4) & ~1
        al_syms = al.load()[1]
        al_base = al_pic_r4 - al_syms["al_pic_r4"]
        al_data = al_base + al_syms["al_data"]
        al_words = {}
        al_block = tgt.read_any(al_data, 96)
        for k in ("SPIC", "NAMED", "PICTURED", "PON"):
            addr = al_data + al.D[k]
            val = struct.unpack_from("<I", al_block, al.D[k])[0]
            if k in ("SPIC", "PON"):
                assert cur_far <= (val & ~1) < cur_far + FAR_LIMIT and (val & 1), \
                    f"amp_list {k} {val:#x} outside {cur_far:#x}"
            else:
                assert cur_va <= val < cur_va + NEAR_LIMIT and (val & 1) == 0, \
                    f"amp_list {k} {val:#x} outside {cur_va:#x}"
            al_words[k] = (addr, val)
        al_info = {"al_data": al_data, "words": al_words}

    return {
        "slot": slot_name,
        "va": cur_va,
        "far": cur_far,
        "node": node,
        "hooks": hooks,
        "fixed_slots": fixed_slots,
        "active_keys": active_keys,
        "violet": violet,
        "amp_list": al_info,
    }


def read_meta(tgt):
    raw = tgt.read_sdram(META_AT, 4096)
    if raw[:8] != META_MAGIC:
        return None
    length = struct.unpack_from("<I", raw, 8)[0]
    assert 0 < length <= 4084, f"bad meta length {length}"
    return json.loads(raw[12:12 + length].decode("utf-8"))


def write_meta(tgt, obj):
    payload = json.dumps(obj, separators=(",", ":")).encode("utf-8")
    assert len(payload) <= 4084
    blob = META_MAGIC + struct.pack("<I", len(payload)) + payload
    blob += bytes(-len(blob) % 4)
    tgt.write(META_AT, blob)
    assert tgt.read_sdram(META_AT, len(blob)) == blob, "meta readback failed"


def reload_on(tgt, lp, pl, al, tag="nam_note_violet_browse", base_hxf=None, precompiled=None):
    """Compile (or use precompiled) m4/look_panel.c, upload to inactive SDRAM slot, and swap atomically."""
    cur = inspect_active(tgt, lp, pl, al)
    meta = read_meta(tgt)

    # Pick inactive slot
    target_va, target_far = SLOTS[1] if cur["va"] == SLOTS[0][0] else SLOTS[0]
    target_slot = "slotB" if target_va == SLOTS[1][0] else "slotA"

    if precompiled is not None:
        p_va, p_far, near_raw, far_raw, syms = precompiled
        assert (p_va, p_far) == (target_va, target_far), "precompiled slot mismatch"
    else:
        near_raw, far_raw, syms = compile_look_panel(lp, target_va, target_far, tag=tag)
    near = bytearray(near_raw)
    far = bytearray(far_raw)

    # Read current module header (256 bytes) + known[64]
    cur_head = tgt.read_any(cur["va"], 256)
    for off in STATE_OFFSETS:
        near[off:off + 4] = cur_head[off:off + 4]

    # Locate and copy known[64]
    if meta and cur["slot"] != "installed" and "cur_known" in meta:
        cur_known_addr = meta["cur_known"]
        known_bytes = tgt.read_any(cur_known_addr, 256)
    else:
        # Read installed near code to find known[64]
        inst_len = min(lp.CODE_LIMIT, 0x2AC0)
        inst_near = tgt.read_any(cur["va"], inst_len)
        cur_known_addr = find_known_in_near(inst_near, cur["va"])
        known_bytes = inst_near[cur_known_addr - cur["va"]:cur_known_addr - cur["va"] + 256] if cur_known_addr else None

    if known_bytes is not None:
        ko = syms["known"] - target_va
        near[ko:ko + 256] = known_bytes

    # Carry over note_locked (if FULL_NOTE)
    note_locked_val = 0
    if "note_locked" in syms:
        if meta and "note_locked_val" in meta:
            note_locked_val = meta["note_locked_val"]
        elif base_hxf and os.path.exists(base_hxf):
            note_locked_val = find_note_locked_in_hxf(base_hxf)
        else:
            live_far = tgt.read_sdram(cur["far"], FAR_LIMIT)
            note_locked_val = _find_note_locked_in_far(live_far, cur["far"], tgt.read_any)
        no = syms["note_locked"] - target_far
        struct.pack_into("<I", far, no, note_locked_val)

    # Mark violet_hooked = 1 (we swap the 5 violet setter targets atomically below)
    if "violet_hooked" in syms and cur["violet"]:
        vo = syms["violet_hooked"] - target_va
        near[vo] = 1

    # Snapshot original installed pointers on the very first reload from installed
    if meta is None:
        assert cur["slot"] == "installed", "no backup metadata in SDRAM while not on installed slot"
        meta = {
            "orig_va": lp.VA,
            "orig_far": lp.FAR_VA,
            "orig_known": cur_known_addr,
            "note_locked_val": note_locked_val,
            "orig_violet": {k: v[1] for k, v in cur["violet"].items()},
            "orig_al": {k: [addr, val] for k, (addr, val) in cur["amp_list"]["words"].items()} if cur["amp_list"] else {},
        }

    # Build the atomic swap list: [(addr, new_word), ...]
    pairs = []
    for _name, (lit_addr, off) in cur["hooks"].items():
        pairs.append((lit_addr, (target_va + off) | 1))
    for _label, slot_addr, off in cur["fixed_slots"]:
        pairs.append((slot_addr, (target_va + off) | 1))
    for slot_addr, off in cur["active_keys"]:
        pairs.append((slot_addr, (target_va + off) | 1))
    if cur["violet"]:
        assert all(k in syms for k, _ in VIOLET_SETTERS), "compiled variant lacks NAM_VIOLET symbols"
        for name, _at in VIOLET_SETTERS:
            lit_addr = cur["violet"][name][0]
            pairs.append((lit_addr, syms[name] | 1))
    if cur["amp_list"]:
        assert all(k in syms for k in ("card_picture", "named", "pictured", "picture_of_name")), \
            "compiled variant lacks NAM_RAIL symbols"
        al_map = {
            "SPIC": syms["card_picture"] | 1,
            "NAMED": syms["named"],
            "PICTURED": syms["pictured"],
            "PON": syms["picture_of_name"] | 1,
        }
        for k, new_val in al_map.items():
            pairs.append((cur["amp_list"]["words"][k][0], new_val))

    # 1. Write new near & far binaries to inactive slot and verify readback
    near_b, far_b = bytes(near), bytes(far)
    tgt.write(target_va, near_b)
    tgt.write(target_far, far_b)
    assert tgt.read_sdram(target_va, len(near_b)) == near_b, "near readback mismatch: aborted before swap"
    assert tgt.read_sdram(target_far, len(far_b)) == far_b, "far readback mismatch: aborted before swap"

    # 2. Write swap table and stub, verify readback
    table_bytes = b"".join(struct.pack("<2I", a, v) for a, v in pairs)
    stub_bytes = assemble_swap_stub(SWAP_TABLE, len(pairs))
    tgt.write(SWAP_TABLE, table_bytes)
    tgt.write(SWAP_STUB, stub_bytes)
    assert tgt.read_sdram(SWAP_TABLE, len(table_bytes)) == table_bytes, "swap table readback mismatch"
    assert tgt.read_sdram(SWAP_STUB, len(stub_bytes)) == stub_bytes, "swap stub readback mismatch"

    # 3. Save metadata before swapping
    meta["cur_slot"] = target_slot
    meta["cur_known"] = syms["known"]
    meta["near_md5"] = hashlib.md5(near_raw).hexdigest()
    meta["far_md5"] = hashlib.md5(far_raw).hexdigest()
    write_meta(tgt, meta)

    # 4. Execute atomic swap (~3 us interrupts-off)
    tgt.call(SWAP_STUB)

    # 5. Verify post-swap state
    after = inspect_active(tgt, lp, pl, al)
    assert after["va"] == target_va and after["far"] == target_far
    return {
        "from": cur["slot"],
        "to": target_slot,
        "va": hex(target_va),
        "far": hex(target_far),
        "near_len": len(near_b),
        "far_len": len(far_b),
        "swapped_words": len(pairs),
        "known_copied": known_bytes is not None,
        "note_locked": hex(note_locked_val),
    }


def reload_off(tgt, lp, pl, al):
    """Atomically revert all Look A hooks/pointers back to the installed 0x1008E540 / 0x29F90000."""
    cur = inspect_active(tgt, lp, pl, al)
    if cur["slot"] == "installed":
        return {"status": "already installed"}
    meta = read_meta(tgt)
    assert meta is not None, "no backup metadata in SDRAM; power cycle to restore installed Look A"
    orig_va = meta["orig_va"]

    # Copy live runtime header state (LIFTED, GS_ON, PL_ON, ML_ON, DRAWN) back to installed VA
    cur_head = tgt.read_sdram(cur["va"], 256)
    pairs = []
    for off in (28, 48, 92, 104, 124):
        pairs.append((orig_va + off, struct.unpack_from("<I", cur_head, off)[0]))

    for _name, (lit_addr, off) in cur["hooks"].items():
        pairs.append((lit_addr, (orig_va + off) | 1))
    for _label, slot_addr, off in cur["fixed_slots"]:
        pairs.append((slot_addr, (orig_va + off) | 1))
    for slot_addr, off in cur["active_keys"]:
        pairs.append((slot_addr, (orig_va + off) | 1))
    for name, _at in VIOLET_SETTERS:
        if name in cur["violet"]:
            pairs.append((cur["violet"][name][0], meta["orig_violet"][name]))
    for k, (addr, val) in meta.get("orig_al", {}).items():
        pairs.append((addr, val))

    table_bytes = b"".join(struct.pack("<2I", a, v) for a, v in pairs)
    stub_bytes = assemble_swap_stub(SWAP_TABLE, len(pairs))
    tgt.write(SWAP_TABLE, table_bytes)
    tgt.write(SWAP_STUB, stub_bytes)
    assert tgt.read_sdram(SWAP_TABLE, len(table_bytes)) == table_bytes
    assert tgt.read_sdram(SWAP_STUB, len(stub_bytes)) == stub_bytes

    tgt.call(SWAP_STUB)

    after = inspect_active(tgt, lp, pl, al)
    assert after["slot"] == "installed"
    return {"from": cur["slot"], "to": "installed", "swapped_words": len(pairs)}


class LiveTarget(Target):
    def __init__(self, poke, peek, read_local_fn):
        self.p = poke
        self.pk = peek
        self._read_local = read_local_fn
        self._win_cache = {}  # base -> 768 KB bytes; cleared on any write/call

    def _invalidate(self):
        self._win_cache.clear()

    def read_sdram(self, addr, n):
        LO, HI, FRAME = 0x28000000, 0x2A000000, 480 * 1600
        out, a = bytearray(), addr
        while len(out) < n:
            # Reuse an already-cached window that covers `a` if one exists
            data = None
            for base, buf in self._win_cache.items():
                if base <= a < base + len(buf):
                    data = buf
                    break
            if data is None:
                base = a & ~((1 << 17) - 1)
                if base + FRAME > HI:
                    base = (HI - FRAME) & ~((1 << 17) - 1)
                data = self.pk.window(base)
                self._win_cache[base] = data
            off = a - base
            take = min(n - len(out), len(data) - off)
            out += data[off:off + take]
            a += take
        return bytes(out)

    def read_local(self, addr, n):
        self._invalidate()
        return self._read_local(self.p, self.pk, addr, n)

    def write(self, addr, data):
        self._invalidate()
        if not self.p.bulk:
            self.p.enable_bulk()
        self.pk.screen()
        self.p.write_bulk(addr, data) if len(data) >= 32 else self.p.write(addr, data)

    def call(self, addr, arg=0):
        self._invalidate()
        self.pk.screen()
        self.p.call(addr, arg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("state", "on", "off"))
    ap.add_argument("--worktree", default=os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
    ap.add_argument("--tag", default="nam_note_violet_browse")
    ap.add_argument("--base-hxf", default=None)
    args = ap.parse_args()

    lp, al = load_floor_modules(args.worktree)
    import floor_peek
    import floor_poke
    import look_header_live as hl
    import look_panel_live as pl

    base_hxf = args.base_hxf
    if base_hxf is None:
        live_json = os.environ.get("HX_LIVE_JSON", "")
        if live_json.endswith(".live.json") and os.path.exists(live_json[:-10]):
            base_hxf = live_json[:-10]

    # Pre-warm swap stub assembly offline before opening USB (avoid >4s heartbeat timeout)
    if args.cmd in ("on", "off"):
        assemble_swap_stub(SWAP_TABLE, 0)
    precompiled = None
    if args.cmd == "on":
        # Phase 1: brief USB peek to see which slot is active, then close before zig compile
        with floor_poke.Poke() as p:
            pk = floor_peek.Peek(p.ctl)
            try:
                present = read_u32(pk.read, pl.PRESENT_LITERAL)
                cur_va = (present & ~1) - lp.PRESENT_AT
            finally:
                pk.screen()
        target_va, target_far = SLOTS[1] if cur_va == SLOTS[0][0] else SLOTS[0]
        near_raw, far_raw, syms = compile_look_panel(lp, target_va, target_far, tag=args.tag)
        precompiled = (target_va, target_far, near_raw, far_raw, syms)

    with floor_poke.Poke() as p:
        pk = floor_peek.Peek(p.ctl)
        tgt = LiveTarget(p, pk, hl.read_local)
        try:
            if args.cmd == "state":
                info = inspect_active(tgt, lp, pl, al)
                meta = read_meta(tgt)
                print(json.dumps({
                    "slot": info["slot"],
                    "va": hex(info["va"]),
                    "far": hex(info["far"]),
                    "violet": bool(info["violet"]),
                    "amp_list": bool(info["amp_list"]),
                    "active_keys": len(info["active_keys"]),
                    "meta_slot": meta.get("cur_slot") if meta else None,
                }, indent=2))
            elif args.cmd == "on":
                res = reload_on(tgt, lp, pl, al, tag=args.tag, base_hxf=base_hxf, precompiled=precompiled)
                print(json.dumps(res, indent=2))
            elif args.cmd == "off":
                res = reload_off(tgt, lp, pl, al)
                print(json.dumps(res, indent=2))
        finally:
            pk.screen()


if __name__ == "__main__":
    main()
