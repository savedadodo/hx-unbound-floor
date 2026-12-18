# Firmware map: open unknowns

This is the list of things we still do not know about the Floor's firmware, gathered from ten readers who each went
through one part of the map. Their 181 questions are merged here into one ranked list. Questions that were really
stale comments or plain to-dos have been left out, because they are answered already or only need someone to fix a
line of text. The list is in rank order: first the questions where a wrong guess could freeze a Floor, brick it or
lose a player's data, then the ones that hold up planned work (headnoodle's settings PRs #38 and #39 against Look A's
setting IDs, room for modules before Look A's header, the DSP budget), then everything else. Each entry says what the
answer would unlock, how to find it, and what it needs. "Offline reading" means someone can read the stock firmware
image or our own code at a desk. "Emulator" means it can be tried in our emulator. "A Floor" means someone must run
something on a real unit, and it needs the owner's go-ahead first. "The boot loader image" means a copy of the Floor's boot
loader, which is not inside the firmware file. "A person" means a decision or a fact only that person has. Where a
source says something is a guess, it is still a guess here. Look A is savedadodo's work; the settings framework
and `NAM_TABLES_SDRAM` are headnoodle's.

## Could hurt a Floor or its data

1. **Does the boot loader cap segment sizes, or use bank-0 RAM above `0x10011870`, while it loads the firmware?**
   - **Why it matters / what it unlocks:** Decides whether the seg0 cave can safely be filled up to `0x10020000`. The
     fullest cave booted so far is not recorded (the SM mix leaves 16 B).
   - **How to answer:** Boot a build whose cave ends at `0x1001fff0` or fuller and record it; or read the boot loader.
   - **Needs:** A Floor, or the boot loader image (not in the `.hxf`; only a hardware dump would give it).
   - **Source:** helix-floor/docs/FINDINGS.md:73; FINDINGS.md:73, :442.

2. **Is the seg0 local-SRAM cave from `0x10011870` really free at run time?**
   - **Why it matters / what it unlocks:** The old NAM2 patches and tables live there. A stock user would corrupt them,
     or be corrupted by them.
   - **How to answer:** Find every stock reference, or watch the range over a long session.
   - **Needs:** Offline reading (static scan); a Floor for the watch.
   - **Source:** helix-floor/docs/FINDINGS.md:629.

3. **Does stock code use local SRAM after segment 1 (`0x1008ba38`..`0x10092000`) at run time?**
   - **Why it matters / what it unlocks:** The Focus reader, clock-stop wrappers (`0x1008c0ac`), unbound info, the
     mirror and IR filter on extras builds, and Look A's header (`0x1008cd00`) all sit there. A stock use would corrupt
     them.
   - **How to answer:** Watch the range over a long play session on a unit (suggested, not found done), or prove no
     stock reference reaches it.
   - **Needs:** A Floor; a static reference scan can be done offline first.
   - **Source:** FINDINGS.md:976, 1006; FINDINGS.md:976, :1000.

4. **Is the top of SDRAM that our tools and Look A use (`0x29900000`..`0x2a000000`) really never touched by stock?**
   - **Why it matters / what it unlocks:** Every picture-store buffer, unbound info, the dev area, Look A's state and
     `0x29f68000`..`0x29f70000` rely on it. It has only been seen holding the memory-test pattern after start-up, and
     `watch_range.py` is cited but is not in the repo.
   - **How to answer:** A static proof that no stock code or allocator reaches it; peek `0x29fa17e0`..`0x2a000000`
     after long use on a Look A unit and compare with the pattern.
   - **Needs:** Offline reading for the proof; a Floor for the peek.
   - **Source:** FINDINGS.md:936; look_panel.c:1080; look_panel.py:22.

5. **How large is the SDRAM, and where does it end?**
   - **Why it matters / what it unlocks:** Confirms that `0x29822b44`..`0x2a000000` exists on every Floor. Everything in
     item 4 assumes it.
   - **How to answer:** Read the boot loader's memory-controller set-up, or probe on a Floor.
   - **Needs:** A Floor, or the boot loader image.
   - **Source:** an earlier investigation (not in the repository).

6. **Where do the stacks of the three struct-fed RTOS task-create sites (`0x100060ec`, `0x280e943a`, `0x280f7e76`)
   come from?**
   - **Why it matters / what it unlocks:** It is the last unproven way stock could place memory outside its static
     sections, and so on top of our modules.
   - **How to answer:** Trace the writers of the stack fields back to their source.
   - **Needs:** Offline reading.
   - **Source:** an earlier investigation (not in the repository).

7. **Is the area used by `NAM_TABLES_SDRAM` (the Entry 2 DSP-image copy at the start of segment 2, tables at
   `0x28001000`) really unused, including by update and recovery paths?**
   - **Why it matters / what it unlocks:** headnoodle's flag frees about 55 KB; a stock use would corrupt the tables.
     The aim is to confirm `0x28000000`..`0x28001000` stays untouched and `0x28001000` is clear.
   - **How to answer:** Find the reset literals in stock Entry 0 that point into `0x28000000`..`0x28001000`; read the
     update paths; install another firmware over a flag-on build and back to stock.
   - **Needs:** Offline reading; a Floor for the install round trip.
   - **Source:** FINDINGS.md:72.

