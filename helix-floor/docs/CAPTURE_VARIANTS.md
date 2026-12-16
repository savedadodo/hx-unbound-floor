# One capture, one number: ways to make room (#76 part 3)

Design note, read from the code and docs only. Nothing here was built or run on a Floor.

## What the store does today (`floor/nam_store.py`)

- Numbers 1..128 are files 1..128 of an rJFS volume at eMMC sector `0x3C0000`; file 0 is the descriptor. Each file is
  `SPF = 0x100` sectors = 131,072 B, split into two safety copies of `COPY_BYTES` = 65,524 B.
- One number holds **one** file with **one** kind in its header (Full, Lite, Pedal; for Lite also the layer byte 0 / 16 / 14).
  Sizes: Full 48,556 B (128 header + 48,428 payload), each Lite or Pedal file 8,320 B.
- `store_read_lite(idx, dst)` already hands back `kind | layer << 8` for the file at `idx`.
- The store ends at `END_SEC = 0x3C8100`. `FIRMWARE_MAP.md` lists the sectors from there up to the picture store at
  `0x400000` (the gap `0x3b7607..0x400000` is past every partition) as unused.

The map's "unused" rests on about 80 sampled points that read as zeros on one Floor (2026-11-14), not on a scan of the
range. So the room limit looks like the copy size, not the eMMC (the gap above the store is about 233,000 sectors, 114 MB),
On 2026-12-16 a read-only scan of 255 samples (64 sectors every 0x200 sectors, `0x3C8100` to `0x3E7D00`, one eighth of
the range, on a build without the NAM store) read all zeros: no data found. That is a sample, not proof every sector is free.

## Why the sums in the issue come out as they do

Full + two Lite = 48,556 + 2 x 8,320 = 65,196 (fits, 328 spare). Full + A2 Lite + Lite 16 + Lite 14 = 73,516 (7,992 over).
The three Lite payloads are each 2,048 float words of different weights, so tighter packing does not shrink them unless
the kernel reads a smaller format (not checked, and it would change the DSP code). Packing is the weakest of the three ways.

## Ways to do it

**A. Bigger files (`SPF` 0x100 -> 0x200).** Copy size 131,060 B: room for Full + four Lite versions. Every file moves
(file f starts at `BASE_SEC + f * SPF`), so existing stores need a migration, and a power cut during it is the risk.
Safer variant: a new store at a new base (for example `0x3D0000`, 66,048 sectors, ends `0x3E0200`), copy number by number,
clear the old one last (the way `CLEAR_OLD` treats the format 1 store today). Needs the address constants, the cache-window
assert, the descriptor format and the editor's reading of the geometry to change together.

**B. One file per variant, same file size (recommended).** Keep `SPF` and the file format. Give each number five
variant files: file `n` (as today), then `n + 128 * k` for k = 1..4 (Full, Lite, Lite 16, Lite 14, Pedal by a fixed order).
Files in use: 1 + 5 x 128 = 641, ending at sector `0x3C0000 + 641 x 0x100 = 0x3E8100`, still 24,000+ sectors below
`0x400000`. The "list" is the index arithmetic, so no new on-card structure and no new commit logic.
- Existing v0.10.0 stores keep working untouched: the files are where they were. Only the descriptor changes (NF 129 ->
  641), and a firmware that reads the old descriptor simply sees no variants. A build that does not know the new
  descriptor sees a foreign store and does not mount it, so a downgrade needs the descriptor put back (to check).
- A block of kind K on Model n reads file `n + 128 * variant(K)` first; if that is empty it may fall back to file n when
  file n's header has the same kind and layer (that is exactly what v0.10.0 users have).
- The editor sends one capture as up to five commits under one number; command `0x13` needs the variant (or the kind and
  layer) to choose the file, and LIST needs to report which variants exist per number. The capture pictures stay per number.
- Cost: more eMMC (80 MB of the gap) and more commits for a full set; each file is still a small power-cut-safe write.

**C. One file per number with an entry table inside.** Needs A's bigger file anyway, and a new in-file format with its own
CRC and partial-update rules. More code than B for the same result.

## What a block plays when its version is missing

What the code shows today: `store_read_lite` answers -61 for a file that is not a Lite / Pedal (a Full is AFB's) and -60 for an
empty one, and `nam_afb.s` clears the DSP's stale bit for a number that is not a Lite. It also treats a kind 2 file with any
layer byte as a ready Lite, so a Lite block does not check the layer against the block. What a block then sounds like (silent
or bypassed) was **not** read or run. Suggestion: make a missing version play nothing and show the missing version in the editor's capture list and on the Floor's name line, rather than play
a different net at the wrong DSP cost. A fallback from a Lite block to the Full's number is not possible (different kernel).

## To check before anyone writes code

1. Read the rest of `0x3C8100..0x3E8100` if full coverage is wanted (1/8 sampled, all zeros; the stock firmware's use of the gap is unknown).
2. `desc_check` behaviour on a longer descriptor in the older firmware (downgrade).
3. The size of the change in `nam_store_cmd.s` / `nam_store_emmc.s` for `f = idx - (LO-1)` plus the variant offset, and in
   the editor's `floor_capture`.
