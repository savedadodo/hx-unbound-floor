@ nam_store_cmd.s: editor command 0x13 (the captures store protocol) for FN6c (NAM_STORE_CMD; nam_store.py writes the
@ .equ lines in front). Wire: hx-edit-unbound floor_capture_store.py (P / R / STATES / error codes).
@
@ Registered as {nc_valid, nc_sync, 0} (nc_register, called by the ui_more chain): the dispatcher (0x280ee2a8) runs
@ nc_valid(stream, ctx) on the first piece of a request, sends the error reply itself when it returns < 0, and then
@ calls nc_sync(stream, ctx). nc_valid parses the params map (fixmap / map16, keys in any order, ints at any width,
@ fixstr / str8 / str16 / bin8 / bin16 data) into ctx + 0x10.. and, on success only, sets the arm token (V_TOKEN =
@ ctx). nc_sync acts only when the token matches and clears it first, so a continuation piece of an oversized
@ request (the dispatcher calls the sync slot again with a stale ctx) does nothing and sends nothing.
@ nc_sync takes IR mutex A (blocking, as the stock IR commands do), locks the write gate when the arm's time limit has
@ passed (nc_ttl), does the op, locks the gate after a COMMIT / ABORT / DELETE or an error (nc_relock), replies
@ through the stock reply writers (0x280ed960 ok with the raw MessagePack result, 0x280edac0 error; both pick the
@ service from the stream) and returns 0 (a negative return would make the dispatcher send a second reply). Every
@ reply is non-empty.
@
@ store_read_capture(idx, dst, max) and store_idle(allow_flush) are the functions AFB calls (through SB_FN_READ and
@ SB_FN_IDLE): try-lock only, never a write. store_idle is the idle mount (read-only, with no host) and runs the arm's
@ time limit between requests. One mount serves AFB, the idle path and every host op (SB_MOUNT); every change of it
@ from 0 or to 0 goes through nc_mount / nc_rescan / nc_moved (every number dirty, GEN + 1, IDLE_ST), and a change at
@ a number moves GEN when SEL or LASTRD (the number AFB last read) names it (gen_if_sel).
@ The store core is reached through nc_core (the build writes the core module's jump table | 1, or nc_stub | 1 when
@ NAM_STORE_EMMC is off); nc_feat holds the switches the build passed (FEAT_EMMC, FEAT_DEBUG, FEAT_AFB, and FEAT_HOST
@ in a build without NAM Full, whose Lite feed runs in the feed host, nam_afb.s assembled FULL 0).
@ NAM_STORE_LITE (`.if LITE`, nam_store.preamble(lite)): kinds 2 (NAM Lite, layer byte 0 / 16 / 14) and 3 (NAM Pedal)
@ beside the Full: BEGIN's key 5 = kind | layer << 8 (kind_ok), the kind's validator (lite_check), REPLACE by the same
@ cid and kind (occ_cmp), store_read_lite (SB_FN_LITE), the name cache's kind bits (nc_kindbits) and LDIRTY. Without
@ the switch every LITE block is out and the module is the Full store's byte for byte.

.macro CORE k
    mov.w r12, #(\k * 4)
    bl core_call