8. **Does the boot check entry lengths against the partition sizes, and how big is Entry 2's slot?**
   - **Why it matters / what it unlocks:** FINDINGS.md:463 says it checks; :949 says Entry 2 ran 13 sectors over
     without harm; :963 allows a spill to `0x40d` sectors while the partition guard allows none; :15 says "~1 MiB,
     unverified" against the table's `0x400` sectors (512 KiB). It decides whether an over-sized Entry 2 fails safe or
     silently overwrites the next sectors. Entry 2 is the tightest entry (5,316 B spare plain, 4,804 B pedal-only).
   - **How to answer:** Re-read `0x281135f0` and `0x28113644` in the stock image and say which entries they cover.
   - **Needs:** Offline reading.
   - **Source:** FINDINGS.md:463, 955; FINDINGS.md:969; partition_guard.py:9-11; FINDINGS.md:15.

9. **Does any stock path (update, recovery, user factory reset) use the eMMC areas outside the partition table where
   our stores sit (`0x400000`, `0x440000`, `0x460000`)?**
   - **Why it matters / what it unlocks:** Our picture, icon and background stores could be overwritten, or could
     overwrite stock data. It also tells players whether a reset means a 30-minute re-send.
   - **How to answer:** Static read of the updater and restore sector users (only a zero-read scan exists); the owner
     runs a factory reset on a Floor with a store and reads `0x400000` and `0x45fff0` (`floor_look.py status`).
   - **Needs:** Offline reading; a Floor, and a person (the owner) to run the reset.
   - **Source:** FINDINGS.md:954, :953; PICTURE_STORE.md; FINDINGS.md has no factory reset recorded.

10. **Where exactly are the user IR store, the preset store and the global settings on the eMMC?**
    - **Why it matters / what it unlocks:** Would let a guard or backup protect user data, and settles what FOCUS11
      overwrote on 2026-11-15 (including whether Sample Rate was also reset).
    - **How to answer:** Trace the IR import and preset save paths in the stock main program to their sector
      constants. A blind literal scan gives 2,221 hits, which is too noisy.
    - **Needs:** Offline reading.
    - **Source:** FINDINGS.md:967.

11. **When is the Global Settings store written to flash, and in which partition and file path? Does a change survive a
    sudden power-off?**
    - **Why it matters / what it unlocks:** Says whether a setting change is safe against a power cut, and where a
      backup tool could read settings. The map marks the current answer as a guess.
    - **How to answer:** Follow the setter's dirty bytes and the file writer from `0x280fa8e8` / `0x281121e8`; then a
      power-cut test.
    - **Needs:** Offline reading; then a Floor.
    - **Source:** an earlier investigation (not in the repository).

12. **Did the 22 Global Settings lost on savedadodo's Floor after installing Look A come from the firmware install's own
    "restore select factory settings" (FINDINGS.md:909), or from something Look A does?**
    - **Why it matters / what it unlocks:** Whether Look A can damage user settings. The Look A web page tells players to note
      their Global Settings first, so players may blame Look A.
    - **How to answer:** Install a build without Look A and compare settings before and after, noting all pages first.
    - **Needs:** A Floor.
    - **Source:** FINDINGS.md:909; floor-web/index.html:88.

13. **Does the stock partition table's one-sector overlap (partition 12's last data sector `0x12090c` is partition 11's
    header) matter?**
    - **Why it matters / what it unlocks:** If Entry 12 ever grew to its full size an install would overwrite partition
      11's header; the guard allows up to the full size. Entry 12 is 27,988 of 81,920 B today.
    - **How to answer:** Check how stock reads partition 11's header sector, and whether Entry 12 can grow.
    - **Needs:** Offline reading.
    - **Source:** an earlier investigation (not in the repository).

