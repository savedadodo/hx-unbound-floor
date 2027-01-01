/* tuner_tu3.c - V6 Boss TU-3 tuner stabilizer for Helix Floor (RAM-only, hooks 0x2818F790).
 *
 * Built from real Helix Floor guitar traces (2048-sample recordings):
 *   1. Pitch-class lock (note % 12): ignores DSP octave flips (e.g. G2=43 <-> G1=31) that caused
 *      both stock and V5 to wipe the filter and teleport the needle mid-note.
 *   2. Confirming-frame median init: initializes a new note from the median of the confirming frames
 *      instead of the single last frame (eliminates sharp pick-attack spikes on string plucks).
 *   3. 9-sample median pre-filter (~0.5 s = 4.5 real 9 Hz DSP readings): averages out natural guitar
 *      string beat/wander and kills 2-3 frame harmonic bursts.
 *   4. Trend-gated dual-speed smoothing + gentle slew cap: rock-solid on steady ringing strings
 *      (E-string total wander reduced from 1.3c to 0.3c over 3.5 s), while tracking real peg turns
 *      smoothly without overshoot.
 *   5. Smooth continuous quadratic center ease (out = ema * |ema| / K inside ±K): calm at dead
 *      center with ZERO snap cliff in zoomed Fine mode, 100% 1:1 honest outside ±K.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef int s32;
typedef short s16;

#define R32(a) (*(volatile u32 *)(a))

#define LOCK    ((u32 (*)(void))0x28156b01u)
#define UNLOCK  ((void (*)(u32))0x28156959u)
#define UPDATE  ((void (*)(u32))0x280df219u)
#define REPAINT ((void (*)(u32, u32))0x2808a061u)
#define TICK    ((u32 (*)(void))0x28156c79u)

#define LAST_OUT_F 0x281b9f84u
#define LAST_NOTE  0x281b9f88u
#define LOG_AT     0x29f09000u   /* 2048 x 8 B = 16 KB */
#define LOG_N      2048u
#define MED_MAX    11u

struct tu3_cfg {
    u32 magic;          /* +0x00: 0x33555448 "HTU3" */
    u32 enabled;        /* +0x04: 1 = filter active, 0 = passthrough */
    u32 note_confirm;   /* +0x08: consecutive reports to switch pitch class (default 3) */
    u32 start_confirm;  /* +0x0c: consecutive reports from silence 0x80 (default 2) */
    u32 silence_hold;   /* +0x10: silence frames to hold last note before clearing (default 6) */
    u32 alpha_slow;     /* +0x14: Q8 smoothing weight when steady (default 8 = 3.1%) */
    u32 alpha_fast;     /* +0x18: Q8 smoothing weight during peg turn (default 96 = 37.5%) */
    u32 trend_thresh;   /* +0x1c: |diff| above this counts as directional move (tenths of cent, default 8) */
    u32 slew_steady;    /* +0x20: max step per frame when steady (tenths of cent, default 2 = 0.2c) */
    u32 knee_k;         /* +0x24: smooth center ease knee K (tenths of cent, default 12 = 1.2c; 0=off) */
    u32 trend_engage;   /* +0x28: |trend| at which fast tracking starts (default 32 = 2 frames) */
    u32 med_len;        /* +0x2c: median window length 3..11 (default 9) */
    /* Live telemetry */
    u32 calls;          /* +0x30 */
    u32 last_tick;      /* +0x34 */
    u32 avg_dt;         /* +0x38 */
    u32 last_raw_note;  /* +0x3c */
    s32 last_raw_off;   /* +0x40 */
    u32 last_out_note;  /* +0x44 */
    s32 last_out_off;   /* +0x48 */
};

__attribute__((section(".cfg"), used))
volatile struct tu3_cfg cfg = {
    .magic = 0x33555448u,
    .enabled = 1,
    .note_confirm = 3,
    .start_confirm = 2,
    .silence_hold = 6,
    .alpha_slow = 8,
    .alpha_fast = 96,
    .trend_thresh = 8,
    .slew_steady = 2,
    .knee_k = 12,
    .trend_engage = 32,
    .med_len = 9,
};

static s32 cur_pc = -1;         /* 0..11 pitch class, -1 = silence */
static u32 cur_note = 0x80u;    /* displayed MIDI note for stock UI */
static s32 cand_pc = -1;
static u32 cand_cnt = 0;
static s32 cand_offs[6] = { 0 };
static u32 silence_cnt = 0;
static s32 hist[MED_MAX] = { 0 };
static u32 hist_idx = 0;
static u32 hist_fill = 0;
static s32 ema_q8 = 0;
static s32 shown_off = 0;
static s32 trend = 0;