.endm
.macro VAL rd, k                    @ an int key's value, or a bytes key's pointer (r6 = ctx + PR_VALS)
    ldr \rd, [r6, #(8 * \k)]
.endm
.macro LEN rd, k                    @ a bytes key's length
    ldr \rd, [r6, #(8 * \k + 4)]
.endm

@ ---------------------------------------------------------------------------------------------------------------------
@ nc_register(): REGISTER(0x13, {nc_valid, nc_sync, 0}). Called once, after the stock registrations (A5: ui_more).
nc_register:
    push {r4, lr}
    sub sp, #16
    adr.w r0, nc_valid
    orr r0, r0, #1
    str r0, [sp, #4]
    adr.w r0, nc_sync
    orr r0, r0, #1
    str r0, [sp, #8]
    movs r0, #0
    str r0, [sp, #12]
    movs r0, #CMD
    add r1, sp, #4
    ldr r3, =REGISTER
    blx r3
    add sp, #16
    pop {r4, pc}

@ nc_init(): the boot init (A5's boot hook calls it before anything else): the state block's header (MAGIC, VERSION,
@ FN_READ = store_read_capture, FN_IDLE = store_idle), every other word of it zero (WGATE 0: locked; IDLE_ST pending),
@ the store's variables and session zero, the name cache zero (every entry not read yet), then the core's init (rjfs_init_buffered: no card access).
nc_init:
    push {r4, lr}
    ldr r0, =SB
    mov.w r1, #SB_LEN
    bl zero
    ldr r4, =SB
    ldr r0, =FN6C_MAGIC
    str r0, [r4, #SB_MAGIC]
    movs r0, #1
    str r0, [r4, #SB_VERSION]
    adr.w r0, store_read_capture
    orr r0, r0, #1
    str r0, [r4, #SB_FN_READ]
    adr.w r0, store_idle
    orr r0, r0, #1
    str r0, [r4, #SB_FN_IDLE]
.if LITE
    adr.w r0, store_read_lite
    orr r0, r0, #1
    str r0, [r4, #SB_FN_LITE]
.endif
    ldr r0, =VARS
    movs r1, #VARS_LEN
    bl zero
    ldr r0, =SESS
    movs r1, #SESS_LEN
    bl zero
    ldr r0, =SB                     @ the name cache: nothing read yet (the SDRAM may hold an earlier boot's)
    add.w r0, r0, #T_OFF
    mov.w r1, #T_LEN
    bl zero
    CORE CE_INIT                    @ the core's init also sets the core's own per-boot word
    adr.w r0, nc_boot               @ last: this boot's state block is in place
    ldr r1, =BOOT_MAGIC
    str r1, [r0]
    pop {r4, pc}

@ ---------------------------------------------------------------------------------------------------------------------
@ store_read_capture(r0 idx, r1 dst, r2 max) -> the payload length, or -60 empty, -61 damaged, -62 needs-fix, -63
@ another layout / value map, -64 busy (IR mutex A or the card mutex taken: try again next tick), -65 store not
@ mounted. Both mutexes by try-lock only: it never waits. Holding IR mutex A it records idx in LASTRD (gen_if_sel).
@ idx 0xFF: the RAM staging (only while STAGED_LEN > 0; its CRC is checked again on the copy; NAM_STORE_LITE: a kind 2 / 3
@ staging is -61). idx LO..HI (1..128): the core (NAM_STORE_LITE: a kind 2 / 3 file is -61, CE_RCAP).
store_read_capture:
    push {r4-r6, lr}
    mov r4, r0
    mov r5, r1
    mov r6, r2
    ldr r0, =IR_MUTEX_A
    ldr r3, =MUTEX_TRY
    blx r3
    cmp r0, #0
    bne rc_busy
    ldr r3, =SB
    str r4, [r3, #SB_LASTRD]        @ the number AFB asked for: its capture is in flight or in DSP 1
    cmp r4, #0xFF
    bne 1f
    ldr r3, =SB
    ldr r0, [r3, #SB_STAGED]
    cbz r0, rc_empty
.if LITE
    ldr r1, =SESS
    ldrb r1, [r1, #S_KIND]
    cmp r1, #KIND_FULL
    bne rc_damaged                  @ a Lite / Pedal staged: never a Full block's
.endif
    cmp r6, r0
    blo rc_damaged
    mov r6, r0
    mov r0, r5
    ldr r1, =STAGING
    mov r2, r6
    bl copy
    mov r0, r5
    mov r1, r6
    movs r2, #0
    bl crc
    ldr r3, =SESS
    ldr r1, [r3, #S_CRC]
    cmp r0, r1
    bne rc_damaged
    mov r4, r6
    b rc_unlock
1:  subs r0, r4, #LO
    cmp r0, #(NCAP - 1)
    bhi rc_empty
    ldr r0, =CARD_MUTEX             @ emmc_read_blocks takes it with the blocking lock: try it first (recursive, so
    ldr r3, =MUTEX_TRY              @ its own lock inside then succeeds at once)
    blx r3
    cmp r0, #0
    bne rc_card_busy
    subs r0, r4, #(LO - 1)
    mov r1, r5
    mov r2, r6
    CORE CE_RCAP
    mov r4, r0
    ldr r0, =CARD_MUTEX
    ldr r3, =MUTEX_UNLOCK
    blx r3
    b rc_unlock
rc_card_busy:
    mvn r4, #63
    b rc_unlock
rc_empty:
    mvn r4, #59
    b rc_unlock
rc_damaged:
    mvn r4, #60
rc_unlock:
    ldr r0, =IR_MUTEX_A
    ldr r3, =MUTEX_UNLOCK
    blx r3
    mov r0, r4
    pop {r4-r6, pc}
rc_busy:
    mvn r0, #63
    pop {r4-r6, pc}

.if LITE
@ store_read_lite(r0 idx, r1 dst) -> LITE_PLEN and r1 = kind | layer << 8: the kind 2 / 3 capture at idx 1..128, its
@ 8,192-byte payload in WAV order at dst (header and payload CRC checked: CE_RLITE); or -60 empty, -61 damaged or not
@ a Lite / Pedal (a Full is AFB's), -62 needs-fix, -64 busy (IR mutex A or the card mutex taken: try again next tick),
@ -65 store not mounted. The Lite feed's read (SB_FN_LITE). Both mutexes by try-lock only; never a write; LASTRD
@ (AFB's) untouched. r1 is defined only when r0 > 0.
store_read_lite:
    push {r4-r6, lr}
    mov r4, r0
    mov r5, r1
    ldr r0, =IR_MUTEX_A
    ldr r3, =MUTEX_TRY
    blx r3
    cmp r0, #0
    bne sl_busy
    subs r0, r4, #LO
    cmp r0, #(NCAP - 1)
    bhi sl_empty
    ldr r0, =CARD_MUTEX
    ldr r3, =MUTEX_TRY
    blx r3
    cmp r0, #0
    bne sl_card_busy
    subs r0, r4, #(LO - 1)
    mov r1, r5
    CORE CE_RLITE
    mov r4, r0
    mov r6, r1
    ldr r0, =CARD_MUTEX
    ldr r3, =MUTEX_UNLOCK
    blx r3
    b sl_unlock
sl_card_busy:
    mvn r4, #63
    b sl_unlock
sl_empty:
    mvn r4, #59
sl_unlock:
    ldr r0, =IR_MUTEX_A
    ldr r3, =MUTEX_UNLOCK
    blx r3
    mov r0, r4
    mov r1, r6
    pop {r4-r6, pc}
sl_busy:
    mvn r0, #63
    pop {r4-r6, pc}
.endif

@ ---------------------------------------------------------------------------------------------------------------------
@ store_idle(r0 allow_flush) -> 1 when this call read the card (the idle mount was tried, or names were read), or the
@ mount is still pending, a mutex was busy and allow_flush is 0 (AFB waits for the mount: at most IDLE_GATE such calls);
@ else 0. Mounted with the gate locked and allow_flush 1: nc_names(T_IDLE) when a dirty bit is set (both mutexes by
@ try-lock; busy: nothing this call).
@ AFB's tick calls it through SB_FN_IDLE in IDLE (0 at its head, 1 at its idle exits) and OFF (1) only.
@ Read-only: the mount runs only with the gate locked (WGATE 0: a locked ce_mount never formats and never fixes), never
@ while a split COMMIT runs, and nothing here writes the card. Both mutexes by try-lock (A, then the card); busy is
@ "the next call". Armed, every call takes IR mutex A and runs nc_ttl first (the arm's time limit with no request);
@ otherwise nothing to do (mounted, blank, given up, or a not-ours answer less than IDLE_RETRY_US ago) is lock-free.
@ The try: CE_CLASSIFY(0, 0) first (file 0 empty: BLANK, with no blank_check's 128 reads), else the mount: MOUNTED;
@ not mounted (not ours, or a card read error): FOREIGN, tried again IDLE_RETRY_US later, IDLE_RETRIES times, then
@ GIVEN_UP (a host op still mounts lazily).
store_idle:
    push {r4-r6, lr}
    mov r6, r0
    adr.w r0, nc_boot               @ nc_init not run this boot: nothing
    ldr r0, [r0]
    ldr r1, =BOOT_MAGIC
    cmp r0, r1
    bne si_zero
    ldr r4, =SB
    ldr r0, [r4, #SB_WGATE]
    cmp r0, #1
    beq si_try                      @ armed: no lock-free answer (nc_ttl on every call)
    ldr r0, [r4, #SB_MOUNT]
    cmp r0, #0
    bne si_names                    @ mounted
    ldrb r0, [r4, #SB_IDLE_ST]
    cmp r0, #IDLE_PENDING
    beq si_try
    cmp r0, #IDLE_FOREIGN
    bne si_zero                     @ blank or given up: a host op mounts
    ldr r3, =MICROS
    blx r3
    ldr r1, [r4, #SB_IDLE_T]
    subs r0, r0, r1
    ldr r1, =IDLE_RETRY_US
    cmp r0, r1
    blo si_zero                     @ not ours: the next try IDLE_RETRY_US after the last
si_try:
    ldr r0, =IR_MUTEX_A
    ldr r3, =MUTEX_TRY
    blx r3
    cmp r0, #0
    bne si_busy
    bl nc_ttl                       @ the idle tick's time limit check: an armed gate whose host has gone locks
    ldr r0, =SESS
    ldr r0, [r0, #C_PHASE]
    cmp r0, #1
    beq si_none                     @ a split COMMIT runs: nothing
    ldr r0, [r4, #SB_WGATE]
    cmp r0, #0
    bne si_none                     @ the gate open: never the mount (armed, ce_mount formats and fixes: writes)
    ldr r0, [r4, #SB_MOUNT]
    cmp r0, #0
    bne si_none
    ldrb r0, [r4, #SB_IDLE_ST]
    cmp r0, #IDLE_PENDING
    beq 1f
    cmp r0, #IDLE_FOREIGN
    bne si_none
1:  ldr r0, =CARD_MUTEX
    ldr r3, =MUTEX_TRY
    blx r3
    cmp r0, #0
    bne si_busy_a
    ldr r3, =MICROS
    blx r3
    str r0, [r4, #SB_IDLE_T]
    movs r0, #0
    movs r1, #0
    CORE CE_CLASSIFY
    cmp r0, #ST_EMPTY
    bne 2f
    movs r0, #IDLE_BLANK            @ file 0 empty: a blank range (formatted only by a host's armed op)
    b 3f
2:  bl nc_mount
    cbz r0, 4f
    movs r0, #IDLE_MOUNTED          @ (nc_moved wrote HOST: this mount is the idle path's)
    b 3f
4:  ldr r0, [r4, #SB_IDLE_ST]
    lsrs r0, r0, #8
    adds r0, #1                     @ one more not-ours answer
    lsls r1, r0, #8
    cmp r0, #IDLE_RETRIES
    ite ls
    addls r0, r1, #IDLE_FOREIGN
    addhi r0, r1, #IDLE_GIVEN_UP
3:  str r0, [r4, #SB_IDLE_ST]
    ldr r0, =CARD_MUTEX
    ldr r3, =MUTEX_UNLOCK
    blx r3
    movs r5, #1
    b si_unlock
si_none:
    movs r5, #0
si_unlock:
    ldr r0, =IR_MUTEX_A
    ldr r3, =MUTEX_UNLOCK
    blx r3
    mov r0, r5
    pop {r4-r6, pc}
si_busy_a:
    ldr r0, =IR_MUTEX_A
    ldr r3, =MUTEX_UNLOCK
    blx r3
si_busy:                            @ the next call; only a pending mount makes AFB wait (allow_flush 0)
    cmp r6, #0
    bne si_zero
    ldrb r0, [r4, #SB_IDLE_ST]
    cmp r0, #IDLE_PENDING
    bne si_zero
    ldr r0, [r4, #SB_IDLE_N]
    adds r0, #1
    str r0, [r4, #SB_IDLE_N]
    cmp r0, #IDLE_GATE
    bhi si_zero
    movs r0, #1
    pop {r4-r6, pc}
si_zero:
    movs r0, #0
    pop {r4-r6, pc}
si_names:                           @ mounted: the name cache's dirty numbers, T_IDLE a call (allow_flush 1 only)
    cmp r6, #0
    beq si_zero
    ldr r0, [r4, #SB_DIRTY]         @ (lock-free: nothing dirty, nothing to do)
    ldr r1, [r4, #(SB_DIRTY + 4)]
    orrs r0, r1
    ldr r1, [r4, #(SB_DIRTY + 8)]
    orrs r0, r1
    ldr r1, [r4, #(SB_DIRTY + 12)]
    orrs r0, r1
    beq si_zero
    ldr r0, =IR_MUTEX_A
    ldr r3, =MUTEX_TRY
    blx r3
    cmp r0, #0
    bne si_zero
    ldr r0, =CARD_MUTEX
    ldr r3, =MUTEX_TRY
    blx r3
    cmp r0, #0
    bne si_none
    movs r0, #T_IDLE
    bl nc_names                  @ (read-only: classify reads, never a write)
    ldr r0, =CARD_MUTEX
    ldr r3, =MUTEX_UNLOCK
    blx r3
    movs r5, #1
    b si_unlock

.ltorg

@ ---------------------------------------------------------------------------------------------------------------------
@ nc_valid(r0 stream, r1 ctx) -> 0 (parsed; the arm token is set) or < 0 (-3 bad params, -46 index out of range, -32
@ not initialised). ctx: {buffer, length, params offset, ..., u16 seq @ 0xC}; the parse record goes to ctx + 0x10:
@ PR_SEEN (bit k: key k given), PR_OP, PR_VALS + 8k {value or pointer, length or -1 for an int}.
nc_valid:
    push {r4-r11, lr}
    sub sp, #4
    mov r11, r1
    ldr r0, =VARS
    movs r1, #0
    str r1, [r0, #V_TOKEN]          @ the arm token: cleared before anything else
    adr.w r0, nc_boot               @ nc_init not run this boot: the state block may be a previous boot's (-32)
    ldr r0, [r0]
    ldr r1, =BOOT_MAGIC
    cmp r0, r1
    bne v_busy
    ldr r0, =SB
    ldr r0, [r0, #SB_MAGIC]
    ldr r1, =FN6C_MAGIC
    cmp r0, r1
    bne v_busy
    add r0, r11, #PR_SEEN
    movs r1, #(PR_VALS + 8 * PR_KEYS - PR_SEEN)
    bl zero
    ldr r4, [r11]                   @ the request
    ldr r0, [r11, #8]               @ where its params start
    ldr r1, [r11, #4]               @ its length
    cmp r0, r1
    bhs v_bad
    adds r5, r4, r1                 @ end
    adds r4, r4, r0                 @ p
    ldrb r0, [r4], #1
    and r1, r0, #0xF0
    cmp r1, #0x80
    bne 1f
    and r6, r0, #0x0F               @ fixmap
    b v_pairs
1:  cmp r0, #0xDE                   @ map16
    bne v_bad
    adds r1, r4, #2
    cmp r1, r5
    bhi v_bad
    ldrb r6, [r4]
    ldrb r1, [r4, #1]
    orr r6, r1, r6, lsl #8
    adds r4, #2
v_pairs:
    cmp r6, #0
    beq v_done
    mov r0, r4
    mov r1, r5
    bl mp_read                      @ the key: an int
    cmp r0, #0
    beq v_bad
    adds r2, #1
    bne v_bad
    mov r7, r1
    mov r1, r5
    bl mp_read                      @ its value
    cmp r0, #0
    beq v_bad
    mov r4, r0
    cmp r7, #PR_KEYS
    bhs v_next                      @ keys 24 and up: read and ignored
    ldr r0, [r11, #PR_SEEN]
    movs r3, #1
    lsls r3, r7
    tst r0, r3
    bne v_bad                       @ a key given twice
    orrs r0, r3
    str r0, [r11, #PR_SEEN]
    movw r0, #((1 << 4) | (1 << 8) | (1 << 9))
    tst r0, r3                      @ keys 4 (data), 8 (name), 9 (cid) are bytes; every other key an int
    beq 2f
    cmp r2, #-1
    beq v_bad
    b 3f
2:  cmp r2, #-1
    bne v_bad
3:  add r0, r11, #PR_VALS
    add r0, r0, r7, lsl #3
    str r1, [r0]
    str r2, [r0, #4]
v_next:
    subs r6, #1
    b v_pairs
v_done:
    ldr r0, [r11, #PR_SEEN]
    tst r0, #2
    beq v_bad                       @ no op
    ldr r7, [r11, #(PR_VALS + 8)]
    adr.w r3, op_table
4:  ldrb r0, [r3]
    cmp r0, #0xFF
    beq v_bad                       @ not an op of this build
    cmp r0, r7
    beq 5f
    adds r3, #4
    b 4b
5:  ldrb r0, [r3, #1]
    ldr r1, nc_feat
    bic r0, r0, r1
    cmp r0, #0
    bne v_bad                       @ its switch is off
    ldrh r0, [r3, #2]
    ldr r1, [r11, #PR_SEEN]
    bic r0, r0, r1
    cmp r0, #0
    bne v_bad                       @ a key it needs is missing
    str r7, [r11, #PR_OP]
    mov r0, r7
    bl v_ranges
    cmp r0, #0
    blt v_ret
    ldr r0, =VARS
    str r11, [r0, #V_TOKEN]         @ armed: nc_sync may act on this ctx once
    movs r0, #0
v_ret:
    add sp, #4
    pop {r4-r11, pc}
v_bad:
    mvn r0, #2
    b v_ret
v_busy:
    mvn r0, #31
    b v_ret

@ v_ranges(r0 op) -> 0 / -3 / -46: the checks that need no store state (r11 = ctx)
v_ranges:
    push {r4-r6, lr}
    add r6, r11, #PR_VALS
    ldr r4, [r11, #PR_SEEN]
    mov r5, r0
    tst r4, #(1 << 13)              @ flag 13 is 0 or 1 (except CRAFT's cell)
    beq 1f
    cmp r5, #0x43
    beq 1f
    VAL r0, 13
    cmp r0, #1
    bhi vr_bad
1:  cmp r5, #1
    beq vr_list
    cmp r5, #2
    beq vr_begin
    cmp r5, #3
    beq vr_put
    cmp r5, #6
    beq vr_delete
    cmp r5, #7
    beq vr_read
    cmp r5, #9
    beq vr_select
    cmp r5, #0x42
    beq vr_torn
    cmp r5, #0x43
    beq vr_craft
    cmp r5, #0x48
    beq vr_arm
    cmp r5, #0x4B
    beq vr_clear
.if LITE
    cmp r5, #0x4C
    beq vr_pool
.endif
    b vr_ok
vr_list:
    tst r4, #(1 << 16)              @ places 0 / 1; with it an idx, when given, is a number
    beq vl_count
    VAL r0, 16
    cmp r0, #1
    bhi vr_bad
    tst r4, #(1 << 11)
    beq vl_count
    VAL r0, 11
    bl idx_ok
    cmp r0, #0
    bne vr_out
vl_count:
    tst r4, #(1 << 3)
    beq vr_ok
    VAL r0, 3
    subs r0, #1
    cmp r0, #(PAGE - 1)
    bhi vr_bad                      @ count 1..16
    b vr_ok
vr_begin:
.if LITE
    VAL r0, 5
    cmp r0, #KIND_FULL
    bne vb_kind                     @ kinds 2 / 3: layout / vmap 0 or absent (op_begin)
    and r0, r4, #((1 << 10) | (1 << 14))
    cmp r0, #((1 << 10) | (1 << 14))
    bne vr_bad                      @ kind 1: both keys, as without the switch
vb_kind:
.endif
    tst r4, #(1 << 15)              @ an amp id (a version): not 0, and a number (key 11) to put it at
    beq vb_noamp
    VAL r0, 15
    cmp r0, #0
    beq vr_bad
    VAL r0, 11
    cmp r0, #-1
    beq vr_bad
vb_noamp:
    VAL r0, 11
    cmp r0, #-1
    beq 2f
    bl idx_ok
    cmp r0, #0
    bne vr_out
2:  LEN r0, 8
    cmp r0, #63
    bhi vr_bad                      @ name: at most 63 bytes
    LEN r0, 9
    cmp r0, #16
    bne vr_bad                      @ cid: 16 bytes
    b vr_ok
vr_put:
    LEN r0, 4
    subs r0, #1
    movw r1, #(PUT_MAX - 1)
    cmp r0, r1
    bhi vr_bad                      @ data: 1..PUT_MAX bytes
    b vr_ok
vr_delete:
    VAL r0, 11
    bl idx_ok
    cmp r0, #0
    bne vr_out
    tst r4, #(1 << 17)              @ a version slot: place 1..5, the cid when given (without: a damaged slot only)
    beq vd_n
    VAL r0, 17
    subs r0, #1
    cmp r0, #(VPLACES - 1)
    bhi vr_bad
    tst r4, #(1 << 9)
    beq vr_ok
    b vd_cid
vd_n:
    tst r4, #(1 << 13)
    beq 3f
    VAL r0, 13
    cmp r0, #1
    beq vr_ok                       @ flag 13: a damaged file, by number
3:  tst r4, #(1 << 9)
    beq vr_bad
vd_cid:
    LEN r0, 9
    cmp r0, #16
    bne vr_bad
    b vr_ok
vr_read:
    VAL r0, 11
    bl idx_ok
    cmp r0, #0
    bne vr_out
    VAL r0, 12
    subs r0, #1
    movw r1, #(PUT_MAX - 1)
    cmp r0, r1
    bhi vr_bad
    b vr_ok
vr_select:
    VAL r0, 11
    cbz r0, vr_ok                   @ 0: none (AFB pushes the image's built-in table)
    bl idx_ok
    b vr_out
vr_torn:
    VAL r0, 11
    bl idx_ok
    cmp r0, #0
    bne vr_out
    VAL r0, 12
    ldr r1, =FLEN
    cmp r0, r1
    bhi vr_bad
    b vr_ok
vr_craft:
    VAL r0, 11
    bl idx_ok
    cmp r0, #0
    bne vr_out
    VAL r0, 13
    cmp r0, #8
    bhi vr_bad
    b vr_ok
vr_clear:
    VAL r0, 12
    ldr r1, =CLEAR_MAGIC
    cmp r0, r1
    bne vr_bad
    b vr_ok
vr_arm:
    VAL r0, 12
    ldr r1, =ARM_MAGIC
    cmp r0, r1
    bne vr_bad
vr_ok:
    movs r0, #0
vr_out:
    pop {r4-r6, pc}
vr_bad:
    mvn r0, #2
    pop {r4-r6, pc}
.if LITE
vr_pool:                            @ POOL: n 1..128 (-46), mask 1..3, action 0..2 (-3)
    VAL r0, 11
    bl idx_ok
    cmp r0, #0
    bne vr_out
    VAL r0, 15
    subs r0, #1
    cmp r0, #2
    bhi vr_bad
    VAL r0, 3
    cmp r0, #2
    bhi vr_bad
    b vr_ok
.endif

idx_ok:                             @ (r0 user number) -> 0 for LO..HI, else -46
    subs r0, #LO
    cmp r0, #(NCAP - 1)
    ite ls
    movls r0, #0
    mvnhi r0, #45
    bx lr

@ mp_read(r0 p, r1 end) -> r0 the next p (0: malformed or past the end), r1 the value (an int, sign-extended) or the
@ data's pointer, r2 -1 for an int or the data's length. Ints: positive / negative fixint, uint8/16/32, int8/16/32,
@ false / true; data: fixstr, str8, str16, bin8, bin16.
mp_read:
    push {r4, lr}
    mov r12, r1
    cmp r0, r12
    bhs mr_err
    ldrb r2, [r0], #1
    cmp r2, #0x80
    blo mr_fixint
    cmp r2, #0xE0
    bhs mr_negfix
    and r3, r2, #0xE0
    cmp r3, #0xA0
    beq mr_fixstr
    cmp r2, #0xCC
    beq mr_u8
    cmp r2, #0xCD
    beq mr_u16
    cmp r2, #0xCE
    beq mr_u32
    cmp r2, #0xD0
    beq mr_i8
    cmp r2, #0xD1
    beq mr_i16
    cmp r2, #0xD2
    beq mr_u32
    cmp r2, #0xC2
    beq mr_false
    cmp r2, #0xC3
    beq mr_true
    cmp r2, #0xD9
    beq mr_s8
    cmp r2, #0xC4
    beq mr_s8
    cmp r2, #0xDA
    beq mr_s16
    cmp r2, #0xC5
    beq mr_s16
mr_err:
    movs r0, #0
    pop {r4, pc}
mr_fixint:
    mov r1, r2
    b mr_int
mr_negfix:
    sxtb r1, r2
    b mr_int
mr_false:
    movs r1, #0
    b mr_int
mr_true:
    movs r1, #1
    b mr_int
mr_u8:
    adds r3, r0, #1
    cmp r3, r12
    bhi mr_err
    ldrb r1, [r0], #1
    b mr_int
mr_i8:
    adds r3, r0, #1
    cmp r3, r12
    bhi mr_err
    ldrsb r1, [r0], #1
    b mr_int
mr_u16:
    bl mr_be16
    cmp r0, #0
    beq mr_err
    b mr_int
mr_i16:
    bl mr_be16
    cmp r0, #0
    beq mr_err
    sxth r1, r1
    b mr_int
mr_u32:                             @ uint32 and int32 (the same 32 bits)
    adds r3, r0, #4
    cmp r3, r12
    bhi mr_err
    ldrb r1, [r0]
    ldrb r3, [r0, #1]
    orr r1, r3, r1, lsl #8
    ldrb r3, [r0, #2]
    orr r1, r3, r1, lsl #8
    ldrb r3, [r0, #3]
    orr r1, r3, r1, lsl #8
    adds r0, #4
mr_int:
    mov.w r2, #-1
    pop {r4, pc}
mr_fixstr:
    and r3, r2, #0x1F
    b mr_bytes
mr_s8:
    adds r3, r0, #1
    cmp r3, r12
    bhi mr_err
    ldrb r3, [r0], #1
    b mr_bytes
mr_s16:
    bl mr_be16
    cmp r0, #0
    beq mr_err
    mov r3, r1
mr_bytes:                           @ r3 = the data's length
    adds r2, r0, r3
    cmp r2, r12
    bhi mr_err
    mov r1, r0
    mov r0, r2
    mov r2, r3
    pop {r4, pc}
mr_be16:                            @ (leaf) a big-endian u16 at r0 -> r1, r0 += 2; r0 = 0 when past the end
    adds r3, r0, #2
    cmp r3, r12
    bhi 1f
    ldrb r1, [r0]
    ldrb r3, [r0, #1]
    orr r1, r3, r1, lsl #8
    adds r0, #2
    bx lr
1:  movs r0, #0
    bx lr

.ltorg
.balign 4
op_table:                           @ {op, the switches it needs, the keys it needs (bit k = key k)}; 0xFF ends it
    .byte 0x00, 0
    .hword 0
    .byte 0x01, 0
    .hword 0
    .byte 0x02, 0
    .hword ((1 << 2) | (1 << 5) | (1 << 6) | (1 << 7) | (1 << 8) | (1 << 9) | (1 << 10) | (1 << 11) | (1 << 14)) & ~(LITE * ((1 << 10) | (1 << 14)))   @ LITE: 10 / 14 kind 1's (v_ranges)
    .byte 0x03, 0
    .hword (1 << 2) | (1 << 3) | (1 << 4)
    .byte 0x04, 0
    .hword (1 << 2)
    .byte 0x05, 0
    .hword 0
    .byte 0x06, 0
    .hword (1 << 11)
    .byte 0x07, 0
    .hword (1 << 3) | (1 << 11) | (1 << 12)
    .byte 0x09, FEAT_DEBUG
    .hword (1 << 11)
    .byte 0x0A, 0                   @ SUMMARY (#76 part 3)
    .hword 0
    .byte 0x40, FEAT_DEBUG
    .hword 0
    .byte 0x41, FEAT_DEBUG | FEAT_AFB
    .hword (1 << 13)
    .byte 0x42, FEAT_DEBUG | FEAT_EMMC
    .hword (1 << 11) | (1 << 12)
    .byte 0x43, FEAT_DEBUG | FEAT_EMMC
    .hword (1 << 11) | (1 << 13)
    .byte 0x44, FEAT_DEBUG | FEAT_EMMC
    .hword (1 << 13)
    .byte 0x48, 0
    .hword (1 << 12) | (1 << 13)
    .byte 0x49, FEAT_DEBUG | FEAT_AFB
    .hword 0
    .byte 0x4A, FEAT_DEBUG
    .hword (1 << 13)
    .byte 0x4B, FEAT_DEBUG | FEAT_EMMC
    .hword (1 << 12)
.if LITE
    .byte 0x4C, FEAT_DEBUG | FEAT_AFB          @ (the feed host's debug twin: the build writes FEAT_DEBUG | FEAT_HOST here)
    .hword (1 << 3) | (1 << 11) | (1 << 15)
.endif
    .byte 0xFF, 0
    .hword 0

@ ---------------------------------------------------------------------------------------------------------------------
@ core_call(r12 = entry * 4; r0..r3 the arguments): through nc_core
core_call:
    push {r4, lr}
    ldr r4, nc_core
    add r4, r12
    blx r4
    pop {r4, pc}

.balign 4
nc_core:                            @ the build: the core's jump table | 1, or nc_stub | 1 (NAM_STORE_EMMC off)
    .word 0
nc_feat:                            @ the build: FEAT_EMMC | FEAT_DEBUG | FEAT_AFB | FEAT_HOST as switched on
    .word 0
nc_boot:                            @ run-time: BOOT_MAGIC once nc_init ran this boot (0 in the image)
    .word 0

nc_stub:                            @ the core without NAM_STORE_EMMC: nothing mounted, no card access
    b.w stub_zero                   @ CE_INIT
    b.w stub_zero                   @ CE_MOUNT: 0
    b.w stub_none                   @ CE_CLASSIFY
    b.w stub_none                   @ CE_CSTART
    b.w stub_none                   @ CE_STEP
    b.w stub_none                   @ CE_DELETE
    b.w stub_none                   @ CE_READ
    b.w stub_nomount                @ CE_RCAP
    b.w stub_zero                   @ CE_RESCAN
    b.w stub_none                   @ CE_TORN
    b.w stub_none                   @ CE_CRAFT
    b.w stub_free                   @ CE_FREE
    b.w stub_zero                   @ CE_FINDCID
    b.w stub_none                   @ CE_CLEAR_OLD
.if LITE
    b.w stub_nomount                @ CE_RLITE
.endif
stub_zero:
    movs r0, #0
    bx lr
stub_free:
    movs r0, #0
    movs r1, #0
    bx lr
stub_none:
    mvn r0, #59
    bx lr
stub_nomount:
    mvn r0, #64
    bx lr

@ ---------------------------------------------------------------------------------------------------------------------
@ nc_sync(r0 stream, r1 ctx) -> 0. Acts once per validated request (the arm token), else does nothing.
nc_sync:
    push {r4-r11, lr}
    sub sp, #4
    adr.w r2, nc_boot               @ not initialised this boot: a stale token in SDRAM must not match
    ldr r2, [r2]
    ldr r3, =BOOT_MAGIC
    cmp r2, r3
    bne sy_nothing
    ldr r2, =VARS
    ldr r3, [r2, #V_TOKEN]
    cbz r3, sy_nothing              @ no validated request (also ctx 0)
    cmp r3, r1
    bne sy_nothing
    movs r3, #0
    str r3, [r2, #V_TOKEN]          @ the token is cleared before any work
    mov r10, r0
    mov r11, r1
    ldr r0, =IR_MUTEX_A
    ldr r3, =MUTEX_LOCK
    blx r3
    bl nc_ttl                       @ the arm's time limit, before the op
    bl vsel0
    bl dispatch
    bl vsel0                        @ volume 0 again after a version op (keeps r0..r3)
    cmp r0, #0
    blt 1f                          @ an error the sync handler answers: the gate locks
    ldr r2, [r11, #PR_OP]
    subs r2, #4
    cmp r2, #2
    bhi 2f                          @ COMMIT, ABORT, DELETE (any outcome): the gate locks
1:  bl nc_relock                    @ (after the reply is built; keeps r0..r3)
2:  cmp r0, #0
    blt sy_err
    str r0, [sp]                    @ 0x280ed960(stream, seq, 0, result, length)
    mov r3, r1
    movs r2, #0
    ldrh r1, [r11, #0xC]
    mov r0, r10
    ldr r12, =REPLY_OK
    blx r12
    b sy_unlock
sy_err:
    mov r2, r0                      @ 0x280edac0(stream, seq, error)
    ldrh r1, [r11, #0xC]
    mov r0, r10
    ldr r3, =REPLY_ERR
    blx r3
sy_unlock:
    movs r0, #NCAP
    bl nc_names                  @ the name cache, after the reply (still under IR mutex A)
    ldr r0, =IR_MUTEX_A
    ldr r3, =MUTEX_UNLOCK
    blx r3
sy_nothing:
    movs r0, #0
    add sp, #4
    pop {r4-r11, pc}

.ltorg

@ dispatch() (r11 = ctx) -> r0 the result's length and r1 the result (MessagePack), or r0 < 0 (the error code).
@ In every op: r4 = SESS, r5 = SB, r6 = the parsed values, r7 = the reply's start; [sp .. sp + 16) locals.
dispatch:
    push {r3-r9, lr}
    sub sp, #16
    ldr r4, =SESS
    ldr r5, =SB
    add r6, r11, #PR_VALS
    ldr r0, [r11, #PR_OP]
    cmp r0, #0
    beq op_info
    cmp r0, #1
    beq op_list
    cmp r0, #2
    beq op_begin
    cmp r0, #3
    beq op_put
    cmp r0, #4
    beq op_commit
    cmp r0, #5
    beq op_abort
    cmp r0, #6
    beq op_delete
    cmp r0, #7
    beq op_read
    cmp r0, #9
    beq op_select
    cmp r0, #0x0A
    beq op_summary
    cmp r0, #0x40
    beq op_staged_crc
    cmp r0, #0x41
    beq op_select_staged
    cmp r0, #0x42
    beq op_torn
    cmp r0, #0x43
    beq op_craft
    cmp r0, #0x44
    beq op_slow
    cmp r0, #0x48
    beq op_arm
    cmp r0, #0x49
    beq op_flip
    cmp r0, #0x4A
    beq op_cmode
    cmp r0, #0x4B
    beq op_clear_old
.if LITE
    cmp r0, #0x4C
    beq op_pool
.endif
    b d_bad
d_reply:                            @ r0 the reply's end, r7 its start
    subs r0, r0, r7
    mov r1, r7
d_ret:
    add sp, #16
    pop {r3-r9, pc}
d_bad:
    mvn r0, #2
    b d_ret
d_busy:
    mvn r0, #31
    b d_ret
d_range:
    mvn r0, #45
    b d_ret
d_notmounted:
    mvn r0, #59
    b d_ret
d_full:
    mvn r0, #60
    b d_ret
d_step:
    mvn r0, #61
    b d_ret
d_crc:
    mvn r0, #62
    b d_ret
d_refused:
    mvn r0, #63
    b d_ret
d_io:
    mvn r0, #64
    b d_ret
d_occupied:
    mvn r0, #66
    b d_ret
d_locked:
    mvn r0, #67
    b d_ret
d_amp:
    mvn r0, #68                     @ -69: another amp's version is at that number
    b d_ret

@ --- 0 INFO: {1 fmt (nil: not mounted), 2 n, 3 file_max, 4 put_max, 5 mounted, 6 free, 7 staging {2 token, 3 got,
@ 6 total} or nil, 8 uptime_ok, 10 layout, 14 armed, 15 vmap, 16.. the state block's words, 30 commit phase, 31 bytes
@ written, 32 commit result, 33 commit index, 34 GEN, 35 the idle mount's state IDLE_ST; NAM_STORE_LITE: 36 [DSP 0's
@ capacity word, DSP 1's, the highest entry end on DSP 0, on DSP 1] (the records read now), 37 the Lite feed's [LCNT,
@ LFAIL, LDSP, LSTEP, LREQ, LRES]}. A split COMMIT goes one step further first; else the lazy mount.
op_info:
    ldr r0, [r4, #C_PHASE]
    cmp r0, #1
    bne 1f
    ldr r0, [r4, #S_VOL]            @ the commit's volume
    bl vsel
    ldr r0, [r4, #C_SLOW]
    cmp r0, #0
    ite ne
    movne r0, #1
    moveq r0, #STEP_SECTORS
    CORE CE_STEP
    cmp r0, #1
    beq 2f
    mov r8, r0                      @ the commit ended (written and read back, or failed)
    bl nc_relock                    @ its writer is closed or aborted: the gate locks
    ldr r0, [r4, #C_F]
    bl gen_f
    cmp r8, #0
    bne 2f
    bl sess_done                    @ the staging is free again
    b 2f
1:  bl nc_mount
2:  bl vsel0
    movs r0, #0
    str r0, [sp]                    @ free
    ldr r0, [r5, #SB_MOUNT]
    cbz r0, 3f
    CORE CE_FREE
    cmp r0, #0
    it lt
    movlt r0, #0
    str r0, [sp]
3:  ldr r7, =REPLY
    movs r1, #0xDE
    strb r1, [r7]
    movs r1, #0
    strb r1, [r7, #1]
.if LITE
    movs r1, #35                    @ the entries below
.else
    movs r1, #33                    @ the entries below
.endif
    strb r1, [r7, #2]
    adds r0, r7, #3
    movs r1, #1
    strb r1, [r0], #1
    ldr r1, [r5, #SB_MOUNT]
    cmp r1, #0
    ite ne
    movne r1, #STORE_FMT
    moveq r1, #0xC0
    strb r1, [r0], #1
    movs r1, #2
    movs r2, #NCAP
    bl mp_kv
    movs r1, #3
    ldr r2, =FLEN
    bl mp_kv
    movs r1, #4
    mov.w r2, #PUT_MAX
    bl mp_kv
    movs r1, #5
    ldr r2, [r5, #SB_MOUNT]
    bl mp_kv
    movs r1, #6
    ldr r2, [sp]
    bl mp_kv
    movs r1, #7
    strb r1, [r0], #1
    ldr r1, [r4, #S_ACTIVE]
    cbz r1, 4f
    movs r1, #0x83
    strb r1, [r0], #1
    movs r1, #2
    ldr r2, [r4, #S_TOKEN]
    bl mp_kv
    movs r1, #3
    ldr r2, [r4, #S_RECV]
    bl mp_kv
    movs r1, #6
    ldr r2, [r4, #S_TOTAL]
    bl mp_kv
    b 5f
4:  movs r1, #0xC0
    strb r1, [r0], #1
5:  mov r8, r0
    bl uptime_ok
    mov r2, r0
    mov r0, r8
    movs r1, #8
    bl mp_kv
    movs r1, #10
    ldr r2, =LAYOUT
    bl mp_kv
    movs r1, #14
    ldr r2, [r5, #SB_WGATE]
    bl mp_kv
    movs r1, #15
    ldr r2, =VMAP
    bl mp_kv
    adr.w r8, info_words
6:  ldrb r1, [r8]
    cbz r1, 8f
    ldrb r2, [r8, #1]
    ldr r2, [r5, r2]
    ldrb r3, [r8, #2]
    add r8, r8, #4
    cbz r3, 7f
    bl mp_kvs
    b 6b
7:  bl mp_kv
    b 6b
8:  movs r1, #30
    ldr r2, [r4, #C_PHASE]
    bl mp_kv
    movs r1, #31
    ldr r2, [r4, #C_DONE]
    bl mp_kv
    movs r1, #32
    ldr r2, [r4, #C_RESULT]
    bl mp_kvs
    movs r1, #33
    ldr r2, [r4, #C_F]
    cmp r2, #0
    it ne
    blne s_idx
    bl mp_kv
    bl info_vol
.if LITE
    bl info_lite
.endif
    b d_reply

.balign 4
info_words:                         @ {INFO key, state block offset, signed, 0}
    .byte 16, SB_SEL, 0, 0
    .byte 17, SB_SELST, 0, 0
    .byte 18, SB_STAGED, 0, 0
    .byte 19, SB_FLIP, 0, 0
    .byte 20, SB_CMODE, 0, 0
    .byte 21, SB_AFB_STATE, 0, 0
    .byte 22, SB_AFB_REASON, 1, 0
    .byte 23, SB_CAP, 0, 0
    .byte 24, SB_TEMPLATE_OK, 0, 0
    .byte 25, SB_HAVE, 0, 0
    .byte 26, SB_PUSH_US, 0, 0
    .byte 27, SB_PUSHES, 0, 0
    .byte 28, SB_PUSH_FAILS, 0, 0
    .byte 29, SB_REPAIRS, 0, 0
    .byte 34, SB_GEN, 0, 0
    .byte 35, SB_IDLE_ST, 0, 0
    .byte 0, 0, 0, 0
.if LITE
info_feed:                          @ INFO 37's words, in order
    .byte SB_LCNT, SB_LFAIL, SB_LDSP, SB_LSTEP, SB_LREQ, SB_LRES, 0, 0

@ info_lite(r0 the reply's end) -> r0 advanced: INFO 36 and 37 (r5 = SB)
info_lite:
    push {r4-r8, lr}
    mov r8, r0
    movs r1, #36
    strb r1, [r8], #1
    movs r1, #0x94
    strb r1, [r8], #1
    ldr r4, =RC_DSP0
    ldr r2, [r4, #4]
    mov r0, r8
    bl mp_u
    ldr r4, =RC_DSP1
    ldr r2, [r4, #4]
    bl mp_u
    mov r8, r0
    ldr r4, =RC_DSP0
    bl rc_top
    mov r0, r8
    bl mp_u
    mov r8, r0
    ldr r4, =RC_DSP1
    bl rc_top
    mov r0, r8
    bl mp_u
    movs r1, #37
    strb r1, [r0], #1
    movs r1, #0x96
    strb r1, [r0], #1
    adr.w r6, info_feed
1:  ldrb r1, [r6], #1
    cbz r1, 2f
    ldr r2, [r5, r1]
    bl mp_u
    b 1b
2:  pop {r4-r8, pc}

rc_top:                             @ (r4 a DSP's resource-cache record) -> r2 the highest entry end (offset + size) of
    ldr r1, [r4, #8]                @ its first min(count, room, RC_MAXE) entries (read lock-free: a debug read)
    movw r3, #RC_MAXE
    cmp r1, r3
    it hi
    movhi r1, r3
    add r3, r4, #0x5000
    ldr r0, [r3, #0xc]
    cmp r0, r1
    it hi
    movhi r0, r1
    add r3, r4, #0x14
    movs r2, #0
1:  cbz r0, 2f
    ldr r1, [r3]
    ldr r12, [r3, #4]
    add r1, r12
    cmp r1, r2
    it hi
    movhi r2, r1
    adds r3, #16
    subs r0, #1
    b 1b
2:  bx lr
.endif

.ltorg

@ --- 1 LIST {2 start, 3 count}: {2: [{11 idx, 5 kind, 8 name (bin), 9 cid (bin 16), 6 length, 7 crc, 10 layout,
@ 16 state}, ...], 1: total}; entries in index order, a page of at most `count` from list position `start`
@ (NAM_STORE_LITE: key 5 is the header's kind | flags << 8, BEGIN's form: 0x1002 a Lite 16; a Full 1)
op_list:
    ldr r0, [r4, #C_PHASE]
    cmp r0, #1
    beq d_busy
    ldr r3, [r11, #PR_SEEN]
    mov.w r8, #0
    tst r3, #(1 << 2)
    it ne
    ldrne r8, [r6, #(8 * 2)]
    cmp r8, #NCAP
    it hi
    movhi r8, #NCAP
    mov.w r9, #PAGE
    tst r3, #(1 << 3)
    it ne
    ldrne r9, [r6, #(8 * 3)]
    add r9, r8                      @ positions [start, start + count)
    tst r3, #(1 << 16)
    beq 1f
    VAL r0, 16
    cmp r0, #0
    bne op_vlist
1:  bl nc_mount
    ldr r7, =CACHE
    movs r0, #0x82
    strb r0, [r7]
    movs r0, #2
    strb r0, [r7, #1]
    movs r0, #0xDC                  @ array16; its count is written at the end
    strb r0, [r7, #2]
    movs r0, #0
    str r0, [sp]                    @ list position
    str r0, [sp, #4]                @ entries written
    adds r0, r7, #5
    str r0, [sp, #8]                @ out
    ldr r0, [r5, #SB_MOUNT]
    cbz r0, ls_end
    movs r0, #1
    str r0, [sp, #12]               @ f
ls_loop:
    ldr r0, [sp, #12]
    movs r1, #0
    CORE CE_CLASSIFY
    cmp r0, #0
    blt ls_next
    cmp r0, #ST_EMPTY
    beq ls_next
    ldr r1, [sp]
    adds r2, r1, #1
    str r2, [sp]
    cmp r1, r8
    blo ls_next
    cmp r1, r9
    bhs ls_next
    ldr r0, [sp, #12]
    movs r1, #1
    CORE CE_CLASSIFY
    cmp r0, #0
    blt ls_next
    mov r2, r0
    ldr r0, [sp, #8]
    ldr r1, [sp, #12]
    adds r1, #(LO - 1)
    bl list_entry
    str r0, [sp, #8]
    ldr r0, [sp, #4]
    adds r0, #1
    str r0, [sp, #4]
ls_next:
    ldr r0, [sp, #12]
    adds r0, #1
    str r0, [sp, #12]
    cmp r0, #NF
    blo ls_loop
ls_end:
    ldr r1, [sp, #4]
    lsrs r2, r1, #8
    strb r2, [r7, #3]
    strb r1, [r7, #4]
    ldr r0, [sp, #8]
    movs r1, #1
    ldr r2, [sp]
    bl mp_kv
    b d_reply

@ list_entry(r0 out, r1 the user number, r2 state) -> r0: one LIST entry from HDR
list_entry:
    push {r4-r6, lr}
    mov r4, r1
    mov r5, r2
    ldr r6, =HDR
    movs r1, #0x88
    strb r1, [r0], #1
    movs r1, #11
    mov r2, r4
    bl mp_kv
    movs r1, #5
.if LITE
    ldrh r2, [r6, #H_KIND]          @ kind | layer << 8, as BEGIN's key 5 (a Full: 1)
.else
    ldrb r2, [r6, #H_KIND]
.endif
    bl mp_kv
    movs r1, #8
    strb r1, [r0], #1
    add r1, r6, #H_NAME
    movs r2, #0
1:  ldrb r3, [r1, r2]
    cbz r3, 2f
    adds r2, #1
    cmp r2, #63
    blo 1b
2:  bl mp_bin
    movs r1, #9
    strb r1, [r0], #1
    add r1, r6, #H_CID
    movs r2, #16
    bl mp_bin
    movs r1, #6
    ldr r2, [r6, #H_PLEN]
    bl mp_kv
    movs r1, #7
    ldr r2, [r6, #H_PCRC]
    bl mp_kv
    movs r1, #10
    ldr r2, [r6, #H_LAYOUT]
    bl mp_kv
    movs r1, #16
    mov r2, r5
    bl mp_kv
    pop {r4-r6, pc}

.ltorg

@ --- 2 BEGIN {2 token, 5 kind, 6 total, 7 crc, 8 name, 9 cid, 10 layout, 14 vmap, 11 idx or -1, 13 REPLACE}:
@ {2 token, 11 idx, 4 put_max}. RAM only: allowed while locked. An occupied number only with REPLACE, and then only
@ if it holds this capture (same id), a damaged or needs-fix file, or nothing (occ_cmp): another capture's number is
@ -67. A cid stored at another number: -67.
op_begin:
    ldr r0, [r4, #C_PHASE]
    cmp r0, #1
    beq d_busy
    bl uptime_ok
    cmp r0, #0
    beq d_busy
    VAL r0, 5
.if LITE
    bl kind_ok                      @ key 5 = kind | layer << 8 -> r1 PLEN, r2 LAYOUT, r3 VMAP of the kind, or -64
    cmp r0, #0
    bne d_ret
    VAL r0, 6
    cmp r0, r1
    bne d_refused
    VAL r0, 10
    cmp r0, r2
    bne d_refused
    VAL r0, 14
    cmp r0, r3
    bne d_refused
.else
    cmp r0, #KIND_FULL
    bne d_refused
    VAL r0, 6
    ldr r1, =PLEN
    cmp r0, r1
    bne d_refused
    VAL r0, 10
    ldr r1, =LAYOUT
    cmp r0, r1
    bne d_refused
    VAL r0, 14
    ldr r1, =VMAP
    cmp r0, r1
    bne d_refused
.endif
    mov.w r8, #0
    ldr r3, [r11, #PR_SEEN]
    tst r3, #(1 << 13)
    it ne
    ldrne r8, [r6, #(8 * 13)]       @ REPLACE
    VAL r9, 11
    ldr r3, [r11, #PR_SEEN]
    tst r3, #(1 << 15)
    bne bg_version
    movs r0, #0
    str r0, [r4, #S_VOL]
    bl nc_mount
    cmp r9, #-1
    bne bg_number
    cmp r8, #0
    bne d_bad                       @ REPLACE needs a number
    ldr r0, [r5, #SB_MOUNT]
    cbz r0, bg_nostore
    CORE CE_FREE
    cmp r0, #0
    ble d_full
    mov r9, r1
    b bg_cid
bg_nostore:
    mov.w r9, #1
    b bg_session
bg_number:
    sub r9, r9, #(LO - 1)
    ldr r0, [r5, #SB_MOUNT]
    cbz r0, bg_session              @ no store: nothing to check (COMMIT will say)
    mov r0, r9
    mov r1, r8                      @ a REPLACE reads the header too
    CORE CE_CLASSIFY
    cmp r0, #0
    blt d_io
    cmp r0, #ST_EMPTY
    beq bg_cid
    cmp r8, #0
    bne bg_replace
    cmp r0, #ST_FIX
    beq d_step                      @ needs-fix (an interrupted write): a re-arm or a REPLACE clears it
    b d_occupied
bg_replace:                         @ the occupant's id is BEGIN's (no META yet): another capture's number is -67
    VAL r1, 9
.if LITE
    VAL r2, 5
.endif
    bl occ_cmp
    cmp r0, #0
    bne d_ret
bg_cid:
    VAL r0, 9
    movs r1, #0
    cmp r8, #0
    it ne
    movne r1, r9                    @ a REPLACE may find its cid at its own number
    CORE CE_FINDCID
    cmp r0, #0
    bne d_occupied
bg_session:
    movs r0, #1
    str r0, [r4, #S_ACTIVE]
    VAL r0, 2
    str r0, [r4, #S_TOKEN]
    VAL r0, 6
    str r0, [r4, #S_TOTAL]
    movs r0, #0
    str r0, [r4, #S_RECV]
    str r0, [r4, #S_LASTLEN]
    str r0, [r5, #SB_STAGED]
    mov.w r0, #-1
    str r0, [r4, #S_LASTOFF]
    str r9, [r4, #S_F]
    str r8, [r4, #S_REPLACE]
    VAL r0, 7
    str r0, [r4, #S_CRC]
.if LITE
    VAL r0, 5
    str r0, [r4, #S_KIND]
.endif
    bl build_meta
    bl meta_vol
    ldr r7, =REPLY
    movs r1, #0x83
    strb r1, [r7]
    adds r0, r7, #1
    movs r1, #2
    VAL r2, 2
    bl mp_kv
    movs r1, #11
    bl s_idx
    bl mp_kv
    movs r1, #4
    mov.w r2, #PUT_MAX
    bl mp_kv
    b d_reply

@ build_meta(): the new file's 128-byte header (META) from BEGIN's params (r6) and f (r9)
build_meta:
    push {r4, lr}
    ldr r4, =META
    mov r0, r4
    movs r1, #HDR_LEN
    bl zero
    ldr r0, =NAMC
    str r0, [r4, #H_MAGIC]
.if LITE
    VAL r0, 5
    lsls r0, r0, #16
    orr r0, r0, #STORE_FMT          @ fmt, kind, the layer byte (kind 1: HW1)
.else
    ldr r0, =HW1
.endif
    str r0, [r4, #H_FMTKIND]
    add r0, r9, #(LO - 1)
    str r0, [r4, #H_IDX]
.if LITE
    VAL r0, 10                      @ (op_begin checked keys 10 / 14 / 6 against the kind's)
.else
    ldr r0, =LAYOUT
.endif
    str r0, [r4, #H_LAYOUT]
.if LITE
    VAL r0, 14
.else
    ldr r0, =VMAP
.endif
    str r0, [r4, #H_VMAP]
.if LITE
    VAL r0, 6
.else
    ldr r0, =PLEN
.endif
    str r0, [r4, #H_PLEN]
    VAL r0, 7
    str r0, [r4, #H_PCRC]
    add r0, r4, #H_CID
    VAL r1, 9
    movs r2, #16
    bl copy
    add r0, r4, #H_NAME
    VAL r1, 8
    LEN r2, 8
    bl copy
    mov r0, r4
    movs r1, #H_HCRC
    movs r2, #0
    bl crc
    str r0, [r4, #H_HCRC]
    pop {r4, pc}

@ --- 3 PUT {2 token, 3 offset, 4 data}: {3 next offset}. New data at the received offset (offset + len <= total), or
@ the last piece again with the same length (a resend: copied again). The last byte in, the CRC right and every float
@ within the bound: STAGED_LEN; a float out of bound: -64 and nothing staged.
op_put:
    ldr r0, [r4, #C_PHASE]
    cmp r0, #1
    beq d_busy
    ldr r0, [r4, #S_ACTIVE]
    cmp r0, #0
    beq d_step
    VAL r0, 2
    ldr r1, [r4, #S_TOKEN]
    cmp r0, r1
    bne d_step
    VAL r7, 3
    LEN r8, 4
    VAL r9, 4
    ldr r0, [r4, #S_RECV]
    cmp r7, r0
    bne pt_resend
    adds r0, r7, r8
    bcs d_step
    ldr r1, [r4, #S_TOTAL]
    cmp r0, r1
    bhi d_step                      @ offset + len <= total
    b pt_copy
pt_resend:
    ldr r0, [r4, #S_LASTOFF]
    cmp r7, r0
    bne d_step
    ldr r0, [r4, #S_LASTLEN]
    cmp r8, r0
    bne d_step
pt_copy:
    ldr r0, =STAGING
    add r0, r7
    mov r1, r9
    mov r2, r8
    bl copy
    str r7, [r4, #S_LASTOFF]
    str r8, [r4, #S_LASTLEN]
    adds r0, r7, r8
    ldr r1, [r4, #S_RECV]
    cmp r0, r1
    it hi
    strhi r0, [r4, #S_RECV]
    movs r0, #0
    str r0, [r5, #SB_STAGED]
    ldr r1, [r4, #S_RECV]
    ldr r2, [r4, #S_TOTAL]
    cmp r1, r2
    bne 1f
    ldr r0, =STAGING
    movs r2, #0
    bl crc
    ldr r1, [r4, #S_CRC]
    cmp r0, r1
    bne 1f
    bl finite_check                 @ every float finite and within FLOAT_BOUND, or the staging is not staged
    cmp r0, #0
    bne d_refused
    ldr r0, [r4, #S_TOTAL]
    str r0, [r5, #SB_STAGED]
1:  movs r0, #3
    ldr r1, [r4, #S_RECV]
    bl reply1
    b d_ret

@ --- 4 COMMIT {2 token, 13 REPLACE}: {11 idx, 7 crc} (sync), or {11 idx, 30 1} (split: INFO steps it on).
@ A REPLACE checks the occupant again (occ_ok: the number may have changed since BEGIN): -67 when it is another capture.
@ The write gate is the first check: locked, nothing else is looked at (-68).
op_commit:
    ldr r0, [r5, #SB_WGATE]
    cmp r0, #1
    bne d_locked
    ldr r0, [r4, #C_PHASE]
    cmp r0, #1
    beq d_busy
    ldr r0, [r4, #S_ACTIVE]
    cmp r0, #0
    beq d_step
    VAL r0, 2
    ldr r1, [r4, #S_TOKEN]
    cmp r0, r1
    bne d_step
    bl uptime_ok
    cmp r0, #0
    beq d_busy
    ldr r0, [r4, #S_RECV]
    ldr r1, [r4, #S_TOTAL]
    cmp r0, r1
    bne d_step
    ldr r0, =STAGING
    movs r2, #0
    bl crc
    ldr r1, [r4, #S_CRC]
    cmp r0, r1
    bne d_crc
    bl finite_check
    cmp r0, #0
    bne d_refused
    mov.w r8, #0
    ldr r3, [r11, #PR_SEEN]
    tst r3, #(1 << 13)
    beq 1f
    VAL r8, 13
    ldr r0, [r4, #S_REPLACE]
    and r8, r8, r0                  @ REPLACE: given at BEGIN and at COMMIT
1:  ldr r0, [r4, #S_VOL]
    cbz r0, cm_n
    bl vmount                       @ a version: its own volume; amp and place were checked at BEGIN (one session)
    cmp r0, #2
    bne d_notmounted
    b cm_start
cm_n:
    bl nc_mount
    cmp r0, #2
    bne d_notmounted
    ldr r0, =META + H_CID
    ldr r1, [r4, #S_F]
    CORE CE_FINDCID
    cmp r0, #0
    bne d_occupied
    cmp r8, #0
    beq cm_start
    ldr r0, [r4, #S_F]
    bl occ_ok                       @ before CE_CSTART fixes a needs-fix file: the exemption is its state before the fix
    cmp r0, #0
    bne d_ret
cm_start:
    ldr r0, [r4, #S_F]
    mov r1, r8
    CORE CE_CSTART
    cmp r0, #0
    blt cm_nostart
    ldr r0, [r5, #SB_CMODE]
    ldr r1, [r4, #SLOW_REQ]
    orrs r0, r1
    bne cm_split
cm_loop:
    movw r0, #0xFFFF
    CORE CE_STEP
    cmp r0, #0
    bgt cm_loop
    mov r9, r0
    ldr r0, [r4, #S_F]
    bl gen_f                   @ the file at that number changed (written, or deleted again)
    movs r0, r9
    blt d_ret
    bl sess_done
    movs r0, #11
    bl s_idx
    mov r1, r2
    movs r2, #7
    ldr r3, [r4, #S_CRC]
    bl reply2
    b d_ret
cm_nostart:                         @ a REPLACE that failed after its delete may have changed the number
    cmp r8, #0
    beq d_ret
    cmn r0, #65
    bne d_ret
    mov r9, r0
    ldr r0, [r4, #S_F]
    bl gen_f
    mov r0, r9
    b d_ret
cm_split:
    ldr r0, [r4, #S_F]
    bl gen_f                   @ the old file is gone or going: AFB reads -64 until INFO ends the commit
    ldr r0, [r4, #SLOW_REQ]
    str r0, [r4, #C_SLOW]
    movs r0, #0
    str r0, [r4, #SLOW_REQ]
    movs r0, #11
    bl s_idx
    mov r1, r2
    movs r2, #30
    movs r3, #1
    bl reply2
    b d_ret

@ --- 5 ABORT {2 token}: {3: 0}. Drops the staging (RAM only). A token given must be the session's (else -62).
op_abort:
    ldr r0, [r4, #C_PHASE]
    cmp r0, #1
    beq d_busy
    ldr r3, [r11, #PR_SEEN]
    tst r3, #(1 << 2)
    beq 1f
    ldr r0, [r4, #S_ACTIVE]
    cbz r0, 1f
    VAL r0, 2
    ldr r1, [r4, #S_TOKEN]
    cmp r0, r1
    bne d_step
1:  bl sess_done
    movs r0, #3
    movs r1, #0
    bl reply1
    b d_ret

@ --- 6 DELETE {11 idx, 9 cid} or {11 idx, 13 1} (a damaged file: G/G only): {11 idx}
op_delete:
    ldr r0, [r5, #SB_WGATE]
    cmp r0, #1
    bne d_locked
    ldr r0, [r4, #C_PHASE]
    cmp r0, #1
    beq d_busy
    ldr r3, [r11, #PR_SEEN]
    tst r3, #(1 << 17)
    bne dl_version
    VAL r9, 11
    sub r9, r9, #(LO - 1)
    bl nc_mount
    cmp r0, #2
    bne d_notmounted
    ldr r3, [r11, #PR_SEEN]
    tst r3, #(1 << 13)
    beq 1f
    VAL r0, 13
    cmp r0, #1
    bne 1f
    mov r0, r9
    movs r1, #1
    CORE CE_DELETE
    b 2f
1:  mov r0, r9
    movs r1, #1
    CORE CE_CLASSIFY
    cmp r0, #0
    blt d_io
    cmp r0, #ST_EMPTY
    beq d_range
    cmp r0, #ST_DAMAGED
    beq d_bad
    ldr r0, =HDR + H_CID
    VAL r1, 9
    movs r2, #16
    bl cmp_bytes
    cmp r0, #0
    bne d_range                     @ not the capture listed at that number
    mov r0, r9
    movs r1, #0
    CORE CE_DELETE
2:  cmp r0, #0
    bge 3f
    cmn r0, #65                     @ a write failed part way: the number may have changed
    bne d_ret
3:  mov r8, r0
    add r0, r9, #(LO - 1)
    bl gen_if_sel
    movs r0, r8
    blt d_ret
    movs r0, #11
    add r1, r9, #(LO - 1)
    bl reply1
    b d_ret

@ --- #76 part 3: the version region (volume 1 of the store core; nam_store.VBASE_SEC) --------------------------------
@ A version op selects volume 1 (vsel / vmount) under IR mutex A; nc_sync makes volume 0 current again before the
@ reply goes and before the name cache runs, so AFB, the idle path and every v0.10.0 op only ever see the store.

@ vsel(r0 0 / 1) / vsel0(): VCUR = that volume's table (nam_store.VO; ce_init wrote both). Keeps r0..r3.
vsel0:
    push {r0-r3, r12, lr}
    movs r0, #0
    b 1f
vsel:
    push {r0-r3, r12, lr}
1:  ldr r1, =VTAB0
    cbz r0, 2f
    ldr r1, =VTAB1
2:  ldr r0, =VCUR
    movs r2, #VO_SIZE
    bl copy
    pop {r0-r3, r12, pc}

@ vmount() -> r0 VMOUNT (0 none, 1 read-only, 2 read-write): CE_MOUNT on volume 1, which stays current. Keeps r4..r11.
vmount:
    push {r4, lr}
    movs r0, #1
    bl vsel
    CORE CE_MOUNT
    pop {r4, pc}

@ s_idx() -> r2 the session's user number: S_N for a version, else S_F + LO - 1. Keeps r0, r1, r3; clobbers r12.
s_idx:
    ldr r2, =SESS
    ldr r12, [r2, #S_VOL]
    tst r12, r12
    bne 1f
    ldr r2, [r2, #S_F]
    adds r2, #(LO - 1)
    bx lr
1:  ldr r2, [r2, #S_N]
    bx lr

@ gen_f(r0 f in the session's volume): gen_if_sel(f + LO - 1) for the store; nothing for a version file (no number of
@ the name cache or of AFB). Keeps r0..r3.
gen_f:
    push {r0, r1, r12, lr}
    ldr r1, =SESS
    ldr r1, [r1, #S_VOL]
    cbnz r1, 1f
    adds r0, #(LO - 1)
    bl gen_if_sel
1:  pop {r0, r1, r12, pc}

@ meta_vol(): a version session's header (META from build_meta): idx = its number, the amp id, the header CRC again
meta_vol:
    push {r4, lr}
    ldr r4, =SESS
    ldr r0, [r4, #S_VOL]
    cbz r0, 1f
    ldr r1, =META
    ldr r0, [r4, #S_N]
    str r0, [r1, #H_IDX]
    ldr r0, [r4, #S_AMP]
    str r0, [r1, #H_AMP]
    mov r0, r1
    movs r1, #H_HCRC
    movs r2, #0
    bl crc
    ldr r1, =META
    str r0, [r1, #H_HCRC]
1:  pop {r4, pc}

@ vplace(r0 BEGIN's key 5, checked by kind_ok) -> r0 the version's place: 1 A2 Lite, 2 Lite 16, 3 Lite 14, 4 Pedal,
@ 5 Full (nam_store.VPLACE_KIND)
vplace:
    and r1, r0, #0xFF
    cmp r1, #1
    beq 5f
    cmp r1, #3
    beq 4f
    lsrs r0, r0, #8
    cmp r0, #16
    beq 2f
    cmp r0, #14
    beq 3f
    movs r0, #1
    bx lr
2:  movs r0, #2
    bx lr
3:  movs r0, #3
    bx lr
4:  movs r0, #4
    bx lr
5:  movs r0, #5
    bx lr

@ BEGIN with key 15 (from op_begin; r8 REPLACE, r9 the number): the version of amp key 15 at that number, in the place
@ of its kind word. A readable version of another amp at the number (state ok or needs-resend): -69. The place: empty,
@ or with REPLACE anything (the scan leaves this amp's version or a slot of no readable amp); else -62 needs-fix /
@ -67. Not mounted (blank while locked, or not ours): the session starts and COMMIT says.
bg_version:
    VAL r0, 5
    bl vplace
    str r0, [sp]                    @ the place
    sub r0, r9, #LO
    movs r1, #VPLACES
    mul r0, r0, r1
    str r0, [sp, #4]                @ the number's file before place 1
    bl vmount
    cmp r0, #0
    beq bg_vsess
    movs r0, #1
    str r0, [sp, #8]
bg_vscan:
    ldr r0, [sp, #4]
    ldr r1, [sp, #8]
    add r0, r1
    movs r1, #1
    CORE CE_CLASSIFY
    cmp r0, #0
    blt d_io
    cmp r0, #ST_OK
    it ne
    cmpne r0, #ST_RESEND
    bne 1f
    ldr r1, =HDR
    ldr r1, [r1, #H_AMP]
    VAL r2, 15
    cmp r1, r2
    bne d_amp
1:  ldr r0, [sp, #8]
    adds r0, #1
    str r0, [sp, #8]
    cmp r0, #VPLACES
    bls bg_vscan
    ldr r0, [sp, #4]
    ldr r1, [sp]
    add r0, r1
    movs r1, #0
    CORE CE_CLASSIFY
    cmp r0, #0
    blt d_io
    cmp r0, #ST_EMPTY
    beq bg_vsess
    cmp r8, #0
    bne bg_vsess
    cmp r0, #ST_FIX
    beq d_step
    b d_occupied
bg_vsess:
    ldr r0, [sp, #4]
    ldr r1, [sp]
    add r9, r0, r1                  @ f in the version region
    movs r0, #1
    str r0, [r4, #S_VOL]
    VAL r0, 11
    str r0, [r4, #S_N]
    VAL r0, 15
    str r0, [r4, #S_AMP]
    b bg_session

@ DELETE with key 17 (from op_delete; armed, no commit running): {11 idx, 17 place, 9 cid} that slot when its header's
@ id is the cid; {11 idx, 17 place} a slot that is damaged (G/G) only: {11 idx}. An empty slot or another id: -46.
dl_version:
    VAL r0, 11
    sub r9, r0, #LO
    movs r1, #VPLACES
    mul r9, r9, r1
    VAL r0, 17
    add r9, r0                      @ f in the version region
    bl vmount
    cmp r0, #2
    bne d_notmounted
    mov r0, r9
    movs r1, #1
    CORE CE_CLASSIFY
    cmp r0, #0
    blt d_io
    cmp r0, #ST_EMPTY
    beq d_range
    ldr r3, [r11, #PR_SEEN]
    tst r3, #(1 << 9)
    bne 1f
    cmp r0, #ST_DAMAGED
    bne d_bad                       @ no id: a damaged slot only
    mov r0, r9
    movs r1, #1
    CORE CE_DELETE
    b 2f
1:  cmp r0, #ST_DAMAGED
    beq d_bad
    ldr r0, =HDR + H_CID
    VAL r1, 9
    movs r2, #16
    bl cmp_bytes
    cmp r0, #0
    bne d_range                     @ not the version listed at that place
    mov r0, r9
    movs r1, #0
    CORE CE_DELETE
2:  cmp r0, #0
    blt d_ret
    movs r0, #11
    VAL r1, 11
    bl reply1
    b d_ret

@ LIST with key 16 = 1 (from op_list; r8 / r9 the positions [start, start + count)): file n (place 0) and the version
@ slots 1..5 of every number in turn, or of number key 11 only; each entry with 42 place and, a version, 43 amp. A
@ version slot that is damaged or not ours comes as {11 idx, 42 place, 16 state} only.
op_vlist:
    sub sp, #16                     @ [sp] n, +4 place, +8 the last n, +12 mounts (bit 0 store, bit 1 versions);
    movs r0, #LO                    @ then op_list's: +16 position, +20 written, +24 out, +28 f
    movs r1, #HI
    ldr r3, [r11, #PR_SEEN]
    tst r3, #(1 << 11)
    beq 1f
    VAL r0, 11
    mov r1, r0
1:  str r0, [sp]
    str r1, [sp, #8]
    bl nc_mount
    cmp r0, #0
    ite ne
    movne r0, #1
    moveq r0, #0
    str r0, [sp, #12]
    bl vmount
    cmp r0, #0
    ldr r1, [sp, #12]
    it ne
    orrne r1, #2
    str r1, [sp, #12]
    ldr r7, =CACHE
    movs r0, #0x82
    strb r0, [r7]
    movs r0, #2
    strb r0, [r7, #1]
    movs r0, #0xDC                  @ array16; its count is written at the end
    strb r0, [r7, #2]
    movs r0, #0
    str r0, [sp, #16]
    str r0, [sp, #20]
    str r0, [sp, #4]
    adds r0, r7, #5
    str r0, [sp, #24]
vl_loop:
    ldr r0, [sp, #4]
    ldr r1, [sp, #12]
    cbnz r0, 1f
    tst r1, #1
    beq vl_next
    movs r0, #0
    bl vsel
    ldr r0, [sp]
    subs r0, #(LO - 1)              @ file n
    b 2f
1:  tst r1, #2
    beq vl_next
    movs r0, #1
    bl vsel
    ldr r0, [sp]
    subs r0, #LO
    movs r1, #VPLACES
    ldr r2, [sp, #4]
    mla r0, r0, r1, r2              @ the number's version slot
2:  str r0, [sp, #28]
    movs r1, #0
    CORE CE_CLASSIFY
    cmp r0, #0
    blt vl_next
    cmp r0, #ST_EMPTY
    beq vl_next
    ldr r1, [sp, #16]
    adds r2, r1, #1
    str r2, [sp, #16]
    cmp r1, r8
    blo vl_next
    cmp r1, r9
    bhs vl_next
    ldr r0, [sp, #28]
    movs r1, #1
    CORE CE_CLASSIFY
    cmp r0, #0
    blt vl_next
    mov r2, r0
    ldr r0, [sp, #24]
    ldr r1, [sp]
    ldr r3, [sp, #4]
    bl vlist_entry
    str r0, [sp, #24]
    ldr r0, [sp, #20]
    adds r0, #1
    str r0, [sp, #20]
vl_next:
    ldr r0, [sp, #4]
    adds r0, #1
    cmp r0, #VPLACES
    bls 3f
    ldr r1, [sp]
    adds r1, #1
    str r1, [sp]
    ldr r2, [sp, #8]
    cmp r1, r2
    bhi vl_end
    movs r0, #0
3:  str r0, [sp, #4]
    b vl_loop
vl_end:
    bl vsel0
    ldr r1, [sp, #20]
    lsrs r2, r1, #8
    strb r2, [r7, #3]
    strb r1, [r7, #4]
    ldr r0, [sp, #24]
    movs r1, #1
    ldr r2, [sp, #16]
    bl mp_kv
    add sp, #16
    b d_reply

@ vlist_entry(r0 out, r1 the number, r2 state, r3 place) -> r0: one LIST entry of a version Floor
vlist_entry:
    push {r3-r7, lr}
    mov r4, r1
    mov r5, r2
    mov r6, r3
    mov r7, r0
    cbz r6, 1f
    cmp r5, #ST_DAMAGED
    it ne
    cmpne r5, #ST_FOREIGN
    beq 2f
1:  mov r1, r4
    mov r2, r5
    bl list_entry
    movs r1, #0x8A
    cmp r6, #0
    it eq
    moveq r1, #0x89
    strb r1, [r7]                   @ list_entry's 8 keys and 42 (and 43)
    movs r1, #42
    mov r2, r6
    bl mp_kv
    cbz r6, 3f
    movs r1, #43
    ldr r2, =HDR
    ldr r2, [r2, #H_AMP]
    bl mp_kv
3:  pop {r3-r7, pc}
2:  movs r1, #0x83
    strb r1, [r0], #1
    movs r1, #11
    mov r2, r4
    bl mp_kv
    movs r1, #42
    mov r2, r6
    bl mp_kv
    movs r1, #16
    mov r2, r5
    bl mp_kv
    pop {r3-r7, pc}

@ --- 0x0A SUMMARY: {2: [{11 idx, 38 mask, 41 bad, 43 amp}, ...], 1: total}, one entry per used number in number order.
@ mask: bit 0 file n, bit k the version slot of place k; bad: those slots that are damaged or not ours; amp: the amp id
@ of the first readable version (0: none). Built in CACHE (128 entries: at most 1,800 bytes).
op_summary:
    ldr r0, [r4, #C_PHASE]
    cmp r0, #1
    beq d_busy
    sub sp, #16                     @ [sp] n, +4 mask, +8 bad, +12 amp; +16 entries, +20 out, +24 versions mounted,
    bl nc_mount                     @ +28 store mounted
    str r0, [sp, #28]
    bl vmount
    str r0, [sp, #24]
    ldr r7, =CACHE
    movs r0, #0x82
    strb r0, [r7]
    movs r0, #2
    strb r0, [r7, #1]
    movs r0, #0xDC
    strb r0, [r7, #2]
    adds r0, r7, #5
    str r0, [sp, #20]
    movs r0, #0
    str r0, [sp, #16]
    movs r0, #LO
    str r0, [sp]
sm_num:
    movs r0, #0
    str r0, [sp, #4]
    str r0, [sp, #8]
    str r0, [sp, #12]
    ldr r0, [sp, #28]
    cmp r0, #0
    beq 1f
    movs r0, #0
    bl vsel
    ldr r0, [sp]
    subs r0, #(LO - 1)
    movs r1, #0
    CORE CE_CLASSIFY
    cmp r0, #0
    blt 1f
    cmp r0, #ST_EMPTY
    beq 1f
    movs r0, #1
    str r0, [sp, #4]
1:  ldr r0, [sp, #24]
    cmp r0, #0
    beq sm_put
    movs r0, #1
    bl vsel
    mov.w r8, #1
sm_place:
    ldr r0, [sp]
    subs r0, #LO
    movs r1, #VPLACES
    mla r0, r0, r1, r8
    movs r1, #1
    CORE CE_CLASSIFY
    cmp r0, #0
    blt sm_pnext
    cmp r0, #ST_EMPTY
    beq sm_pnext
    movs r1, #1
    lsl r1, r1, r8
    ldr r2, [sp, #4]
    orrs r2, r1
    str r2, [sp, #4]
    cmp r0, #ST_DAMAGED
    it ne
    cmpne r0, #ST_FOREIGN
    bne 2f
    ldr r2, [sp, #8]
    orrs r2, r1
    str r2, [sp, #8]
    b sm_pnext
2:  ldr r2, [sp, #12]
    cmp r2, #0
    bne sm_pnext
    ldr r2, =HDR
    ldr r2, [r2, #H_AMP]
    str r2, [sp, #12]
sm_pnext:
    add r8, #1
    cmp r8, #VPLACES
    bls sm_place
sm_put:
    ldr r0, [sp, #4]
    cmp r0, #0
    beq sm_next
    ldr r0, [sp, #20]
    movs r1, #0x84
    strb r1, [r0], #1
    movs r1, #11
    ldr r2, [sp]
    bl mp_kv
    movs r1, #38
    ldr r2, [sp, #4]
    bl mp_kv
    movs r1, #41
    ldr r2, [sp, #8]
    bl mp_kv
    movs r1, #43
    ldr r2, [sp, #12]
    bl mp_kv
    str r0, [sp, #20]
    ldr r0, [sp, #16]
    adds r0, #1
    str r0, [sp, #16]
sm_next:
    ldr r0, [sp]
    adds r0, #1
    str r0, [sp]
    cmp r0, #HI
    bls sm_num
    bl vsel0
    ldr r1, [sp, #16]
    lsrs r2, r1, #8
    strb r2, [r7, #3]
    strb r1, [r7, #4]
    ldr r0, [sp, #20]
    movs r1, #1
    ldr r2, [sp, #16]
    bl mp_kv
    add sp, #16
    b d_reply

@ info_vol(r0 the reply's end) -> r0 advanced: INFO 39 vmounted (1 mounted; 2 blank: the first armed version write
@ formats it; 0 neither) and 40 vfree (free version slots). While a split COMMIT runs: 39 from VMOUNT, 40 0 (no reads).
info_vol:
    push {r4, r5, r8, lr}
    mov r8, r0
    movs r5, #0
    ldr r0, =SESS
    ldr r0, [r0, #C_PHASE]
    cmp r0, #1
    bne 1f
    ldr r4, =VMOUNT
    ldr r4, [r4]
    cbz r4, 3f
    movs r4, #1
    b 3f
1:  ldr r0, =VMOUNT
    ldr r0, [r0]
    cbnz r0, 2f
    movs r0, #1                     @ not mounted: an empty descriptor file says blank (no blank scan per INFO)
    bl vsel
    movs r0, #0
    movs r1, #0
    CORE CE_CLASSIFY
    movs r4, #2
    cmp r0, #ST_EMPTY
    it eq
    movweq r5, #(VNF - 1)           @ blank: the room the first write gives (every file but the descriptor)
    beq 3f
2:  bl vmount
    mov r4, r0
    cbz r4, 3f
    movs r4, #1
    CORE CE_FREE
    cmp r0, #0
    it gt
    movgt r5, r0
3:  bl vsel0
    mov r0, r8
    movs r1, #39
    mov r2, r4
    bl mp_kv
    movs r1, #40
    mov r2, r5
    bl mp_kv
    pop {r4, r5, r8, pc}

.ltorg

@ --- 7 READ {11 idx, 3 offset, 12 len}: bin16 of the payload's bytes [offset, offset + len)
op_read:
    ldr r0, [r4, #C_PHASE]
    cmp r0, #1
    beq d_busy
    bl nc_mount
    cmp r0, #0
    beq d_notmounted
    VAL r0, 11
    subs r0, #(LO - 1)
    VAL r1, 3
    VAL r2, 12
    ldr r3, =CACHE + 3
    CORE CE_READ
    cmp r0, #0
    blt d_ret
    ldr r7, =CACHE
    movs r1, #0xC5
    strb r1, [r7]
    lsrs r1, r0, #8
    strb r1, [r7, #1]
    strb r0, [r7, #2]
    adds r0, #3
    mov r1, r7
    b d_ret

@ --- 9 SELECT {11 idx or 0} (NAM_STORE_DEBUG): {11 SEL}. A store number also mounts the store (read-only while
@ locked) for AFB.
op_select:
    VAL r0, 11
    str r0, [r5, #SB_SEL]
    bl gen_bump
    cbz r0, 1f
    ldr r1, [r4, #C_PHASE]
    cmp r1, #1
    beq 1f
    bl nc_mount
1:  movs r0, #11
    ldr r1, [r5, #SB_SEL]
    bl reply1
    b d_ret

.ltorg

@ --- debug ops (NAM_STORE_DEBUG; 0x48 is not one: every build answers it) ----------------------------------------------
@ 0x40 STAGED_CRC: {7 crc of what was received, 3 received, 6 total}
op_staged_crc:
    ldr r0, =STAGING
    ldr r1, [r4, #S_RECV]
    movs r2, #0
    bl crc
    mov r2, r0
    ldr r7, =REPLY
    movs r1, #0x83
    strb r1, [r7]
    adds r0, r7, #1
    movs r1, #7
    bl mp_kv
    movs r1, #3
    ldr r2, [r4, #S_RECV]
    bl mp_kv
    movs r1, #6
    ldr r2, [r4, #S_TOTAL]
    bl mp_kv
    b d_reply

@ 0x41 SELECT_STAGED {13 0/1} (NAM_AFB): {13 SEL_STAGED}
op_select_staged:
    VAL r1, 13
    str r1, [r5, #SB_SELST]
    bl gen_bump
    movs r0, #13
    bl reply1
    b d_ret

@ 0x42 TORN {11 idx, 12 len} (NAM_STORE_EMMC; armed): an interrupted write into an empty number: {11 idx}
op_torn:
    ldr r0, [r5, #SB_WGATE]
    cmp r0, #1
    bne d_locked
    ldr r0, [r4, #C_PHASE]
    cmp r0, #1
    beq d_busy
    bl nc_mount
    cmp r0, #2
    bne d_notmounted
    VAL r0, 11
    subs r0, #(LO - 1)
    VAL r1, 12
    CORE CE_TORN
    cmp r0, #0
    blt d_ret
    VAL r0, 11
    bl gen_if_sel                   @ the file at that number changed
    movs r0, #11
    VAL r1, 11
    bl reply1
    b d_ret

@ 0x43 CRAFT {11 idx, 13 cell 0..8} (NAM_STORE_EMMC; armed): records (cell / 3, cell % 3), 0 V 1 Z 2 G: {11 idx, 13 cell}
op_craft:
    ldr r0, [r5, #SB_WGATE]
    cmp r0, #1
    bne d_locked
    ldr r0, [r4, #C_PHASE]
    cmp r0, #1
    beq d_busy
    bl nc_mount
    cmp r0, #2
    bne d_notmounted
    VAL r0, 11
    subs r0, #(LO - 1)
    VAL r1, 13
    CORE CE_CRAFT
    cmp r0, #0
    blt d_ret
    VAL r0, 11
    bl gen_if_sel                   @ the file at that number changed
    movs r0, #11
    VAL r1, 11
    movs r2, #13
    VAL r3, 13
    bl reply2
    b d_ret

@ 0x44 SLOW_COMMIT {13 0/1} (NAM_STORE_EMMC; armed): the next COMMIT is split and writes one sector per INFO: {13}
op_slow:
    ldr r0, [r5, #SB_WGATE]
    cmp r0, #1
    bne d_locked
    VAL r1, 13
    str r1, [r4, #SLOW_REQ]
    movs r0, #13
    bl reply1
    b d_ret

@ 0x48 ARM_WRITES {12 0x57524954, 13 1 arm / 0 lock} (every build): {14 WGATE}. Arming rescans the store (read-write
@ mount, every needs-fix file fixed) and starts the arm's time limit (ARM_TTL_US from the rescan's end); locking is
@ nc_relock (the mount read-only). The gate also locks itself (nc_sync, nc_ttl): one arm covers one write. Refused
@ (-32) while a split COMMIT runs, locking too: the host finishes it with INFO polls first (a power cycle drops it: the
@ number is then empty, or unchanged without REPLACE).
op_arm:
    ldr r0, [r4, #C_PHASE]
    cmp r0, #1
    beq d_busy
    VAL r0, 13
    cbz r0, 1f
    movs r0, #1
    str r0, [r5, #SB_WGATE]
    bl nc_rescan
    bl arm_time
    b 2f
1:  bl nc_relock
2:  movs r0, #14
    ldr r1, [r5, #SB_WGATE]
    bl reply1
    b d_ret

@ 0x49 PUSH_FLIPPED {13 0/1, default 1} (NAM_AFB): FLIP_REQ: {13 FLIP_REQ}
op_flip:
    movs r1, #1
    ldr r3, [r11, #PR_SEEN]
    tst r3, #(1 << 13)
    it ne
    ldrne r1, [r6, #(8 * 13)]
    str r1, [r5, #SB_FLIP]
    bl gen_bump
    movs r0, #13
    bl reply1
    b d_ret

@ 0x4A COMMIT_MODE {13 0 sync / 1 split}: {13 COMMIT_MODE}
op_cmode:
    VAL r1, 13
    str r1, [r5, #SB_CMODE]
    movs r0, #13
    bl reply1
    b d_ret

.if LITE
@ 0x4C POOL {11 n, 15 the DSP mask (1 DSP 0, 2 DSP 1, 3 both), 3 action: 0 push the staging, 1 the flag off, 2 the cap
@ states only} (NAM_STORE_LITE; NAM_AFB, debug; armed): the Lite feed's request, LREQ = n | mask << 8 | action << 12 |
@ 1 << 31 (LRES zeroed); AFB's tick runs it in the feed's order and locks and clears bit 31 (INFO 37: LREQ, LRES):
@ {11 n, 15 mask}. -68 locked, -32 a request still pending, -62 action 0 without a complete Lite / Pedal staged (STAGED
@ 8,192 and S_KIND 2 / 3: BEGIN kind 2 / 3 and its PUTs, no COMMIT). Nothing is read from or written to the card.
op_pool:
    ldr r0, [r5, #SB_WGATE]
    cmp r0, #1
    bne d_locked
    ldr r0, [r5, #SB_LREQ]
    cmp r0, #0
    blt d_busy
    VAL r2, 3
    cbnz r2, 2f
    ldr r0, [r5, #SB_STAGED]
    cmp r0, #LITE_PLEN
    bne d_step
    ldrb r0, [r4, #S_KIND]
    cmp r0, #KIND_LITE
    beq 2f
    cmp r0, #KIND_PEDAL
    bne d_step
2:  VAL r0, 11
    VAL r1, 15
    orr r0, r0, r1, lsl #8
    orr r0, r0, r2, lsl #12
    orr r0, r0, #0x80000000
    movs r1, #0
    str r1, [r5, #SB_LRES]
    str r0, [r5, #SB_LREQ]
    movs r0, #11
    VAL r1, 11
    movs r2, #15
    VAL r3, 15
    bl reply2
    b d_ret
.endif

@ 0x4B CLEAR_OLD {12 CLEAR_MAGIC} (NAM_STORE_EMMC; armed; nothing mounted): FN6c's store (format 1), which is never
@ mounted, cleared: {11 files cleared}. A mounted store (ours) is -3. The core checks file 0 (exactly OLD_DESC, else
@ -3) and zeroes the first sector of every file of it, file 0 last. SB_MOUNT stays 0 (checked, and the clear mounts
@ nothing), so the next armed mount finds a blank range and formats; nc_moved(0) for the view (every number dirty,
@ GEN + 1, the idle mount pending again: once the gate locks it finds BLANK). Like TORN / CRAFT it leaves the gate as
@ it is; an error locks it (nc_sync).
op_clear_old:
    ldr r0, [r5, #SB_WGATE]
    cmp r0, #1
    bne d_locked
    ldr r0, [r5, #SB_MOUNT]
    cmp r0, #0
    bne d_bad
    CORE CE_CLEAR_OLD
    cmp r0, #0
    blt d_ret
    mov r8, r0
    movs r0, #0
    bl nc_moved
    mov r1, r8
    movs r0, #11
    bl reply1
    b d_ret

.ltorg

@ ---------------------------------------------------------------------------------------------------------------------
@ GEN: AFB pushes again whenever it changes. gen_bump(): GEN + 1; gen_if_sel(r0 user number): the file at that number
@ changed: its dirty bit set, and GEN + 1 (once) when SEL or LASTRD names it. LASTRD: AFB may hold that number's old
@ capture while SEL has already moved on (the Model turned during a REPLACE or DELETE of it). Both keep r0..r3.
@ The store core's fx_view (nam_store_emmc.s, after the arm's fix of a file) follows the same rule.
gen_if_sel:
    push {r0-r3}
    ldr r12, =SB
    ldr r1, [r12, #SB_SEL]
    ldr r2, [r12, #SB_LASTRD]
    cmp r0, r1
    it ne
    cmpne r0, r2
    bne 1f
    ldr r1, [r12, #SB_GEN]
    adds r1, #1
    str r1, [r12, #SB_GEN]
1:  subs r0, #LO
    cmp r0, #(NCAP - 1)
    bhi 2f
    lsrs r1, r0, #5
    add r1, r12, r1, lsl #2
    ldr r2, [r1, #SB_DIRTY]
    and r0, r0, #31
    movs r3, #1
    lsls r3, r0
.if LITE
    ldr r0, [r1, #SB_LDIRTY]
    orrs r0, r3
    str r0, [r1, #SB_LDIRTY]
.endif
    orrs r2, r3
    str r2, [r1, #SB_DIRTY]
2:  pop {r0-r3}
    bx lr

gen_bump:
    push {r0, r1}
    ldr r12, =SB
    ldr r1, [r12, #SB_GEN]
    adds r1, #1
    str r1, [r12, #SB_GEN]
    pop {r0, r1}
    bx lr

@ ---------------------------------------------------------------------------------------------------------------------
@ The name cache (nam_store.TITLE = SB + T_OFF: NCAP entries of T_ENTRY bytes, entry i for number LO + i), what the
@ store title module (nam_title.s) shows on the Full's inspector title and what knows which numbers hold a capture.
@ Entry: word 0 = T_TAG << 24 | gen << 8 | state (T_NAMED: an OK capture with a name; T_NONAME: an OK capture whose
@ name has no printable byte; T_EMPTY: nothing that plays: empty, damaged, needs-fix, foreign or re-send), then the
@ name (T_NAME bytes, NUL-terminated, NUL-padded). A word whose top byte is not T_TAG: not read yet (gen kept in bits
@ 8..23). Written only here, under IR mutex A: the word cleared to its gen first, then the name, then the new word with
@ gen + 1, so a lock-free reader that reads the word, the name and the word again sees an unchanged word only for a
@ whole entry. nc_init zeroes it (nothing read yet); TREADY = 1 once every number of a mount has been read.
@ nc_names(r0 max): every number whose dirty bit is set (gen_if_sel, fx_view, nc_moved): while the store is not
@ readable (not mounted, or a split COMMIT runs: its file is in flux) its entry becomes not-read-yet and the bit stays;
@ else CE_CLASSIFY(f, 1) for at most max numbers (a card error: the entry not read yet, gen kept, and the bit stays: the next flush tries again), the entry
@ written from the class and HDR's name (bytes 0x20..0x7a but the backquote, the title font's glyphs; at most T_NAME - 1),
@ the bit cleared (NAM_STORE_LITE: an OK capture's word also carries its kind and layer class, nc_kindbits; LDIRTY is
@ never cleared here). TREADY := 1 when no bit is left. The caller holds IR mutex A (and the card mutex when it must not
@ wait for it). Reads the card only through CE_CLASSIFY (never a write). Keeps r4..r11.
nc_names:
    push {r3-r11, lr}               @ (r3: an 8-byte aligned stack, and a scratch word at sp)
    ldr r4, =SB
    add.w r5, r4, #T_OFF
    mov r6, r0
    movs r7, #0                     @ r7: 1 = the store is readable now
    add.w r0, r4, #(SESS - SB)
    ldr r0, [r0, #C_PHASE]
    cmp r0, #1
    beq 1f
    ldr r0, [r4, #SB_MOUNT]
    cbz r0, 1f
    movs r7, #1
1:  movs r8, #0
tf_loop:
    lsrs r0, r8, #5
    add.w r9, r4, r0, lsl #2        @ + SB_DIRTY: this number's dirty word
    ldr r1, [r9, #SB_DIRTY]
    and r0, r8, #31
    mov.w r10, #1
    lsl r10, r10, r0
    tst r1, r10
    beq tf_next
    add.w r11, r5, r8, lsl #T_SHIFT @ its entry
    cbnz r7, 2f
tf_unread:
    ldr r0, [r11]                   @ not readable (or a card error): not read yet, gen kept, the bit stays
    ubfx r0, r0, #8, #16
    lsls r0, r0, #8
    str r0, [r11]
    b tf_next
2:  cmp r6, #0
    beq tf_next                     @ no classification left this time: the bit stays
    subs r6, #1
    adds r0, r8, #1                 @ number LO + i is file i + 1
    movs r1, #1
    CORE CE_CLASSIFY
    cmp r0, #0
    blt tf_unread                   @ a card error: not read yet (never the old name), the bit stays
    mov r2, r0
    ldr r0, [r11]
    ubfx r0, r0, #8, #16
    lsls r1, r0, #8
    str r1, [r11]                   @ not read yet while the name changes (gen kept)
    dmb sy
    adds r0, #1
    lsls r0, r0, #16
    lsrs r0, r0, #8                 @ (gen + 1) << 8, 16 bits
    orr r0, r0, #(T_TAG << 24)
    movs r3, #T_EMPTY
    cmp r2, #ST_OK
    bne 3f
    movs r3, #T_NONAME
3:  orrs r0, r3
    str r0, [sp]                    @ the new word
    add.w r0, r11, #4
    movs r1, #T_NAME
    bl zero
    ldr r0, [sp]
    and r1, r0, #0xFF
    cmp r1, #T_NONAME
    bne 6f
    add.w r1, r4, #(HDR - SB)
    adds r1, #H_NAME                @ the header's name
    add.w r2, r11, #4
    movs r3, #0                     @ bytes taken
    mov.w r12, #(H_HCRC - H_NAME)   @ the header's name field
4:  ldrb r0, [r1], #1
    cbz r0, 5f
    cmp r0, #0x20
    blo 7f
    cmp r0, #0x7A
    bhi 7f
    cmp r0, #0x60
    beq 7f
    strb r0, [r2, r3]
    adds r3, #1
    cmp r3, #(T_NAME - 1)
    beq 5f
7:  subs r12, #1
    bne 4b
5:  ldr r0, [sp]
    cbz r3, 6f
    bic r0, r0, #0xFF
    orr r0, r0, #T_NAMED
.if LITE
6:  bl nc_kindbits                  @ an OK capture's kind and layer class
    dmb sy
.else
6:  dmb sy
.endif
    str r0, [r11]
    ldr r1, [r9, #SB_DIRTY]
    bic r1, r1, r10
    str r1, [r9, #SB_DIRTY]
tf_next:
    adds r8, #1
    cmp r8, #NCAP
    blo tf_loop
    cbz r7, 8f
    ldr r0, [r4, #SB_DIRTY]
    ldr r1, [r4, #(SB_DIRTY + 4)]
    orrs r0, r1
    ldr r1, [r4, #(SB_DIRTY + 8)]
    orrs r0, r1
    ldr r1, [r4, #(SB_DIRTY + 12)]
    orrs r0, r1
    bne 8f
    movs r0, #1
    str r0, [r4, #SB_TREADY]
8:  pop {r3-r11, pc}

@ nc_mount() / nc_rescan() -> r0 SB_MOUNT: CE_MOUNT / CE_RESCAN for every op, the arm and the idle mount (the only
@ callers of either). SB_MOUNT from 0 to mounted, or from mounted to 0 (an armed rescan whose card read failed), is
@ nc_moved; 1 <-> 2 (arm, lock) changes nothing of the view. The caller holds IR mutex A. Keeps r4..r11.
nc_mount:
    mov.w r12, #(CE_MOUNT * 4)
    b 1f
nc_rescan:
    mov.w r12, #(CE_RESCAN * 4)
1:  push {r4, lr}
    ldr r4, =SB
    ldr r4, [r4, #SB_MOUNT]
    bl core_call
    cmp r4, #0
    it ne
    movne r4, #1
    cmp r0, #0
    ite ne
    movne r1, #1
    moveq r1, #0
    cmp r1, r4
    it ne
    blne nc_moved
    pop {r4, pc}

@ nc_moved(r0 SB_MOUNT now): the store was mounted from 0, or is not mounted any more (also CLEAR_OLD): every number
@ dirty (the name cache reads all again: TREADY 0), GEN + 1 (AFB reads its number again), IDLE_ST HOST (mounted by an op;
@ store_idle writes MOUNTED for its own) or pending (the idle path tries again once the gate is locked). Keeps r0.
nc_moved:
    push {r0, lr}
    ldr r12, =SB
    cmp r0, #0
    ite ne
    movne r1, #IDLE_HOST
    moveq r1, #IDLE_PENDING
    str r1, [r12, #SB_IDLE_ST]
    mov.w r1, #-1
    str r1, [r12, #SB_DIRTY]
    str r1, [r12, #(SB_DIRTY + 4)]
    str r1, [r12, #(SB_DIRTY + 8)]
    str r1, [r12, #(SB_DIRTY + 12)]
.if LITE
    str r1, [r12, #SB_LDIRTY]
    str r1, [r12, #(SB_LDIRTY + 4)]
    str r1, [r12, #(SB_LDIRTY + 8)]
    str r1, [r12, #(SB_LDIRTY + 12)]
.endif
    movs r1, #0
    str r1, [r12, #SB_TREADY]       @ the name cache is not complete for this mount (or no mount) yet
    bl gen_bump
    pop {r0, pc}

@ sess_done(): the upload session ends (ABORT, or a COMMIT that was read back): staging empty
sess_done:
    ldr r1, =SESS
    movs r0, #0
    str r0, [r1, #S_ACTIVE]
    ldr r1, =SB
    str r0, [r1, #SB_STAGED]
    bx lr

@ ---------------------------------------------------------------------------------------------------------------------
@ The write gate locks itself (C3). The events: after the sync handler's reply when it is an error or the op is COMMIT,
@ ABORT or DELETE (nc_sync); a lock request (op_arm); the INFO that ends a split COMMIT (op_info); ARM_TTL_US after the
@ arm (nc_ttl). A validator's refusal is none: it changes no state.
@ nc_relock(): WGATE := 0 and a read-write mount becomes read-only (MOUNT 2 -> 1). Nothing while a split COMMIT runs
@ (C_PHASE 1): its steps, its close and its w_abort are gate-checked, so a lock would strand the writer; the INFO that
@ ends it locks. The caller holds IR mutex A. Keeps r0..r11 (r0..r3: the reply's length and pointer); clobbers r12.
nc_relock:
    push {r0, r1}
    ldr r12, =SESS
    ldr r0, [r12, #C_PHASE]
    cmp r0, #1
    beq 1f
    ldr r12, =SB
    movs r0, #0
    str r0, [r12, #SB_WGATE]
    ldr r0, [r12, #SB_MOUNT]
    cmp r0, #0
    it ne
    movne r0, #1
    str r0, [r12, #SB_MOUNT]
    ldr r12, =VMOUNT                @ the version region's mount: 2 -> 1 as well
    ldr r0, [r12]
    cmp r0, #0
    it ne
    movne r0, #1
    str r0, [r12]
1:  pop {r0, r1}
    bx lr

@ nc_ttl(): the arm's time limit, the one timer path: WGATE 1 and ARM_TTL_US or more since the arm (micros, unsigned:
@ a wrap in between still counts right) -> nc_relock (nothing while a split COMMIT runs). nc_sync calls it at the head
@ of every request, and store_idle (AFB's tick) on every call while the gate is armed, first thing under IR mutex A:
@ an armed gate whose host has gone locks within a tick of the limit without a request (before the micros wrap, 71.6
@ minutes on, could make it look fresh). The caller holds IR mutex A. Clobbers r0..r3, r12.
nc_ttl:
    push {r4, lr}
    ldr r4, =SB
    ldr r0, [r4, #SB_WGATE]
    cmp r0, #1
    bne 1f
    ldr r3, =MICROS
    blx r3
    ldr r1, =VARS
    ldr r1, [r1, #V_ARMT]
    subs r0, r0, r1
    ldr r1, =ARM_TTL_US
    cmp r0, r1
    blo 1f
    bl nc_relock
1:  pop {r4, pc}

@ arm_time(): V_ARMT := micros() (the arm's time). Clobbers r0..r3, r12.
arm_time:
    push {r4, lr}
    ldr r3, =MICROS
    blx r3
    ldr r1, =VARS
    str r0, [r1, #V_ARMT]
    pop {r4, pc}

@ uptime_ok() -> 1 once micros() has passed UPTIME_US (latched: micros wraps after 71 minutes), else 0
uptime_ok:
    push {r4, lr}
    ldr r4, =VARS
    ldr r0, [r4, #V_UPLATCH]
    cmp r0, #1
    beq 1f
    ldr r3, =MICROS
    blx r3
    ldr r1, =UPTIME_US
    cmp r0, r1
    blo 2f
    movs r0, #1
    str r0, [r4, #V_UPLATCH]
1:  movs r0, #1
    pop {r4, pc}
2:  movs r0, #0
    pop {r4, pc}

@ finite_check() -> 0 when every float word of the staging is within +-FLOAT_BOUND (NaN and the infinities never are),
@ else 1
finite_check:
.if LITE
    ldr r0, =SESS
    ldrb r0, [r0, #S_KIND]
    cmp r0, #KIND_FULL
    bne lite_check
.endif
    ldr r0, =STAGING
    ldr r1, =NFLOAT
    ldr r12, =FLOAT_BOUND_BITS
1:  ldr r2, [r0], #4
    bic r2, r2, #0x80000000
    cmp r2, r12
    bhi 2f
    subs r1, #1
    bne 1b
    movs r0, #0
    bx lr
2:  movs r0, #1
    bx lr

.if LITE
@ lite_check() -> 0 / 1 (finite_check for kinds 2 / 3; S_KIND = kind | layer << 8, kind_ok checked it at BEGIN): the
@ staging's 2,048 words: 0..2 the signature (0.5, -0.5, 3.0), 3 the scale (a power of two 2^0..2^6, the editor's
@ check), 4 the kind's (1871 or 627) / 1024, Pedal: words 6 and 7 zero, Lite: word 7 mirrors the layer byte (0: +-0 or
@ 23/32; 16: 16/32; 14: 14/32); every word finite and within +-FLOAT_BOUND. Bit compares only.
lite_check:
    push {r4, lr}
    ldr r0, =SESS
    ldrh r4, [r0, #S_KIND]
    ldr r0, =STAGING
    ldr r1, [r0]
    ldr r2, =W_SIG0
    cmp r1, r2
    bne lc_bad
    ldr r1, [r0, #4]
    ldr r2, =W_SIG1
    cmp r1, r2
    bne lc_bad
    ldr r1, [r0, #8]
    ldr r2, =W_SIG2
    cmp r1, r2
    bne lc_bad
    ldr r1, [r0, #12]               @ word 3: the scale
    ubfx r2, r1, #0, #23
    cmp r2, #0
    bne lc_bad
    ldr r2, =W_SCALE_LO
    cmp r1, r2
    blo lc_bad
    ldr r2, =W_SCALE_HI
    cmp r1, r2
    bhi lc_bad
    ldr r1, [r0, #16]               @ word 4
    ldr r2, [r0, #24]
    ldr r3, [r0, #28]               @ word 7
    uxtb r12, r4
    cmp r12, #KIND_PEDAL
    bne lc_lite
    orrs r2, r3
    bne lc_bad
    ldr r2, =W4_PEDAL
    b lc_w4
lc_lite:
    lsrs r12, r4, #8                @ the layer byte
    cmp r12, #0
    bne 1f
    lsls r2, r3, #1
    beq 2f                          @ +-0: all 23 layers
    ldr r2, =W7_23
    b 3f
1:  ldr r2, =W7_16
    cmp r12, #16
    beq 3f
    ldr r2, =W7_14
3:  cmp r3, r2
    bne lc_bad
2:  ldr r2, =W4_LITE
lc_w4:
    cmp r1, r2
    bne lc_bad                       @ word 4
    movw r1, #LITE_NW
    ldr r12, =FLOAT_BOUND_BITS
4:  ldr r3, [r0], #4
    bic r3, r3, #0x80000000
    cmp r3, r12
    bhi lc_bad
    subs r1, #1
    bne 4b
    movs r0, #0
    pop {r4, pc}
lc_bad:
    movs r0, #1
    pop {r4, pc}

@ kind_ok(r0 BEGIN's key 5) -> r0 0 and r1 PLEN, r2 LAYOUT, r3 VMAP of the kind (nam_store.KINDS), or r0 -64: key 5 is
@ 1 (Full), 2 | layer << 8 with the layer byte 0, 16 or 14 (Lite), or 3 (Pedal); nothing else.
kind_ok:
    cmp r0, #KIND_FULL
    beq ko_full
    cmp r0, #KIND_PEDAL
    beq ko_lite
    cmp r0, #KIND_LITE
    beq ko_lite
    movw r1, #(KIND_LITE | 16 << 8)
    cmp r0, r1
    beq ko_lite
    movw r1, #(KIND_LITE | 14 << 8)
    cmp r0, r1
    beq ko_lite
    mvn r0, #63
    bx lr
ko_full:
    ldr r1, =PLEN
    ldr r2, =LAYOUT
    ldr r3, =VMAP
    movs r0, #0
    bx lr
ko_lite:
    mov.w r1, #LITE_PLEN
    movs r2, #0
    movs r3, #0
    movs r0, #0
    bx lr

@ nc_kindbits(r0 a name cache word) -> r0: an OK capture's (state bit 0: NAMED / NONAME) word with (kind - 1) << T_KSHIFT
@ and the layer class << T_CSHIFT (16: 1, 14: 2) from HDR; a Full's word unchanged (kind 1, layer byte 0), EMPTY too.
@ Clobbers r1, r2.
nc_kindbits:
    tst r0, #1
    beq 1f                           @ EMPTY: the state alone
    ldr r1, =HDR
    ldrb r2, [r1, #H_KIND]
    subs r2, #1
    orr r0, r0, r2, lsl #T_KSHIFT
    ldrb r2, [r1, #(H_KIND + 1)]    @ the layer byte
    cmp r2, #16
    it eq
    orreq r0, r0, #(1 << T_CSHIFT)
    cmp r2, #14
    it eq
    orreq r0, r0, #(2 << T_CSHIFT)
1:  bx lr
.endif

@ reply1(r0 key, r1 value) -> r0 length, r1 REPLY = {key: value}
reply1:
    push {r4, lr}
    mov r2, r1
    mov r1, r0
    ldr r0, =REPLY
    movs r3, #0x81
    strb r3, [r0], #1
    bl mp_kv
    ldr r1, =REPLY
    subs r0, r0, r1
    pop {r4, pc}

@ reply2(r0 key, r1 value, r2 key, r3 value) -> r0 length, r1 REPLY = {key: value, key: value}
reply2:
    push {r4-r6, lr}
    mov r5, r2
    mov r6, r3
    mov r2, r1
    mov r1, r0
    ldr r0, =REPLY
    movs r3, #0x82
    strb r3, [r0], #1
    bl mp_kv
    mov r1, r5
    mov r2, r6
    bl mp_kv
    ldr r1, =REPLY
    subs r0, r0, r1
    pop {r4-r6, pc}

@ MessagePack writers (leaf; r0 = where to write, returned advanced)
mp_kv:                              @ (r0, r1 key < 128, r2 unsigned value)
    strb r1, [r0], #1
mp_u:                               @ (r0, r2): positive fixint, uint8, uint16 or uint32
    cmp r2, #0x80
    bhs 1f
    strb r2, [r0], #1
    bx lr
1:  cmp r2, #0x100
    bhs 2f
    movs r3, #0xCC
    strb r3, [r0], #1
    strb r2, [r0], #1
    bx lr
2:  cmp r2, #0x10000
    bhs 3f
    movs r3, #0xCD
    strb r3, [r0], #1
    lsrs r3, r2, #8
    strb r3, [r0], #1
    strb r2, [r0], #1
    bx lr
3:  movs r3, #0xCE
mp_be32:
    strb r3, [r0], #1
    lsrs r3, r2, #24
    strb r3, [r0], #1
    lsrs r3, r2, #16
    strb r3, [r0], #1
    lsrs r3, r2, #8
    strb r3, [r0], #1
    strb r2, [r0], #1
    bx lr
mp_kvs:                             @ (r0, r1 key, r2 signed value)
    strb r1, [r0], #1
    cmp r2, #0
    bge mp_u
    cmn r2, #32
    blt 1f
    strb r2, [r0], #1               @ negative fixint
    bx lr
1:  cmn r2, #128
    blt 2f
    movs r3, #0xD0
    strb r3, [r0], #1
    strb r2, [r0], #1
    bx lr
2:  cmn r2, #0x8000
    blt 3f
    movs r3, #0xD1
    strb r3, [r0], #1
    lsrs r3, r2, #8
    strb r3, [r0], #1
    strb r2, [r0], #1
    bx lr
3:  movs r3, #0xD2
    b mp_be32
mp_bin:                             @ (r0, r1 data, r2 length < 65536): bin8 / bin16
    cmp r2, #0x100
    bhs 1f
    movs r3, #0xC4
    strb r3, [r0], #1
    strb r2, [r0], #1
    b 2f
1:  movs r3, #0xC5
    strb r3, [r0], #1
    lsrs r3, r2, #8
    strb r3, [r0], #1
    strb r2, [r0], #1
2:  cbz r2, 4f
3:  ldrb r3, [r1], #1
    strb r3, [r0], #1
    subs r2, #1
    bne 3b
4:  bx lr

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

@ occ_ok(r0 f 0..NF-1) -> r0: whether a REPLACE may take number f for the capture in META: 0, -65 (the card), -67
@ (another capture's). A COMMIT's check: classifies f with its header into HDR, then occ_cmp.
occ_ok:
    push {r4, lr}
    movs r1, #1
    CORE CE_CLASSIFY
    ldr r1, =VARS
    adds r1, #(META + H_CID - VARS)  @ (HDR and META are placed from VARS: no literal word of their own)
.if LITE
    ldrb r2, [r1, #(H_KIND - H_CID)]
.endif
    pop {r4, lr}
    b occ_cmp

@ occ_cmp(r0 the state ce_classify(f, 1) answered, r1 the capture's id, NAM_STORE_LITE: r2 its kind in the low byte) ->
@ r0: 0 the number is free to take, -65 the card failed (state < 0), -67 it holds another capture (its header's id in
@ HDR differs; NAM_STORE_LITE: or its header's kind byte). Free to take: no file, a damaged file (no id) and a needs-fix
@ file (the arm's repair is part of the replace).
occ_cmp:
    cmp r0, #0
    blt oc_io
    cmp r0, #ST_EMPTY
    beq oc_free
    cmp r0, #ST_DAMAGED
    beq oc_free
    cmp r0, #ST_FIX
    beq oc_free
    push {r4, lr}
    ldr r0, =VARS
    adds r0, #(HDR + H_CID - VARS)
.if LITE
    ldrb r3, [r0, #(H_KIND - H_CID)]
    uxtb r2, r2
    cmp r3, r2
    bne oc_kind                     @ the same id of another kind: another capture
.endif
    movs r2, #16
    bl cmp_bytes
    cbz r0, 1f
    mvn r0, #66
1:  pop {r4, pc}
.if LITE
oc_kind:
    mvn r0, #66
    pop {r4, pc}
.endif
oc_free:
    movs r0, #0
    bx lr
oc_io:
    mvn r0, #64
    bx lr

.ltorg