14. **Does every Helix Floor's eMMC have `0x760000` sectors?**
    - **Why it matters / what it unlocks:** The PC tools hard-code it as the card end; a smaller card would only fail at
      the firmware's own bounds check.
    - **How to answer:** Read the card struct's `+0x250` on another Floor, or have the tools read it live.
    - **Needs:** A Floor (savedadodo's, per the source).
    - **Source:** FINDINGS.md:937; helix-floor/floor/auto/floor_emmc.py:49, 58.

15. **Where should `floor_sharc.py`'s dev image area (`0x29a00000`, up to 1.06 MiB) go, given it lies on the icon store's
    RAM copy (`0x29a00000`..`0x29f00000`) that the picture module reads at every paint?**
    - **Why it matters / what it unlocks:** On a build with the picture store, `stage` overwrites loaded icons (garbage
      or wild frame writes, so a possible freeze), or a first icon load overwrites a staged DSP image. No free 1.06 MiB
      remains above `0x29900000` on such a build.
    - **How to answer:** Refuse `stage` when `0x29a00000` holds "HXPI", or move the image, or document that the tools
      never run together.
    - **Needs:** Offline reading and a code change; a person (the owner) to choose.
    - **Source:** FINDINGS.md:1023; m4/focus_emmc.s:53-57; floor_sharc.py:29.

16. **`clk_fix.py` and `floor_sharc.py` (and the uncommitted-loader `probe_param.s`) share RAM at `0x29f03000`. Move one?**
    - **Why it matters / what it unlocks:** Using one after the other runs the wrong code: a crash at the next MIDI
      clock stop, or when the spawned task wakes (10 s). A revived `probe_param` loader would hit the same block.
    - **How to answer:** Give `clk_fix` its own block (the source suggests `0x29f04000`..`0x29f04208`) and add a
      free-pattern check before every stub upload; retire or move `probe_param.s`.
    - **Needs:** Offline reading and a code change; a person (the owner) for `probe_param.s`.
    - **Source:** auto/clk_fix.py:13, 49; auto/floor_sharc.py:26; m4/probe_param.s:2, 11.

17. **Should `floor_ram_art.py` refuse to run on builds with the picture module or unbound info?**
    - **Why it matters / what it unlocks:** It fills `0x29900000`..`0x29eff800` and writes a jump over meter+1082
      unchecked; on such builds the installed code reads and writes inside its blob (garbage icons, wild writes,
      corrupted pictures after a `0x4f` query).
    - **How to answer:** Refuse when `live.json` names the focus module or command `0x4f`, or retire the tool.
    - **Needs:** Offline reading and a code change.
    - **Source:** helix-floor/floor/auto/floor_ram_art.py:21-60.

18. **Is `io_meter_live.py`'s copy target `0x29e10000`..`0x29e20000` safe, given it is not pattern-checked and lies
    inside the icon store's largest range?**
    - **Why it matters / what it unlocks:** With an icon store over 8,310 picture sectors it overwrites icon pixels
      until a power cycle.
    - **How to answer:** Apply the free check to the target too, or move it above Look A and shorten it: the 64 KB copy
      cannot go at `0x29fb0000`, which lies in NAM Full's fallback block (`0x29fa8000`..`0x29fe0000`, used only if the top
      block, `0x29fc0000`..`0x29ff8000`, the one in use, proves not free). Only `0x29fa17e0`..`0x29fa8000` (26,656 B) is free of Look A and of both of NAM Full's
      ranges.
    - **Needs:** Offline reading and a code change.
    - **Source:** helix-floor/floor/auto/io_meter_live.py:20-49.

19. **Should Look A's `GEQ_STATE` (`0x29fa0000`..`0x29fa17e0`) be reserved in the map and the tools?**
    - **Why it matters / what it unlocks:** It is missing from `look_a.json` parts and from `floor_emmc.py`'s Look A
      extent ("to `0x29fa0000`"); `floor_poke.py` and FINDINGS still call the whole top free. The next tool to pick
      "free" RAM there repeats the 2026-12-02 freeze pattern.
    - **How to answer:** List it in the map and `look_a.json`, extend the reserved range, update the docstrings.
    - **Needs:** Offline reading and a code change; a person (the owner) to decide.
    - **Source:** floor/auto/floor_emmc.py:19; m4/look_panel.c:1080; auto/floor_poke.py:13-14.

20. **Is the SHARC-side DDR2 gap `0x30dac0`..`0x328000` (moved Heap 6, kernel tables) really unused by stock SHARC code
    at run time?**
    - **Why it matters / what it unlocks:** A stock writer there would corrupt Heap 6 or the NAM tables intermittently.
    - **How to answer:** Read the SHARC code for dynamic addresses into that range; a long soak on a unit.
    - **Needs:** Offline reading; a Floor for the soak.
    - **Source:** FINDINGS.md:434, :462.

21. **Is the registry record's instance size (`0x58a` / `0x1be`) safe with the `0x822` init handler, which declares
    `0x91` / `0xd`?**
    - **Why it matters / what it unlocks:** If the init handler assumes its own layout it could write into NAM instance
      memory.
    - **How to answer:** Decode handler `0x61343a`.
    - **Needs:** Offline reading.
    - **Source:** FINDINGS.md:433.

22. **Who unmasks P9I (EP DMA channel 0 interrupt) on the Floor, and can a Line 6 interrupt routine start a channel 0
    transfer while a NAM call has P9I masked?**
    - **Why it matters / what it unlocks:** `P9_SHARE` assumes no stock channel 0 transfer during the call; a collision
      would corrupt audio or hang.
    - **How to answer:** Find the `LIRPTL` write (not a bit-set/immediate form) and the vector `0xf` handler in Entry 2.
    - **Needs:** Offline reading.
    - **Source:** FINDINGS.md:583-584.