static s32 iabs(s32 x) { return x < 0 ? -x : x; }
static s32 clamp(s32 x, s32 lo, s32 hi) { return x < lo ? lo : (x > hi ? hi : x); }

static u32 s32_to_f32_bits(s32 v)
{
    if (!v)
        return 0u;
    u32 sign = (v < 0) ? 0x80000000u : 0u;
    u32 m = (u32)(v < 0 ? -v : v);
    int lz = __builtin_clz(m);
    u32 exp = (u32)(127 + (31 - lz));
    u32 mant = (lz <= 8) ? (m >> (8 - lz)) : (m << (lz - 8));
    return sign | (exp << 23) | (mant & 0x7fffffu);
}

static s32 median_n(const s32 *src, u32 n)
{
    s32 a[MED_MAX];
    if (n > MED_MAX)
        n = MED_MAX;
    for (u32 i = 0; i < n; i++)
        a[i] = src[i];
    for (u32 i = 1; i < n; i++) {
        s32 v = a[i];
        s32 j = (s32)i - 1;
        while (j >= 0 && a[j] > v) {
            a[j + 1] = a[j];
            j--;
        }
        a[j + 1] = v;
    }
    return a[n / 2];
}

static s32 apply_knee(s32 ema)
{
    s32 k = (s32)cfg.knee_k;
    if (k > 0) {
        s32 ae = iabs(ema);
        if (ae < k) {
            s32 mag = (ae * ae + k / 2) / k;
            return (ema < 0) ? -mag : mag;
        }
    }
    return ema;
}

static void reset_filter(s32 off)
{
    hist[0] = off;
    hist_idx = 1;
    hist_fill = 1;
    ema_q8 = off << 8;
    shown_off = apply_knee(off);
    trend = 0;
}

static void step_filter(u32 raw_note, s32 raw_off, u32 *out_note, s32 *out_off)
{
    /* Stage 1: pitch-class (note % 12) debounce & silence hold */
    if (raw_note == 0x80u) {
        cand_pc = -1;
        cand_cnt = 0;
        if (cur_pc >= 0) {
            if (++silence_cnt <= cfg.silence_hold) {
                *out_note = cur_note;
                *out_off = shown_off;
                return;
            }
            cur_pc = -1;
            cur_note = 0x80u;
            hist_fill = 0;
            trend = 0;
        }
        *out_note = 0x80u;
        *out_off = 0;
        return;
    }

    silence_cnt = 0;
    raw_off = clamp(raw_off, -500, 500);
    s32 pc = (s32)(raw_note % 12u);

    if (pc != cur_pc) {
        if (pc == cand_pc) {
            if (cand_cnt < 6u)
                cand_offs[cand_cnt] = raw_off;
            cand_cnt++;
        } else {
            cand_pc = pc;
            cand_offs[0] = raw_off;
            cand_cnt = 1;
        }
        u32 need = (cur_pc < 0) ? cfg.start_confirm : cfg.note_confirm;
        if (need < 1u)
            need = 1u;
        if (cand_cnt < need) {
            *out_note = cur_note;
            *out_off = (cur_pc < 0) ? 0 : shown_off;
            return;
        }
        cur_pc = pc;
        cur_note = raw_note;
        u32 n_init = cand_cnt < 6u ? cand_cnt : 6u;
        s32 init_off = median_n(cand_offs, n_init);
        cand_cnt = 0;
        reset_filter(init_off);
        *out_note = cur_note;
        *out_off = shown_off;
        return;
    }

    cand_pc = pc;
    cand_cnt = 0;

    /* Stage 2: dual median from the same ring buffer:
     *   - med_long (7..11 samples): rock-solid steady pitch (averages out 1-2 Hz string wander & bursts)
     *   - med_fast (last 3 samples): zero-lag trend detector & peg-turn target */
    u32 mlen = cfg.med_len;
    if (mlen < 3u) mlen = 3u;
    if (mlen > MED_MAX) mlen = MED_MAX;
    if (hist_idx >= mlen) hist_idx = 0;
    hist[hist_idx] = raw_off;
    hist_idx = (hist_idx + 1u) % mlen;
    if (hist_fill < mlen)
        hist_fill++;
    s32 med_long = median_n(hist, hist_fill);

    s32 recent[3];
    u32 rcnt = hist_fill < 3u ? hist_fill : 3u;
    for (u32 i = 0; i < rcnt; i++) {
        u32 p = (hist_idx + mlen - 1u - i) % mlen;
        recent[i] = hist[p];
    }
    s32 med_fast = median_n(recent, rcnt);

    /* Stage 3: directional trend from med_fast -> switches smoothly from med_long (steady) to med_fast (peg turn) */
    s32 diff_fast = med_fast - (ema_q8 / 256);
    s32 thr = (s32)cfg.trend_thresh;

    if (diff_fast > thr) {
        trend = (trend < 0) ? 16 : clamp(trend + 16, -64, 64);
    } else if (diff_fast < -thr) {
        trend = (trend > 0) ? -16 : clamp(trend - 16, -64, 64);
    } else {
        trend = (trend * 3) / 4;
    }

    s32 at = iabs(trend);
    s32 t_lo = (s32)cfg.trend_engage;
    s32 t_hi = 64;
    u32 a_lo = cfg.alpha_slow, a_hi = cfg.alpha_fast;
    u32 alpha;
    s32 target;
    if (at <= t_lo || t_hi <= t_lo) {
        alpha = a_lo;
        target = med_long;
    } else if (at >= t_hi) {
        alpha = a_hi;
        target = med_fast;
    } else {
        u32 num = (u32)(at - t_lo), den = (u32)(t_hi - t_lo);
        alpha = a_lo + ((a_hi - a_lo) * num) / den;
        target = med_long + ((med_fast - med_long) * (s32)num) / (s32)den;
    }
    if (alpha > 256u)
        alpha = 256u;

    s32 diff_q8 = (target << 8) - ema_q8;
    s32 step_q8 = (diff_q8 * (s32)alpha) / 256;

    /* Steady slew cap (kills bursts) + gentle fast-mode slew cap (2.2c/frame = 40c/s, zero teleports) */
    s32 lim_q8 = (at <= t_lo && cfg.slew_steady > 0u) ? ((s32)cfg.slew_steady << 8) : (22 << 8);
    step_q8 = clamp(step_q8, -lim_q8, lim_q8);
    ema_q8 += step_q8;

    s32 ema = (ema_q8 + (ema_q8 >= 0 ? 128 : -128)) / 256;

    /* Stage 4: smooth continuous center ease */
    shown_off = apply_knee(ema);
    *out_note = cur_note;
    *out_off = clamp(shown_off, -500, 500);
}

