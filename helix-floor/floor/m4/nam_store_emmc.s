@ nam_store_emmc.s: the FN6c captures store core (NAM_STORE_EMMC; nam_store.py writes the .equ lines in front).
@
@ The store is an rJFS area of NF files (file 0 the descriptor, files 1..128 = user numbers 1..128) at BASE_SEC, with
@ the store's own 2 KB cache (rjfs_init_buffered). Safety:
@  - Reads never use rJFS: ce_classify reads a file's first sector with emmc_read_blocks (no path to a write) and
@    classifies both records V (CRC good) / Z (len 0 and crc 0) / G (else) as the stock check does; contents are read
@    raw from the copy rJFS would serve (the newer seq, 28 bits; a tie or a zeroed B serves copy 0).
@  - rJFS is used only to write (open mode 1, write, close, abort, delete), always through the w_* wrappers. Each
@    checks the write gate (SB_WGATE == 1, else -68), the file bound, and before an open or a delete the raw header
@    check: a file the stock repair (0x28111e80) would touch (G/x, V/G) is never handed to rJFS.
@  - A stale record (V/G, G/V, G/Z: needs-fix) is fixed by one raw read-modify-write of the file's first sector, only
@    while armed (w_raw); the fixed number is marked dirty and moves GEN when SEL or LASTRD names it (fx_view). G/G is
@    damaged: only DELETE flag 13 (or a REPLACE) zeroes both records.
@  - Lazy mount: a blank range (every first sector zero) is formatted only while armed; a valid store mounts read-only
@    while locked and read-write when armed, when every needs-fix file is fixed. Anything else is not mounted.
@  - FN6c's store (format 1) is never mounted: only ce_clear_old (debug op 0x4B, armed) zeroes it, through w_raw.
@ All state lives in SDRAM (the state block and the store's 4 KB); the module has none.
@ NAM_STORE_LITE (`.if LITE`): hdr_state takes kinds 2 / 3 (hs_lite), the read-back and READ use the kind's PLEN,
@ ce_read_capture refuses kinds 2 / 3, ce_read_lite (CE_RLITE) reads them, fx_view sets LDIRTY. Out: The Full store's bytes.

@ Two volumes (#76 part 3): 0 the store above, 1 the version region (VBASE_SEC, VNF files, its own fs / cache / locks /
@ handle / descriptor / mount word). Every word that differs between them is read from VCUR, the current volume's
@ table (nam_store.VO): volume 0 outside a version op, always for AFB and the idle path (IR mutex A serialises them).
.macro VOLW rd, off                 @ rd = the current volume's word at VO_off
    ldr \rd, =VCUR
    ldr \rd, [\rd, #\off]
.endm

ce_table:                           @ the core's entries, 4 bytes each (the command module calls nc_core + 4 * CE_*)
    b.w ce_init                     @ CE_INIT     ()
    b.w ce_mount                    @ CE_MOUNT    () -> SB_MOUNT
    b.w ce_classify                 @ CE_CLASSIFY (f, full) -> state
    b.w ce_commit_start             @ CE_CSTART   (f, replace) -> 0 / < 0
    b.w ce_commit_step              @ CE_STEP     (sectors) -> 1 more, 0 done, < 0 failed
    b.w ce_delete                   @ CE_DELETE   (f, damaged) -> 0 / < 0
    b.w ce_read                     @ CE_READ     (f, offset, n, dst) -> n / < 0
    b.w ce_read_capture             @ CE_RCAP     (f, dst, max) -> PLEN / < 0 (interface codes)
    b.w ce_rescan                   @ CE_RESCAN   () -> SB_MOUNT
    b.w ce_torn                     @ CE_TORN     (f, len) -> 0 / < 0
    b.w ce_craft                    @ CE_CRAFT    (f, cell) -> 0 / < 0
    b.w ce_free                     @ CE_FREE     () -> r0 free count, r1 lowest free f (0 none)
    b.w ce_find_cid                 @ CE_FINDCID  (cid, except f) -> f holding that cid, or 0
    b.w ce_clear_old                @ CE_CLEAR_OLD () -> OLD_NF / < 0 (FN6c's store cleared; debug op 0x4B)
.if LITE
    b.w ce_read_lite                @ CE_RLITE    (f, dst) -> LITE_PLEN and r1 kind | layer << 8 / < 0
.endif

@ ---------------------------------------------------------------------------------------------------------------------
@ ce_init(): the fs object over the store (no card access: rjfs_init_buffered only sets the geometry), lock bytes and
@ handle zeroed. Called by nc_init at boot.
ce_init:
    push {r4, lr}
    ldr r4, =VTAB0                  @ volume 0: the store
    ldr r0, =FS
    str r0, [r4, #VO_FS]
    ldr r0, =LOCKS
    str r0, [r4, #VO_LOCKS]
    ldr r0, =HANDLE
    str r0, [r4, #VO_HANDLE]
    ldr r0, =BASE_SEC
    str r0, [r4, #VO_BASE]
    movs r0, #NF
    str r0, [r4, #VO_NF]
    ldr r0, =CACHE
    str r0, [r4, #VO_CACHE]
    adr.w r0, desc_img
    str r0, [r4, #VO_DESC]
    ldr r0, =(SB + SB_MOUNT)
    str r0, [r4, #VO_MOUNT]
    movw r0, #LOCKS_N
    str r0, [r4, #VO_LOCKSN]
    ldr r0, =TOTAL_SEC
    str r0, [r4, #VO_TOTAL]
    movs r0, #0
    str r0, [r4, #VO_ID]
    movw r0, #LOCKS_LEN
    str r0, [r4, #VO_LOCKSZ]
    ldr r4, =VTAB1                  @ volume 1: the version region
    ldr r0, =VFS
    str r0, [r4, #VO_FS]
    ldr r0, =VLOCKS
    str r0, [r4, #VO_LOCKS]
    ldr r0, =VHANDLE
    str r0, [r4, #VO_HANDLE]
    ldr r0, =VBASE_SEC
    str r0, [r4, #VO_BASE]
    movw r0, #VNF
    str r0, [r4, #VO_NF]
    ldr r0, =VCACHE
    str r0, [r4, #VO_CACHE]
    adr.w r0, vdesc_img
    str r0, [r4, #VO_DESC]
    ldr r0, =VMOUNT
    str r0, [r4, #VO_MOUNT]
    movw r0, #VLOCKS_N
    str r0, [r4, #VO_LOCKSN]
    ldr r0, =VTOTAL_SEC
    str r0, [r4, #VO_TOTAL]
    movs r0, #1
    str r0, [r4, #VO_ID]
    movw r0, #VLOCKS_LEN
    str r0, [r4, #VO_LOCKSZ]
    movs r1, #0
    ldr r0, =VMOUNT
    str r1, [r0]
    movs r0, #1                     @ both fs objects (no card access), volume 1's first, then volume 0 current
    bl vol_use
    bl fs_init
    movs r0, #0
    bl vol_use
    bl fs_init
    adr.w r0, ce_boot               @ this boot's init ran (nc_init calls it after the state block)
    ldr r1, =BOOT_MAGIC
    str r1, [r0]
    pop {r4, pc}

@ vol_use(r0 0 / 1): VCUR = that volume's table. Only a version op names 1, under IR mutex A, and puts 0 back before it
@ lets go. Keeps nothing but r0..r3.
vol_use:
    ldr r1, =VTAB0
    cbz r0, 1f
    ldr r1, =VTAB1
1:  ldr r0, =VCUR
    movs r2, #VO_SIZE
    b copy

@ fs_init(): the current volume's fs over its range (rjfs_init_buffered only sets the geometry: no card access), its
@ lock bytes and handle zeroed. ce_init runs it for both volumes; w_abort for the current one.
fs_init:
    push {r4, lr}
    sub sp, #16
    VOLW r0, VO_LOCKS
    VOLW r1, VO_LOCKSZ
    bl zero
    VOLW r0, VO_HANDLE
    movs r1, #HANDLE_LEN
    bl zero
    VOLW r0, VO_TOTAL
    str r0, [sp]
    mov.w r0, #SPF
    str r0, [sp, #4]
    VOLW r0, VO_CACHE
    str r0, [sp, #8]
    movs r0, #CACHE_LOG2
    str r0, [sp, #12]
    VOLW r0, VO_FS                  @ (fs, locks, locks size, base, total, spf, cache, log2 sectors)
    VOLW r1, VO_LOCKS
    VOLW r2, VO_LOCKSN
    VOLW r3, VO_BASE
    ldr r12, =RJFS_INIT_BUF
    blx r12
    add sp, #16
    pop {r4, pc}

@ ---------------------------------------------------------------------------------------------------------------------
@ ce_classify(r0 f 0..NF-1, r1 full) -> r0 ST_EMPTY / ST_OK / ST_DAMAGED / ST_FOREIGN / ST_RESEND / ST_FIX, or < 0
@ (card error, -3 bad f). Reads the first sector raw (SECT). Leaves V_KA / V_KB (record kinds), V_COPY (the copy rJFS
@ would serve, or the good copy of a needs-fix file), V_LEN (its file length). full = 1 also reads the file's 128-byte
@ header into HDR (zeros when there is none) and checks it: OK, FOREIGN (not our header, or a length that does not fit)
@ or RESEND (made for another layout / value map). Without full, a clean non-empty file answers ST_OK.
ce_classify:
    push {r3-r7, lr}
    mov r4, r0
    mov r5, r1
    cbz r5, 1f
    ldr r0, =HDR
    movs r1, #HDR_LEN
    bl zero
1:  mov r0, r4
    bl rd_sec0
    cmp r0, #0
    blt cl_out
    ldr r0, =SECT
    bl rec_kind
    mov r6, r0                      @ A
    ldr r0, =SECT + 12
    bl rec_kind
    mov r7, r0                      @ B
    ldr r3, =VARS
    str r6, [r3, #V_KA]
    str r7, [r3, #V_KB]
    ldr r1, =SECT
    @ the cells: G/x and V/G are where the stock repair would run
    cmp r6, #K_G
    bne cl_a_not_g
    cmp r7, #K_G
    beq cl_damaged                  @ G/G
    cmp r7, #K_V
    beq cl_fix_b                    @ G/V: repair A would copy over A; B holds the file
    movs r0, #0                     @ G/Z: repair A would zero A; nothing stored
    str r0, [r3, #V_LEN]
    str r0, [r3, #V_COPY]
    movs r0, #ST_FIX
    b cl_out
cl_a_not_g:
    cmp r6, #K_V
    bne cl_clean                    @ Z/V, Z/Z, Z/G: no repair
    cmp r7, #K_G
    bne cl_clean                    @ V/V, V/Z: no repair
    movs r2, #0                     @ V/G: repair B would run; A holds the file
    ldr r0, [r1]
    b cl_fix
cl_fix_b:
    movs r2, #1
    ldr r0, [r1, #12]
cl_fix:
    str r2, [r3, #V_COPY]
    str r0, [r3, #V_LEN]
    movs r6, #ST_FIX
    b cl_content
cl_damaged:
    movs r0, #0
    str r0, [r3, #V_LEN]
    str r0, [r3, #V_COPY]
    movs r0, #ST_DAMAGED
    b cl_out
cl_clean:                           @ the copy rJFS serves: B (zeroed in RAM when neither record is V) wins on a higher seq
    ldr r2, [r1, #4]
    ldr r0, [r1, #16]
    cmp r6, #K_V
    beq 2f
    cmp r7, #K_V
    beq 2f
    movs r0, #0
2:  bic r2, r2, #0xF0000000
    bic r0, r0, #0xF0000000
    cmp r2, r0
    bhs 3f
    movs r2, #1
    ldr r0, [r1, #12]
    b 4f
3:  movs r2, #0
    ldr r0, [r1]
4:  str r2, [r3, #V_COPY]
    str r0, [r3, #V_LEN]
    cmp r0, #0
    beq cl_empty
    movs r6, #ST_OK
cl_content:                         @ r6: ST_OK or ST_FIX
    cbz r5, cl_ret6
    ldr r0, [r3, #V_LEN]
    cbz r0, cl_ret6
    ldr r2, [r3, #V_COPY]
    ldr r1, =COPY_BYTES
    mul r2, r2, r1
    adds r2, #DATA0
    ldr r0, =HDR
    movs r1, #HDR_LEN
    mov r3, r4
    mov.w r12, #0
    bl rdb
    cmp r0, #0
    blt cl_out
    cmp r6, #ST_OK
    bne cl_ret6                     @ a needs-fix file keeps its state; its header is only for the list
    bl hdr_state
    b cl_out
cl_empty:
    movs r0, #ST_EMPTY
    b cl_out
cl_ret6:
    mov r0, r6
cl_out:
    pop {r3-r7, pc}

@ hdr_vol(r1 HDR, r4 f) -> r0 0 when the header belongs at file f: volume 0, idx = f + LO - 1; volume 1 (the version
@ region), idx = the number n of file f = 1 + (n - LO) * VPLACES + place - 1, an amp id that is not 0 and the kind word
@ (FMTKIND's high half) of that place (vplace_kind). Keeps r1, r4; clobbers r2, r3, r12.
hdr_vol:
    VOLW r3, VO_ID
    ldr r0, [r1, #H_IDX]            @ u16 index and a zero pad
    cbnz r3, 1f
    adds r2, r4, #(LO - 1)
    subs r0, r0, r2
    bx lr
1:  subs r2, r4, #1
    movs r3, #VPLACES
    udiv r12, r2, r3
    mls r3, r12, r3, r2             @ the place - 1
    add r12, r12, #LO               @ the number
    subs r0, r0, r12
    bne 2f
    ldr r0, [r1, #H_AMP]
    cbz r0, 3f
    adr.w r2, vplace_kind
    ldrh r2, [r2, r3, lsl #1]
    ldrh r0, [r1, #(H_FMTKIND + 2)]
    subs r0, r0, r2
2:  bx lr
3:  movs r0, #1
    bx lr
.balign 4
vplace_kind:                        @ places 1..5: A2 Lite, Lite 16, Lite 14, Pedal, Full (nam_store.VPLACE_KIND)
    .hword VPK1, VPK2, VPK3, VPK4, VPK5

@ hdr_state(r4 f) -> ST_OK / ST_FOREIGN / ST_RESEND from HDR and V_LEN. NAM_STORE_LITE: a FMTKIND other than HW1 goes
@ to hs_lite (kinds 2 / 3, nam_store.KINDS); kind 1 is checked as without the switch.
hdr_state:
    push {r4, lr}
    ldr r1, =HDR
    ldr r0, [r1, #H_MAGIC]
    ldr r2, =NAMC
    cmp r0, r2
    bne hs_foreign
    ldr r0, [r1, #H_FMTKIND]
    ldr r2, =HW1
    cmp r0, r2
.if LITE
    bne hs_lite
.else
    bne hs_foreign
.endif
    bl hdr_vol                      @ the u16 index (and in the version region the amp id and kind)
    cmp r0, #0
    bne hs_foreign
    ldr r0, [r1, #H_PLEN]
    ldr r2, =PLEN
    cmp r0, r2
    bne hs_foreign
    ldr r2, =VARS
    ldr r0, [r2, #V_LEN]
    ldr r2, =FLEN
    cmp r0, r2
    bne hs_foreign
    mov r0, r1
    movs r1, #H_HCRC
    movs r2, #0
    bl crc
    ldr r1, =HDR
    ldr r2, [r1, #H_HCRC]
    cmp r0, r2
    bne hs_foreign
    ldr r0, [r1, #H_LAYOUT]
    ldr r2, =LAYOUT
    cmp r0, r2
    bne hs_resend
    ldr r0, [r1, #H_VMAP]
    ldr r2, =VMAP
    cmp r0, r2
    bne hs_resend
    movs r0, #ST_OK
    pop {r4, pc}
hs_resend:
    movs r0, #ST_RESEND
    pop {r4, pc}
hs_foreign:
    movs r0, #ST_FOREIGN
    pop {r4, pc}
.if LITE
@ hs_lite (r0 FMTKIND, r1 HDR, r4 f): kind 2 (layer byte 0, 16 or 14) or kind 3 (layer byte 0) in fmt STORE_FMT, the
@ index, PLEN LITE_PLEN, the file's length LITE_FLEN and the header CRC: ST_OK. Anything else (another kind or layer
@ byte, a layer byte on kind 1 / 3): ST_FOREIGN. LAYOUT / VMAP are kind 1's (RESEND is Full-only).
hs_lite:
    lsrs r2, r0, #16                @ kind
    uxtb r2, r2
    lsrs r3, r0, #24                @ the layer byte
    uxth r0, r0
    cmp r0, #STORE_FMT
    bne hs_foreign
    cmp r2, #KIND_PEDAL
    beq hs_l0
    cmp r2, #KIND_LITE
    bne hs_foreign
    cmp r3, #16
    it ne
    cmpne r3, #14
    beq hs_lidx
hs_l0:
    cmp r3, #0
    bne hs_foreign
hs_lidx:
    bl hdr_vol
    cmp r0, #0
    bne hs_foreign
    ldr r0, [r1, #H_PLEN]
    cmp r0, #LITE_PLEN
    bne hs_foreign
    ldr r2, =VARS
    ldr r0, [r2, #V_LEN]
    ldr r2, =LITE_FLEN
    cmp r0, r2
    bne hs_foreign
    mov r0, r1
    movs r1, #H_HCRC
    movs r2, #0
    bl crc
    ldr r1, =HDR
    ldr r2, [r1, #H_HCRC]
    cmp r0, r2
    bne hs_foreign
    movs r0, #ST_OK
    pop {r4, pc}
.endif

@ rec_kind(r0 record) -> 0 V (crc32(len, seq) == crc), 1 Z (len 0 and crc 0), 2 G
rec_kind:
    push {r4, lr}
    mov r4, r0
    movs r1, #8
    movs r2, #0
    bl crc
    ldr r1, [r4, #8]
    cmp r0, r1
    beq rk_v
    ldr r0, [r4]
    orrs r0, r1
    ite eq
    moveq r0, #K_Z
    movne r0, #K_G
    pop {r4, pc}
rk_v:
    movs r0, #K_V
    pop {r4, pc}

@ rd_sec0(r0 f) -> r0 >= 0: the file's first sector into SECT (emmc_read_blocks)
rd_sec0:
    push {r4, lr}
    VOLW r12, VO_NF
    cmp r0, r12
    bhs rs_bad
    mov.w r1, #SPF
    VOLW r2, VO_BASE
    mla r1, r0, r1, r2
    ldr r0, =SECT
    movs r2, #1
    ldr r3, =EMMC_READ
    blx r3
    pop {r4, pc}
rs_bad:
    mvn r0, #2
    pop {r4, pc}

@ rdb(r0 dst or 0, r1 n, r2 offset in the slot, r3 f, r12 0 = SECT one sector at a time / 1 = CACHE four) -> 0 / < 0
@ Reads bytes [offset, offset + n) of file f's slot raw, copies them to dst (when not 0) and runs them through
@ V_RDCRC. Never leaves the slot.
rdb:
    push {r3-r11, lr}
    mov r4, r0
    mov r5, r1
    mov r6, r2
    mov r7, r3
    VOLW r9, VO_NF
    cmp r7, r9
    bhs rdb_bad
    adds r0, r6, r5
    bcs rdb_bad
    cmp r0, #SLOT_BYTES
    bhi rdb_bad
    mov.w r0, #SPF
    VOLW r1, VO_BASE
    mla r7, r7, r0, r1              @ the slot's first sector
    ldr r9, =SECT
    mov.w r10, #1
    cmp r12, #0
    beq rdb_loop
    VOLW r9, VO_CACHE
    mov.w r10, #(1 << CACHE_LOG2)
rdb_loop:
    cmp r5, #0
    beq rdb_done
    lsrs r0, r6, #9                 @ the sector in the slot
    rsb r1, r0, #SPF
    cmp r1, r10
    it hi
    movhi r1, r10
    mov r11, r1                     @ sectors this time
    add r1, r0, r7
    mov r0, r9
    mov r2, r11
    ldr r3, =EMMC_READ
    blx r3
    cmp r0, #0
    blt rdb_out
    ubfx r0, r6, #0, #9
    lsl r1, r11, #9
    subs r1, r1, r0
    cmp r1, r5
    it hi
    movhi r1, r5
    mov r11, r1                     @ bytes this time
    add r8, r9, r0                  @ from
    ldr r3, =VARS
    ldr r2, [r3, #V_RDCRC]
    mov r0, r8
    bl crc
    ldr r3, =VARS
    str r0, [r3, #V_RDCRC]
    cbz r4, 2f
    mov r0, r4
    mov r1, r8
    mov r2, r11
    bl copy
    add r4, r11
2:  add r6, r11
    subs r5, r5, r11
    b rdb_loop
rdb_done:
    movs r0, #0
rdb_out:
    pop {r3-r11, pc}
rdb_bad:
    mvn r0, #2
    pop {r3-r11, pc}

.ltorg

@ ---------------------------------------------------------------------------------------------------------------------
@ ce_mount() -> SB_MOUNT: 0 none, 1 read-only, 2 read-write. Lazy: nothing happens while mounted read-write, or
@ read-only and still locked.
ce_mount:
    push {r4-r6, lr}
    ldr r4, =SB
    ldr r5, [r4, #SB_WGATE]
    VOLW r4, VO_MOUNT               @ the current volume's mount word (SB_MOUNT for volume 0)
    ldr r0, [r4]
    cmp r0, #2
    beq mt_out
    cmp r0, #1
    bne 1f
    cmp r5, #1
    bne mt_out
1:  bl desc_check
    cmp r0, #1
    beq mt_valid
    cmp r0, #0
    bne mt_none
    cmp r5, #1                      @ a blank range: formatted only while armed
    bne mt_none
    cbz r1, 3f
    movs r0, #0                     @ a cut-short format left file 0 needs-fix: fix it first
    bl fix
    cmp r0, #0
    blt mt_none
3:  bl format
    cmp r0, #0
    blt mt_none
    bl desc_check
    cmp r0, #1
    bne mt_none
mt_valid:                           @ r1 = 1: file 0 needs the stale-record fix
    cmp r5, #1
    beq mt_rw
    movs r0, #1
    str r0, [r4]
    b mt_out
mt_rw:
    cbz r1, 2f
    movs r0, #0
    bl fix
2:  movs r0, #2
    str r0, [r4]
    bl fixpass
    b mt_out
mt_none:
    movs r0, #0
    str r0, [r4]
mt_out:
    ldr r0, [r4]
    pop {r4-r6, pc}

@ ce_rescan(): after arming: mount again (read-write now) and fix every needs-fix file
ce_rescan:
    VOLW r0, VO_MOUNT
    ldr r1, [r0]
    cmp r1, #2
    bne ce_mount
    movs r1, #1
    str r1, [r0]
    b ce_mount

@ desc_check() -> r0 1 (a valid descriptor, read raw from a good copy of file 0), 0 (a blank range: may be formatted),
@ -1 (anything else: not ours); r1 = 1 when file 0 needs the stale-record fix. Blank = the first sectors of files
@ 1..NF-1 all zero and file 0 either empty (Z/Z, Z/G) or a partial descriptor (a V record of at most 32 bytes that are
@ the descriptor's first bytes; beside a G it is fixed before the format). A power loss during the format leaves one
@ of these. Not ours: G/Z, G/G, a V with any other content, or any non-zero first sector in files 1..NF-1.
desc_check:
    push {r4, r5, r6, lr}
    movs r0, #0
    movs r1, #0
    bl ce_classify
    mov r4, r0
    cmp r4, #ST_EMPTY
    beq dc_blank
    cmp r4, #ST_OK
    beq dc_read
    cmp r4, #ST_FIX
    bne dc_foreign
    ldr r3, =VARS                   @ needs-fix: only with a V record (V/G, G/V); G/Z holds no descriptor bytes
    ldr r0, [r3, #V_KA]
    ldr r1, [r3, #V_KB]
    cmp r0, #K_V
    it ne
    cmpne r1, #K_V
    bne dc_foreign
dc_read:
    ldr r3, =VARS
    ldr r5, [r3, #V_LEN]
    cmp r5, #DESC_LEN
    bhi dc_foreign
    cbz r5, 1f
    ldr r2, [r3, #V_COPY]
    ldr r1, =COPY_BYTES
    mul r2, r2, r1
    adds r2, #DATA0
    ldr r0, =HDR
    mov r1, r5
    movs r3, #0
    mov.w r12, #0
    bl rdb
    cmp r0, #0
    blt dc_foreign
    ldr r0, =HDR
    VOLW r1, VO_DESC
    mov r2, r5
    bl cmp_bytes
    cmp r0, #0
    bne dc_foreign                  @ other content: not ours
1:  cmp r5, #DESC_LEN
    bne dc_blank                    @ a partial descriptor
    movs r1, #0
    cmp r4, #ST_FIX
    it eq
    moveq r1, #1
    movs r0, #1
    pop {r4, r5, r6, pc}
dc_blank:                           @ r4: file 0's state (EMPTY, OK or FIX); r0 = blank_check's 0 or -1
    bl blank_check
    movs r1, #0
    cmp r4, #ST_FIX
    it eq
    moveq r1, #1
    pop {r4, r5, r6, pc}
dc_foreign:
    mov.w r0, #-1
    movs r1, #0
    pop {r4, r5, r6, pc}

@ blank_check() -> 0 when the first sector of every file 1..NF-1 is all zero, else -1
blank_check:
    push {r4, lr}
    movs r4, #1
1:  mov r0, r4
    bl rd_sec0
    cmp r0, #0
    blt bc_no
    ldr r0, =SECT
    movs r1, #0
    movs r2, #128
2:  ldr r3, [r0], #4
    orrs r1, r3
    subs r2, #1
    bne 2b
    cbnz r1, bc_no
    adds r4, #1
    VOLW r12, VO_NF
    cmp r4, r12
    blo 1b
    movs r0, #0
    pop {r4, pc}
bc_no:
    mov.w r0, #-1
    pop {r4, pc}

@ format(): the descriptor into file 0 of a blank range (every call gated)
format:
    push {r4, lr}
    bl w_open0
    cmp r0, #0
    blt fm_out
    VOLW r0, VO_DESC
    movs r1, #DESC_LEN
    bl w_write
    cmp r0, #0
    blt fm_abort
    bl w_close
    cmp r0, #0
    blt fm_abort
    b fm_out
fm_abort:
    mov r4, r0
    bl w_abort
    mov r0, r4
fm_out:
    pop {r4, pc}

@ fixpass(): the stale-record fix of every needs-fix file (armed)
fixpass:
    push {r4, lr}
    movs r4, #1
1:  mov r0, r4
    movs r1, #0
    bl ce_classify
    cmp r0, #ST_FIX
    bne 2f
    mov r0, r4
    bl fix
2:  adds r4, #1
    VOLW r12, VO_NF
    cmp r4, r12
    blo 1b
    pop {r4, pc}

@ fix(r0 f) -> 0 / < 0: the stale-record fix: the G record of V/G or G/V becomes {0, 0, crc32(0, 0)}, the G of G/Z
@ becomes zeros. One read-modify-write of the file's first sector (w_raw: gated). G/G is refused (damaged), and so is
@ a G/V whose B has seq 0 (28 bits): no A record can make rJFS serve B then.
fix:
    push {r4-r6, lr}
    mov r4, r0
    bl rd_sec0
    cmp r0, #0
    blt fx_out
    ldr r0, =SECT
    bl rec_kind
    mov r5, r0
    ldr r0, =SECT + 12
    bl rec_kind
    mov r6, r0
    cmp r5, #K_G
    bne fx_a_ok
    cmp r6, #K_G
    beq fx_refuse
    cmp r6, #K_V                    @ G/V: B must win over a {0, 0} A, so its 28-bit seq must not be 0 (a tie serves A)
    bne 1f
    ldr r0, =SECT
    ldr r0, [r0, #16]
    bics r0, r0, #0xF0000000
    beq fx_refuse
1:  ldr r0, =SECT
    mov r1, r6
    bl fx_rec
    b fx_write
fx_a_ok:
    cmp r5, #K_V
    bne fx_none
    cmp r6, #K_G
    bne fx_none
    ldr r0, =SECT + 12
    movs r1, #K_V
    bl fx_rec
fx_write:
    mov r0, r4
    bl w_raw
    bl fx_view
    b fx_out
fx_none:
    movs r0, #0
    b fx_out
fx_refuse:
    mvn r0, #2
fx_out:
    pop {r4-r6, pc}

@ fx_view(r4 f) keeps r0: a fixed file is a changed number (whatever w_raw answered): GEN + 1 when SEL or LASTRD names
@ it (a needs-fix file played the blank table: AFB reads it again; the cmd module's gen_if_sel rule), and its dirty
@ bit set (the name cache reads it again). File 0 (the descriptor) is no number. Clobbers r1..r3, r12.
fx_view:
    cmp r4, #0
    beq 2f
    VOLW r1, VO_ID                  @ a version file is no number of the name cache or of AFB
    cmp r1, #0
    bne 2f
    adds r1, r4, #(LO - 1)
    ldr r12, =SB
    ldr r2, [r12, #SB_SEL]
    ldr r3, [r12, #SB_LASTRD]
    cmp r1, r2
    it ne
    cmpne r1, r3
    bne 1f
    ldr r2, [r12, #SB_GEN]
    adds r2, #1
    str r2, [r12, #SB_GEN]
1:  subs r1, r4, #1
    lsrs r2, r1, #5
    add r2, r12, r2, lsl #2
    ldr r3, [r2, #SB_DIRTY]
    and r1, r1, #31
    mov.w r12, #1
    lsl r12, r12, r1
    orr r3, r3, r12
.if LITE
    ldr r1, [r2, #SB_LDIRTY]
    orr r1, r1, r12
    str r1, [r2, #SB_LDIRTY]
.endif
    str r3, [r2, #SB_DIRTY]
2:  bx lr

@ fx_rec(r0 record, r1 the other record's kind): {0, 0, crc32(0, 0)} when the other is V, else 12 zero bytes
fx_rec:
    movs r2, #0
    str r2, [r0]
    str r2, [r0, #4]
    cmp r1, #K_V
    bne 1f
    ldr r2, =ZREC_CRC
1:  str r2, [r0, #8]
    bx lr

@ ce_clear_old() -> OLD_NF (FN6c's store cleared) or < 0: -68 locked, -3 file 0 does not hold exactly OLD_DESC (a V
@ record of its 32 bytes, read raw from the copy rJFS would serve, or a needs-fix file's good copy), -65 card error.
@ Then 512 zero bytes over the first sector of files OLD_NF - 1 .. 1 and file 0 last (blank_check wants whole zero
@ sectors), each by w_raw (gated). The first failed write ends it before file 0: the old descriptor stays, and the op
@ runs again.
ce_clear_old:
    push {r4, lr}
    VOLW r0, VO_ID                  @ the old store lies under volume 0 only
    cmp r0, #0
    bne co_bad
    bl gate
    cmp r0, #0
    bne co_out
    movs r0, #0
    movs r1, #0
    bl ce_classify
    cmp r0, #0
    blt co_io
    ldr r3, =VARS                   @ every state but a V record (clean, or V/G, G/V) leaves V_LEN 0
    ldr r0, [r3, #V_LEN]
    cmp r0, #32
    bne co_bad
    ldr r2, [r3, #V_COPY]
    ldr r1, =COPY_BYTES
    mul r2, r2, r1
    adds r2, #DATA0
    ldr r0, =HDR
    movs r1, #32
    movs r3, #0
    mov.w r12, #0
    bl rdb
    cmp r0, #0
    blt co_io
    ldr r0, =HDR
    adr.w r1, old_desc_img
    movs r2, #32
    bl cmp_bytes
    cmp r0, #0
    bne co_bad
    ldr r0, =SECT
    mov.w r1, #512
    bl zero
    movs r4, #(OLD_NF - 1)
2:  mov r0, r4
    bl w_raw
    cmp r0, #0
    blt co_io
    subs r4, #1
    bge 2b
    movs r0, #OLD_NF
    b co_out
co_bad:
    mvn r0, #2
    b co_out
co_io:
    cmn r0, #68
    beq co_out
    mvn r0, #64
co_out:
    pop {r4, pc}

.ltorg
.balign 4
desc_img:                           @ the descriptor file 0 holds (nam_store.DESC)
    .word DESC_W0, DESC_W1, DESC_W2, DESC_W3, DESC_W4, DESC_W5, DESC_W6, DESC_W7
old_desc_img:                       @ FN6c's descriptor (nam_store.OLD_DESC): CLEAR_OLD runs only on exactly this
    .word OLD_DESC_W0, OLD_DESC_W1, OLD_DESC_W2, OLD_DESC_W3, OLD_DESC_W4, OLD_DESC_W5, OLD_DESC_W6, OLD_DESC_W7
vdesc_img:                          @ the version region's descriptor, its file 0 (nam_store.VDESC)
    .word VDESC_W0, VDESC_W1, VDESC_W2, VDESC_W3, VDESC_W4, VDESC_W5, VDESC_W6, VDESC_W7

@ ---------------------------------------------------------------------------------------------------------------------
@ ce_commit_start(r0 f, r1 replace) -> 0 (the writer is open and the header written; C_PHASE 1) or < 0
@ (-68 locked, -67 occupied, -65 card / rJFS error, -32 a commit is running, -3 bad f)
ce_commit_start:
    push {r4-r6, lr}
    mov r4, r0
    mov r5, r1
    bl gate
    cmp r0, #0
    bne cs_out
    cmp r4, #1
    blo cs_bad
    VOLW r12, VO_NF
    cmp r4, r12
    bhs cs_bad
    ldr r0, =SESS
    ldr r1, [r0, #C_PHASE]
    cmp r1, #1
    beq cs_busy
    mov r0, r4
    movs r1, #0
    bl ce_classify
    cmp r0, #0
    blt cs_io
    cmp r0, #ST_FIX
    bne 1f
    mov r0, r4
    bl fix
    cmp r0, #0
    blt cs_io
    mov r0, r4
    movs r1, #0
    bl ce_classify
    cmp r0, #0
    blt cs_io
1:  cmp r0, #ST_EMPTY
    beq cs_open
    cbz r5, cs_occupied
    cmp r0, #ST_DAMAGED             @ REPLACE: the old file goes first (one record write)
    bne 2f
    ldr r0, =SECT                   @ G/G: both records zeroed (SECT holds the first sector)
    movs r1, #24
    bl zero
    mov r0, r4
    bl w_raw
    b 3f
2:  mov r0, r4
    bl w_delete
3:  cmp r0, #0
    blt cs_io
    mov r0, r4
    movs r1, #0
    bl ce_classify
    cmp r0, #ST_EMPTY
    bne cs_io
cs_open:
    mov r0, r4
    bl w_open
    cmp r0, #0
    blt cs_io
    ldr r0, =META
    movs r1, #HDR_LEN
    bl w_write
    cmp r0, #0
    blt cs_abort
    ldr r1, =SESS
    movs r0, #1
    str r0, [r1, #C_PHASE]
    movs r0, #0
    str r0, [r1, #C_DONE]
    str r0, [r1, #C_RESULT]
    str r4, [r1, #C_F]
    b cs_out
cs_abort:
    bl w_abort
cs_io:
    cmn r0, #68
    beq cs_out
    mvn r0, #64
    b cs_out
cs_occupied:
    mvn r0, #66
    b cs_out
cs_busy:
    mvn r0, #31
    b cs_out
cs_bad:
    mvn r0, #2
cs_out:
    pop {r4-r6, pc}

@ ce_commit_step(r0 sectors) -> 1 (more to write), 0 (closed, read back and checked: C_PHASE 2), < 0 (failed: C_PHASE 3,
@ C_RESULT = the code). Writes at most r0 * 512 payload bytes; the last step closes (commit), then reads the file back
@ raw: the header must equal META and the payload's CRC the declared one, else the file is deleted again (-66).
ce_commit_step:
    push {r4-r6, lr}
    ldr r4, =SESS
    ldr r1, [r4, #C_PHASE]
    cmp r1, #1
    bne st_idle
    lsls r5, r0, #9
    ldr r0, [r4, #S_TOTAL]
    ldr r1, [r4, #C_DONE]
    subs r6, r0, r1
    beq st_close
    cmp r6, r5
    it hi
    movhi r6, r5
    ldr r0, =STAGING
    add r0, r1
    mov r1, r6
    bl w_write
    cmp r0, #0
    blt st_fail_abort
    ldr r1, [r4, #C_DONE]
    add r1, r6
    str r1, [r4, #C_DONE]
    ldr r0, [r4, #S_TOTAL]
    cmp r1, r0
    blo st_more
st_close:
    bl w_close
    cmp r0, #0
    blt st_fail_abort               @ a failed close keeps its writer slot and stream: rjfs_abort releases both
    ldr r0, [r4, #C_F]
    movs r1, #1
    bl ce_classify
    cmp r0, #ST_OK
    bne st_rb_bad
    ldr r0, =HDR
    ldr r1, =META
    movs r2, #HDR_LEN
    bl cmp_bytes
    cbnz r0, st_rb_bad
    ldr r3, =VARS
    movs r0, #0
    str r0, [r3, #V_RDCRC]
    ldr r2, [r3, #V_COPY]
    ldr r1, =COPY_BYTES
    mul r2, r2, r1
    adds r2, #(DATA0 + HDR_LEN)
    movs r0, #0
.if LITE
    ldr r1, [r4, #S_TOTAL]          @ the kind's PLEN (BEGIN checked it)
.else
    ldr r1, =PLEN
.endif
    ldr r3, [r4, #C_F]
    mov.w r12, #1
    bl rdb
    cmp r0, #0
    blt st_rb_bad
    ldr r3, =VARS
    ldr r0, [r3, #V_RDCRC]
    ldr r1, [r4, #S_CRC]
    cmp r0, r1
    bne st_rb_bad
    movs r0, #2
    str r0, [r4, #C_PHASE]
    movs r0, #0
    str r0, [r4, #C_RESULT]
    b st_out
st_more:
    movs r0, #1
    b st_out
st_fail_abort:
    bl w_abort
st_fail:
    mvn r0, #64
    b st_end
st_rb_bad:
    ldr r0, [r4, #C_F]
    bl w_delete
    mvn r0, #65
st_end:
    movs r1, #3
    str r1, [r4, #C_PHASE]
    str r0, [r4, #C_RESULT]
    b st_out
st_idle:
    mvn r0, #2
st_out:
    pop {r4-r6, pc}

@ ce_delete(r0 f, r1 damaged) -> 0 / < 0. damaged = 1 (DELETE flag 13): only a G/G file; both records zeroed by one raw
@ write. Otherwise rjfs_delete of a file with clean records (a needs-fix file is fixed first); -46 when empty.
ce_delete:
    push {r4-r6, lr}
    mov r4, r0
    mov r5, r1
    bl gate
    cbnz r0, dl_out
    cmp r4, #1
    blo dl_bad
    VOLW r12, VO_NF
    cmp r4, r12
    bhs dl_bad
    mov r0, r4
    movs r1, #0
    bl ce_classify
    cmp r0, #0
    blt dl_io
    cbz r5, dl_normal
    cmp r0, #ST_DAMAGED
    bne dl_bad
    ldr r0, =SECT
    movs r1, #24
    bl zero
    mov r0, r4
    bl w_raw
    b dl_check
dl_normal:
    cmp r0, #ST_EMPTY
    beq dl_none
    cmp r0, #ST_DAMAGED
    beq dl_bad
    cmp r0, #ST_FIX
    bne 1f
    mov r0, r4
    bl fix
    cmp r0, #0
    blt dl_io
1:  mov r0, r4
    bl w_delete
dl_check:
    cmp r0, #0
    blt dl_io
    mov r0, r4
    movs r1, #0
    bl ce_classify
    cmp r0, #ST_EMPTY
    bne dl_io
    movs r0, #0
    b dl_out
dl_none:
    mvn r0, #45
    b dl_out
dl_bad:
    mvn r0, #2
    b dl_out
dl_io:
    cmn r0, #68
    beq dl_out
    mvn r0, #64
dl_out:
    pop {r4-r6, pc}

.ltorg

@ ---------------------------------------------------------------------------------------------------------------------
@ ce_read(r0 f, r1 offset, r2 n, r3 dst) -> bytes read (<= n) / < 0: payload bytes of an ok or needs-resend file, raw
@ (NAM_STORE_LITE: bounded by the header's PLEN, the kind's)
ce_read:
    push {r4-r8, lr}
    mov r4, r0
    mov r5, r1
    mov r6, r2
    mov r7, r3
    cmp r4, #1
    blo rd_bad
    VOLW r12, VO_NF
    cmp r4, r12
    bhs rd_bad
    mov r0, r4
    movs r1, #1
    bl ce_classify
    cmp r0, #0
    blt rd_io
    cmp r0, #ST_EMPTY
    beq rd_none
    cmp r0, #ST_FIX
    beq rd_fix
    cmp r0, #ST_OK
    beq 1f
    cmp r0, #ST_RESEND
    bne rd_refused
.if LITE
1:  ldr r0, =HDR
    ldr r0, [r0, #H_PLEN]           @ the kind's PLEN (hdr_state checked it for OK and RESEND)
.else
1:  ldr r0, =PLEN
.endif
    cmp r5, r0
    bhs rd_bad
    subs r0, r0, r5
    cmp r6, r0
    it hi
    movhi r6, r0
    ldr r3, =VARS
    ldr r2, [r3, #V_COPY]
    ldr r1, =COPY_BYTES
    mul r2, r2, r1
    add r2, r5
    adds r2, #(DATA0 + HDR_LEN)
    mov r0, r7
    mov r1, r6
    mov r3, r4
    mov.w r12, #0
    bl rdb
    cmp r0, #0
    blt rd_io
    mov r0, r6
    b rd_out
rd_fix:
    bl refused
rd_refused:
    mvn r0, #63
    b rd_out
rd_none:
    mvn r0, #45
    b rd_out
rd_bad:
    mvn r0, #2
    b rd_out
rd_io:
    mvn r0, #64
rd_out:
    pop {r4-r8, pc}

@ ce_read_capture(r0 f, r1 dst, r2 max) -> PLEN, or -60 empty, -61 damaged (NAM_STORE_LITE: or a kind 2 / 3 file, before a
@ byte is copied), -62 needs-fix, -63 another layout / value map, -64 busy (a split COMMIT holds the cache), -65 not
@ mounted. Raw reads only: it writes nothing in any state.
ce_read_capture:
    push {r4-r6, lr}
    mov r4, r0
    mov r5, r1
    mov r6, r2
    ldr r3, =SB
    ldr r0, [r3, #SB_MOUNT]
    cmp r0, #0
    beq rc_nomount
    ldr r3, =SESS
    ldr r0, [r3, #C_PHASE]
    cmp r0, #1
    beq rc_busy
    cmp r4, #1
    blo rc_empty
    VOLW r12, VO_NF
    cmp r4, r12
    bhs rc_empty
    mov r0, r4
    movs r1, #1
    bl ce_classify
    cmp r0, #0
    blt rc_damaged
    cmp r0, #ST_EMPTY
    beq rc_empty
    cmp r0, #ST_FIX
    beq rc_fix
    cmp r0, #ST_RESEND
    beq rc_foreign
    cmp r0, #ST_OK
    bne rc_damaged
.if LITE
    ldr r0, =HDR
    ldrb r0, [r0, #H_KIND]
    cmp r0, #KIND_FULL
    bne rc_damaged                  @ kinds 2 / 3: never a Full block's (before a byte is copied; Full store answers -61 too)
.endif
    ldr r0, =PLEN
    cmp r6, r0
    blo rc_damaged
    ldr r3, =VARS
    movs r0, #0
    str r0, [r3, #V_RDCRC]
    ldr r2, [r3, #V_COPY]
    ldr r1, =COPY_BYTES
    mul r2, r2, r1
    adds r2, #(DATA0 + HDR_LEN)
    mov r0, r5
    ldr r1, =PLEN
    mov r3, r4
    mov.w r12, #1
    bl rdb
    cmp r0, #0
    blt rc_damaged
    ldr r3, =VARS
    ldr r0, [r3, #V_RDCRC]
    ldr r1, =HDR
    ldr r1, [r1, #H_PCRC]
    cmp r0, r1
    bne rc_damaged
    ldr r0, =PLEN
    b rc_out
rc_fix:
    bl refused
    b rc_out
rc_nomount:
    mvn r0, #64
    b rc_out
rc_busy:
    mvn r0, #63
    b rc_out
rc_empty:
    mvn r0, #59
    b rc_out
rc_foreign:
    mvn r0, #62
    b rc_out
rc_damaged:
    mvn r0, #60
rc_out:
    pop {r4-r6, pc}

@ refused() -> -62: REPAIRS_REFUSED + 1 (a file was not opened or read because the stock repair would run)
refused:
    ldr r1, =SB
    ldr r0, [r1, #SB_REPAIRS]
    adds r0, #1
    str r0, [r1, #SB_REPAIRS]
    mvn r0, #61
    bx lr

.if LITE
@ ce_read_lite(r0 f, r1 dst) -> LITE_PLEN and r1 = kind | layer << 8 (the header's kind and flags bytes): a kind 2 / 3
@ file's payload (WAV order) at dst, its CRC checked against PCRC; or -60 empty, -61 damaged, a Full or a bad payload
@ CRC, -62 needs-fix (refused, counted), -64 busy (a split COMMIT holds the cache), -65 not mounted. Raw reads only (the
@ ce_read_capture rules); r1 is defined only when r0 > 0.
ce_read_lite:
    push {r4-r6, lr}
    mov r4, r0
    mov r5, r1
    ldr r3, =SB
    ldr r0, [r3, #SB_MOUNT]
    cbz r0, rl_nomount
    ldr r3, =SESS
    ldr r0, [r3, #C_PHASE]
    cmp r0, #1
    beq rl_busy
    cmp r4, #1
    blo rl_empty
    VOLW r12, VO_NF
    cmp r4, r12
    bhs rl_empty
    mov r0, r4
    movs r1, #1
    bl ce_classify
    cmp r0, #0
    blt rl_damaged
    cmp r0, #ST_EMPTY
    beq rl_empty
    cmp r0, #ST_FIX
    beq rl_fix
    cmp r0, #ST_OK
    bne rl_damaged
    ldr r6, =HDR
    ldrb r0, [r6, #H_KIND]
    cmp r0, #KIND_FULL
    beq rl_damaged                  @ a Full: AFB's (ST_OK and another kind is 2 or 3: hdr_state)
    ldr r3, =VARS
    movs r0, #0
    str r0, [r3, #V_RDCRC]
    ldr r2, [r3, #V_COPY]
    ldr r1, =COPY_BYTES
    mul r2, r2, r1
    adds r2, #(DATA0 + HDR_LEN)
    mov r0, r5
    mov.w r1, #LITE_PLEN
    mov r3, r4
    mov.w r12, #1
    bl rdb
    cmp r0, #0
    blt rl_damaged
    ldr r3, =VARS
    ldr r0, [r3, #V_RDCRC]
    ldr r1, [r6, #H_PCRC]
    cmp r0, r1
    bne rl_damaged
    ldrh r1, [r6, #H_KIND]
    mov.w r0, #LITE_PLEN
    pop {r4-r6, pc}
rl_fix:
    bl refused
    pop {r4-r6, pc}
rl_nomount:
    mvn r0, #64
    pop {r4-r6, pc}
rl_busy:
    mvn r0, #63
    pop {r4-r6, pc}
rl_empty:
    mvn r0, #59
    pop {r4-r6, pc}
rl_damaged:
    mvn r0, #60
    pop {r4-r6, pc}
.endif

@ ce_free() -> r0 free files, r1 the lowest free f (0 none)
ce_free:
    push {r4-r6, lr}
    movs r4, #1
    movs r5, #0
    movs r6, #0
1:  mov r0, r4
    movs r1, #0
    bl ce_classify
    cmp r0, #ST_EMPTY
    bne 2f
    adds r5, #1
    cbnz r6, 2f
    mov r6, r4
2:  adds r4, #1
    VOLW r12, VO_NF
    cmp r4, r12
    blo 1b
    mov r0, r5
    mov r1, r6
    pop {r4-r6, pc}

@ ce_find_cid(r0 cid (16 bytes), r1 f to skip) -> the f whose header holds that cid, or 0
ce_find_cid:
    push {r4-r6, lr}
    mov r5, r0
    mov r6, r1
    movs r4, #1
1:  cmp r4, r6
    beq 2f
    mov r0, r4
    movs r1, #1
    bl ce_classify
    cmp r0, #0
    blt 2f
    cmp r0, #ST_EMPTY
    beq 2f
    cmp r0, #ST_DAMAGED
    beq 2f
    ldr r0, =HDR + H_CID
    mov r1, r5
    movs r2, #16
    bl cmp_bytes
    cbz r0, 3f
2:  adds r4, #1
    VOLW r12, VO_NF
    cmp r4, r12
    blo 1b
    movs r0, #0
    pop {r4-r6, pc}
3:  mov r0, r4
    pop {r4-r6, pc}

.ltorg

@ ---------------------------------------------------------------------------------------------------------------------
@ Debug (NAM_STORE_DEBUG; the command module refuses them without the switch, and -68 while locked).
@ ce_torn(r0 f, r1 len) -> 0 / < 0: an interrupted write into an empty file: open a writer, write len bytes (META,
@ then the staging), abort without commit (rjfs_abort flushes the data and the invalidated record).
ce_torn:
    push {r4-r6, lr}
    mov r4, r0
    mov r5, r1
    bl gate
    cbnz r0, tn_out
    cmp r4, #1
    blo tn_bad
    VOLW r12, VO_NF
    cmp r4, r12
    bhs tn_bad
    ldr r0, =FLEN
    cmp r5, r0
    bhi tn_bad
    mov r0, r4
    movs r1, #0
    bl ce_classify
    cmp r0, #0
    blt tn_io
    cmp r0, #ST_EMPTY
    bne tn_occupied
    mov r0, r4
    bl w_open
    cmp r0, #0
    blt tn_io
    mov r6, r5
    cmp r6, #HDR_LEN
    it hi
    movhi r6, #HDR_LEN
    cbz r6, 1f
    ldr r0, =META
    mov r1, r6
    bl w_write
    cmp r0, #0
    blt 2f
1:  subs r5, r5, r6
    beq 2f
    ldr r0, =STAGING
    mov r1, r5
    bl w_write
2:  bl w_abort
    cmp r0, #0
    blt tn_io
    movs r0, #0
    b tn_out
tn_occupied:
    mvn r0, #66
    b tn_out
tn_bad:
    mvn r0, #2
    b tn_out
tn_io:
    cmn r0, #68
    beq tn_out
    mvn r0, #64
tn_out:
    pop {r4-r6, pc}

@ ce_craft(r0 f, r1 cell 0..8) -> 0 / < 0: records A and B set to (cell / 3, cell % 3) with 0 V (kept when already V,
@ else {0, 0, crc32(0, 0)}), 1 Z (zeros), 2 G (0x47 bytes); one raw write of the file's first sector
ce_craft:
    push {r4-r6, lr}
    mov r4, r0
    mov r5, r1
    bl gate
    cbnz r0, cr_out
    cmp r4, #1
    blo cr_bad
    VOLW r12, VO_NF
    cmp r4, r12
    bhs cr_bad
    cmp r5, #8
    bhi cr_bad
    mov r0, r4
    bl rd_sec0
    cmp r0, #0
    blt cr_io
    movs r1, #3
    udiv r6, r5, r1
    mls r5, r6, r1, r5
    ldr r0, =SECT
    mov r1, r6
    bl craft_rec
    ldr r0, =SECT + 12
    mov r1, r5
    bl craft_rec
    mov r0, r4
    bl w_raw
    cmp r0, #0
    blt cr_io
    movs r0, #0
    b cr_out
cr_bad:
    mvn r0, #2
    b cr_out
cr_io:
    cmn r0, #68
    beq cr_out
    mvn r0, #64
cr_out:
    pop {r4-r6, pc}

craft_rec:                          @ (r0 record, r1 kind)
    push {r3-r5, lr}
    mov r4, r0
    mov r5, r1
    cmp r5, #K_G
    beq 2f
    cmp r5, #K_Z
    beq 1f
    bl rec_kind
    cbz r0, 3f
    mov r0, r4
    movs r1, #K_V
    bl fx_rec
    b 3f
1:  mov r0, r4
    movs r1, #K_Z
    bl fx_rec
    b 3f
2:  ldr r0, =0x47474747
    str r0, [r4]
    str r0, [r4, #4]
    str r0, [r4, #8]
3:  pop {r3-r5, pc}

.ltorg

@ ---------------------------------------------------------------------------------------------------------------------
@ The wrappers: the only places that call a function which can write the card. Each checks the write gate first.
@ gate() -> 0 when armed (SB_WGATE == 1), else -68
gate:                               @ (clobbers r0, r1) both: this boot's init ran, and WGATE == 1
    adr.w r0, ce_boot
    ldr r0, [r0]
    ldr r1, =BOOT_MAGIC
    cmp r0, r1
    bne 1f
    ldr r0, =SB
    ldr r0, [r0, #SB_WGATE]
    cmp r0, #1
    bne 1f
    movs r0, #0
    bx lr
1:  mvn r0, #67
    bx lr

.balign 4
ce_boot:                            @ run-time: BOOT_MAGIC once ce_init ran this boot (0 in the image)
    .word 0

@ w_open(r0 f 1..NF-1) / w_open0() (file 0: the descriptor) -> rjfs_open(fs, f, 1, HANDLE, 0)'s result, -68, -62
@ (the raw check says the stock repair would run: refused) or -3 (bounds)
w_open0:
    movs r0, #0
    b wo_any
w_open:
    cmp r0, #1
    blo wo_bad0
wo_any:
    push {r4, lr}
    mov r4, r0
    VOLW r12, VO_NF
    cmp r4, r12
    bhs wo_bad
    bl gate
    cbnz r0, wo_out
    mov r0, r4
    movs r1, #0
    bl ce_classify
    cmp r0, #0
    blt wo_out
    cmp r0, #ST_FIX
    beq wo_refuse
    cmp r0, #ST_DAMAGED
    beq wo_refuse
    sub sp, #8
    movs r0, #0
    str r0, [sp]                    @ force 0
    VOLW r0, VO_FS
    mov r1, r4
    movs r2, #1                     @ mode 1: write
    VOLW r3, VO_HANDLE
    ldr r12, =RJFS_OPEN
    blx r12
    add sp, #8
    b wo_out
wo_refuse:
    bl refused
    b wo_out
wo_bad:
    mvn r0, #2
wo_out:
    pop {r4, pc}
wo_bad0:
    mvn r0, #2
    bx lr

@ w_delete(r0 f 1..NF-1) -> rjfs_delete(fs, f)'s result / -68 / -62 / -3
w_delete:
    cmp r0, #1
    blo wo_bad0
    push {r4, lr}
    mov r4, r0
    VOLW r12, VO_NF
    cmp r4, r12
    bhs wd_bad
    bl gate
    cbnz r0, wd_out
    mov r0, r4
    movs r1, #0
    bl ce_classify
    cmp r0, #0
    blt wd_out
    cmp r0, #ST_FIX
    beq wd_refuse
    cmp r0, #ST_DAMAGED
    beq wd_refuse
    VOLW r0, VO_FS
    mov r1, r4
    ldr r3, =RJFS_DELETE
    blx r3
    b wd_out
wd_refuse:
    bl refused
    b wd_out
wd_bad:
    mvn r0, #2
wd_out:
    pop {r4, pc}

@ w_write(r0 buffer, r1 n) -> rjfs_write(HANDLE, buffer, n) / -68
w_write:
    push {r4-r6, lr}
    mov r4, r0
    mov r5, r1
    bl gate
    cbnz r0, ww_out
    VOLW r0, VO_HANDLE
    mov r1, r4
    mov r2, r5
    ldr r3, =RJFS_WRITE
    blx r3
ww_out:
    pop {r4-r6, pc}

@ w_close() -> rjfs_close(HANDLE) (the commit) / -68
w_close:
    push {r4, lr}
    bl gate
    cbnz r0, 1f
    VOLW r0, VO_HANDLE
    ldr r3, =RJFS_CLOSE
    blx r3
1:  pop {r4, pc}

@ w_abort() -> rjfs_abort(HANDLE) / -68. Then the fs starts afresh (ce_init: no card access): after a close that failed
@ at the header write, rjfs_abort leaves the file's writer bit set and every later open of it fails until a reboot
@ (rJFS line 0xca). Nothing else uses this fs, and the caller holds IR mutex A.
w_abort:
    push {r4, lr}
    bl gate
    cbnz r0, 1f
    VOLW r0, VO_HANDLE
    ldr r3, =RJFS_ABORT
    blx r3
    mov r4, r0
    bl fs_init                      @ the current volume's fs only
    mov r0, r4
1:  pop {r4, pc}

@ w_raw(r0 f) -> emmc_write_blocks(SECT, the file's first sector, 1) / -68 / -3: the one raw write (stale-record fix,
@ G/G zeroing, CRAFT). The sector is BASE_SEC + f * SPF with f < NF: inside the store, on a file's first sector.
w_raw:
    push {r4, lr}
    mov r4, r0
    VOLW r12, VO_NF
    cmp r4, r12
    bhs wr_bad
    bl gate
    cbnz r0, wr_out
    mov.w r0, #SPF
    VOLW r1, VO_BASE
    mla r1, r4, r0, r1
    ldr r0, =SECT
    movs r2, #1
    ldr r3, =EMMC_WRITE
    blx r3
    b wr_out
wr_bad:
    mvn r0, #2
wr_out:
    pop {r4, pc}

@ ---------------------------------------------------------------------------------------------------------------------
@ small helpers
zero:                               @ (r0 dst, r1 n)
    mov r2, r1
    movs r1, #0
    ldr r3, =MEMSET
    bx r3

copy:                               @ (r0 dst, r1 src, r2 n)
    ldr r3, =MEMCPY
    bx r3

crc:                                @ (r0 buffer, r1 n, r2 running crc) -> r0 (crc32_update: zlib's crc32)
    push {r2, lr}
    mov r2, r1
    mov r1, r0
    mov r0, sp
    ldr r3, =CRC_UPDATE
    blx r3
    pop {r0, pc}

cmp_bytes:                          @ (r0 a, r1 b, r2 n) -> 0 equal, 1 different
    cbz r2, 2f
1:  ldrb r3, [r0], #1
    ldrb r12, [r1], #1
    cmp r3, r12
    bne 3f
    subs r2, #1
    bne 1b
2:  movs r0, #0
    bx lr
3:  movs r0, #1
    bx lr

.ltorg