23. **What is the mechanism of the stock value-text recursion on a spare setting ID?**
    - **Why it matters / what it unlocks:** Every new setting must give value strings or the Floor freezes. Knowing why
      would show whether a cheaper guard exists.
    - **How to answer:** Disassemble `0x280941c0` and its table `0x280941ec` for a spare ID in the stock image.
    - **Needs:** Offline reading.
    - **Source:** look_panel.c:3391.

24. **What does the unit do with presets over the block caps (more than 2 big-slot blocks per DSP), and which SHARC slot
    does a new block bind to when none fits?**
    - **Why it matters / what it unlocks:** Whether an over-cap or old shared preset is merely silent in one block or
      fails a whole path graph. It may also explain why a Cab Dual played beside 2 amps on test2b. Over-cap presets load
      unchecked today; only `check_presets.py` flags them offline.
    - **How to answer:** Disassemble the SHARC bind and allocator code (no decoder in the project); load such a preset.
    - **Needs:** Offline reading; a Floor.
    - **Source:** FINDINGS.md:329, :426, :500; :323, :469.

25. **Why did the Floor hang at 2026-11-11 10:42 on the PAIR kernel?**
    - **Why it matters / what it unlocks:** An unexplained hang on the shipped kernel.
    - **How to answer:** Reproduce a MIDI program change into another setlist followed by USB control.
    - **Needs:** A Floor.
    - **Source:** FINDINGS.md:841, :839.

26. **Why do many back-to-back USB host sessions, a fast IR export plus preset select burst, an Undo (issue #21), or a
    07D snapshot trial wedge or freeze the Floor?**
    - **Why it matters / what it unlocks:** Editor and tool stability, and fewer power cycles. These may be one cause or
      several; that is not known.
    - **How to answer:** Instrumented session tests compared with stock HX Edit pacing; trace the Undo's USB traffic;
      repeat with a Floor-only capture.
    - **Needs:** A Floor.
    - **Source:** FINDINGS.md:794, :955.

27. **Does the firmware's DSP boot keep pointers to the stream objects at `0x29f05020`..`0x29f050a0` after it returns?**
    - **Why it matters / what it unlocks:** It would make `floor_sharc`'s control block a permanent claim, not a
      call-only one.
    - **How to answer:** Read `0x100059e0` and the link driver in the stock image.
    - **Needs:** Offline reading.
    - **Source:** helix-floor/floor/m4/sharc_ramboot.s:9-12.

28. **Can the firmware enforce the RAM-only rule of the poke (`fm_peekset` accepts any address)?**
    - **Why it matters / what it unlocks:** A wrong host pointer could write peripheral registers.
    - **How to answer:** There is room for an address check in the mirror module; add and test it.
    - **Needs:** Offline reading; emulator.
    - **Source:** FINDINGS.md:1005.

29. **Should the firmware range-check the picture store header's own first sectors and the picture indexes?**
    - **Why it matters / what it unlocks:** A corrupt header can make the picture routines read any card sector into
      their caches (reads only, sizes capped). A check would keep them inside the store.
    - **How to answer:** Decide the rule, add checks in `m4/focus_emmc.s` and cases in `test_focus_emmc.py` and
      `test_block_icons.py`.
    - **Needs:** A person (the owner) to decide; then emulator.
    - **Source:** m4/focus_emmc.s:110, 703-704, 799-800.

## Blocks planned work

30. **Is there room for new modules before Look A's header at `0x1008cd00`?**
    - **Why it matters / what it unlocks:** Look A's header is savedadodo's. SPM ends segment 1 at `0x1008ccf8`
      (8 B left) and SPM plus `NAM_IR_FILTER` exactly at `0x1008cd00` (0 B). headnoodle's settings module (#38/#39)
      overruns it in the Look A mixes (ML over by 132 B, PML by 1,724 B per the project notes; one mix ends 64 B below per
      another reading). Without room, `stage_look.py` refuses the build, and PR #37 under Look A stays open.
    - **How to answer:** Build every Look A mix with #38/#39 and check the segment-1 tail; move modules (for example into
      the space PR #46 frees); decide whether to move the header or cap the tail.
    - **Needs:** Offline reading (builds); a person (the owner; savedadodo per the project notes) to choose.
    - **Source:** floor/look_header.py:21-23.

31. **Which limit is meant for the end of Look A's header: `0x1008e540` (`CODE_LIMIT`) or `0x1008e4e0` (the reset stub)?**
    - **Why it matters / what it unlocks:** The prebuilt header is exactly `0x17e0`, the whole room, with zero spare;
      any growth breaks the build.
    - **How to answer:** Decide whether the header or the reset stub moves, then align `CODE_LIMIT`.
    - **Needs:** A person (the owner).
    - **Source:** helix-floor/floor/look_header.py:24; floor/stage_look.py:193.

32. **Who keeps setting IDs 118 and 119: Look A, or headnoodle's PRs #38/#39?**
    - **Why it matters / what it unlocks:** Look A owns both (model list view, keyboard). PR #38 puts both in its spare
      pool and PR #39 claims 118 for the IR filter switch, so one value would be shared (turning the filter Off would
      also switch the model list to List). Both PRs list 119 as free. Both cannot be installed as they stand.
    - **How to answer:** Decide the split with the PR authors; move one use to a free ID (58-63, 120, 121, 123-125,
      129-132) and register both of Look A's IDs in `settings.IDS`; take them out of #38's pool.
    - **Needs:** A person: the owner to decide, with savedadodo and headnoodle (the source tags savedadodo).
    - **Source:** docs/NAMES_TOGGLE.md:43-53.