__attribute__((section(".text.entry"), used))
u32 tu3_handler(u32 listener)
{
    if (!listener)
        return 0;
    u32 irq = LOCK();
    u32 flags = R32(listener + 0x10u);
    R32(listener + 0x10u) = 0;
    u32 state = listener - 0x4cu;
    u32 raw_note = R32(state);
    s32 raw_off = (s32)R32(state + 4u);
    UNLOCK(irq);

    if (!(flags & 3u))
        return 0;

    u32 now = TICK();
    if (cfg.calls > 0u) {
        u32 dt = now - cfg.last_tick;
        if (dt < 500000u)
            cfg.avg_dt = cfg.avg_dt ? (cfg.avg_dt * 7u + dt) >> 3 : dt;
    }
    cfg.last_tick = now;
    cfg.calls++;
    cfg.last_raw_note = raw_note;
    cfg.last_raw_off = raw_off;

    u32 out_note = raw_note;
    s32 out_off = raw_off;
    if (cfg.enabled) {
        step_filter(raw_note, raw_off, &out_note, &out_off);
        cfg.last_out_note = out_note;
        cfg.last_out_off = out_off;

        R32(state) = out_note;
        R32(state + 4u) = (u32)out_off;
        if (out_note != 0x80u) {
            R32(LAST_OUT_F) = s32_to_f32_bits(out_off);
            R32(LAST_NOTE) = out_note;
        }
    } else {
        cfg.last_out_note = raw_note;
        cfg.last_out_off = raw_off;
    }

    u32 idx = (cfg.calls - 1u) & (LOG_N - 1u);
    volatile u32 *slot = (volatile u32 *)(LOG_AT + idx * 8u);
    slot[0] = ((u32)(u16)(s16)raw_off) | (((u32)(u16)(s16)out_off) << 16);
    slot[1] = (raw_note & 0xffu) | ((out_note & 0xffu) << 8) | ((flags & 0xffu) << 16) | (((u32)(u8)(s32)trend) << 24);

    UPDATE(state);
    REPAINT(1u, 0u);
    return 0;
}