33. **Who owns Preferences page 2 and the Global Settings category screen: Look A's six cards or #38's 4x2 grid plus
    Unbound cell?**
    - **Why it matters / what it unlocks:** Both rewrite the same screen and slots, so a mix with both is undefined.
      PR #38 has seven categories under Look A's six cards and empties page 2, where Look A's own switches sit.
    - **How to answer:** Agree one design (for example a 7th "Unbound" card for Look A, and Look A's switches declared
      through the framework on an Unbound page); see it on the mirror or a Floor.
    - **Needs:** A person (the owner, savedadodo, headnoodle); a Floor or the mirror to see it.
    - **Source:** docs/NAMES_TOGGLE.md:50.

34. **With Look A and PR #38 both in, does the value-text chain run `lp_text` -> `fs_text` -> stock at run time?**
    - **Why it matters / what it unlocks:** PR #39's ID 118 text would be shadowed by Look A's "List" / "Grid".
    - **How to answer:** Emulate `look_boot` over a PR #38 image, or run on a Floor.
    - **Needs:** Emulator.
    - **Source:** an earlier investigation (not in the repository).

35. **What do HX Edit's own Global Settings backup and restore do with PR #38's marker in ID 57 (outside stock 0..1023)?**
    - **Why it matters / what it unlocks:** A restore could clamp or reject the marker and make `fs_keep` lose settings
      over an install, and players' backups would be affected.
    - **Answer from the files (2026-12-15):** a restore writes the backup's value into 57 without a range check. A backup made
      on stock firmware holds 0, so the marker is lost and the next install resets our settings. 61 goes to the backup's
      value too; 74, 118, 119 and 122 are not touched. See GLOBAL_SETTINGS.md.
    - **Still to do:** Back up and restore Global Settings with HX Edit on a Floor running our firmware.
    - **Needs:** A Floor.
    - **Source:** an earlier investigation (not in the repository).

36. **Are the defaults of IDs 118 and 119 really 1, as the source comments say?**
    - **Why it matters / what it unlocks:** Decides which screen (Grid / QWERTY or stock) a fresh install shows. Only
      74 and 122 are checked against the stock limits function `0x2814ea2c`.
    - **Answer (2026-12-15):** yes, the stock limits function gives both a default of 1 (range 0 to 1), checked by
      `scripts/settings_list.py stock`.
    - **How to answer:** Read the stock limits function for IDs 118 and 119.
    - **Needs:** Offline reading.
    - **Source:** an earlier investigation (not in the repository).

37. **Do today's builder mixes without Pedal or Lite really have `dm_cfg` at `0x1001fedc`, and which mixes can Look A
    be built for?**
    - **Why it matters / what it unlocks:** `stage_look` refuses (no boot module) for mixes whose layout is not
      prebuilt. In the project's build logs `0x1001fedc` appears only in November focus26/27; focus28-pedal and SPMN use `0x1001f98c`,
      lite16 `0x1001fa60`; the layout tried on a Floor (aee26983) is neither prebuilt layout.
    - **How to answer:** Build each builder mix and read its `dm_cfg`.
    - **Needs:** Offline reading.
    - **Source:** helix-floor/floor/stage_look.py:21.

38. **Which build ran on each Floor, and has any current builder reference image (24, after commit 36fce8c) run on one?**
    - **Why it matters / what it unlocks:** The per-mix Floor record. The "tested" list has SPMLI (its
      current file ran on a Floor on 2026-12-15); MNLFI's mark went when the store's version region (#76 part 3) changed
      every store mix, and store mixes are listed again once their new files have run on a Floor; the page warns on every other mix. Open points: the image on the test Floor 2026-11-27 15:35 to 11-28 21:17 (d7d321b2, 807b4dbb or
      aee26983), whether SPMNL 21a39fdc (Look A) has been on the owner's Floor since 2026-12-02 and its checklist result,
      and which build froze on 2026-12-02. It also gates the #38/#39 merge ("one mix played on a Floor").
    - **How to answer:** Ask the owner and savedadodo; record the result of that build; read the `0x4f`
      answer logs; flash one mix.
    - **Needs:** A person (the owner, savedadodo); a Floor to flash (needs the owner's yes).
    - **Source:** floor-web/floor-worker.js:219-220.

39. **Does Look A work with `NAM_TABLES_SDRAM=1` (tables at `0x28001000`)?**
    - **Why it matters / what it unlocks:** Turning headnoodle's flag on for everyone (PR #46).
    - **How to answer:** Run a Look A mix with the flag on and see the model grid on a Floor or the mirror.
    - **Needs:** A Floor.
    - **Source:** an earlier investigation (not in the repository).

40. **How should the 55 KB hole `NAM_TABLES_SDRAM=1` leaves in the cave (55,312 / 55,912 B of zeros) be used, and should
    the flag become the default?**
    - **Why it matters / what it unlocks:** Room for the settings framework and other modules. `put()` only appends, so
      reuse needs address-based placement; the default-on step needs a run on a second Floor.
    - **How to answer:** Decide whether to add an address-placed allocator; follow-up PR; regenerate references.
    - **Needs:** A person (the owner; savedadodo's or the owner's Floor for the run).
    - **Source:** floor/stage_main.py:433.

41. **What declared DSP cost do main builds use: 3600 or 3250?**
    - **Why it matters / what it unlocks:** HX Edit budgets NAM at 48% and refuses swaps (issue #23). README says 3600
      with the mirror off; builder images have 3250 with the mirror on, those with NAM Full too (the Full-only fallback 3600).
    - **How to answer:** Read the `DSP_COST` default in `stage_main`; decide which wording is true.
    - **Needs:** Offline reading; a person (the owner).
    - **Source:** FINDINGS.md:881; helix-floor/README.md:31; floor-web/floor-worker.js:234-239.

42. **What are SHARC heaps d, e, f and g for (heap e is about 21K words in Block 1)?**
    - **Why it matters / what it unlocks:** Heap e is the only large unexplained on-chip memory. If over-sized it could
      give the NAM kernel room for weights on chip, or more blocks.
    - **How to answer:** Find the heap users in the SHARC code. A blind shrink risks a boot failure like test2d.
    - **Needs:** Offline reading.
    - **Source:** FINDINGS.md:191, :596, :615.

43. **What does the stock program use EP DMA channel 1 for, and why did weights on channel 1 (`NAM2_CH1_METER`) hang the
    Floor?**
    - **Why it matters / what it unlocks:** Channel 1 was the faster kernel design (about 27% less DSP; about 25%
      against about 37%). The two questions decide whether it can come back.
    - **How to answer:** Decode the vector `0x17` handler (dispatch to `0x...796e`); a hardware-only bug hunt with a
      probe image.
    - **Needs:** Offline reading; a Floor.
    - **Source:** FINDINGS.md:576; FINDINGS.md:687.

44. **Does Global EQ still run when switched off, and would stripping it save 1-2% DSP?**
    - **Why it matters / what it unlocks:** Free DSP.
    - **How to answer:** Build without it and burn-test.
    - **Needs:** A Floor.
    - **Source:** FINDINGS.md:731.

45. **Which IR filter hooks were in the unit-tested first version (commit 99a3439), and does the Floor report its own slot
    move to HX Edit when the filter is on?**
    - **Why it matters / what it unlocks:** Evidence for the IR filter hooks stays "stock" until a unit run; wrong slots
      in the editor or failed slot checks. The `if_core` / `if_core7` wrappers are not stated as unit-tested.
    - **How to answer:** Run a `NAM_IR_FILTER=1` image on a Floor.
    - **Needs:** A Floor.
    - **Source:** commit 99a3439.

46. **Can the IR filter tell Lite 16/14 versions apart (knob 1 on a Lite block lands on full captures)?**
    - **Why it matters / what it unlocks:** Silence on Lite blocks with the filter on.
    - **How to answer:** Make the filter version-aware, or document the limit.
    - **Needs:** A person (savedadodo, per the source).
    - **Source:** an earlier investigation (not in the repository).

47. **Can the Look A DSP meter, spy and Focus View be built together?**
    - **Why it matters / what it unlocks:** The spy and Focus View both trampoline `0x2808b668`; with both on,
      `dsp_meter.check_stock` would find the spy's trampoline and stop. This is a GUESS, not tested. Chaining needs one
      to call the other.
    - **How to answer:** Decide whether to chain (as `0x280ee594` does) or forbid the pair in `build_floor2`.
    - **Needs:** A person (the owner).
    - **Source:** floor/screen_mirror.py:126-128; dsp_meter.py:65.

## Good to know

48. **Is stock command `0x00` free, and where does an editor command table entry keep its check (`+8` or `+4`)?**
    - **Why it matters / what it unlocks:** Whether `0x00` can be offered as a free command number, and the safe way for
      a module to write the table directly.
    - **How to answer:** Disassemble the unresolved `bl 0x280ee19c` site in `cmdscan.py`'s output and the dispatcher's
      loads from `0x281c927c`.
    - **Needs:** Offline reading.
    - **Source:** FINDINGS.md:956.

49. **Does command `0x4f` (with the 4 KB "mf" manifest) answer on a unit?**
    - **Why it matters / what it unlocks:** HX Edit Unbound identifies the firmware and the art-pack status with it. So
      far it is emulator-only (PR #47), and the on-unit evidence is indirect (EDITOR.md:35, commit 9c62aa8).
    - **How to answer:** Run `floor_info.py identify` against a Floor with a current build, check the manifest bytes,
      and keep a dated log of the answers.
    - **Needs:** A Floor.
    - **Source:** 36fce8c; floor/unbound_info.py.

50. **Where do the limits of the Floor's stores A and B (IDs 150..164 except 155, and 190..203) come from?**
    - **Why it matters / what it unlocks:** `0x2814ea2c` returns -3 for them. Needed before anyone reuses or patches
      those IDs.
    - **How to answer:** Find the other limits source (callers that fill the records at `0x284e66fc` / `0x284e6990`).
    - **Needs:** Offline reading.
    - **Source:** an earlier investigation (not in the repository).

51. **What are partition Entries 10, 11, 13 and 14, and what does word 1 ("name") of each partition index record at
    `0x2811619c` hold?**
    - **Why it matters / what it unlocks:** Completes the archive map and lets partitions be named with confidence.
      None is changed today.
    - **How to answer:** Read the stock payloads and the main program's users of those partitions; disassemble the
      partition table's users in stock Entry 0.
    - **Needs:** Offline reading.
    - **Source:** an earlier investigation (not in the repository).

52. **Can partition 9 be enlarged (to `0x9d41` sectors), or Entry 9 moved to an unlisted area?**
    - **Why it matters / what it unlocks:** Entry 9 has only +1.89 MB and Entry 8 +5.4 KB of room in the image.
    - **How to answer:** Patch the partition table and test install and boot.
    - **Needs:** A Floor. Firmware flashing needs the owner's explicit yes.
    - **Source:** FINDINGS.md:955.

53. **Does the picture-store behaviour hold on a unit: the per-preset scene table, see-through pixels, the 52x68
    lifted-block frame, and the selected-block border (`SEL_BLOCK`)?**
    - **Why it matters / what it unlocks:** Only emulator-tested so far. The `SEL_BLOCK` version is said to hold in dev
      mode but FINDINGS.md:1049 says it was "Not installed"; whether the built-in border is verified is open.
    - **How to answer:** Install and observe on a unit.
    - **Needs:** A Floor.
    - **Source:** m4/focus_emmc.s:38; FINDINGS.md:1049.

54. **Why does a picture send now run at about 36 KB/s when November's writes ran at about 96-98 KB/s, and how fast
    would a firmware "write sectors" command be?**
    - **Why it matters / what it unlocks:** A full send takes about 34 minutes. The plan for a firmware write command
      exists only in an artifact, not in the repo.
    - **How to answer:** Time `floor_emmc` pieces with and without the pre-write peek checks; write the plan down.
    - **Needs:** A Floor.
    - **Source:** FINDINGS.md:959, 962.

55. **Should icons of 39..44 px be allowed? The firmware and tools accept them; Look A ignores sizes over 38.**
    - **Why it matters / what it unlocks:** A player choosing 40 px icons would silently lose Look A's tiles.
    - **How to answer:** Decide the cap and make `store_input` and Look A agree.
    - **Needs:** A person (the owner).
    - **Source:** m4/look_panel.c:1277; floor/store_input.py:66.

56. **Can a hybrid effect-kind NAM work (Table 2 byte 22 = 2, browser btype 1), and what does byte 22 select?**
    - **Why it matters / what it unlocks:** NAM as an effect, escaping the 2-amp limit.
    - **How to answer:** Edit-buffer test on 06D.
    - **Needs:** A Floor.
    - **Source:** FINDINGS.md:719.

57. **How could a live DSP percentage reach the ARM side, and is there an ARM idle loop or counter?**
    - **Why it matters / what it unlocks:** A real load meter instead of declared costs. Only the SHARC idle word
      (DM `0xc3b9b`) is known.
    - **How to answer:** Map the frame handler (how a DSP-to-M4 frame word reaches the ARM) and find the scheduler's
      idle task.
    - **Needs:** Offline reading.
    - **Source:** FINDINGS.md:864, :862; no idle loop found in FINDINGS.md:596-1049.

58. **How can a RAM-booted SHARC image play without a power cycle?**
    - **Why it matters / what it unlocks:** Live testing of DSP patches with no install, which supports the goal of easy
      live testing for everyone.
    - **How to answer:** Tear down and rebuild both driver layers (`0x1000e2d1`..`0x1000e035` and `0x2810be98`) without
      the `bkpt` halt; lower the task priority.
    - **Needs:** A Floor.
    - **Source:** FINDINGS.md:1025, :1022.

59. **Is there a harmless "repaint the home view now" call, and which view node is the bottom parameter panel?**
    - **Why it matters / what it unlocks:** Removes the gear-menu round trip and brief blends when leaving Focus View.
    - **How to answer:** Walk the view and layer lists, match the paint that draws y >= 350, trace the UI dirty flag.
    - **Needs:** Offline reading.
    - **Source:** FINDINGS.md:1037, :1039.

60. **What is the real Floor value of `STOMP_DBU` (input-trim calibration; 11.5 on the Stomp)?**
    - **Why it matters / what it unlocks:** Captures with level data may play at the wrong level.
    - **How to answer:** A level comparison with a known capture on the unit.
    - **Needs:** A Floor.
    - **Source:** FINDINGS.md:428.

61. **Are the NAM output clicks only the USB test rig?**
    - **Why it matters / what it unlocks:** Kernel correctness under real playing.
    - **How to answer:** Listen on the guitar input path.
    - **Needs:** A person (the owner) with a Floor.
    - **Source:** FINDINGS.md:788.

62. **What, if anything, is in AHB SRAM `0x20009970`..`0x2000be00`?**
    - **Why it matters / what it unlocks:** About 9 KB of possibly free M0-side RAM.
    - **How to answer:** Trace M0 task stacks and pointer arithmetic in the M0 image.
    - **Needs:** Offline reading.
    - **Source:** an earlier investigation (not in the repository).

## Smaller questions

| Question | Needs | Source |
| --- | --- | --- |
| Do the guards behave correctly with `NAM_MAX_BLOCKS=16` (shipped value)? Tests only run the 13-block rules. | Offline reading | floor/build_floor2.py:970 |
| Units of the task sleep at `0x1008971c`: microseconds, ticks x 10, or milliseconds (three sources differ)? | Offline reading | floor/m4/floor_mirror.s:47 |
| LCD init address: `0x2808ab8a` or `0x2808ab56` (call site versus function)? | Offline reading | floor_mirror.s:29 |
| Can `GET_VALUE` `0x28150828` fail at run time for IDs 74/122 (meter keeps last value)? | Offline reading | m4/floor_dsp_meter.s:39 |
| Are `0x280d735c`, `0x280b1740` and `0x1000e034` veneers or leaf functions (no leading push)? | Offline reading | an earlier investigation (not in the repository) |
| Which dev-mode tools still work? `dm_event2`, `event_log`, `fe_pre.s`, `rt_*.s`, `copy16` hard-code meter `0x1001f82c`. | A person (the user) | m4/dm_event2.s |
| Home press value: does the panel post 0 or 1/2/3, and the mirror 1 or 1/2? | A Floor (spy) | m4/floor_dsp_meter.s:639; FINDINGS.md:902, 1032 |
| Sizes of dev-area addresses `0x29f00000`, `0x29f03000`, `0x29f05000`, `0x29f20000`, `ram_art`'s table | Offline reading | an earlier investigation (not in the repository) |
| What is stock `0x2808ee50` (stubbed in tests; guess: widget registration)? | Offline reading | helix-floor/floor/test_look_panel.py:6-7, 35 |
| Global EQ store `0x284e6998` (44-byte records) versus main store `0x284e80ac` (40-byte): two stores or two layouts? | Offline reading | an earlier investigation (not in the repository) |
| What owns the present chain's original target (stock literal `0x100032f9`) in a full build? | Offline reading | an earlier investigation (not in the repository) |
| Does the icon load offset agree: `focus_emmc.s` says TBL + `0x1000`, Look A reads ICONS + 5120? | Offline reading | m4/focus_emmc.s:52; look_panel.c:1284 |
| Do PR #38's and #39's free-ID counts (16 versus 17) agree? | A person (savedadodo) | an earlier investigation (not in the repository) |
| Stock block-record counter "n records + 3": what are the extra three? | Offline reading | FINDINGS.md:390, :389 |
| What does the third IR test at `0x280ac546` do (left stock)? | Offline reading | FINDINGS.md:56, :449 |
| Does HX Edit apply its own block rules, or only the unit's? | A Floor | FINDINGS.md:327 |
| Where are SHARC Block 0 and Block 1 based: `0x80000`/`0xa0000` or `0x92000`/`0xb2000`? | Offline reading (HRM) | dsp/occupancy.py:12; FINDINGS.md:124 |
| Stereo primitive calling convention (only if a stereo NAM block returns) | Offline reading | FINDINGS.md:376 |
| Does the Floor answer a universal MIDI identity request over USB (static read says yes, unit showed no reply)? | A Floor | FINDINGS.md:671 |
| Which routine is the footswitch scanner: `0x100064a0` or `0x2808b7e0`? | Offline reading | FINDINGS.md:902 |
| SHARC vector `0x17`: P13I/DAI or UART? | Offline reading | FINDINGS.md:675 |
| Which image ran on the Floor on 2026-11-07 (NOMASK_C3600 or an earlier candidate build d1ef5d6f)? | A person (the user) | FINDINGS.md:709 |
| Did `--probe` (`nam_floor5t`) or `build_dsp_meter --burn` images ever run on a unit? | A person (savedadodo) | FINDINGS.md: not found |
| Flags and MD5s of savedadodo's 2026-11-20 image and Look A soak build, and headnoodle's IR_FILTER / TABLES_SDRAM builds | A person (savedadodo, headnoodle) | an earlier investigation (not in the repository) |
| Per-stage build times | Offline reading | no timestamps in the build logs |
