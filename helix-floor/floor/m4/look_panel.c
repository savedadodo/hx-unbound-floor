/* look_panel.c - Look A, stage 4: knob dials, a taller knob panel and closer signal chain rows (prototype, not yet run
 * on a Floor).
 *
 * Positions: each of five stock widget setters is to start with `ldr.w pc, [pc]; .word <our branch>` over its first 8
 * bytes. A hook changes the y (or, for a line's size, the height) it was given, runs the displaced instructions and goes
 * on in the stock setter. Which widget it is decides the change:
 *   - the six knob sliders at y 425 go to SLIDER_Y, inside their dial's box (the dial covers them);
 *   - the six value texts at y 398 go to VALUE_Y, under the dials; the names stay at 457;
 *   - the title row (category and model texts, their pictures) moves up by TITLE_LIFT, clear of the dials;
 *   - every other panel widget at y 340..440 moves up by LIFT;
 *   - home view widgets at y 62..339 (blocks, path lines, joins) are mapped onto closer rows: 90 -> 88, 306 -> 286.
 * Not covered: a stock routine that reads a moved widget's position back and sets another from it moves that one twice.
 *
 * Other screens (preset list, model list, Global Settings...) use the same panel widgets and reach down to row 345, so
 * the panel is lifted only while the home view is shown. The hooks keep each panel widget's stock y; the home view's
 * show / hide handler (its layer node's pointer, changed at install to lp_handler) flips LIFTED and sets them all again.
 *
 * Colours: every stock line, box and clear is one rectangle routine (r3 width; on the stack height, 24-bit colour,
 * anchor). Its greys become HX Edit Unbound's: separators dark, path lines soft, slider tracks dark with a purple fill
 * and thumb, the white page marker purple. Black and category colours stay.
 *
 * The paths' rounded corners are small stock pictures: their greys are brought to the lines' colour as they are drawn.
 * In move mode the lifted block's 68-row picture reaches, on the closer rows, over the line below it: before a frame is
 * shown, that line is drawn on where it shows on both sides of the picture. The installed block picture module wipes the
 * outline's straight sides as a block is first lifted: they are drawn again from the corner above; and the picture's black
 * corners over the title bar take the colour beside them.
 *
 * Buttons: the six menu buttons over the knobs are 128 x 85 pictures (grey, label and icon in them). After the stock
 * has drawn one, its greys become a dark rounded card with a border; white stays, the greys between follow.
 *
 * Preset list: a header bar, the setlists in a narrow rail and the eight presets as cards read across in rows of two,
 * number over name (lp_window keeps the first shown even). The stock places those widgets once: lp_pl, in the list's show / hide handler pointer, sets them again as
 * the list shows, and moves the knob panel's title (setlist and current preset) into the header while it is shown
 * (PL_ON). The folder icons and the setlist arrow are drawn as hidden. The selected preset's card (its name widget in
 * the bold style) is purple, the selected setlist gets a pill. lp_presets stands in the list's layer node for its
 * paint, runs it, then colours what is still black or an old card colour; the rectangle hook gives the stock's clears
 * inside a card the card's colour, so text drawn later sits on it.
 *
 * Global Settings: a dark title bar with the mark, the title and the version smaller; six wide cards, each category's
 * picture in a dark box at the left and its name beside it, the chosen one (its name widget white) purple; "Page n of m"
 * (from the knob panel's page marker) beside the knobs' title. lp_gs places the widgets as the view shows and puts them
 * back (where the stock's grid has them) as it hides; lp_settings stands in the view's layer node for its paint. With
 * the build's Unbound category (settings.py: a 4 x 2 grid, seven categories) the cards are four a row, narrower, each
 * picture over its name; the seventh's picture and name are the settings module's, which places them from its
 * neighbours'. The joystick moves on the stock's grid either way.
 *
 * With the joystick left of the models the stock takes them away: the grid then shows the category's first eight from
 * the model table, and the bar its types. In both, and with the joystick on the types, only what the DSP has no room for
 * is grey.
 *
 * What the stock writes grey (no room on the DSP) is grey in the grid, its picture faded in both layouts.
 *
 * The joystick on the model grid and the preset list goes to the neighbour on screen (lp_keys, lp_pkeys, in those views'
 * key routine pointers, taken over with a frame shown while the list is up).
 *
 * Model list: its knobs are dials too (lp_ml, in that view's show / hide handler pointer, ML_ON), under the top line
 * moved up to the list's end; the panel's title is left out there.
 *
 * Model list: the chosen category (its name widget in the bold style) gets a pill in its colour, the chosen type a plain
 * pill, every model a card, the chosen one in the category's colour (lp_models, in that view's layer node). The knob
 * panel's title, moved back to its stock place as the list opens, clears from its old place down over the lowest rows
 * after they are drawn: the rectangle hook starts that clear under them. A model's picture (the block picture, found by
 * the row's name in the stock's model table) is at the left of its card, its name moved right of it. With the Grid setting on the
 * list is a grid instead: a title bar with the types, the categories in a rail, eight cards with each picture at twice its
 * size over the name (the stock's own name texts are moved under the cards and painted over).
 *
 * Global Settings also gets the lifted panel with purple dials (lp_gs in its layer node's show / hide handler pointer,
 * GS_ON). Bypass and Controller Assign (the home view with their title shown) get the same purple dials.
 *
 * Command Center, Global EQ, Rename and the two Assign screens get Global Settings' title bar, their titles placed and
 * sized like its (once, while a title is as the stock builds it); the Command Center a card behind each picture.
 *
 * Global EQ: a curve estimated from its values in the place of the rack picture.
 *
 * Tuner: its bars become rounded segments (greys bluish; lit colours stay) and the note sits on a card.
 *
 * On the home screen the selected block's picture (the installed build's block pictures, as on its tile) is drawn over
 * the title's category icon. A NAM block's title (the title row's, title_row.py: TR_STATE) gets the title row's
 * picture instead: its capture's, as on its tile. A block, or a capture, without a picture keeps the icon.
 *
 * Dials: lp_present runs before the stock frame present and draws a dial for each shown slider (its value and bright
 * colour), only on the home screen. A frame holding a dial whose slider is gone has
 * its leftover pixels wiped black.
 *
 * Two parts: this one in spare local SRAM, and the functions marked FAR in SDRAM (look_panel.py), which runs code about
 * seven times slower and holds what runs only on menu screens and screen changes. Calls between the two go through the
 * linker's long branches.
 *
 * Linked at VA: +0 .. +16 the five hooks' branches, +20 the present's, +24 the old present (set at install), +28 bits:
 * which dials each frame buffer holds, +32 / +36 the last and longest drawing time (10 us a tick), +40 the handler's
 * branch, +44 the old handler (set at install), +48 LIFTED: 1 while the home view is shown, +52 the rectangle's, +56 the picture's, +60 the preset list paint's, +64 the old one (set at install), +68 / +72 the same for Global Settings, +76 / +80 for the model
 * list, +84 / +88 for Global Settings' show / hide handler, +92 GS_ON: 1 while it is shown, +96 / +100 the preset
 * list's show / hide handler and the old one, +104 PL_ON: 1 while it is shown. */
#include "look_dial.h"
#if defined(NAM_VIOLET) && !(defined(NAM_RAIL) && defined(FULL_NOTE))
#error "NAM_VIOLET goes with NAM_RAIL and FULL_NOTE (the nam_note_violet variant)"
#endif

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#ifdef BROWSE
#include "browse.h"                     /* browsing settings (BROWSE=1): their marks, at BR_MARKS */
#define BR_ROWS __attribute__((section(".far"), noinline))
#include "browse_rows.h"
#define MARKS ((const volatile struct br_marks *)BR_MARKS)
#endif

#define FAR __attribute__((section(".far"), noinline))     /* in slow memory: menu screens and screen changes only */
#define NEAR __attribute__((noinline))  /* a pixel loop FAR code calls: kept in the fast memory */
#define SLOW __attribute__((section(".far.data")))      /* in SDRAM: the fast memory is full */
#define R8(a) (*(volatile u8 *)(a))
#define R32(a) (*(volatile u32 *)(a))
#define PACK_AT (0x284e80acu + 0x28u * 58u + 0xcu)  /* pack word 58's value (settings.py): the two switches' bits */

/* a switch's value: its one-bit field of pack word 58 at `lsb`, stored as value XOR its default 1; a word without the
 * pack magic (bits 31..27 = 0b01010) reads as the default. A plain load: no lock, safe from any code */
static inline __attribute__((always_inline)) u32 setting(u32 lsb)
{
    u32 w = R32(PACK_AT);
    return (w >> 27) == 0xau ? ((w >> lsb) & 1u) ^ 1u : 1u;
}

/* Block Pictures (pictures_settings.py): pack word 62's value, and the setting, its bit 11, at Off */
#define PICTURES_AT 0x284e8a68u
static inline __attribute__((always_inline)) u32 pictures_off(void)
{
    u32 w = R32(PICTURES_AT);
    return (w & 0xf8000800u) == 0x50000800u;
}

#define HOME_VIEW 0x2818c21cu
#define HOME_SIZE 0x16c0u               /* the title widgets start here */
#define ARROW (HOME_VIEW + 0x1908u)     /* path 2's input hook arrow: a picture 48 above its row */
/* the title row (title_row.py, every build): its state word (bit 0 a NAM block's title, bits 16..31 the picture id icon A
 * then held), its picture lookup (the capture's picture, as the chain tile's; side 36 then; 0 none), its drawing after
 * the stock picture paint (a NAM block's title icon and chain tile in NAM's colour) and its card pictures (a NAM type's
 * drawing, 36 x 36, for the model list), which go at TR_CARDS (free SDRAM after the title row, 5 x 2592 B, then the Pedal's
 * again for the list view) */
#define TR_STATE 0x28030000u
#define TR_PICTURE ((u32 (*)(int *))(0x28030004u + 1))
#define TR_AFTER ((void (*)(u32, u32))(0x28030008u + 1))
#define TR_CARD ((void (*)(u32, u32))(0x2803000cu + 1))
#define TR_CARDS 0x28031000u
#define PEDAL_CARD (TR_CARDS + 2592 * 4)
#define PEDAL_ROW (TR_CARDS + 2592 * 5)     /* the Pedal's, its 36 rows in the 32 a list row shows */
#define SCREEN0 0x281737d8u             /* bit 0: the home screen is the active one */
#define STATE60 0x281852b4u             /* 1 in the Action menu / move mode */
#define PANEL_LO 0x281b8900u
#define PANEL_HI 0x281b97c0u
#define TITLE_PICTURES 0x281b899cu      /* four image widgets, 0x24 apart */
#define TITLE_TEXTS 0x281b8accu         /* three text widgets, 0x30 apart */
#define VALUES 0x281b8ff0u              /* six text widgets, 0x30 apart */
#define SLIDERS 0x281b9200u             /* six slider widgets, 0x5c apart: +4 y, +0x1c colour, +0x30 value, +0x3d shown */
#define FB0 0x285a3f50u
#define FB_SIZE 0xbb800u
#define TICK ((u32 (*)(void))0x28156c79)

#define DRAWN R32(VA + 28)
#define LAST_TICKS R32(VA + 32)
#define MAX_TICKS R32(VA + 36)
#define LIFTED R32(VA + 48)
#define GS_ON R32(VA + 92)
#define PL_ON R32(VA + 104)
#define ML_ON R32(VA + 124)             /* 1 while the model list is shown: its knobs are dials, under a line at ML_TOP */
#define ML_TOP 336
#define GRID_ID 0xcf                    /* the vid of "Model List / View" (settings.py: look_a.model_list_view),
                                         * Grid (1, the default) or List (0) */
#define GRID_LSB 4                      /* its bit in pack word 58 (settings.py REGISTRY) */
#define GRID (setting(GRID_LSB) != 0)    /* the model list as a grid of pictures */
#define PL_TITLE_LIFT 354               /* the title row from y 359 into the preset list's header */
#define SETTINGS_NODE 0x281753b8u       /* Global Settings' layer node: +0 bit 0 shown */
#define C5(r, g, b) ((r) << 10 | (g) << 5 | (b))
#define GS_VIEW 0x2818884cu             /* Global Settings' widgets, to the model list's view */
#define GS_SIZE 0x66cu

#define LIFT 24
#define TOP_LIFT 50                     /* the panel's top line (stock y 350) and the gain meter beside the title */
#define TOP_BELOW 380
#define TITLE_LIFT 56
#define TITLE_STOCK 359
#define TOP_RECTS 0x281b8914u           /* the panel's top line and its page marker, two rect widgets 0x1c apart */
#define TOP_STOCK 350
#define VALUE_Y 411                     /* menus use the same widgets with two-line names from 434: end above them */
#define SLIDER_Y 369                    /* the stock slider clears 40 rows from here: all above the values */
#define DIAL_Y 345
#define DIAL_ROWS 65                    /* a dial's lit rows (it is open at the bottom): the value starts right under */
#define DIAL_X(i) (64 + 134 * (i) - DIAL / 2)           /* even: rows are stored a word at a time */
#define STRIP 26                        /* the track is 119 wide: this much shows each side */
#define TRACK_FIRST (-3)                /* the rows, from SLIDER_Y, the stock slider paints or clears: the track (0..3), */
#define TRACK_LAST 7                    /* two black rows each side of it and the controller marks */

__attribute__((naked, section(".text.entry"))) void entry(void)
{
    __asm__("b.w hook_text\n b.w hook_image\n b.w hook_rect\n b.w hook_size\n b.w hook_slider\n b.w lp_present\n"
            " .word 0\n .word 0\n .word 0\n .word 0\n b.w lp_handler\n .word 0\n .word 1\n b.w hook_fill\n b.w lp_picture\n b.w lp_presets\n .word 0\n b.w lp_settings\n .word 0\n b.w lp_models\n .word 0\n b.w lp_gs\n .word 0\n .word 0\n"
            " b.w lp_pl\n .word 0\n .word 0\n b.w lp_text\n .word 0\n b.w lp_ml\n .word 0\n .word 0\n b.w lp_keys\n .word 0\n b.w lp_pkeys\n .word 0\n"
            " b.w lp_home\n .word 0\n .word 0\n b.w lp_post\n .word 0\n b.w lp_hkeys\n .word 0\n b.w lp_window\n b.w lp_ekeys\n .word kb_row\n");
}

/* the home view's rows 90, 162, 234, 306 (72 apart) -> 88, 149, 211, 272. The first stays at 88 or lower: the header
 * module draws a block's tile only from row 64 */
static int row(int y) { return 88 + ((y - 90) * 23 + (y >= 90 ? 13 : -13)) / 27; }
static int unrow(int y) { return 90 + ((y - 88) * 27 + (y >= 88 ? 11 : -11)) / 23; }
static int in_home(u32 w) { return w - HOME_VIEW < HOME_SIZE; }

enum { TEXT, SLIDER, IMAGE, RECT };            /* a panel widget's kind: its setter, where it keeps x and its surface */
static const u32 SETTER[4] = { 0x2808e009, 0x2808db29, 0x2808e679, 0x2808eab5 };
static const u8 X_AT[4] = { 8, 0, 0xc, 4 }, SURFACE_AT[4] = { 0x2c, 0x58, 0x20, 0x18 };

#define KNOWN 64
/* a panel widget a word: bits 0..15 its offset from PANEL_LO, 16..29 its stock y, 30..31 its kind; 0 none */
static u32 known[KNOWN] __attribute__((section(".data"))) = { 0 };

/* keep (or, kind < 0, drop) panel widget w's stock y */
static void note(u32 w, int y, int kind)
{
    u32 at = w - PANEL_LO;
    int free = -1;
    for (int k = 0; k < KNOWN; k++) {
        if (known[k] && (known[k] & 0xffff) == at) {
            free = k;
            break;
        }
        if (!known[k] && free < 0)
            free = k;
    }
    if (free < 0)
        return;
    if (kind >= 0)
        known[free] = at | (u32)y << 16 | (u32)kind << 30;
    else if (known[free])
        known[free] = 0;
}

__attribute__((used)) static int move_y(u32 w, int y, int kind)
{
    if (w == ARROW)
        return row(y + 48) - 48;
    if (in_home(w))             /* (0x10a4: path 2's four upright lines, 306 only until a split: over the panel's line here) */
        return y >= 62 && y < 340 ? row(kind == RECT && y == 306 && w - HOME_VIEW - 0x10a4 < 4 * 0x44 ? 270 : y) : y;
    if (w - PANEL_LO >= PANEL_HI - PANEL_LO)
        return y;
    int title = w - TITLE_PICTURES < 4 * 0x24 || w - TITLE_TEXTS < 3 * 0x30;
    if (title && y == TITLE_STOCK - TITLE_LIFT) /* the stock copied a lifted title row's y */
        y = TITLE_STOCK;
    if (title && y >= 0 && y < 100)             /* or a header title row's */
        y += PL_TITLE_LIFT;
    if (kind == RECT && w - TOP_RECTS < 2 * 0x1c && (y == TOP_STOCK - TOP_LIFT || y == ML_TOP))  /* likewise the */
        y = TOP_STOCK;                                                                           /* top line's */
    if (y < 340 || y > 440) {
        note(w, 0, -1);
        return y;
    }
    note(w, y, kind);
    if (ML_ON) {                /* the model list: the knobs lifted for their dials, the top line over them */
        if (kind == SLIDER && w - SLIDERS < 6 * 0x5c && y == 425)
            return SLIDER_Y;
        if (w - VALUES < 6 * 0x30 && y == 398)
            return VALUE_Y;
        return kind == RECT && w - TOP_RECTS < 2 * 0x1c && y == TOP_STOCK ? ML_TOP : y;
    }
    if (title && PL_ON)
        return y - PL_TITLE_LIFT;
    if (!LIFTED)
        return y;
    if (kind == SLIDER && w - SLIDERS < 6 * 0x5c && y == 425)
        return SLIDER_Y;
    if (w - VALUES < 6 * 0x30 && y == 398)
        return VALUE_Y;
    if (title)
        return y - TITLE_LIFT;
    return y - (y < TOP_BELOW ? TOP_LIFT : LIFT);
}

/* a line's height on the closer rows; thin (horizontal) lines keep theirs. w: the rect widget (+8 its moved y) */
__attribute__((used)) static int move_h(u32 w, int h)
{
    if (!in_home(w) || h <= 6)
        return h;
    int top = (int)R32(w + 8);
    if (top < 60 || top >= 340)
        return h;
    return row(unrow(top) + h) - top;
}

/* r0 widget, r1 x, r2 y: change r2, then the setter's own first instructions and on past our 8 bytes */
#define HOOK(name, kind, sub, add, back)                                                                            \
    __attribute__((naked, used)) void name(void)                                                                      \
    {                                                                                                                 \
        __asm__("push {r0, r1, r3, lr}\n mov r1, r2\n movs r2, #" #kind "\n bl move_y\n mov r2, r0\n"               \
                " pop.w {r0, r1, r3, lr}\n push {r4, r5, lr}\n mov r4, r0\n sub sp, #" #sub "\n " add "\n"            \
                " ldr.w pc, 1f\n .p2align 2\n 1: .word " #back "\n");                                                 \
    }

HOOK(hook_text, 0, 0x1c, "add r5, sp, #0x10", 0x2808e011)
HOOK(hook_image, 2, 0x1c, "add r5, sp, #0x10", 0x2808e681)
HOOK(hook_rect, 3, 0x1c, "add r5, sp, #0x10", 0x2808eabd)
HOOK(hook_slider, 1, 0xc, "mov r5, sp", 0x2808db31)

__attribute__((naked, used)) void hook_size(void)   /* r1 width, r2 height */
{
    __asm__("push {r0, r1, r3, lr}\n mov r1, r2\n bl move_h\n mov r2, r0\n pop.w {r0, r1, r3, lr}\n"
            " push {r4, r5, lr}\n mov r4, r0\n sub sp, #0x1c\n add r5, sp, #0x10\n ldr.w pc, 1f\n .p2align 2\n"
            " 1: .word 0x2808eb2d\n");
}

/* a widget set through its stock setter (the hooks may move it on). Its surface keeps the area it repaints (twice: w, h,
 * x, y), which the setter grows over the old place and the new, and the next paint would wipe all of it: set it to the
 * area it had, moved as far as the widget */
FAR static void set(u32 w, int kind, u32 x, int y)
{
    u32 s = R32(w + SURFACE_AT[kind]), at = w + X_AT[kind], area[4];
    if (s && !(w < s && s <= w + 0x400))        /* not such a widget: a setter would write to a wild address */
        return;
    for (int i = 0; i < 4; i++)
        area[i] = s ? R32(s + 16 + 4 * i) : 0;
    u32 ox = R32(at), oy = R32(at + 4);
    ((void (*)(u32, u32, int))SETTER[kind])(w, x, y);
    area[2] += R32(at) - ox;
    area[3] += R32(at + 4) - oy;
    if (s && area[0] <= 800 && area[1] <= 480 && area[2] < 800 && area[3] < 480)
        for (int i = 0; i < 4; i++)
            R32(s + 4 * i) = R32(s + 16 + 4 * i) = area[i];
}

/* every panel widget set again from its stock y, so the hooks place it for LIFTED and PL_ON now */
FAR static void replace(void)
{
    ((void (*)(void))0x2808ee39)();             /* the UI's lock for the whole move (recursive: the setters take it too): */
    for (int k = 0; k < KNOWN; k++) {           /* no paint comes between a setter and its area being set right */
        u32 e = known[k], w = PANEL_LO + (e & 0xffff), kind = e >> 30;
        if (e)
            set(w, (int)kind, R32(w + X_AT[kind]), (int)(e >> 16 & 0x3fff));
    }
    ((void (*)(void))0x2808ee45)();
}

/* in place of the home view's handler (event 0: being shown or hidden), which it calls. The panel goes back to stock
 * before a hide, so that its old places are cleared before the next screen paints (not over the model list), and is
 * lifted after a show */
FAR __attribute__((used)) static u32 lp_handler(u32 event, u32 shown, u32 view)
{
    if (!event && !shown && LIFTED && !GS_ON) {
        LIFTED = 0;
        replace();
    }
    u32 result = ((u32 (*)(u32, u32, u32))R32(VA + 44))(event, shown, view);
    u32 on = R32(HOME_VIEW) == 1 || GS_ON;
    if (!event && on != LIFTED) {
        LIFTED = on;
        replace();
    }
    return result;
}

#define GS_TITLE 0x281888f0u            /* its title and version texts: +0x14 height, +0x18 font style */
#define GS_VERSION 0x28188870u
#define GS_LABELS 0x28188b10u           /* the six category names, 0x30 apart, and their pictures, 0x24 apart */
#define GS_PICTURES 0x28188948u
#define GS_PLACES 0x28083618u           /* the stock's grid places by category: u32[6] x, picture y (+0x18), name y
                                         * (+0x30) */
#define GS_MAP 0x280c4450u              /* the stock's grid: a category per cell; its 7th byte (padding, 0) is 6 when
                                         * the settings module made it 4 x 2 with its Unbound category in that cell */
#define SEVEN (R8(GS_MAP + 6) == 6)
#define TABS (SEVEN ? 7 : 6)
#define TAB_X(i) (SEVEN ? 16 + 195 * ((i) % 4) : 16 + 260 * ((i) % 3))
#define TAB_Y(i) (68 + 116 * ((i) / (SEVEN ? 4 : 3)))
#define TAB_W (SEVEN ? 183 : 248)
#define TAB_H 104
#define BOX_X (SEVEN ? 57 : 12)         /* the picture's 68 x 56 box in a card: at the left, or over the name */
#define BOX_Y (SEVEN ? 10 : 24)
#define LABEL_X (SEVEN ? 91 : 166)      /* the name's top centre in a card */
#define LABEL_Y (SEVEN ? 74 : 40)

static void set_font(u32 w, u32 height, u32 style, int x, int y)
{
    R32(w + 0x14) = height;
    R32(w + 0x18) = style;
    set(w, TEXT, (u32)x, y);
}

/* the settings view's widgets as design A places them (ours 1), or back where the stock has them */
FAR static void place_gs(int ours)
{
    ((void (*)(void))0x2808ee39)();
    for (int i = 0; i < 6; i++) {
        u32 x = R32(GS_PLACES + 4 * i);
        int y = (int)R32(GS_PLACES + 0x18 + 4 * i), name_y = (int)R32(GS_PLACES + 0x30 + 4 * i);
        set(GS_PICTURES + 0x24 * i, IMAGE, ours ? (u32)(TAB_X(i) + BOX_X + 34) : x, ours ? TAB_Y(i) + BOX_Y + 28 : y);
        set(GS_LABELS + 0x30 * i, TEXT, ours ? (u32)(TAB_X(i) + LABEL_X) : x, ours ? TAB_Y(i) + LABEL_Y : name_y);
    }
    set_font(GS_TITLE, ours ? 30 : 50, ours ? 1 : 4, ours ? 44 : 4, ours ? 12 : 4);
    set_font(GS_VERSION, ours ? 23 : 30, ours ? 0 : 3, ours ? 788 : 780, ours ? 16 : 20);
    ((void (*)(void))0x2808ee45)();
}

/* in place of Global Settings' show / hide handler, which it calls: its widgets placed, the panel lifted there too */
FAR __attribute__((used)) static u32 lp_gs(u32 event, u32 shown, u32 view)
{
    if (!event && shown)
        place_gs(1);
    u32 result = ((u32 (*)(u32, u32, u32))R32(VA + 88))(event, shown, view);
    if (!event && !shown)
        place_gs(0);
    if (!event) {
        GS_ON = shown != 0;
        u32 on = GS_ON || R32(HOME_VIEW) == 1;
        if (on != LIFTED) {
            LIFTED = on;
            replace();
        }
    }
    return result;
}

#ifdef NAM_RAIL
FAR static void nam_open(void);
FAR static void nam_closed(void);
#endif

/* in place of the model list's show / hide handler, which it calls: the panel's knobs lifted while it is shown; on a
 * NAM block the list opened on the block's own capture (nam_open) */
FAR __attribute__((used)) static u32 lp_ml(u32 event, u32 shown, u32 view)
{
    if (!event && !shown && ML_ON) {
        ML_ON = 0;
        replace();
    }
#ifdef NAM_RAIL
    if (!event && !shown)
        nam_closed();                   /* the folder's words the whole list's again */
#endif
    u32 result = ((u32 (*)(u32, u32, u32))R32(VA + 120))(event, shown, view);
    if (!event && shown) {
        ML_ON = 1;
        replace();
#ifdef NAM_RAIL
        nam_open();
#endif
    }
    return result;
}

/* The joystick. The stock's lists get {class, key, 0, 0, value 1: pressed} in a key routine the view keeps; ours stands in
 * its place and sends the stock the keys it knows, with the choice moved first where one step is not enough. Keys 8 up,
 * 9 down, 10 left, 11 right; turning the joystick is another routine, one step at a time, left as it is. */
enum { UP = 8, DOWN, LEFT, RIGHT };
#define JOY_PRESS 19                    /* the joystick's press */
#define HOME_KEYS_SLOT 0x2818c248u      /* the home view's key routine */
#define HOME_KEYS_STOCK 0x280d5215u
#define SPLITS 3                        /* the model list's columns for the pickers of a split, an input and an output */
#define INPUTS 4
#define OUTPUTS 5
#define KEYS_SLOT 0x28188edcu           /* the model list view's key routine: set once the list has shown */
#define KEYS_STOCK 0x280cb231u
#define KEYS_VIEW 0x28188eb8u           /* that view: +0x43 the column the joystick is in */
#define PKEYS_SLOT 0x2818adacu          /* the preset list view's likewise */
#define PKEYS_STOCK 0x280d0f8du
static int chosen(int side, int i);

#define SEL_BLOCK ((u32 (*)(u32 *))0x281043e9)

#define MODEL_COUNT ((int (*)(int, int))0x2814781d)    /* models in a category's type */
#define FAVORITE_COUNT (((int (*)(u32))0x280b20f1)(((u32 (*)(void))0x280b2dd9)()))

FAR static void send(u32 old, u32 event, u32 view, int key, int times)
{
    volatile u32 copy[2];
    copy[0] = R32(event);
    copy[1] = R32(event + 4);
    ((volatile u8 *)copy)[1] = (u8)key;
    while (times--)
        ((void (*)(u32, u32))old)((u32)copy, view);
}

/* one stock step from `from`, with `top` the first model shown: if the stock finds nothing it can offer that way it
 * moves nothing, and the choice and the view are put back as they were */
FAR static void move(u32 old, u32 event, u32 view, int key, u32 at, int from, int top)
{
    u32 chosen = R32(at);
    int shown = R8(view + 0x49);
    R32(at) = (u32)from;
    R8(view + 0x49) = (u8)top;
    send(old, event, view, key, 1);
    if (R32(at) == (u32)from) {
        R32(at) = chosen;
        R8(view + 0x49) = (u8)shown;
    }
}

/* The model list as a grid, two lines of four in reading order. view +0x43: the column the stock has focused (0
 * categories, 1 types, 2 models, 6 favorites), +0x49 the first model shown, +0x54 the chosen one (a word a DSP; the
 * favorites' is the first), +0x4f / +0x51 the category and type (a byte a DSP). The categories stay a column (right: into
 * the models). The types lie in the bar: left and right choose, down goes to the models. In the models the four keys go
 * to the neighbouring card; left of the first column are the categories, over the first line of the list the types.
 * The favorites move the same way, with no types over them */
static u32 slid __attribute__((section(".data"))) = 0;    /* the strips' row changed with no stock page to turn */
#ifdef NAM_RAIL
FAR static int nam_keys(u32 view, int key, int col, int cat, int type, int turn);
FAR static int nam_page(int top, int chosen);
#endif

FAR __attribute__((used)) static void lp_keys(u32 event, u32 view)
{
    u32 old = KEYS_STOCK;
    int key = R8(event + 1), col = R8(view + 0x43);
    if (slid) {
        slid = 0;
        ((void (*)(int, int))0x2808a061)(1, 0);
        return;
    }
    if ((key == 6 || key == 7) && R32(event + 4) == 2 && col >= SPLITS && col <= OUTPUTS) {
        send(old, event, view, key, 1);         /* the panel's page keys: a paint can run between its widgets' change */
        ((void (*)(int, int))0x2808a061)(1, 0); /* and the page's, leaving the old row's layout: ask for one after */
        return;
    }
#ifdef NAM_RAIL
    /* (the joystick's press too: on the NAM row and in NAM's bar it is nam_keys', anywhere else the stock's) */
    if (!GRID || R32(event + 4) != 1 || key < UP || (key > RIGHT && key != JOY_PRESS) || (col > 2 && col != 6)) {
#else
    if (!GRID || R32(event + 4) != 1 || key < UP || key > RIGHT || (col > 2 && col != 6)) {
#endif
        send(old, event, view, key, 1);
        return;
    }
    u32 which = 0;
    SEL_BLOCK(&which);
    int dsp = which & 0xff, cat = R8(view + 0x4f + dsp), type = R8(view + 0x51 + dsp);
#ifdef NAM_RAIL
    if (nam_keys(view, key, col, cat, type, 0))
        return;
    if (key == JOY_PRESS) {
        send(old, event, view, key, 1);
        return;
    }
#endif
    if (col == 0) {                                     /* right goes past the types, which are not beside it here */
        send(old, event, view, key, key == RIGHT && cat > 1 ? 2 : 1);
    } else if (col == 1) {
        if (key == DOWN) {
            send(old, event, view, RIGHT, 1);
        } else if (key == LEFT) {
            send(old, event, view, type ? UP : LEFT, 1);
            if (type && R8(view + 0x51 + dsp) == type)  /* none offered before this type: to the categories */
                send(old, event, view, LEFT, 1);
        } else if (key == RIGHT) {
            send(old, event, view, DOWN, 1);
        }
    } else {
        u32 at = view + 0x54 + (col == 2 ? 4 * dsp : 0);
        int chosen = (int)R32(at), top = R8(view + 0x49), place = chosen - top, out = col == 2 ? 2 : 1;
        if (key == LEFT) {
            if (place & 3) {
                send(old, event, view, UP, 1);
                if ((int)R32(at) == chosen)             /* nothing offered before it: out to the categories */
                    send(old, event, view, LEFT, out);
            } else {
                send(old, event, view, LEFT, out);
            }
        } else if (key == RIGHT) {
            if ((place & 3) != 3)
                send(old, event, view, DOWN, 1);
        } else if (key == UP) {
            if (chosen < 4) {
                if (col == 2)                           /* the favorites have no types over them */
                    send(old, event, view, LEFT, 1);
                return;
            }
            move(old, event, view, UP, at, chosen - 3, place < 4 ? (top >= 4 ? top - 4 : 0) : top);
            if ((int)R32(at) == chosen && col == 2)     /* nothing offered above: the types */
                send(old, event, view, LEFT, 1);
        } else {
            int last = (col == 2 ? MODEL_COUNT(cat, type) : FAVORITE_COUNT) - 1;
            int to = chosen + 4 > last ? last : chosen + 4;
            if (to <= chosen || (to - top) >> 2 <= place >> 2)
                return;                                 /* no line below */
#ifdef NAM_RAIL
            if (col == 2 && cat == 12 && type == 2) {   /* NAM: never past the stock's own last page */
                move(old, event, view, DOWN, at, to - 1, nam_page(place >= 4 ? top + 4 : top, to));
                return;
            }
#endif
            move(old, event, view, DOWN, at, to - 1, place >= 4 ? top + 4 : top);
        }
    }
}

/* The preset list reads in rows of two (1 2 / 3 4 / ...): up and down go a row, two presets; left and right go
 * across, one; left of the first column the stock goes to the setlists. view +0x6c: 0 setlists, 1 presets; +0x59 the
 * chosen preset, 0..127. The stock's own key then moves the last step */
FAR __attribute__((used)) static void lp_pkeys(u32 event, u32 view)
{
    u32 old = PKEYS_STOCK;
    int key = R8(event + 1), preset = R8(view + 0x59);
    if (R32(event + 4) == 1 && R8(view + 0x6c) == 1) {
        if (key == UP || key == DOWN) {
            int to = preset + (key == DOWN ? 2 : -2);
            if (to >= 0 && to <= 127) {                     /* none above or below: nothing */
                R8(view + 0x59) = (u8)((preset + to) / 2);
                send(old, event, view, key, 1);
            }
            return;
        }
        if (key == RIGHT && !(preset & 1) && preset < 127) {
            send(old, event, view, DOWN, 1);
            return;
        }
        if (key == LEFT && (preset & 1)) {
            send(old, event, view, UP, 1);
            return;
        }
    }
    send(old, event, view, key, 1);
}

/* before the stock sets the first preset shown (view +0x5c) and fills the eight from it: kept even, so a preset keeps
 * its column however the list is moved (knobs too), the chosen one among the eight, so the stock leaves it */
FAR __attribute__((used)) static void window_top(u32 view)
{
    int preset = R8(view + 0x59), top = (int)R32(view + 0x5c) & ~1;
    if (preset > 127)
        return;
    if (preset < top)
        top = preset & ~1;
    if (preset > top + 7)
        top = (preset - 6) & ~1;
    R32(view + 0x5c) = (u32)(top < 0 ? 0 : top > 120 ? 120 : top);
}

/* in front of that stock routine: window_top, then its first two instructions and on into it */
__attribute__((naked, used)) void lp_window(void)
{
    __asm__("push {r0, lr}\n bl window_top\n pop.w {r0, lr}\n push.w {r4, r5, r6, r7, r8, sb, sl, lr}\n"
            " add.w r6, r0, #0x12e0\n ldr.w pc, 1f\n .p2align 2\n 1: .word 0x280d0c81\n");
}

#define MODELS_NODE 0x28175358u         /* the model list's layer node */
#define PRESETS_NODE 0x28175370u        /* the preset list's layer node: +0 bit 0 shown */
#define KB_ID 0xd0                      /* the vid of "Name Entry / Keyboard" (look_a.name_entry), default 1: 1 the keyboard,
                                         * 0 the stock's wheel */
#define KB_LSB 5
#define KB_ON (setting(KB_LSB) != 0)
#define EDIT_NODE 0x28175328u           /* the name editor's layer node (Rename and Save): +0 bit 0 shown */
#define EDIT_VIEW 0x2818a380u           /* its view: +1 the cursor, +0x3c the name's longest, +0x48 the name, */
#define EDIT_KEYS_SLOT (EDIT_VIEW + 0x28)       /* and its key routine, set as it opens */
#define EDIT_KEYS_STOCK 0x280cf791u

#ifdef NAM_RAIL
#define TURN_SLOT 0x28188ec0u           /* the model list view's routine for the joystick's turn (event 7, the steps) */
#define TURN_STOCK 0x280cb749u
FAR static void lp_turn(u32 event, u32 view);
#endif

/* a list shown: its keys come to ours, if the stock's routine is there */
FAR static void take_keys(void)
{
    if ((R32(MODELS_NODE) & 1) && R32(KEYS_SLOT) == KEYS_STOCK)
        R32(KEYS_SLOT) = (VA + 128) | 1;
#ifdef NAM_RAIL
    if ((R32(MODELS_NODE) & 1) && R32(TURN_SLOT) == TURN_STOCK)
        R32(TURN_SLOT) = (u32)lp_turn;
#endif
    if (R32(HOME_VIEW) == 1 && R32(HOME_KEYS_SLOT) == HOME_KEYS_STOCK)
        R32(HOME_KEYS_SLOT) = (VA + 164) | 1;
    if ((R32(PRESETS_NODE) & 1) && R32(PKEYS_SLOT) == PKEYS_STOCK)
        R32(PKEYS_SLOT) = (VA + 136) | 1;
    if ((R32(EDIT_NODE) & 1) && R32(EDIT_KEYS_SLOT) == EDIT_KEYS_STOCK)
        R32(EDIT_KEYS_SLOT) = (VA + 176) | 1;
}

#define ACCENT 0xb072e0u                /* Unbound's purple */
#define SEPARATOR 0x262932u
#ifdef NAM_VIOLET
/* NAM_VIOLET (the owner's choice): everything of a NAM block in violet, apart from Amp's red and the stock purple of
 * Pitch, Filter and Wah; the dim one in the stock's proportion (its dims are 0.4 of the colour). The violet part of this
 * file is under the name violet_ (after lp_picture) */
#define VIOLET 0x7f66ffu
#define VIOLET_DIM 0x332966u
FAR static void violet_picture(u32 canvas, u32 w);
FAR static void violet_panel(void);
FAR static void violet_tiles(u16 *fb, u32 view);
#endif

__attribute__((used)) static u32 recolour(u32 w, u32 h, u32 colour)
{
    int line = w <= 2 || h <= 2;
    switch (colour) {
    case 0xb1b1b1: return line ? SEPARATOR : ACCENT;    /* else a slider's thumb */
    case 0x979797: return line ? SEPARATOR : colour;
    case 0x6b6b6b: return line && w == 800 ? SEPARATOR : 0x6a4690;      /* else a slider's filled part */
    case 0x4d4d4d: return 0x2b2e37;                     /* a slider's track */
    case 0x808080: return 0x4a4e59;                     /* the signal paths */
    case 0xffffff: return line && w >= 100 ? ACCENT : colour;           /* the page marker */
    }
    return colour;
}

#define SET_ROWS 0x2818b6f0u            /* the eight setlist name widgets, 0x30 apart: +0x18 style, 1 bold */
#define PRESET_ROWS 0x2818bdb8u         /* the eight preset name widgets, likewise */
#define BOLD 1
#define C888(c) ((u32)(((c) >> 10 & 31) << 19 | ((c) >> 5 & 31) << 11 | ((c) & 31) << 3))
#define CARD C5(2, 3, 4)                /* HX Edit Unbound's cards */
#define CHOSEN C5(5, 3, 7)              /* the selected preset's */
#define CHOSEN_EDGE C5(22, 14, 28)      /* its purple border */
#define RAIL C5(5, 5, 7)                /* the selected setlist's pill */
#define SECOND C5(13, 22, 31)           /* the B path's and the split drawings' blue */
#define DARK C5(1, 1, 2)
#define PALE C5(29, 29, 30)
#define MUTED C5(12, 12, 14)

#define PL_BAR 40                       /* the header's rows */
#define SET_NUMBERS 0x2818b0acu         /* the setlists' numbers, 0x30 apart like their names */
#define PRESET_NUMBERS 0x2818ba20u
#define PL_ICONS 0x2818adf4u            /* the eight folder pictures, 0x24 apart */
#define PL_ARROW 0x2818b39cu            /* the selected setlist's arrow, then the scroll arrows up and down */
#define PL_UP 0x2818b3e4u
#define PL_DOWN 0x2818b408u
#define PL_LINE 0x2818c0e0u             /* the upright line between setlists and presets, a rect widget */

/* row i of side 0 (setlists) or 1 (presets, four rows of two, read across): its card's box */
static void box_of(int side, int i, int *x, int *y, int *w, int *h)
{
    *x = side ? 236 + 282 * (i & 1) : 4;
    *y = side ? 54 + 70 * (i >> 1) : 52 + 36 * i;
    *w = side ? 278 : 224;
    *h = side ? 62 : 32;
}

/* the list's widgets into the rail and the cards (the stock places them as it builds the view) */
FAR static void place_presets(void)
{
    ((void (*)(void))0x2808ee39)();
    for (int i = 0; i < 8; i++) {
        int x, y, w, h;
        box_of(0, i, &x, &y, &w, &h);
        set(SET_NUMBERS + 0x30 * i, TEXT, 206, y + 1);
        set(SET_ROWS + 0x30 * i, TEXT, 16, y + 1);
        box_of(1, i, &x, &y, &w, &h);
        set(PRESET_NUMBERS + 0x30 * i, TEXT, (u32)x + 14, y + 3);
        set(PRESET_ROWS + 0x30 * i, TEXT, (u32)x + 14, y + 29);
    }
    set(PL_UP, IMAGE, 506, 41);
    set(PL_DOWN, IMAGE, 506, 330);
    set(PL_LINE, RECT, 232, PL_BAR);
    ((void (*)(u32, int, int))0x2808eb25)(PL_LINE, 1, 350 - PL_BAR);
    ((void (*)(void))0x2808ee45)();
}

static int chosen(int side, int i) { return R8((side ? PRESET_ROWS : SET_ROWS) + 0x30 * i + 0x18) == BOLD; }
#ifdef BROWSE
#define PL_VIEW 0x2818ad84u             /* the preset list: +0x59 the highlighted preset, +0x5c the first shown */

/* preset card i: its colour and its edge's. With a preset waiting the loaded one is the chosen card; the highlighted one
 * has a plain card's colour and the chosen one's edge, fainter, which list_card() draws in dashes */
FAR static u16 preset_card(int i, u16 *edge)
{
    int look = chosen(1, i);
    if (MARKS->magic == BR_MAGIC && MARKS->preset_faded) {
        int number = (int)R32(PL_VIEW + 0x5c) + i;
        look = number == MARKS->preset_row ? 1 : number == R8(PL_VIEW + 0x59) ? 2 : 0;
    }
    *edge = look == 2 ? br_faint(CARD, CHOSEN_EDGE) : look ? CHOSEN_EDGE : CARD;
    return look == 1 ? CHOSEN : CARD;
}

FAR static u16 ground(int side, int i)
{
    u16 edge;
    return side ? preset_card(i, &edge) : chosen(0, i) ? RAIL : 0;
}
#else
static u16 ground(int side, int i) { return side ? chosen(1, i) ? CHOSEN : CARD : chosen(0, i) ? RAIL : 0; }
#endif

#define LABELS 0x28188b10u              /* its six category names, 0x30 apart: +0x1c colour, white for the chosen */
#define PICTURES 0x28188948u            /* their pictures, 0x24 apart: +0xc centre x, +0x10 centre y, +0x14 w, +0x18 h */
#define TOPBAR C5(2, 2, 3)
#define BAR_ROWS 55

/* category i's card */
static void tab_box(int i, int *x, int *y)
{
    *x = TAB_X(i);
    *y = TAB_Y(i);
}

/* the seventh (Unbound: its name is the settings module's) is chosen when none of the six is */
FAR static u16 tab_ground(int i)
{
    if (i < 6)
        return R32(LABELS + 0x30 * i + 0x1c) == 0xffffff ? CHOSEN : CARD;
    for (int k = 0; k < 6; k++)
        if (R32(LABELS + 0x30 * k + 0x1c) == 0xffffff)
            return CARD;
    return CHOSEN;
}

#define CATEGORIES 0x281897ccu          /* its text widgets, eight rows 0x30 apart: +0x18 style (1 chosen), +0x1c colour, */
#define TYPES 0x28189c14u               /* +0x2a shown, +0x2c surface */
#define MODELS 0x28189ff4u

#define AMP_CAT 12                      /* the category and type NAM's models are listed under */
#define NAM_TYPE 2
FAR static int listed(int *type);
#ifdef NAM_VIOLET
#define NAM_TINT 8                      /* past the categories': a NAM model's row in the list view */
#define TINTS 9
#define NAM_TINTS [NAM_TINT] = C5(3, 3, 7)              /* VIOLET as colours() makes them */
#define NAM_EDGES [NAM_TINT] = C5(15, 12, 31) ^ 1
#else
#define TINTS 8
#define NAM_TINTS 0
#define NAM_EDGES 0
#endif
static u16 tint[TINTS] __attribute__((section(".data"))) = { NAM_TINTS };   /* each category's dim and full colour, as last read */
static u16 edge_of[TINTS] __attribute__((section(".data"))) = { NAM_EDGES };

static void colours(void)
{
    for (int i = 0; i < 8; i++) {
        u32 c = R32(CATEGORIES + 0x30 * i + 0x1c);
        int r = c >> 19 & 31, g = c >> 11 & 31, b = c >> 3 & 31;
        tint[i] = (u16)(C5(r / 6 + 1, g / 6 + 1, b / 6 + 2));
        edge_of[i] = (u16)(C5(r, g, b) ^ 1);    /* a step off the letters' colour, so cards never take letters for edge */
    }
}

static u16 blend(u16 under, u16 over, int a);

#ifdef BROWSE
#define MODEL_WAITS (MARKS->magic == BR_MAGIC && MARKS->model_faded)
#endif

static int category(void)
{
    for (int i = 0; i < 8; i++)
        if (R8(CATEGORIES + 0x30 * i + 0x18) == BOLD)
            return i;
    return 0;
}

/* row i of side (0 categories, 1 types, 2 models): its box. As a grid: the categories in a narrow rail under a title
 * bar, the types in the bar, the models in two lines of four cards, column after column. 0: it has none */
FAR static int cell(int side, int i, int *x, int *y, int *w, int *h)
{
    if (!GRID) {
        *x = side == 0 ? 4 : side == 1 ? 252 : 472;
        *y = 22 + 39 * i;
        *w = side == 0 ? 240 : side == 1 ? 208 : 324;
        *h = 36;
    } else if (side == 0) {
        *x = 2, *y = 55 + 33 * i, *w = 192, *h = 32;
    } else if (side == 1) {
        *x = 200 + 149 * i, *y = 11, *w = 145, *h = 32;
        return i < 4;
    } else {
        *x = 198 + 150 * (i & 3), *y = 58 + 138 * (i >> 2), *w = 146, *h = 134;
    }
    return 1;
}

#ifdef BROWSE
/* row i of column side: 0 as the others, 1 the chosen card, 2 highlighted while another is loaded */
FAR static int model_look(int side, int i)
{
    int column = R8(KEYS_VIEW + 0x43);
    u32 list = KEYS_VIEW + (side ? 0x13fc : 0xbd4);
    if (side != 1 && MODEL_WAITS && column >= COL_MODELS && list == PICKER_LIST(column))
        return i == br_shown_row(column, MARKS->model_row) ? 1 : i == (int)R32(list + 4) ? 2 : 0;
    return R8((side == 0 ? CATEGORIES : side == 1 ? TYPES : MODELS) + 0x30 * i + 0x18) == BOLD;
}
#endif

/* row i of column side: its colour (0: none) and its edge's */
FAR static u16 model_ground(int side, int i, u16 *edge)    /* a few reads: slow memory will do */
{
    u32 widget = (side == 0 ? CATEGORIES : side == 1 ? TYPES : MODELS) + 0x30 * i;
#ifdef BROWSE
    int sel = model_look(side, i), cat = side || !MODEL_WAITS ? category() : i;     /* two on the left: each in its own */
#else
    int sel = R8(widget + 0x18) == BOLD, cat = category();
#endif
#ifdef NAM_VIOLET
    int type;
    if (side == 2 && listed(&type) == AMP_CAT && type == NAM_TYPE)
        cat = NAM_TINT;
#endif
    u16 c = 0;
    if (R8(widget + 0x2a) == 1)
        c = side == 1 ? (sel ? RAIL : 0) : sel == 1 ? tint[cat] : sel || side == 2 ? CARD : 0;
    if (side == 2 && c) {
        u32 s = R32(widget);
        if (s - 0x28000000 >= 0x2000000 || !R8(s))     /* emptied (no name): the joystick is left of this column */
            c = 0;
    }
    *edge = sel && c && side != 1 ? edge_of[cat] : c;
#ifdef BROWSE
    if (sel == 2 && c)
        *edge = br_faint(CARD, edge_of[cat]);
#endif
    return c;
}

static int inside(int x, int y, u32 w, u32 h, int bx, int by, int bw, int bh)
{
    return x >= bx && x + (int)w <= bx + bw && y >= by && y + (int)h <= by + bh;
}

/* a black clear on Global Settings: the bar's colour, or a card's outside its picture's box */
FAR static void settings_fill(u32 *regs, int x, int y, u32 w, u32 h)
{
    int bx, by;
    if (inside(x, y, w, h, 0, 0, 800, BAR_ROWS))
        regs[7] = C888(TOPBAR);
    for (int i = 0; i < TABS; i++) {
        tab_box(i, &bx, &by);
        if (inside(x, y, w, h, bx + 2, by + 2, TAB_W - 4, TAB_H - 4) &&
            !inside(x, y, w, h, bx + BOX_X, by + BOX_Y, 68, 56))
            regs[7] = C888(tab_ground(i));
    }
}

/* B2 tuner: suppress stock's 10 tall bars, strobe bars, and 6 Fine short bars by redirecting them to a 1x1 black pixel
 * at (0,0) (under the title bar), so tuner() owns the entire 800x349 B2 canvas cleanly with zero overlap or flicker. */
FAR static int tuner_bar_suppress(u32 *regs)
{
    u32 y = regs[2], w = regs[3], h = regs[6];
    u8 anchor = (u8)regs[8];
    if ((y == 329 && (h == 155 || h == 116) && (anchor == 6 || anchor == 7)) ||
        (y == 196 && h == 22 && (anchor == 6 || anchor == 7)) ||
        (y >= 170 && y <= 332 && !regs[7] && !anchor && w >= 20)) {
        regs[1] = 0;
        regs[2] = 1;
        regs[3] = 1;
        regs[6] = 1;
        regs[7] = 0;
        return 1;
    }
    return 0;
}

/* regs: the rectangle routine's saved r0..r3, r4, lr, then its stack: height, colour, anchor */
__attribute__((used)) static void fill(u32 *regs)
{
    u32 w = regs[3], h = regs[6], colour = regs[7];
    if (R32(0x28175340u) & 1) {                                     /* TUNER_NODE: suppress stock bars & clears */
        if (tuner_bar_suppress(regs))
            return;
    }
    if (!colour && !(u8)regs[8]) {
        int x = (int)regs[1], y = (int)regs[2], bx, by, bw;
        if (R32(PRESETS_NODE) & 1) {
            if (inside(x, y, w, h, 0, 0, 800, PL_BAR))
                regs[7] = C888(TOPBAR);
            for (int i = 0; i < 8; i++)
                for (int side = 0; side < 2; side++) {
                    int bh;
                    box_of(side, i, &bx, &by, &bw, &bh);
                    if (inside(x, y, w, h, bx + 2, by + 1, bw - 4, bh - 2))
                        regs[7] = C888(ground(side, i));
                }
        }
        if (R32(MODELS_NODE) & 1) {
            /* the knob panel's title clearing from its lifted place down to its stock one, after the lowest rows are
             * drawn: start it under them */
            if (y >= 300 && y < 340 && y + (int)h > 346 && x < 252) {
                regs[2] = 346;
                regs[6] = (u32)(y + (int)h - 346);
                return;
            }
            colours();
            for (int i = 0; i < 8; i++)
                for (int side = 0; side < (GRID ? 2 : 3); side++) {     /* a grid card is drawn anew instead */
                    u16 e;
                    int by0, bh;
                    if (cell(side, i, &bx, &by0, &bw, &bh) && inside(x, y, w, h, bx + 2, by0 + 1, bw - 4, bh - 2))
                        regs[7] = C888(model_ground(side, i, &e));
                }
        }
        if (R32(SETTINGS_NODE) & 1)
            settings_fill(regs, x, y, w, h);
        return;
    }
    regs[7] = recolour(w, h, colour);
}

__attribute__((naked, used)) void hook_fill(void)
{
    __asm__("push {r0, r1, r2, r3, r4, lr}\n mov r0, sp\n bl fill\n pop.w {r0, r1, r2, r3, r4, lr}\n sub sp, #8\n"
            " push.w {r4, r5, r6, r7, r8, sb, sl, lr}\n sub sp, #8\n ldr.w pc, 1f\n .p2align 2\n 1: .word 0x2808cfe1\n");
}

static int ours(u16 c, int border)
{
    if (!c || c == CARD || c == CHOSEN || c == CHOSEN_EDGE || c == RAIL || c == TOPBAR)
        return 1;
    for (int i = 0; i < TINTS; i++)
        if (c == tint[i] || (border && c == edge_of[i]))
            return 1;
    return 0;
}

/* n pixels of a row to `to` where black or an old card colour, two at a time: nearly all of a card, and most of them
 * done already, so a pair like the last one costs no look-up */
NEAR static void span(volatile u16 *p, int n, u16 to, int border)
{
    if (n && ((u32)p & 2)) {
        if (ours(*p, border))
            *p = to;
        p++, n--;
    }
    u32 two = to * 0x10001u, seen = two, made = two;
    for (; n >= 2; n -= 2, p += 2) {
        u32 v = *(volatile u32 *)p;
        if (v == two)
            continue;
        if (v != seen) {
            u16 a = (u16)v, b = (u16)(v >> 16);
            if (ours(a, border))
                a = to;
            if (ours(b, border))
                b = to;
            seen = v, made = a | (u32)b << 16;
        }
        if (made != v)
            *(volatile u32 *)p = made;
    }
    if (n && ours(*p, border))
        *p = to;
}

/* a card of colour c with a 2 px edge (radius 9), only where the frame is black or an old card colour; bar: the pill's
 * purple bar at its left. Between the corners a row is one colour */
NEAR static void rounded(u16 *fb, int x, int y, int w, int h, u16 c, u16 edge, int bar)
{
    volatile u16 *p = fb + y * 800 + x;
    for (int j = 0; j < h; j++, p += 800)
        for (int k = 0; k < w; k++) {
            if (k == 9 && w > 18) {
                int rim = j < 2 || j >= h - 2;
                span(p + 9, w - 18, c ? rim ? edge : c : 0, !c || rim);
                k = w - 10;
                continue;
            }
            u16 v = p[k];
            int cx = k < 9 ? 9 - k : k - (w - 10), cy = j < 9 ? 9 - j : j - (h - 10), out = c ? 0 : 1;
            int side = k < 2 || j < 2 || k >= w - 2 || j >= h - 2, rim = side;
            if (cx > 0 && cy > 0) {
                int d2 = (2 * cx - 1) * (2 * cx - 1) + (2 * cy - 1) * (2 * cy - 1);
                rim = d2 > 230;
                if (d2 > 324)
                    out = 1;
            }
            u16 to = rim ? edge : c;
            if (!ours(v, out || rim || side))   /* (on a plain card too: an old edge's round corners) */
                continue;
            if (bar && k >= 3 && k < 7 && j >= 8 && j < h - 8)
                to = CHOSEN_EDGE;
            p[k] = out ? 0 : to;
        }
}

#ifdef BROWSE
FAR static void dashes(u16 *fb, int x, int y, int w, int h, int r, u16 colour, u16 under);

static u8 dashed __attribute__((section(".data"))) = 0;      /* a card has had dashes: none is looked for before */

/* An old card's dashes back to the plain card they were drawn on. Their colours are not ours() to take anywhere: a drawing's
 * soft edge can have the same ones. So only a whole dash in the middle of a side, 12 pixels of one such colour, says that
 * there are any, and only their places are put back */
FAR static void undash(u16 *fb, int x, int y, int w, int h)
{
    for (int side = 0; side < 4; side++) {
        int down = side & 1, step = down ? 800 : 1, n = 1;
        volatile u16 *q = fb + (y + (down ? h / 2 - 6 : side ? h - 1 : 0)) * 800 + x + (!down ? w / 2 - 6 : side > 1 ? w - 1 : 0);
        u16 v = *q;
        while (n < 12 && q[n * step] == v)
            n++;
        for (int i = 0; n == 12 && i <= TINTS; i++)
            if (v == br_faint(CARD, i < TINTS ? edge_of[i] : CHOSEN_EDGE)) {
                dashes(fb, x, y, w, h, 9, CARD, v);
                break;
            }
    }
}

/* rounded(), and the card highlighted while another is loaded: a plain one, its edge in dashes. Its corners are open: what
 * rounded() leaves there of a loaded card's edge goes too */
FAR static void list_card(u16 *fb, int x, int y, int w, int h, u16 c, u16 edge, int bar)
{
    int waits = c == CARD && edge != c;
    if (dashed)
        undash(fb, x, y, w, h);
    rounded(fb, x, y, w, h, c, waits ? c : edge, bar);
    if (!waits)
        return;
    for (int k = 0; k < 4 * 81; k++) {
        int i = k % 18, j = k / 18;
        volatile u16 *q = fb + (y + (j < 9 ? j : h - 18 + j)) * 800 + x + (i < 9 ? i : w - 18 + i);
        if (*q && ours(*q, 1))
            *q = c;
    }
    dashes(fb, x, y, w, h, 9, edge, c);
    dashed = 1;
}
#else
#define list_card rounded
#endif

/* a black pixel in n of a row: the stock draws every letter on a black box, which a card or the bar then fills */
NEAR static int holes(const volatile u16 *p, int n)
{
    for (int k = 0; k < n; k++)
        if (!p[k])
            return 1;
    return 0;
}

/* row i of side's card, unless it is there */
FAR static void row_card(u16 *fb, int side, int i)
{
    int x, y, w, h;
    box_of(side, i, &x, &y, &w, &h);
#ifdef BROWSE
    u16 c = ground(side, i), edge = c;
    if (side)
        c = preset_card(i, &edge);
#else
    u16 c = ground(side, i), edge = side && chosen(1, i) ? CHOSEN_EDGE : c;
#endif
    volatile u16 *p = fb + y * 800 + x;
    if (p[h / 2 * 800 + 2] != c || p[h / 2 * 800] != edge || p[2 * 800 + w / 2] != c ||
        (c && (holes(p + (side ? 10 : 16) * 800 + 2, w - 4) || (side && holes(p + 44 * 800 + 2, w - 4)))))
        list_card(fb, x, y, w, h, c, edge, !side && c);
}

/* rows 0..rows-1 where black: the title bar's colour */
NEAR static void bar(u16 *fb, int rows)
{
    volatile u16 *p = fb;
    for (int k = 0; k < rows * 800; k++)
        if (!p[k])
            p[k] = TOPBAR;
}

/* the mark beside the title: two chevrons, purple and blue */
FAR static void mark(u16 *fb)
{
    for (int j = 0; j < 20; j++) {
        int k = (j < 10 ? j : 19 - j) * 6 / 10;
        for (int t = 0; t < 3; t++) {
            fb[(17 + j) * 800 + 14 + k + t] = C5(21, 14, 28);
            fb[(17 + j) * 800 + 31 - k - t] = C5(13, 21, 30);
        }
    }
}

/* the title bar and its mark, unless it is there: two of its pixels and three rows through the texts tell (the stock
 * draws every letter on a black box) */
FAR static void title_bar(u16 *fb)
{
    volatile u16 *top = fb;
    if (top[2 * 800 + 360] != TOPBAR || top[52 * 800 + 700] != TOPBAR || holes(top + 16 * 800 + 44, 744) ||
        holes(top + 28 * 800 + 44, 744) || holes(top + 40 * 800 + 44, 744))
        bar(fb, BAR_ROWS);
    mark(fb);
}

/* the title bar and the category cards, each unless it is there: the card's own pixels tell, and a row through its
 * text. A card holds a black box for its picture */
FAR static void corners(u16 *p, int w, int h, u16 c, int black);

FAR static void settings_cards(u16 *fb)
{
    title_bar(fb);
    int w = TAB_W, bx = BOX_X, by = BOX_Y, name = LABEL_Y + 12, from = SEVEN ? 6 : 90;
    for (int i = 0; i < TABS; i++) {
        int x, y;
        tab_box(i, &x, &y);
        u16 c = tab_ground(i), edge = c == CHOSEN ? CHOSEN_EDGE : c;
        volatile u16 *p = fb + y * 800 + x;
        /* the knob panel, painted after this view, clears the title's old place over a card: its lower corners tell */
        if (p[52 * 800 + 4] != c || p[52 * 800] != edge || p[100 * 800 + 4] != c || p[100 * 800 + w - 5] != c ||
            p[8 * 800 + bx + 112] != c || holes(p + name * 800 + from, w - 6 - from))
            rounded(fb, x, y, w, TAB_H, c, edge, 0);
        if (p[(by + 28) * 800 + bx + 1] == c)               /* the picture's box: black behind and round the picture */
            for (int j = by; j < by + 56; j++)
                for (int k = bx; k < bx + 68; k++)
                    if (p[j * 800 + k] == c)
                        p[j * 800 + k] = 0;
        corners((u16 *)p + by * 800 + bx, 68, 56, c, 1);    /* its corners the card's */
    }
}

#define FONT 0x29f80000u                /* the header module's font ("LAF5"): +16 + k atlas k's capital centre row, +24 + 4k
                                         * its place; an atlas: 4 bytes, then per character from ' ' 8: advance, width,
                                         * first row, rows, u32 place of its pixels (4 bits each, 8 a word) */
#define MARKER 0x281b8930u              /* the knob panel's page marker, a rect widget: +4 x, +0xc width (800 / pages) */

NEAR static void plain(u16 *p, int w, int h, u16 c);

/* "Page n of m" for the marker's x and width (x << 16 | w) in the font's small letters, ending at right, its middle on
 * row mid; with `erase` its pixels that are still as it drew them are blacked instead */
FAR static void page_letters(u16 *fb, int right, int mid, u32 marker, int erase)
{
    int x = (int)(marker >> 16), w = (int)(marker & 0xffff);
    char s[] = "Page 1 of 2\0\0", *p = s + 5;             /* room for "Page 10 of 11" */
    int page = 1 + (x + w / 2) / w, pages = (800 + w / 2) / w;
    if (page > 9)
        *p++ = '1';
    *p++ = (char)('0' + page % 10);
    *p++ = ' ';
    *p++ = 'o';
    *p++ = 'f';
    *p++ = ' ';
    if (pages > 9)
        *p++ = '1';
    *p++ = (char)('0' + pages % 10);
    *p = 0;
    u32 atlas = FONT + R32(FONT + 24 + 4 * 4);
    int at = right;
    for (int i = 0; s[i]; i++)
        at -= R8(atlas + 4 + 8 * (s[i] - 32));
    for (int i = 0; s[i]; i++) {
        u32 g = atlas + 4 + 8 * (s[i] - 32);
        int wide = R8(g + 1), rows = R8(g + 3);
        const volatile u32 *q = (const volatile u32 *)(FONT + R32(g + 4));
        u16 *row = fb + (mid - R8(FONT + 16 + 4) + R8(g + 2)) * 800 + at;
        for (int j = 0; j < rows; j++, row += 800, q += (wide + 7) / 8)
            for (int k = 0; k < wide; k++) {
                int v = (int)(q[k >> 3] >> 4 * (k & 7) & 15), l = (v * 18 + 7) / 15;
                u16 c = (u16)C5(l, l, l + 1);
                if (v && !erase)
                    row[k] = c;
                else if (v && row[k] == c)
                    row[k] = 0;
            }
        at += R8(g);
    }
}

/* the settings' page number as each frame last had it (x << 16 | w, 0 none), and the frames that may still show one */
static u32 page_drawn[2] __attribute__((section(".far.data"))) = { 0 };
static u32 page_left __attribute__((section(".far.data"))) = 0;

/* "Page n of m" ending at right, its middle on row mid, over a black box from left to right + 2 and half rows each way (with
 * `wipe` one less at the top: the rail's last pill ends there).
 * With one page: with `wipe` the box left black (the model list), else (the settings' box, which the stock paints only
 * when it draws its own indicator, never for one page) the numbers drawn before taken away, in both frames as either
 * drew them (the stock copies the shown frame across); likewise when Global Settings goes (issue 100: Unbound's
 * "Page 1 of 6" stayed on Displays) */
FAR static void page_number(u16 *fb, int left, int right, int mid, int half, int wipe)
{
    int x = (int)R32(MARKER + 4), w = (int)R32(MARKER + 0xc), n = fb != (u16 *)FB0;
    if (R32(FONT) != 0x3546414c)
        return;
    int one = w < 42 || w > 400 || x < 0 || x >= 800;       /* 2 to 19 pages (Unbound has 11) */
    if (!wipe) {
        one |= !(R32(SETTINGS_NODE) & GS_ON);
        if (one) {
            if (page_left >> n & 1)
                for (int m = 0; m < 2; m++)
                    if (page_drawn[m])
                        page_letters(fb, right, mid, page_drawn[m], 1);
            page_left &= ~(1u << n);
            return;
        }
        page_drawn[n] = (u32)x << 16 | (u32)w;
        page_left = 3;
    }
    plain(fb + (mid - half + wipe) * 800 + left, right + 2 - left, 2 * half - wipe, 0);
    if (!one)
        page_letters(fb, right, mid, (u32)x << 16 | (u32)w, 0);
}

#define COMMAND_NODE 0x28175388u        /* the Command Center's, Global EQ's and Rename's layer nodes: +0 bit 0 shown */
#define GEQ_NODE 0x281753a0u
#define RENAME_NODE 0x28175328u
#define COMMAND_ICONS 0x281973acu       /* its 24 pictures, 0x24 apart, 347..356: the chosen one's is the even one */
/* the titles of those screens, then Bypass Assign's and Controller Assign's (home view texts) */
static const u32 TITLES[5] = { 0x2819737c, 0x28188778, 0x2818a3dc, HOME_VIEW + 0x1720, HOME_VIEW + 0x1750 };

/* each title where Global Settings' is, and as small: only while it is as the stock builds it (big, in the corner) */
FAR static void place_titles(void)
{
    for (int i = 0; i < 5; i++) {
        u32 w = TITLES[i];
        if (R32(w + 8) == 4 && R32(w + 0xc) == 4 && R32(w + 0x14) == 50 && R32(w + 0x18) == 4) {
            ((void (*)(void))0x2808ee39)();
            set_font(w, 30, 1, 44, 12);
            ((void (*)(void))0x2808ee45)();
        }
    }
}

/* a card behind each of the Command Center's pictures, the chosen one's purple */
FAR static void command_cards(u16 *fb)
{
    for (int i = 0; i < 24; i++) {
        u32 w = COMMAND_ICONS + 0x24 * i, id = R32(w);
        int tall = i >= 19 && i < 22;                       /* the three pedals */
        int x = (int)R32(w + 0xc) - 40, y = tall ? 177 : (int)R32(w + 0x10) - 40, h = tall ? 172 : 80;
        if (R8(w + 0x1d) != 1 || id - 347 >= 10 || x < 0 || x > 720 || y < BAR_ROWS || y > 349 - h)
            continue;
        u16 c = id & 1 ? CARD : CHOSEN, edge = id & 1 ? CARD : CHOSEN_EDGE;
        volatile u16 *p = fb + y * 800 + x;
        if (p[2 * 800 + 40] != c || p[40 * 800] != edge || holes(p + 40 * 800 + 2, 76))
            rounded(fb, x, y, 80, h, c, edge, 0);
    }
}

#define TUNER_NODE 0x28175340u
#define TUNER_STATE 0x2818f73cu         /* +0: note (0x80 = none), +4: raw/filtered offset, +8: type */
#define TUNER_OUT_F 0x281b9f84u         /* float: stabilized offset in tenths of a cent (-500..+500) */
#define TUNER_CHEV_L 0x2971da14u
#define TUNER_CHEV_R 0x2971da38u
#define TUNER_NOTE_IMG 0x2971da5cu
#define TUNER_SHARP_IMG 0x2971da80u
#define TUNER_LIT_L 0x2971d764u         /* the chevrons' lit pictures, over the same places */
#define TUNER_LIT_R 0x2971d788u
#define TUNER_SHIFT_Y 46

NEAR static void plain(u16 *p, int w, int h, u16 c);
FAR static int q8(u32 b);
FAR static int fits(u32 s, int n, int wide, int *width);
FAR static void line_of(u16 *fb, u32 s, int n, int x, int y, u16 ground);
static u16 blend(u16 under, u16 over, int a);
static u32 lettering __attribute__((section(".data"))) = 0;
static u16 ink __attribute__((section(".data"))) = C5(31, 31, 31);

/* solid rounded bar (radius 6) over black ground: fast middle rows via plain(), only top/bottom 6 rows rounded */
FAR static void tuner_bar(u16 *fb, int x, int y, int w, int h, u16 c)
{
    static const u8 inset[6] __attribute__((section(".far.rodata"))) = { 4, 2, 1, 1, 0, 0 };
    if (h > 12)
        plain(fb + (y + 6) * 800 + x, w, h - 12, c);
    for (int j = 0; j < 6 && j < h; j++) {
        int ins = inset[j];
        int rw = w - 2 * ins;
        for (int pass = 0; pass < 2; pass++) {
            int row = pass ? (y + h - 1 - j) : (y + j);
            volatile u16 *p = fb + row * 800 + x;
            for (int k = 0; k < ins; k++)
                p[k] = p[w - 1 - k] = 0;
            for (int k = ins; k < ins + rw; k++)
                p[k] = c;
        }
    }
}

/* fast 2 px rounded border (radius 9) on the note card — touches ONLY outer rim pixels (~700 px) */
FAR static void tuner_card_rim(u16 *fb, int x, int y, int w, int h, u16 edge)
{
    plain(fb + y * 800 + x + 9, w - 18, 2, edge);
    plain(fb + (y + h - 2) * 800 + x + 9, w - 18, 2, edge);
    plain(fb + (y + 9) * 800 + x, 2, h - 18, edge);
    plain(fb + (y + 9) * 800 + x + w - 2, 2, h - 18, edge);
    for (int j = 0; j < 9; j++) {
        for (int side = 0; side < 2; side++) {
            int row = side ? (y + h - 1 - j) : (y + j);
            volatile u16 *p = fb + row * 800 + x;
            int cy = 9 - j;
            for (int k = 0; k < 9; k++) {
                int cx = 9 - k;
                int d2 = (2 * cx - 1) * (2 * cx - 1) + (2 * cy - 1) * (2 * cy - 1);
                u16 v = d2 > 324 ? 0 : (d2 > 230 ? edge : CARD);
                p[k] = v;
                p[w - 1 - k] = v;
            }
        }
    }
}

/* fill black pixels inside the note card with CARD without touching the white stock note letter */
NEAR static void tuner_card_fill(u16 *fb, int x, int y, int w, int h, int wipe)
{
    volatile u16 *p = fb + y * 800 + x;
    for (int j = 0; j < h; j++, p += 800)
        for (int k = 0; k < w; k++)
            if (wipe || !p[k])
                p[k] = CARD;
}

/* glowing circular dot (radius 10 + soft halo) on the slider track */
FAR static void tuner_dot(u16 *fb, int cx, int cy, u16 c)
{
    for (int dy = -13; dy <= 13; dy++) {
        int y = cy + dy;
        volatile u16 *row = fb + y * 800;
        for (int dx = -13; dx <= 13; dx++) {
            int x = cx + dx;
            int d2 = dx * dx + dy * dy;
            if (d2 <= 100)
                row[x] = c;
            else if (d2 <= 121)
                row[x] = blend(row[x], c, 10);
            else if (d2 <= 169)
                row[x] = blend(row[x], c, 4);
        }
    }
}

/* per-framebuffer dirty state for tuner(): avoids redrawing unchanged regions at 18 Hz */
static int tb_off[2] SLOW = { 9999, 9999 };
static int tb_cx[2] SLOW = { -1, -1 };
static int tb_muted[2] SLOW = { -1, -1 };
static u16 tb_acc[2] SLOW = { 0, 0 };

/* B2 tuner screen: title bar + Muted pill, glowing note card, 7+7 center-outward bar ramps, live cents text, dot track */
FAR static void tuner(u16 *fb)
{
    int bi = (u32)fb == FB0 ? 0 : 1;
    u32 old_let = lettering;
    u16 old_ink = ink;

    /* 1. Title bar (y = 0..50) + X mark + "Tuner" + "Muted" pill: only draw when missing or Mute toggled */
    u32 out_str = R32(VALUES + 0x30u);
    int muted = out_str >= 0x28000000u && out_str < 0x2a000000u &&
                R8(out_str) == 'M' && R8(out_str + 1) == 'u' && R8(out_str + 2) == 't' && R8(out_str + 3) == 'e';
    int fresh = fb[2 * 800 + 360] != TOPBAR || fb[348 * 800 + 400] != CHOSEN_EDGE;
    if (fresh || tb_muted[bi] != muted) {
        plain(fb, 800, 50, TOPBAR);
        plain(fb + 50 * 800, 800, 1, C5(7, 8, 10));
        mark(fb);
        if (R32(FONT) == 0x3546414cu) {
            static const char title[] __attribute__((section(".far.rodata"))) = "Tuner";
            lettering = 0;
            ink = C5(31, 31, 31);
            line_of(fb, (u32)title, 5, 50, 27, TOPBAR);
        }
        if (muted) {
            static const char mtxt[] __attribute__((section(".far.rodata"))) = "Muted";
            u16 pill_bg = C5(6, 5, 10);
            tuner_bar(fb, 676, 9, 108, 32, pill_bg);
            for (int k = 682; k < 778; k++)
                fb[9 * 800 + k] = fb[40 * 800 + k] = CHOSEN_EDGE;
            for (int j = 15; j < 35; j++)
                fb[j * 800 + 676] = fb[j * 800 + 783] = CHOSEN_EDGE;
            int w = 0;
            lettering = (u32)name_font;
            ink = C5(31, 31, 31);
            fits((u32)mtxt, 5, 100, &w);
            line_of(fb, (u32)mtxt, 5, 730 - w / 2, 26, pill_bg);
        }
        tb_muted[bi] = muted;
    }

    /* 2. Read live stabilized note & offset (tenths of a cent, -500..+500) */
    u32 note = R32(TUNER_STATE);
    int active = note != 0x80u;
    int q = active ? q8(R32(TUNER_OUT_F)) : 0;
    int off = (q + (q >= 0 ? 128 : -128)) / 256;
    if (off < -500) off = -500;
    if (off > 500) off = 500;
    int aoff = off < 0 ? -off : off;

    /* Type: Fine (the stock's tall bars 116 high) zooms in, +/-20 cents of track and +/-2 counted as in tune; the
     * others show the whole +/-50 with +/-5 as in tune */
    int fine = R32(0x2971d7e4u + 0x10) == 116;
    int zone = fine ? 20 : 50, span = fine ? 200 : 500;

    u16 dim_bar = C5(5, 6, 8);
    u16 accent = C5(9, 10, 13);
    if (active) {
        if (aoff <= zone)
            accent = C5(11, 30, 8);
        else if (aoff <= 200)
            accent = C5(31, 25, 5);
        else
            accent = C5(31, 10, 6);
    }

    /* 3. On first frame on this buffer, clear full canvas cleanly and draw static track + purple divider */
    if (fresh) {
        plain(fb + 51 * 800, 800, 9, 0);
        plain(fb + 60 * 800, 308, 152, 0);
        plain(fb + 60 * 800 + 492, 308, 152, 0);
        plain(fb + 212 * 800, 800, 136, 0);
        tuner_bar(fb, 46, 282, 708, 8, C5(6, 7, 9));
        plain(fb + 271 * 800 + 398, 4, 30, C5(31, 31, 31));
        plain(fb + 348 * 800, 800, 2, CHOSEN_EDGE);
        tb_off[bi] = 9999;
        tb_cx[bi] = -1;
        tb_acc[bi] = 0;
    }

    /* 4. Note card interior + sharp cleanup + 2 px border */
    volatile u16 *cp = fb + 62 * 800 + 310;
    if (fresh || !active || cp[10 * 800 + 10] != CARD || holes(cp + 40 * 800, 180) || holes(cp + 100 * 800, 180)) {
        int wipe = !active && (cp[70 * 800 + 90] != CARD || cp[70 * 800 + 70] != CARD);
        tuner_card_fill(fb, 310, 62, 180, 148, wipe);
    }
    if (active && !R8(TUNER_SHARP_IMG + 0x1du) && fb[100 * 800 + 470] != CARD)
        plain(fb + 66 * 800 + 454, 34, 136, CARD);
    if (fresh || fb[60 * 800 + 400] != accent)
        tuner_card_rim(fb, 308, 60, 184, 152, accent);

    /* Repair top bar / gap if stock chevron clear (0x2808e4e0 at y=42..134) touched it */
    if (fb[45 * 800 + 250] != TOPBAR || fb[45 * 800 + 550] != TOPBAR) {
        plain(fb + 42 * 800 + 224, 56, 8, TOPBAR);
        plain(fb + 42 * 800 + 524, 56, 8, TOPBAR);
        plain(fb + 50 * 800 + 224, 56, 1, C5(7, 8, 10));
        plain(fb + 50 * 800 + 524, 56, 1, C5(7, 8, 10));
        plain(fb + 51 * 800 + 224, 56, 14, 0);
        plain(fb + 51 * 800 + 524, 56, 14, 0);
    }

    if (fb[45 * 800 + 400] != TOPBAR || fb[45 * 800 + 470] != TOPBAR) {   /* the note erased before it moved */
        plain(fb + 21 * 800 + 350, 140, 29, TOPBAR);
        plain(fb + 50 * 800 + 350, 140, 1, C5(7, 8, 10));
        plain(fb + 51 * 800 + 350, 140, 9, 0);
    }

    /* 5. 7 + 7 flanking bar ramps: check BOTH top and middle pixels so chevron clears trigger clean redraw */
    static const u16 steps[2][6] __attribute__((section(".far.rodata"))) = {
        { 80, 130, 190, 270, 340, 420 }, { 35, 50, 70, 90, 120, 150 } };    /* one more bar past each: Coarse, Fine */
    int lit_n = 0;
    if (active && aoff > zone)
        for (lit_n = 1; lit_n < 7 && aoff > steps[fine][lit_n - 1]; lit_n++)
            ;
    int in_tune = active && aoff <= zone;
    for (int i = 0; i < 7; i++) {
        int h = 46 + 16 * i;
        int y0 = 136 - h / 2;
        int lx = 46 + 34 * i;
        u16 lc = (in_tune ? (i >= 5) : (off < 0 && i >= 7 - lit_n)) ? accent : dim_bar;
        if (fb[(y0 + 10) * 800 + lx + 12] != lc || fb[136 * 800 + lx + 12] != lc)
            tuner_bar(fb, lx, y0, 24, h, lc);
        int rx = 526 + 34 * (6 - i);
        u16 rc = (in_tune ? (i >= 5) : (off > 0 && i >= 7 - lit_n)) ? accent : dim_bar;
        if (fb[(y0 + 10) * 800 + rx + 12] != rc || fb[136 * 800 + rx + 12] != rc)
            tuner_bar(fb, rx, y0, 24, h, rc);
    }

    /* 6. Cents text: only redraw small 220x32 strip when off or active state changed */
    int key = active ? off : 9998;
    if (tb_off[bi] != key || tb_acc[bi] != accent) {
        plain(fb + 222 * 800 + 290, 220, 32, 0);
        if (active) {
            char buf[16];
            int n = 0;
            if (aoff <= 2) {
                static const char ok[] __attribute__((section(".far.rodata"))) = "0 cents";
                for (int k = 0; k < 7; k++) buf[n++] = ok[k];
            } else {
                buf[n++] = off < 0 ? '-' : '+';
                if (aoff < 50) {
                    int whole = aoff / 10, frac = aoff % 10;
                    buf[n++] = (char)('0' + whole);
                    buf[n++] = '.';
                    buf[n++] = (char)('0' + frac);
                } else {
                    int whole = (aoff + 5) / 10;
                    if (whole >= 10) buf[n++] = (char)('0' + whole / 10);
                    buf[n++] = (char)('0' + whole % 10);
                }
                static const char unit[] __attribute__((section(".far.rodata"))) = " cents";
                for (int k = 0; k < 6; k++) buf[n++] = unit[k];
            }
            int w = 0;
            lettering = (u32)name_font;
            ink = accent;
            fits((u32)buf, n, 210, &w);
            line_of(fb, (u32)buf, n, 400 - w / 2, 238, 0);
        }
        tb_off[bi] = key;
    }

    /* 7. Glowing dot on slider track: only erase old 30x30 patch and draw new dot when moved */
    int new_cx = -1;
    if (active) {
        new_cx = 400 + (off * 340) / span;
        if (new_cx < 58) new_cx = 58;
        if (new_cx > 742) new_cx = 742;
    }
    if (tb_cx[bi] != new_cx || tb_acc[bi] != accent) {
        int ox = tb_cx[bi];
        if (ox >= 46) {
            int x0 = ox - 14;
            if (x0 < 40) x0 = 40;
            int rw = 29;
            if (x0 + rw > 760) rw = 760 - x0;
            plain(fb + 271 * 800 + x0, rw, 30, 0);
            int tx0 = x0 < 46 ? 46 : x0, tx1 = x0 + rw > 754 ? 754 : x0 + rw;
            if (tx1 > tx0)
                plain(fb + 282 * 800 + tx0, tx1 - tx0, 8, C5(6, 7, 9));
            if (x0 <= 402 && x0 + rw >= 398)
                plain(fb + 271 * 800 + 398, 4, 30, C5(31, 31, 31));
        }
        if (new_cx >= 0)
            tuner_dot(fb, new_cx, 286, accent);
        tb_cx[bi] = new_cx;
    }
    tb_acc[bi] = accent;

    lettering = old_let;
    ink = old_ink;
}

/* Global EQ's curve, in the place of the stock's rack picture. The twelve values are global settings 0xbe..0xc9, 44
 * bytes each, a float at +8: low, mid and high frequency, Q and gain, the cuts and the level; 0xcb: on. The curve is an
 * estimate, in integers (no float routines here): octaves in 1/256 from the floats' own bits, gains in 1/256 dB */
#define GEQ_VALUES 0x284e6998u
#define GEQ_RACK 0x28188754u            /* the rack picture's widget: drawn as hidden */
#define GEQ_STATE 0x29fa0000u           /* SDRAM the watch left alone: what each frame's columns show, a word each */
#define PLOT_X 18
#define PLOT_N 764
#define PLOT_TOP 72
#define PLOT_MID 202
#define PLOT_END 333

NEAR static void plain(u16 *p, int w, int h, u16 c);

FAR static u32 geq_bits(int k) { return R32(GEQ_VALUES + 0x2c * k); }

/* a float (0 or at least 2^-8) in 1/256 */
FAR static int q8(u32 b)
{
    int e = (int)(b >> 23 & 255), m = (int)(b & 0x7fffff) | 0x800000, shift = 142 - e;
    if (e < 119 || e > 149)
        return 0;
    int v = shift >= 0 ? m >> shift : m << -shift;
    return b >> 31 ? -v : v;
}

/* log2 of a positive float in 1/256: its exponent and mantissa, the mantissa's bend put back */
FAR static int octaves(u32 b)
{
    int m = (int)(b >> 15 & 255);
    return (int)(b >> 15) - (127 << 8) + (m * (256 - m) * 88 >> 16);
}

/* what a cut takes at o octaves into it: nothing an octave before, 3 dB at it, then 12 dB an octave */
FAR static int cut(int o)
{
    if (o <= -256)
        return 0;
    return o >= 256 ? 12 * o : 3 * (o + 256) * (o + 256) >> 8;
}

/* the curve's gain at f octaves */
FAR static int gain(int f)
{
    int sum = q8(geq_bits(11));
    for (int band = 0; band < 3; band++) {
        int o = f - octaves(geq_bits(3 * band)), t = (o * q8(geq_bits(3 * band + 1)) >> 8) * 3 / 2;
        t = t > 30000 ? 30000 : t < -30000 ? -30000 : t;
        sum += q8(geq_bits(3 * band + 2)) * 65536 / (65536 + t * t);
    }
    if (q8(geq_bits(9)) >= 20 * 256)                    /* below 20 Hz the low cut is off, above 20 kHz the high one */
        sum -= cut(octaves(geq_bits(9)) - f);
    if (q8(geq_bits(10)) <= 20000 * 256)
        sum -= cut(f - octaves(geq_bits(10)));
    return sum;
}

FAR static int height(int db)
{
    int y = PLOT_MID - ((db * 17 + 256) >> 9);
    return y < PLOT_TOP ? PLOT_TOP : y > PLOT_END - 2 ? PLOT_END - 2 : y;
}

/* one column: the grid, the area between the curve (rows from..to) and 0 dB shaded, the curve over it */
NEAR static void column(u16 *p, int from, int to, int upright, u16 line, u16 shade)
{
    for (int y = PLOT_TOP - 2; y < PLOT_END + 1; y++) {
        u16 c = CARD;
        if (upright || y == PLOT_MID - 102 || y == PLOT_MID - 51 || y == PLOT_MID + 51 || y == PLOT_MID + 102)
            c = C5(4, 5, 6);
        if ((y >= from && y <= PLOT_MID) || (y <= to && y >= PLOT_MID))
            c = shade;
        if (y == PLOT_MID)
            c = C5(8, 9, 11);
        if (y >= from - 1 && y <= to + 1)
            c = line;
        p[(y - (PLOT_TOP - 2)) * 800] = c;
    }
}

/* a band's dot: white rim, filled with c */
NEAR static void dot(u16 *fb, int x, int y, u16 c)
{
    for (int j = -8; j <= 8; j++)
        for (int i = -8; i <= 8; i++) {
            int d = i * i + j * j;
            if (d <= 68)
                fb[(y + j) * 800 + x + i] = d > 40 ? C5(31, 31, 31) : c;
        }
}

/* the card, then each column that changed or that the stock drew over, then the dots again if any column did */
FAR static void geq_curve(u16 *fb, int n)
{
    volatile u32 *seen = (volatile u32 *)(GEQ_STATE + n * 4 * PLOT_N);
    volatile u16 *card_at = fb + 64 * 800 + 14;
    int fresh = card_at[0] != CARD || card_at[771] != CARD;
    if (fresh) {
        plain(fb + 60 * 800 + 8, 784, 285, 0);
        rounded(fb, 10, 62, 780, 280, CARD, CARD, 0);
    }
    int on = R32(GEQ_VALUES + 0x2c * 13) & 255;
    u16 line = on ? CHOSEN_EDGE : C5(14, 14, 17), shade = on ? C5(7, 5, 10) : C5(5, 5, 7);
    int dx[3], dy[3], redrawn = 0;
    for (int band = 0; band < 3; band++) {
        int f = octaves(geq_bits(3 * band)), x = PLOT_X + (f - 1106) * PLOT_N / 2551;
        dx[band] = x < PLOT_X + 8 ? PLOT_X + 8 : x > PLOT_X + PLOT_N - 9 ? PLOT_X + PLOT_N - 9 : x;
        dy[band] = height(gain(f));
        dy[band] = dy[band] < PLOT_TOP + 8 ? PLOT_TOP + 8 : dy[band] > PLOT_END - 10 ? PLOT_END - 10 : dy[band];
    }
    int before = height(gain(1106)), here = before;
    for (int i = 0; i < PLOT_N; i++) {
        int x = PLOT_X + i, next = i + 1 < PLOT_N ? height(gain(1106 + (i + 1) * 2551 / PLOT_N)) : here;
        int a = (before + here) >> 1, b = (here + next) >> 1;     /* the curve joins the neighbouring columns */
        int from = a < here ? a : here, to = a > here ? a : here;
        from = b < from ? b : from;
        to = b > to ? b : to;
        u32 key = (u32)from << 20 ^ (u32)to << 10 ^ on;
        for (int band = 0; band < 3; band++)
            if ((u32)(x - dx[band] + 8) <= 16)
                key = key * 31 + (u32)(dy[band] * 32 + x - dx[band] + 8);
        volatile u16 *p = fb + x;
        if (fresh || seen[i] != key || !p[PLOT_TOP * 800] || !p[140 * 800] || !p[196 * 800] || !p[250 * 800] ||
            !p[(PLOT_END - 2) * 800]) {
            /* the frequencies 50, 100, 200, 500 Hz, 1, 2, 5, 10 kHz: lines every so many columns from 20 Hz */
            int upright = i == 101 || i == 178 || i == 254 || i == 356 || i == 433 || i == 509 || i == 611 || i == 687;
            column(fb + (PLOT_TOP - 2) * 800 + x, from, to, upright, line, shade);
            seen[i] = key;
            redrawn = 1;
        }
        before = here;
        here = next;
    }
    if (redrawn)
        for (int band = 0; band < 3; band++)
            dot(fb, dx[band], dy[band], line);
}

#define LH 0x1008cd00u                  /* the header module: +8 its font, +88 its header's drawing */
#define LH_END 0x1008e540u
#define LH_NUMBER (HOME_VIEW + 0x16c0)  /* the home view's preset number and name (text: +0 string), the edited dot and */
#define LH_NAME (HOME_VIEW + 0x16f0)    /* the snapshot number (pictures: +0x1d shown) */
#define LH_EDITED (HOME_VIEW + 0x1820)
#define LH_SNAPSHOT (HOME_VIEW + 0x18bc)

/* the home screen's header, with the screen's name in the preset's place, on a screen whose own title showed the
 * snapshot: 0 if the header module is not there. It reads the home view's widgets: they say this for the one call */
FAR static int home_header(u16 *fb, u32 title)
{
    u32 draw = R32(LH + 88), font = R32(LH + 8);
    if (draw <= LH || draw >= LH_END || !(draw & 1) || font != FONT || R32(font) != 0x3546414c || !title)
        return 0;
    u32 number = R32(LH_NUMBER), name = R32(LH_NAME);
    u8 edited = R8(LH_EDITED + 0x1d), snapshot = R8(LH_SNAPSHOT + 0x1d);
    R32(LH_NUMBER) = (u32)"";
    R32(LH_NAME) = title;
    R8(LH_EDITED + 0x1d) = 0;
    R8(LH_SNAPSHOT + 0x1d) = 1;
    ((void (*)(u16 *))draw)(fb);
    R32(LH_NUMBER) = number;
    R32(LH_NAME) = name;
    R8(LH_EDITED + 0x1d) = edited;
    R8(LH_SNAPSHOT + 0x1d) = snapshot;
    return 1;
}

/* the title bar on the other titled screens, the Command Center's cards, the tuner. The Command Center and the two
 * Assign screens (the home view under another title) have the home screen's header instead */
FAR static void titled(u16 *fb)
{
    place_titles();
    int command = R32(COMMAND_NODE) & 1, assign = 0;
    if (R32(HOME_VIEW) == 1)
        assign = R8(TITLES[3] + 0x2a) == 1 ? 3 : R8(TITLES[4] + 0x2a) == 1 ? 4 : 0;
    int other = (R32(GEQ_NODE) & 1) || (R32(RENAME_NODE) & 1);
    if (command || assign || other)
        if (other || !home_header(fb, command ? (u32)"Command Center" : R32(TITLES[assign])))
            title_bar(fb);
    if (command)
        command_cards(fb);
    if (R32(TUNER_NODE) & 1)
        tuner(fb);
    if (R32(GEQ_NODE) & 1)
        geq_curve(fb, fb != (u16 *)FB0);
}

FAR __attribute__((used)) static u32 lp_settings(u32 frame, u32 b, u32 c, u32 d)
{
    u32 result = ((u32 (*)(u32, u32, u32, u32))R32(VA + 72))(frame, b, c, d);
    if (frame == FB0 || frame == FB0 + FB_SIZE)
        settings_cards((u16 *)frame);
    return result;
}

#define ICONS 0x29a00000u               /* the block picture store in RAM (m4/focus_emmc.s): "HXPI", +4 u16 size, +6 u16
                                         * preset ids, +12 u16 pictures, +14 u16 sectors a picture, +144 u16 picture[id],
                                         * +1912 the NAM marker (a NAM preset id); the pictures from 5120 on */

/* the picture that the store's word at `word` names (its address and side), or 0; none with Block Pictures at Off */
FAR static u32 picture_at(u32 word, int *side)
{
    int s = *(volatile u16 *)(ICONS + 4);
    if (R32(ICONS) != 0x49505848u || s < 1 || s > 38 || pictures_off())
        return 0;
    u32 p = *(volatile u16 *)word;
    if (p >= *(volatile u16 *)(ICONS + 12))
        return 0;
    *side = s;
    return ICONS + 5120 + p * *(volatile u16 *)(ICONS + 14) * 512;
}

/* preset id's picture in the store (its address and side), or 0; the NAM block has none of its own */
FAR static u32 stored_picture(u32 id, int *side)
{
    if (id >= *(volatile u16 *)(ICONS + 6) || id == *(volatile u16 *)(ICONS + 1912))
        return 0;
    return picture_at(ICONS + 144 + 2 * id, side);
}

#define MODEL_TABLE 0x28134220u         /* the stock's models: a list per category and type (19 x 4) of 48-byte entries, */
#define MODEL_COUNTS 0x28134350u        /* +0xc u16 preset id, +0xe the name; and the lists' lengths */
#define NAME_X 524                      /* the model names, moved from 483 to make room for the pictures */
#define NAME_STOCK 483

static u32 named[8] __attribute__((section(".data"))) = { 0 };          /* each row's name, hashed, and its picture */
static u32 pictured[8] __attribute__((section(".data"))) = { 0 };

/* a NAM model's card picture (the title row's drawing of its type, made once into TR_CARDS), or 0 for any other id */
FAR static u32 nam_card(u32 id)
{
    static u8 made __attribute__((section(".data"))) = 0;
    u32 k = id == 380 ? 0 : id == 383 ? 1 : id == 516 ? 2 : id == 572 ? 3 : id == 768 ? 4 : 5;   /* title_row's order */
    if (k == 5)
        return 0;
    if (!made) {
        for (u32 j = 0; j < 5; j++)
            TR_CARD(j, TR_CARDS + 2592 * j);
        volatile u16 *to = (volatile u16 *)PEDAL_ROW + 36 * 2;      /* thumb() draws rows 2..33: four of the plain ones out */
        for (int j = 0; j < 36; j++)
            for (int i = 0; j != 3 && j != 12 && j != 21 && j != 22 && i < 36; i++)
                *to++ = ((volatile u16 *)PEDAL_CARD)[36 * j + i];
        made = 1;
    }
    return TR_CARDS + 2592 * k;
}

/* a list entry's picture: the store's for this preset id, else a NAM type's drawing, 0 for any other. The amp list's module calls
 * it (amp_list.py D_SPIC) for a capture without a picture of its own */
FAR __attribute__((used, noinline)) static u32 card_picture(u32 id, int *side)
{
    u32 at = stored_picture(id, side), card = at && *side == 36 ? 0 : nam_card(id);
    if (!card)
        return at;
    *side = 36;
    return card;
}

#ifdef NAM_RAIL
/* the NAM amp list's module (amp_list.py), through its veneers when the build has it: a capture's picture by its store
 * number, a row's whole name, an entry's name */
#define AL_VENEER 0x29fa1800u
#define AL_ON (R32(AL_VENEER) == 0xf000f8dfu)  /* ldr.w pc, [pc] */
#define AL_PIC(id, side, item) (((u32 (*)(u32, int *, u32, u32))(AL_VENEER + 8 + 1))((id), (side), 0, (item)))
#define AL_ROW(i, hash) (((u32 (*)(int, u32 *))(AL_VENEER + 16 + 1))((i), (hash)))
#define AL_PNAME (AL_VENEER + 24 + 1)
FAR static u32 entry_picture(u32 e, int *side)
{
    u32 id = *(volatile u16 *)(e + 12);
    return AL_ON ? AL_PIC(id, side, e) : card_picture(id, side);
}

FAR static u32 entry_name(u32 e)
{
    if (!AL_ON)
        return e + 14;
    register u32 r0 __asm__("r0");
    register u32 r4 __asm__("r4") = e;
    __asm__ volatile("blx %2" : "=r"(r0), "+r"(r4) : "r"(AL_PNAME) : "lr", "memory", "cc");
    return r0;
}
#else
#define entry_picture(e, side) card_picture(*(volatile u16 *)((e) + 12), (side))
#define entry_name(e) ((e) + 14)
#endif

/* entry e's card if it is a NAM block type (not a capture of the amp list's, which is tagged), or 0 */
FAR static u32 type_card(u32 e)
{
#ifdef NAM_RAIL
    if (AL_ON && R8(e + 0x2a) == 0xa1 && R8(e + 0x2b) == 0x5e)      /* m4/amp_list.s TAG0, TAG1 */
        return 0;
#endif
    return nam_card(*(volatile u16 *)(e + 12));
}

/* entry e's picture for a card, or 0: a NAM block type's is its card, whatever the store holds under its id */
FAR static u32 card_of(u32 e)
{
    int side = 0;
    u32 at = type_card(e);
    if (at)
        return at;
    at = entry_picture(e, &side);
    return side == 36 ? at : 0;
}

/* the picture of the first model called name (0: none), for a row that is no model of the list on show; a NAM block type's
 * is its card, whatever the store holds under its id, from any list's entry of that name (the first may be another list's,
 * whose id is not the model's) */
FAR static u32 picture_of_name(u32 name)
{
    int seen = 0, nam = R8(name) == 'N' && R8(name + 1) == 'A' && R8(name + 2) == 'M';
    u32 first = 0;
    for (int k = 0; k < 19 * 4; k++) {
        u32 e = R32(MODEL_TABLE + 4 * k), n = R32(MODEL_COUNTS + 4 * k);
        if ((e - 0x28000000 >= 0x1000000 && e - 0x10000000 >= 0x100000) || n > 200)    /* amps: local */
            continue;
        for (; n; n--, e += 48) {
            int j = 0;
            while (j < 25 && R8(name + j) && R8(e + 14 + j) == R8(name + j))
                j++;
            if (R8(name + j) || R8(e + 14 + j))
                continue;
            u32 card = nam ? type_card(e) : 0;
            if (card)
                return card;
            if (!seen) {
                first = card_of(e);
                seen = 1;
            }
            if (!nam)
                return first;
        }
    }
    return first;
}

/* rows 2..33 of a 36-pixel picture (0: none) on ground, from 4 pixels left of it up to the name: the stock leaves
 * parts of a name there that it once drew at its own place */
NEAR static void thumb(u16 *p, const volatile u16 *src, u16 ground)
{
    for (int j = 2; j < 34; j++, p += 800)
        for (int i = -4; i < 40; i++) {
            u16 v = src && (u32)i < 36 ? src[36 * j + i] : 0;
            p[i] = v ? v : ground;
        }
}

#define MIX(a, b) ((u16)((((a) & 0x7bde) >> 1) + (((b) & 0x7bde) >> 1) + ((a) & (b) & 0x0421)))

/* a 36-pixel picture at twice its size on ground, the pixels between its own halfway */
NEAR static void enlarge(u16 *p, const volatile u16 *src, u16 ground)
{
    for (int j = 0; j < 72; j++, p += 800)
        for (int i = 0; i < 72; i++) {
            int x = i >> 1, y = j >> 1, x1 = x + (i & 1 && x < 35), y1 = y + (j & 1 && y < 35);
            u16 a = src[36 * y + x], b = src[36 * y + x1], c = src[36 * y1 + x], d = src[36 * y1 + x1];
            a = a ? a : ground;
            b = b ? b : ground;
            c = c ? c : ground;
            d = d ? d : ground;
            u16 top = MIX(a, b), bottom = MIX(c, d);
            p[i] = MIX(top, bottom);
        }
}

static u32 clip_lo __attribute__((section(".data"))) = 0;      /* drawing leaves alone what lies outside these */
static u32 clip_span __attribute__((section(".data"))) = 0xffffffffu;   /* bytes from clip_lo: whole rows */
#define SHOWN(q) ((u32)(q) - clip_lo < clip_span)

NEAR static void plain(u16 *p, int w, int h, u16 c)
{
    for (int j = 0; j < h; j++, p += 800)
        if (SHOWN(p))
            for (int i = 0; i < w; i++)
                p[i] = c;
}

/* ink declared above tuner() */

#ifdef BROWSE
/* the 2 px border of a w x h box in dashes, 12 on and 8 off, the corners (r) open: from the middle of each side, so that
 * pixel, by which a card is known, is always in one; no stump under 6. Only where the box's own colour is */
FAR static void dashes(u16 *fb, int x, int y, int w, int h, int r, u16 colour, u16 under)
{
    for (int down = 0; down < 2; down++) {
        int length = down ? h : w, end = length / 2 - r;
        for (int i = r; i < length - r; i++) {
            int d = i < length / 2 ? length / 2 - 1 - i : i - length / 2, in = (d + 14) % 20 - 8;   /* in: along its dash */
            if (in < 0 || (d >= 6 && d - in + 6 > end))
                continue;
            for (int k = 0; k < 4; k++) {
                int j = k < 2 ? k : (down ? w : h) - 4 + k;
                volatile u16 *q = fb + (y + (down ? i : j)) * 800 + x + (down ? j : i);
                if (SHOWN(q) && *q == under)
                    *q = colour;
            }
        }
    }
}
#endif

/* a box faded half way to ground */
NEAR static void fade(u16 *p, int w, int h, u16 ground)
{
    for (int j = 0; j < h; j++, p += 800)
        for (int i = 0; i < w; i++)
            p[i] = MIX(p[i], ground);
}

/* the stock writes a model or type it cannot offer (no room left on the DSP) in this grey */
static int offered(u32 widget) { return (R32(widget + 0x1c) & 0xffffff) != 0x666666; }

/* a glyph's pixels (4 bits each, 8 a word) in ink over ground */
NEAR static void glyph(u16 *p, const volatile u32 *bits, int wide, int rows, u16 ground)
{
    for (int j = 0; j < rows; j++, p += 800, bits += (wide + 7) / 8)
        for (int k = 0; SHOWN(p) && k < wide; k++) {
            int v = (int)(bits[k >> 3] >> 4 * (k & 7) & 15);
            if (v)
                p[k] = blend(ground, ink, v);
        }
}

#define SNAPSHOT_SIZE 1                 /* the header font's atlas the grid writes with: condensed, all of ASCII */

/* the face written with: 0, the header font's condensed atlas; else an atlas laid out like it, its pixels' places
 * counted from its own start: the cards' smaller names (look_dial.h) */
/* lettering declared above tuner() */

/* the first of n characters at s that fit wide pixels, and their width */
FAR static int fits(u32 s, int n, int wide, int *width)
{
    u32 atlas = lettering ? lettering : FONT + R32(FONT + 24 + 4 * SNAPSHOT_SIZE);
    int k = 0, at = 0;
    for (; k < n; k++) {
        int c = R8(s + k), a = R8(atlas + 4 + 8 * (c >= 32 && c < 127 ? c - 32 : 31));
        if (at + a > wide)
            break;
        at += a;
    }
    *width = at;
    return k;
}

/* n characters at s in one line, its capitals' middle on row y, left end at x */
FAR static void line_of(u16 *fb, u32 s, int n, int x, int y, u16 ground)
{
    u32 atlas = lettering ? lettering : FONT + R32(FONT + 24 + 4 * SNAPSHOT_SIZE);
    u32 base = lettering ? lettering : FONT;
    int top = y - (lettering ? NAME_CENTRE : R8(FONT + 16 + SNAPSHOT_SIZE));
    for (int k = 0; k < n; k++) {
        int c = R8(s + k);
        u32 g = atlas + 4 + 8 * (c >= 32 && c < 127 ? c - 32 : 31);
        int row = top + R8(g + 2);
        if (row >= 0 && row + R8(g + 3) <= 480 && x >= 0 && x + R8(g + 1) <= 800)
            glyph(fb + row * 800 + x, (const volatile u32 *)(base + R32(g + 4)), R8(g + 1), R8(g + 3), ground);
        x += R8(g);
    }
}

#define PICTURE_Y 8                     /* a card's picture from its top, and its name's lines: always the same rows */
#define NAME_LINE 95
#define NAME_NEXT 21

/* a model's name centred under its picture in the smaller face, in a second line if it must (cut at a space), what does
 * not fit left off */
FAR static void card_name(u16 *fb, u32 s, int x, int y, u16 ground)
{
    int n = 0, width, cut = 0;
    if (R32(FONT) != 0x3546414c)
        return;
    while (n < 25 && R8(s + n))
        n++;
    lettering = (u32)name_font;
    int most = fits(s, n, 138, &width), first = n, from = n;
    if (most < n) {
        for (int k = 1; k <= most; k++)
            if (R8(s + k) == ' ')
                cut = k;
        first = cut ? cut : most;
        from = cut ? cut + 1 : most;
        fits(s, first, 138, &width);
    }
    line_of(fb, s, first, x + 73 - width / 2, y + NAME_LINE, ground);
    if (from < n) {
        int second = fits(s + from, n - from, 138, &width);
        line_of(fb, s + from, second, x + 73 - width / 2, y + NAME_LINE + NAME_NEXT, ground);
    }
    lettering = 0;
}

/* row i's name, hashed, and its picture, looked up when the name changes; 0: no name */
FAR static u32 row_name(int i, u32 *hash)
{
#ifdef NAM_RAIL
    if (AL_ON)
        return AL_ROW(i, hash);
#endif
    u32 s = R32(MODELS + 0x30 * i), h = 5381 + (pictures_off() << 20);     /* (another picture then) */
    if (s - 0x28000000 >= 0x2000000)
        return 0;
    for (int j = 0; j < 26 && R8(s + j); j++)
        h = h * 33 + R8(s + j);
    if (named[i] != h) {
        named[i] = h;
        pictured[i] = picture_of_name(s);
    }
    *hash = h;
    return s;
}

FAR static u32 favorite_picture(int row);
FAR static int listed(int *type);

/* row i's picture: its own model's, as many models share a name (mono and stereo, an amp alone and with its cab, one IR and
 * two); by its name (row_name) only while the row does not show the list's model at its place */
FAR __attribute__((used, noinline)) static u32 row_picture(int i)
{
    int type, cat = listed(&type), column = R8(KEYS_VIEW + 0x43), at = R8(KEYS_VIEW + 0x49) + i;
    if (column > OUTPUTS)                       /* the favorites, and one to replace */
        return favorite_picture(at);
    if (column < SPLITS && cat >= 0 && at < (int)R32(MODEL_COUNTS + 4 * (4 * cat + type))) {
        u32 e = R32(MODEL_TABLE + 4 * (4 * cat + type)) + 48 * at, s = R32(MODELS + 0x30 * i);
        int j = 0;
        while (j < 25 && R8(s + j) && R8(e + 14 + j) == R8(s + j))
            j++;
        if (R8(e + 14 + j) == R8(s + j))
            return card_of(e);
    }
    return pictured[i];
}

static SLOW u8 row_pictures[2] = { 0, 0 };      /* the rows whose picture is in each frame, a bit each */

/* each shown model's picture at the left of its card. A row the stock hides (the joystick out of the models, a shorter list)
 * takes its picture along: the card's wipe takes only the card's own colours. In both frames: each finished one is copied
 * into the other. The pickers' lists have none: nothing to wipe there */
FAR static void model_pictures(u16 *fb)
{
    int n = (u32)fb != FB0, column = R8(KEYS_VIEW + 0x43);
    for (int i = 0; i < 8; i++) {
        u16 e, ground = model_ground(2, i, &e), *at = fb + (24 + 39 * i) * 800 + 484;
        u8 row = (u8)(1 << i);
        u32 hash;
        if (!ground && row_pictures[n] & row) {
            row_pictures[n] &= (u8)~row;
            if (column < SPLITS || column > OUTPUTS)
                thumb(at, 0, 0);
        }
        if (ground && row_name(i, &hash)) {
            row_pictures[0] |= row;
            row_pictures[1] |= row;
            u32 picture = row_picture(i);
            thumb(at, (const volatile u16 *)(picture == PEDAL_CARD ? PEDAL_ROW : picture), ground);
            if (!offered(MODELS + 0x30 * i))
                fade(at, 36, 32, ground);
        }
    }
}

/* the stock's names of a category's types, 26 bytes each, and how many it has: read for while it takes them away */
#define TYPE_NAMES 0x281344ccu
#define TYPE_COUNTS 0x28134480u
#define CATEGORY_COUNT 19
#define FAVORITES 1                     /* the Favorites' category: its models are the favorites' own */

#define FITS 0x28                       /* in a model's entry: the stock's own answer, 0 when the DSP has no room */
#define TYPE_BITS 0x284e6660u           /* 19 words a DSP, a bit for each of a category's types with room for one */

FAR static int type_fits(int cat, int type)
{
    u32 which = 0, dsp = (SEL_BLOCK(&which) & 0xff) / 20;
    return R32(TYPE_BITS + 4 * (19 * (dsp & 1) + cat)) >> type & 1;
}

/* the category and type the list is at, for the selected block's DSP */
FAR static int listed(int *type)
{
    u32 which = 0;
    SEL_BLOCK(&which);
    int dsp = which & 0xff, cat = R8(KEYS_VIEW + 0x4f + dsp);
    *type = R8(KEYS_VIEW + 0x51 + dsp);
    return cat < CATEGORY_COUNT && *type < 4 ? cat : -1;
}

static u32 carded[2][8] __attribute__((section(".data"))) = { { 0 } };  /* what each frame's grid card shows */

static SLOW u8 favorite_cat = 0;        /* the category of the last favorite_entry() */

/* a favorite's model (the row's place in the favorites): its entry in the model table, or 0 */
FAR static u32 favorite_entry(int row)
{
    volatile u32 out[16];
    for (int k = 0; k < 16; k++)
        out[k] = 0;
    if (row < 0 || row >= FAVORITE_COUNT)
        return 0;
    ((void (*)(u32, int, volatile u32 *))0x280b21d1)(((u32 (*)(void))0x280b2dd9)(), row, out);
    u32 cat = ((volatile u8 *)out)[12], type = ((volatile u8 *)out)[13], at = out[4];
    if (cat >= CATEGORY_COUNT || type >= 4 || at >= R32(MODEL_COUNTS + 4 * (4 * cat + type)))
        return 0;
    favorite_cat = (u8)cat;
    return R32(MODEL_TABLE + 4 * (4 * cat + type)) + 48 * at;
}

/* title_row.s tr_shows (r0 = a NAM block's preset id, r1 = its Model - 1): r1, or -1 when that number's picture is not this
 * block's */
FAR static u32 capture_shown(u32 id, u32 n)
{
    register u32 r0 __asm__("r0") = id;
    register u32 r1 __asm__("r1") = n;
    __asm__ volatile("blx %2" : "+r"(r0), "+r"(r1) : "r"(TR_STATE + 20 + 1) : "r2", "r3", "r12", "lr", "cc", "memory");
    return r1;
}

/* a favorite's picture (the row's place in the favorites), whatever it is called: a NAM block's its capture's, as the chain's
 * tile has it, by the Model saved in the favorite, else its type's drawing */
FAR static u32 favorite_picture(int row)
{
    u32 e = favorite_entry(row), id = e ? *(volatile u16 *)(e + 12) : 0, card = nam_card(id), at;
    int side = 0;
    if (!card) {
        at = e ? stored_picture(id, &side) : 0;
        return side == 36 ? at : 0;
    }
    u32 record = ((u32 (*)(void))0x280b2dd9)() + 0x150 * row + 0x2c;    /* the block's: +18 its first parameter's kind, 2 */
    u32 n = R8(record + 18) == 2 ? capture_shown(id, R32(record + 19) - 1) : ~0u;       /* a whole number, then its value */
    at = n < 128 && *(volatile u16 *)(ICONS + 1912) ? picture_at(ICONS + 1920 + 2 * n, &side) : 0;
    return at && side == 36 ? at : card;
}

#ifdef NAM_RAIL
/* ---- NAM as a row of its own in the grid's category rail (the NAM_AMP_LIST builds' far part) ------------------------
 * The stock keeps seeing category 12 (Amp), type 2 (NAM): the row "NAM" is that state, the row "Amp" category 12 with
 * type 0 or 1. The rail has 20 rows, NAM right after Amp; they are written into the stock's eight category widgets
 * before each of the list's paints, from a first row of our own (nam_top), with the stock's own setters. Nothing is
 * stored in the view's words the stock reads, nothing in a preset. The joystick (keys and turn) moves between Amp and
 * NAM by the stock's own keys (into the types, a type up or down, back). On NAM the bar shows tabs, one a part of the
 * list. With the picture store's kind table the amp list writes the captures by group (each entry's group at +0x27):
 * Amps, Amp+Cab, Pedals, Other (the captures of other or unknown kind, then the block types), all four tabs shown;
 * without it the Lite captures, then the Pedal captures, then the block types: Amps, Pedals, Blocks, a tab with nothing
 * in it not shown. A tab shows its own part only: with the joystick on the models the folder's pointer and count words
 * are that part's (nam_window), so the stock's keys, turn, pages, refresh and pick all see that part as the list (the
 * amp list takes the index in it); off the models, or the list closed, they are the whole list's again. In the bar the
 * cards are the highlighted tab's first eight. Only with the grid: the list view is the stock's, the whole list */
#define NAM_ROW 13                      /* the rail's row of NAM; the categories after Amp one row lower */
#define RAIL_ROWS 20
#define TAG0 0xa1                       /* an amp list entry's mark (+0x2a, +0x2b) */
#define TAG1 0x5e
#define PEDAL_PID 768                    /* the NAM Pedal's preset id: its captures' entries carry it */
#define KIND_AT 0x27                    /* an amp list entry's group, 1..4, with the kind table; 0 without */
#define TABS_NAM 5                      /* the tabs by group (0..3) and, without the kind table, Blocks (4) */
#define CAT_INFO 0x280f87d4u            /* the stock's categories, 0x2c each: the name, +0x1c / +0x20 the colour with and
                                         * without room, +0x24 / +0x28 the picture */
#define NAM_SLOW __attribute__((section(".far.data")))

static u32 nam_top NAM_SLOW = 0;            /* the rail's first row shown */
static u32 nam_stock_top NAM_SLOW = 0xff;   /* the stock's first category shown, as last seen */
static u32 nam_tab NAM_SLOW = 1;            /* the tab the joystick is on, in the bar, and the one the models show */
static u32 nam_keep NAM_SLOW = 0;           /* 1: the list opened on a NAM block: nam_tab is its entry's */
static u32 nam_win_e NAM_SLOW = 0;          /* the whole list's pointer while the folder's words are a tab's part; 0 */
static u32 nam_win_n NAM_SLOW = 0;          /* its count, and where the part starts */
static u32 nam_win_first NAM_SLOW = 0;
#define NAM_PTR (MODEL_TABLE + 4 * (4 * AMP_CAT + NAM_TYPE))
#define NAM_CNT (MODEL_COUNTS + 4 * (4 * AMP_CAT + NAM_TYPE))
static const char nam_label[4] __attribute__((section(".far.rodata"))) = "NAM";
static const char nam_none[25] __attribute__((section(".far.rodata"))) = "No captures of this kind";
static const char nam_tab_names[TABS_NAM][8] __attribute__((section(".far.rodata"))) =
    { "Amps", "Amp+Cab", "Pedals", "Other", "Blocks" };

FAR static int rail_row(int cat, int type)
{
    return cat < AMP_CAT ? cat : cat == AMP_CAT ? (type == NAM_TYPE ? NAM_ROW : AMP_CAT) : cat + 1;
}

FAR static int rail_cat(int row)
{
    return row <= AMP_CAT ? row : row == NAM_ROW ? AMP_CAT : row - 1;
}

/* a category's room bits on the selected block's DSP, as the stock reads them (a bit a type) */
FAR static u32 room_bits(int cat)
{
    u32 which = 0, dsp = (SEL_BLOCK(&which) & 0xff) / 20;
    return R32(TYPE_BITS + 4 * (19 * (dsp & 1) + cat));
}

FAR static int row_fits(int row)
{
    int cat = rail_cat(row);
    if (cat == 0)
        return 1;                       /* None: the stock draws it bright either way */
    if (cat == FAVORITES)
        return ((u32 (*)(u32))0x280b2115)(((u32 (*)(void))0x280b2dd9)()) != 0;
    u32 bits = room_bits(cat);
    return cat != AMP_CAT ? bits != 0 : row == NAM_ROW ? (int)(bits >> NAM_TYPE & 1) : (bits & 3) != 0;
}

FAR static int same_text(u32 a, u32 b)
{
    for (int j = 0; j < 26; j++) {
        if (R8(a + j) != R8(b + j))
            return 0;
        if (!R8(a + j))
            return 1;
    }
    return 1;
}

/* the rail's eight widgets as the 20 rows from nam_top have them (before a paint; the stock fills them its own way) */
FAR static void nam_rail(void)
{
    int column = R8(KEYS_VIEW + 0x43), type, cat = listed(&type);
    if (!GRID || (column > 2 && column != 6) || cat < 0)
        return;
    int now = rail_row(cat, type), stock_top = R8(KEYS_VIEW + 0x47), top = (int)nam_top;
    if ((u32)stock_top != nam_stock_top) {      /* the stock turned its page: ours from the same category */
        nam_stock_top = (u32)stock_top;
        top = stock_top <= AMP_CAT ? stock_top : stock_top + 1;
    }
    if (now < top)
        top = now;
    if (now > top + 7)
        top = now - 7;
    top = top > RAIL_ROWS - 8 ? RAIL_ROWS - 8 : top < 0 ? 0 : top;
    nam_top = (u32)top;
    u32 names = KEYS_VIEW + 0xbd4, pictures = KEYS_VIEW + 0x50c;
    ((void (*)(void))0x2808ee39)();
    for (int k = 0; k < 8; k++) {
        int row = top + k, c = rail_cat(row), fits = row_fits(row), chosen = row == now;
        u32 info = CAT_INFO + 0x2c * c, text = row == NAM_ROW ? (u32)nam_label : info, w = CATEGORIES + 0x30 * k;
        u32 colour = R32(info + (fits ? 0x1c : 0x20)), s = R32(w);
#ifdef NAM_VIOLET
        if (row == NAM_ROW)                     /* NAM's row in violet: its pill, tabs and chosen card follow (colours()) */
            colour = fits ? VIOLET : VIOLET_DIM;
#endif
        if (s - 0x28000000 < 0x2000000 && same_text(s, text) && ((R32(w + 0x1c) ^ colour) & 0xffffff) == 0 &&
            (R8(w + 0x18) == BOLD) == chosen)
            continue;
        ((void (*)(u32, int, u32))0x2808e8ad)(pictures, k, R32(info + (fits ? 0x24 : 0x28)));
        ((void (*)(u32, int, u32))0x2808e391)(names, k, text);
        ((void (*)(u32, int, u32))0x2808e3c5)(names, k, colour);
        if (chosen)
            ((void (*)(u32, int))0x2808e3f5)(names, k);
    }
    ((void (*)(void))0x2808ee45)();
}

/* a joystick press as the stock's key routine gets one */
FAR static void nam_press(u32 view, int key)
{
    volatile u32 e[2];
    e[0] = 1u | (u32)key << 8;
    e[1] = 1;
    ((void (*)(u32, u32))KEYS_STOCK)((u32)e, view);
}

/* between Amp and NAM in the categories' column, by the stock's keys: into the types (where the stock starts on the
 * first), a type down (or up), then back (LEFT) or on into that type's models (RIGHT) */
FAR static void nam_switch(u32 view, int to_nam, int then)
{
    int type;
    nam_press(view, RIGHT);
    if (R8(view + 0x43) != 1)
        return;
    for (int k = 0; k < 2; k++) {
        listed(&type);
        if (to_nam ? type == NAM_TYPE : type == 0)
            break;
        nam_press(view, to_nam ? DOWN : UP);
    }
    if (then)
        nam_press(view, then);
}

FAR static int nam_ours(u32 m)
{
    return R8(m + 0x2a) == TAG0 && R8(m + 0x2b) == TAG1;
}

/* the whole list (while a tab's part is shown, the words it had); 0: none */
FAR static int nam_full(u32 *e)
{
    u32 p = nam_win_e ? nam_win_e : R32(NAM_PTR);
    int n = (int)(nam_win_e ? nam_win_n : R32(NAM_CNT));
    if ((p - 0x28000000 >= 0x1000000 && p - 0x10000000 >= 0x100000) || n <= 0 || n > 200)
        return 0;
    *e = p;
    return n;
}

/* the list is by kind: its first entry is a capture with a group (the amp list puts the captures first) */
FAR static int nam_by_kind(u32 e)
{
    return nam_ours(e) && R8(e + KIND_AT) - 1u < 4;
}

/* an entry's tab: by kind, its group - 1 (a block type: Other); else 0 a Lite capture, 2 a Pedal capture, 4 a block */
FAR static int nam_part(u32 m, int kind)
{
    if (!nam_ours(m))
        return kind ? 3 : 4;
    if (kind)
        return R8(m + KIND_AT) - 1u < 4 ? R8(m + KIND_AT) - 1 : 3;
    return *(volatile u16 *)(m + 12) == PEDAL_PID ? 2 : 0;
}

/* where each tab's entries start in the whole list (-1: none) and how many (the amp list writes them by tab, so each
 * tab's are together), whether by kind; the list's length */
FAR static int nam_parts(int *first, int *count, int *kind)
{
    u32 e;
    int n = nam_full(&e);
    for (int t = 0; t < TABS_NAM; t++)
        first[t] = -1, count[t] = 0;
    *kind = 0;
    if (!n)
        return 0;
    *kind = nam_by_kind(e);
    for (int i = n - 1; i >= 0; i--) {
        int t = nam_part(e + 48 * i, *kind);
        first[t] = i;
        count[t]++;
    }
    return n;
}

/* a tab in the bar: by kind the four always, else those with entries */
FAR static int nam_shown(int t, const int *count, int kind)
{
    return kind ? t < 4 : t < TABS_NAM && count[t] > 0;
}

/* the tab the models open on with no capture of the block's to show: Amp+Cab by kind, else the first with entries */
FAR static int nam_default(const int *count, int kind)
{
    int t = 0;
    if (kind)
        return 1;
    while (t < TABS_NAM - 1 && count[t] <= 0)
        t++;
    return t;
}

/* nam_tab if the bar shows it, else the default */
FAR static int nam_tab_now(const int *count, int kind)
{
    return nam_shown((int)nam_tab, count, kind) ? (int)nam_tab : nam_default(count, kind);
}

/* the model list's choices on NAM (each DSP's on the folder) and its first shown, as indexes moved by `by` in a list
 * of n; one outside: the first */
FAR static void nam_shift(u32 view, int by, int n)
{
    u32 which = 0;
    SEL_BLOCK(&which);
    for (int d = 0; d < 2; d++) {
        if (R8(view + 0x4f + d) != AMP_CAT || R8(view + 0x51 + d) != NAM_TYPE)
            continue;
        int c = (int)R32(view + 0x54 + 4 * d) + by;
        c = c < 0 || c >= n ? 0 : c;
        R32(view + 0x54 + 4 * d) = (u32)c;
        if ((int)(which & 0xff) == d)
            R8(view + 0x49) = (u8)nam_page(by < 0 ? (c & ~3) : R8(view + 0x49) + by, c);
    }
}

/* the folder's words: tab t's part of the list (t < 0, or a tab with nothing: the whole list), the choices moved with
 * them. Smaller count first and larger after (a reader in between finds whole entries) */
FAR static void nam_window(u32 view, int t)
{
    if (nam_win_e) {
        int by = (int)nam_win_first, n = (int)nam_win_n;
        R32(NAM_PTR) = nam_win_e;
        __asm__ volatile("dmb" ::: "memory");
        R32(NAM_CNT) = (u32)n;
        nam_win_e = 0;
        nam_shift(view, by, n);
    }
    int first[TABS_NAM], count[TABS_NAM], kind;
    if (t < 0 || t >= TABS_NAM || !nam_parts(first, count, &kind) || count[t] <= 0)
        return;
    u32 e = R32(NAM_PTR);
    nam_win_first = (u32)first[t];
    nam_win_n = R32(NAM_CNT);
    R32(NAM_CNT) = (u32)count[t];
    __asm__ volatile("dmb" ::: "memory");
    R32(NAM_PTR) = e + 48 * (u32)first[t];
    nam_win_e = e;
    nam_shift(view, -first[t], count[t]);
}

/* the tab of the model chosen on NAM (the whole list's entry; with a part shown, that part's tab) */
FAR static int nam_chosen_part(u32 view)
{
    u32 which = 0, e;
    SEL_BLOCK(&which);
    if (nam_win_e)
        return (int)nam_tab;
    int n = nam_full(&e);
    u32 at = R32(view + 0x54 + 4 * (which & 0xff));
    if (!n || at >= (u32)n)
        return -1;
    return nam_part(e + 48 * at, nam_by_kind(e));
}

/* the first model shown on NAM's page with `chosen` on it, from `top` as the grid would turn it: never past the stock's
 * own limit (N - 8 from nine models on, 0 below; 0x280c921c), and the stock's own last page (N - 8) whenever the page
 * would show the list's last four. A block-model notice the list did not cause (the engine the Full's pick adds on path
 * 2) makes the stock place its page again by its own rule: for the Full (always the fourth from the end) that is N - 8,
 * so a page already there does not move under the grid */
FAR static int nam_page(int top, int chosen)
{
    int n = MODEL_COUNT(AMP_CAT, NAM_TYPE);
    if (n <= 8)
        return 0;
    if (chosen >= n - 8 && top > n - 12)
        return n - 8;
    return top > n - 8 ? n - 8 : top;
}

/* the tab NAM's preview shows: in the bar the highlighted one; on the rail (NAM highlighted) the one going right
 * opens (nam_keys): the block's own after the list opened on it, else the default */
FAR static int nam_preview_tab(int column, const int *count, int kind)
{
    return column == 0 && !nam_keep ? nam_default(count, kind) : nam_tab_now(count, kind);
}

/* the cards with the joystick in NAM's bar, or on NAM in the rail: that tab's first ones (nam_preview_tab), from the
 * whole list's entry *top on, *n of them (0: an empty tab); the cards only, nothing chosen or picked */
FAR static void nam_bar_cards(int column, int *top, int *n)
{
    int first[TABS_NAM], count[TABS_NAM], kind;
    *top = *n = 0;
    if (!nam_parts(first, count, &kind))
        return;
    int t = nam_preview_tab(column, count, kind);
    if (count[t] > 0)
        *top = first[t], *n = count[t];
}

/* The list shown on a NAM block: the stock chose the first entry with the block's preset id (0x280c921c, by
 * 0x2814868c), the first capture of that block type, as every capture of a type shares its id. Ours: the capture whose
 * number is the block's Model (knob 0, read as the block title reads it: 0x2813aab9), of the same block type (the three
 * Lite versions count as one); none
 * stored at that Model: the plain block's entry, as the stock would choose with no capture before it. Only the chosen
 * entry and the first shown move (nothing is picked: the block keeps its model), then the stock's own refresh after a
 * place (0x280c9acc, as its notice does) and a paint. In the grid on the entry's tab, in the list view in the whole list.
 * Any other list, or a chosen entry not a capture: as the stock left it */
#define NAM_PARAM ((void (*)(u32, u32, void *, void *))0x2813aab9)
#define NAM_PRESET ((u32 (*)(void))0x28114a1d)
#define NAM_DESC ((int (*)(u32, u32, void *))0x28148ccd)    /* (preset, block, out: 52 bytes): the block's model */
#define NAM_VIEW 0x28188eb8u

FAR static void nam_place(u32 view, int dsp, int moved);

/* a preset id, A2 Lite's for Lite 16 / 14: a number's entry carries its first version's, the block may be on another
 * (the Version knob) */
FAR static u32 nam_one(u32 pid)
{
    return pid == 516 || pid == 572 ? 380 : pid;
}

/* the capture at the block's Model among the n entries from e, in any of its Lite versions (pid: the block's preset id);
 * none: the plain block's entry, else `chosen` */
FAR static int nam_at_model(u32 e, int n, int chosen, u32 pid, u32 id)
{
    u32 q[6];
    for (int k = 0; k < 6; k++)
        ((volatile u32 *)q)[k] = 0;
    ((volatile u32 *)q)[0] = 0xfffffffeu;
    NAM_PARAM(NAM_PRESET(), id, q, q + 3);
    u32 model = ((volatile u32 *)q)[3] >> 8 | (u32)((volatile u8 *)q)[16] << 24;
    int plain = chosen;
    for (int i = n - 1; i >= 0; i--) {
        u32 m = e + 48 * i;
        if (*(volatile u16 *)(m + 12) == pid && !nam_ours(m))
            plain = i;
    }
    for (int i = 0; i < n; i++) {
        u32 m = e + 48 * i;
        if (nam_one(*(volatile u16 *)(m + 12)) == nam_one(pid) && nam_ours(m) && model - 1 < 128 && R8(m + 0x29) == model)
            return i;
    }
    return plain;
}

/* the loaded model's entry in the whole list (shown: no tab's part), -1: not a NAM block, or a dual one's half. By its
 * preset id: the place the stock's description gives is one in the tab it was loaded from */
FAR static int nam_loaded(u32 id)
{
    u32 d[13], e;
    for (int k = 0; k < 13; k++)
        ((volatile u32 *)d)[k] = 0;
    int n = nam_full(&e);
    if (NAM_DESC(NAM_PRESET(), id, d) < 0 || (d[0] & 0xff) || (d[3] & 0xffff) != (AMP_CAT | NAM_TYPE << 8))
        return -1;
    u32 pid = d[0] >> 8 & 0xffff;
    int first = -1;
    for (int i = n - 1; i >= 0; i--)
        if (*(volatile u16 *)(e + 48 * i + 12) == pid)
            first = i;
    return nam_at_model(e, n, first, pid, id);
}

FAR __attribute__((used, noinline)) static void nam_open(void)
{
    u32 which = 0, view = NAM_VIEW, id = SEL_BLOCK(&which);
    int dsp = which & 0xff, first[TABS_NAM], count[TABS_NAM], kind;
    int none = dsp < 2 && R32(view + 0x54 + 4 * dsp) == 0xff;
    nam_window(view, -1);                       /* (as the list closed) */
    if (none)                                   /* Browsing's highlight goes back from another tab (browse_picker.c */
        ((void (*)(u32))0x280c921d)(view);      /* bp_home): the stock's choice first, as when the list opens */
    nam_keep = 0;
    nam_parts(first, count, &kind);
    nam_tab = (u32)nam_default(count, kind);
    if (dsp > 1 || R8(view + 0x4f + dsp) != AMP_CAT || R8(view + 0x51 + dsp) != NAM_TYPE)
        return;
    u32 e;
    int n = nam_full(&e), chosen = (int)R32(view + 0x54 + 4 * dsp);
    if (!n || chosen < 0 || chosen >= n)
        return;
    chosen = nam_at_model(e, n, chosen, *(volatile u16 *)(e + 48 * chosen + 12), id);
    nam_tab = (u32)nam_part(e + 48 * chosen, kind);  /* the block's entry: its tab */
    nam_keep = 1;
    int moved = chosen != (int)R32(view + 0x54 + 4 * dsp);
    R32(view + 0x54 + 4 * dsp) = (u32)chosen;
    nam_place(view, dsp, moved);
}

/* the chosen entry placed (moved: another than the stock's), on the models the tab's part with it; then, when either,
 * the stock's own refresh after a place (0x280c9acc, as its notice does) and a paint. Nothing is picked */
FAR static void nam_place(u32 view, int dsp, int moved)
{
    int chosen = (int)R32(view + 0x54 + 4 * dsp), n = MODEL_COUNT(AMP_CAT, NAM_TYPE);
    if (GRID && R8(view + 0x43) == 2)
        nam_window(view, (int)nam_tab);
    else if (moved)                             /* the list view: the stock's own rule (0x280c921c) */
        R8(view + 0x49) = (u8)(GRID ? nam_page(chosen & ~3, chosen) : n <= 8 || chosen < 4 ? 0 : chosen > n - 4 ? n - 8 : chosen - 4);
    if (!moved && !nam_win_e)
        return;
    ((void (*)(u32))0x280c9acd)(view);
    ((void (*)(int, int))0x2808a061)(1, 0);
}

/* before each of the list's paints: the folder's words the whole list's off NAM's models (any way the joystick left
 * them), the tab's part on them (any way it came there: the tab of the choice) */
FAR static void nam_sync(void)
{
    int type, cat = listed(&type), on = GRID && R8(KEYS_VIEW + 0x43) == 2 && cat == AMP_CAT && type == NAM_TYPE;
    if (on && !nam_win_e) {
        int t = nam_chosen_part(KEYS_VIEW);
        if (t >= 0) {
            nam_tab = (u32)t;
            nam_window(KEYS_VIEW, t);
        }
    } else if (!on && nam_win_e) {
        nam_window(KEYS_VIEW, -1);
    }
}

/* the list closed (and the home view's paint, in case): the whole list */
FAR __attribute__((used)) static void nam_closed(void)
{
    if (nam_win_e)
        nam_window(NAM_VIEW, -1);
}

/* into NAM's models on tab t (the bar's down, the rail's right): the part first, then the stock's keys. From the rail
 * the stock's way in takes the choice placed (the block's own entry in that tab, else its first) and picks it; from the
 * bar the tab's first is picked by the stock's own step onto it (a one-entry part: the step from the entry after it,
 * the part one longer for that step), the block's own entry, in its own tab, only placed. Not on the models after (no room): the whole
 * list again */
FAR static void nam_into(u32 view, int t, int from_rail)
{
    u32 which = 0, e, id = SEL_BLOCK(&which);
    u32 at = view + 0x54 + 4 * (which & 0xff), last = view + (which & 0xff);
    nam_window(view, -1);
    int own = nam_keep ? nam_loaded(id) : -1;   /* (nam_tab is the bar's by now, the choice maybe one browsed to) */
    int keep = own >= 0 && nam_full(&e) && nam_part(e + 48 * own, nam_by_kind(e)) == t;
    /* the stock's way in, onto a type other than the last it picked from (+0x4b / +0x4d, a byte a DSP), picks that
     * type's first offered model itself: the part's first, so the step onto it would pick it a second time */
    int picks = R8(last + 0x4b) != AMP_CAT || R8(last + 0x4d) != NAM_TYPE;
    nam_tab = (u32)t;
    nam_window(view, t);
    u32 to = keep && nam_win_e ? (u32)own - nam_win_first : 0;  /* (the block's entry, in the part) */
    if (from_rail) {
        R32(at) = to;                           /* the stock's way in takes (and picks) the choice there */
        R8(view + 0x49) = (u8)nam_page((int)to & ~3, (int)to);
        nam_switch(view, 1, RIGHT);
    } else {
        nam_press(view, RIGHT);
    }
    if (R8(view + 0x43) != 2) {
        nam_window(view, -1);
        return;
    }
    if (!from_rail && !keep && nam_win_e && !picks) {   /* down from the bar: onto the tab's first by the stock's step */
        u32 n = R32(NAM_CNT), grow = n == 1 && nam_win_first + 1 < nam_win_n;
        if (n >= 2 || grow) {
            volatile u32 e[2];
            e[0] = 1u | (u32)UP << 8;
            e[1] = 1;
            if (grow)
                R32(NAM_CNT) = 2;
            move(KEYS_STOCK, (u32)e, view, UP, at, 1, 0);
            if (grow) {
                R32(NAM_CNT) = 1;
                R32(at) = 0;
                R8(view + 0x49) = 0;
                ((void (*)(u32))0x280c9acd)(view);
            }
            return;
        }
    }
    if (R32(at) != to && to < R32(NAM_CNT)) {   /* the stock's way in chose by its own rule: ours, nothing picked */
        R32(at) = to;
        R8(view + 0x49) = (u8)nam_page((int)to & ~3, (int)to);
        ((void (*)(u32))0x280c9acd)(view);
        ((void (*)(int, int))0x2808a061)(1, 0);
    }
}

/* the joystick on the rail and the bar around Amp and NAM; 1: done here. turn: the joystick's turn (stays in the bar).
 * The bar's tabs are ours alone: a tab change that presses no stock key asks for the paint itself */
FAR static int nam_keys(u32 view, int key, int col, int cat, int type, int turn)
{
    if (!GRID || key < UP || (key > RIGHT && key != JOY_PRESS))
        return 0;
    int nam = cat == AMP_CAT && type == NAM_TYPE;
    u32 bits = room_bits(AMP_CAT);
    if (col == 0 && (key == UP || key == DOWN)) {
        if (cat == AMP_CAT && !nam && key == DOWN && (bits >> NAM_TYPE & 1)) {
            nam_switch(view, 1, LEFT);
            return 1;
        }
        if (nam && key == UP && (bits & 3)) {
            nam_switch(view, 0, LEFT);
            return 1;
        }
        nam_press(view, key);
        int now, at = listed(&now);
        if (at == AMP_CAT && cat != AMP_CAT && (bits >> NAM_TYPE & 1) && (key == UP || !(bits & 3)))
            nam_switch(view, 1, LEFT);  /* up from below lands on NAM; down onto Amp with no room for its types too */
        return 1;
    }
    /* right: into NAM's models (the stock's way in starts on the first type), on the block's tab, else the default; an
     * empty one: its bar. The press: that tab in the bar, as the stock's press goes into every other row's bar (the
     * stock's own would open Amp's, Guitar and Bass) */
    if (col == 0 && nam && (key == RIGHT || key == JOY_PRESS)) {
        int first[TABS_NAM], count[TABS_NAM], kind;
        nam_parts(first, count, &kind);
        int t = nam_keep ? nam_tab_now(count, kind) : nam_default(count, kind);
        if (count[t] > 0 && key == RIGHT) {
            nam_into(view, t, 1);
        } else {
            nam_tab = (u32)t;
            nam_switch(view, 1, 0);
        }
        return 1;
    }
    if (col == 1 && cat == AMP_CAT && !nam)
        return key == RIGHT && (type >= 1 || !(bits >> 1 & 1));     /* nothing right of Bass here */
    if (col == 1 && nam) {
        int first[TABS_NAM], count[TABS_NAM], kind;
        nam_parts(first, count, &kind);
        int t = nam_tab_now(count, kind);
        if (key == LEFT || key == RIGHT) {
            int step = key == LEFT ? -1 : 1, to = t + step;
            while (to >= 0 && to < TABS_NAM && !nam_shown(to, count, kind))
                to += step;
            if (to >= 0 && to < TABS_NAM)
                t = to;
            else if (key == LEFT && !turn)
                nam_press(view, LEFT);  /* left of the first tab: the rail, on NAM */
        } else if ((key == DOWN || key == JOY_PRESS) && count[t] > 0) {
            nam_into(view, t, 0);       /* into the tab's models (an empty tab: nothing); the press as down */
            return 1;
        }
        if ((u32)t != nam_tab) {        /* the bar's highlight moved: no stock key asks for that paint, so ask here */
            nam_tab = (u32)t;
            ((void (*)(int, int))0x2808a061)(1, 0);
        }
        return 1;
    }
    if (col == 2 && nam && key == UP) {
        u32 which = 0;
        SEL_BLOCK(&which);
        if (R32(view + 0x54 + 4 * (which & 0xff)) < 4) {      /* over the tab's first line: the bar, on that tab */
            nam_press(view, LEFT);
            if (R8(view + 0x43) != 2)
                nam_window(view, -1);
            return 1;
        }
    }
    return 0;
}

/* the joystick's turn: on the rail as up and down; in the bar on Amp, not onto NAM; on NAM's bar, along the tabs */
FAR __attribute__((used)) static void lp_turn(u32 event, u32 view)
{
    int key = R8(event + 1), col = R8(view + 0x43), d = (int)R32(event + 4), type;
    if (key == 7 && d && GRID && (col == 0 || col == 1)) {
        int cat = listed(&type);
        if (cat >= 0 && (col == 0 || cat == AMP_CAT) &&
            nam_keys(view, col == 0 ? (d > 0 ? DOWN : UP) : (d > 0 ? RIGHT : LEFT), col, cat, type, 1))
            return;
    }
    ((void (*)(u32, u32))TURN_STOCK)(event, view);
}
#endif

/* a card's pixels, one row in twelve, folded: another number once anything else has drawn there */
NEAR static u32 marks(const volatile u16 *p, int w, int h)
{
    u32 v = 0;
    for (int j = 10; j < h - 4; j += 12)
        for (int k = 4; k < w - 4; k++)
            v = v * 31 + p[j * 800 + k];
    return v;
}

/* for a strip: every step-th row, every twenty-fourth pixel, so a box of the stock's drawn over it tells (its meter,
 * values and sliders are far wider than that, and four rows high or more). Few reads: each costs far more than a
 * write */
NEAR static u32 watched(const volatile u16 *p, int h, int step)
{
    u32 v = 0;
    for (int j = 0; j < h; j += step)
        for (int k = 6; k < 124; k += 24)
            v = v * 31 + p[j * 800 + k];
    return v;
}

static u32 inked[2][8] __attribute__((section(".data"))) = { { 0 } };   /* each card's marks as we left it */

/* the grid's cards, each anew when its model or choice changed or the stock drew over it (its black boxes, or old
 * pixels it copies back) */
FAR static void label(u16 *fb, u32 s, int len, int cx, int y, int wide, u16 colour, u16 ground);

static void stock_picture(u32 canvas, u32 clip, u32 w);

/* a category's own picture as the stock's list has it (its grey one for a model it cannot offer): its number */
FAR static u32 category_picture(int cat, int can)
{
    u32 d[11];
    if (cat < 0 || ((int (*)(u32, u32 *))0x280f827d)((u32)cat, d) < 0)
        return 0;
    return ((volatile u32 *)d)[can ? 9 : 10];
}

/* stock picture `id` with its middle at (x, y), its black as ground */
FAR static void stock_sign(u16 *fb, u32 id, int x, int y, u16 ground)
{
    u32 w[9];                                               /* a picture widget with no surface of its own */
    for (int k = 0; k < 9; k++)
        ((volatile u32 *)w)[k] = 0;
    w[2] = ~0u;
    w[3] = (u32)x;
    w[4] = (u32)y;
    w[7] = 4 | 1 << 8;                                      /* placed by its middle, shown */
    ((void (*)(u32 *, u32))0x2808e605)(w, id);
    int wide = (int)((volatile u32 *)w)[5], high = (int)((volatile u32 *)w)[6];
    if (wide < 1 || high < 1 || wide > 72 || high > 72)
        return;
    stock_picture((u32)fb, 0, (u32)w);
    u16 *p = fb + (y - high / 2) * 800 + x - wide / 2;
    for (int j = 0; j < high; j++, p += 800)
        for (int i = 0; i < wide; i++)
            if (!p[i])
                p[i] = ground;
}

FAR static void model_grid(u16 *fb, int n)
{
    int type, cat = listed(&type), column = R8(KEYS_VIEW + 0x43), preview = column < 2 && cat >= 0, top = 0;
    int shown = 8, empty = 0;
#ifdef NAM_RAIL
    if (preview && cat == AMP_CAT && type == NAM_TYPE) {
        nam_bar_cards(column, &top, &shown);                /* NAM's bar or rail row: the previewed tab's first cards */
        empty = !shown;
    }
#endif
    if (column >= SPLITS && column <= OUTPUTS) {            /* the pickers' own screens */
        for (int i = 0; i < 8; i++)
            carded[n][i] = 0;
        return;
    }
    for (int i = 0; i < 8; i++) {
        int x, y, w, h;
        cell(2, i, &x, &y, &w, &h);
        u16 edge = CARD, ground = 0;
        u32 hash = 0, s = 0, picture = 0;
        int can = 0;
        if (preview) {                                      /* the stock has taken the models away: the first eight */
            u32 list = 4 * cat + type, e = R32(MODEL_TABLE + 4 * list), m = 0;
            if (cat == FAVORITES)
                m = favorite_entry(i);
            else if ((e - 0x28000000 < 0x1000000 || e - 0x10000000 < 0x100000) && i < shown &&
                     top + i < (int)R32(MODEL_COUNTS + 4 * list))
                m = e + 48 * (top + i);
            if (m) {
                s = entry_name(m);
                picture = cat == FAVORITES ? favorite_picture(i) : card_of(m);
                ground = CARD;
                if (cat == FAVORITES)                       /* by the name it was saved under */
                    s = ((u32 (*)(void))0x280b2dd9)() + 0x150 * i + 1;
                hash = s;
                can = R8(m + FITS) != 0;
            }
        } else {
            ground = model_ground(2, i, &edge);
            s = ground ? row_name(i, &hash) : 0;
            picture = s ? row_picture(i) : pictured[i];
            can = offered(MODELS + 0x30 * i);
        }
        volatile u16 *p = fb + y * 800 + x;
        if (!ground) {                                      /* no card: nothing of the stock's stays there either */
            plain(fb + (y - 2) * 800 + x - 4, w + ((i & 3) < 3 ? 4 : 6), h + 4, 0);
            carded[n][i] = 0;
            continue;
        }
        u32 sign = 0;                                       /* Block Pictures at Off: the category's own in the picture's place */
        if (s && !picture && pictures_off()) {
            int fav = preview ? cat == FAVORITES : column > OUTPUTS;
            if (!fav || preview || favorite_entry(R8(KEYS_VIEW + 0x49) + i))
                sign = category_picture(fav ? favorite_cat : cat, can);
        }
        u32 now = (((hash * 31 + ground) * 31 + edge) * 31 + can) * 31 + picture + sign + 1;
#ifdef BROWSE
        /* a plain card and one in dashes differ in the border alone, which the marks leave out, and the firmware copies each
         * finished frame into the other. Before any dash, a name the stock wrote over the border is no reason to draw */
        if (carded[n][i] == now && (!dashed || ground != CARD || p[h / 2 * 800] == edge) && inked[n][i] == marks(p, w, h))
#else
        if (carded[n][i] == now && inked[n][i] == marks(p, w, h))
#endif
            continue;
        carded[n][i] = now;
        plain(fb + (y - 2) * 800 + x - 4, w + ((i & 3) < 3 ? 4 : 6), h + 4, 0);     /* and the gaps round it */
        list_card(fb, x, y, w, h, ground, edge, 0);
        if (picture) {
            enlarge(fb + (y + PICTURE_Y) * 800 + x + 37, (const volatile u16 *)picture, ground);
            if (!can)
                fade(fb + (y + PICTURE_Y) * 800 + x + 37, 72, 72, ground);
        } else if (sign) {
            stock_sign(fb, sign, x + 73, y + PICTURE_Y + 36, ground);
        }
        ink = can ? C5(31, 31, 31) : C5(12, 12, 13);
        if (s)
            card_name(fb, s, x, y, ground);
        ink = C5(31, 31, 31);
        inked[n][i] = marks(p, w, h);
    }
#ifdef NAM_RAIL
    if (empty)                          /* a tab with nothing in it: a line where its cards would be */
        label(fb, (u32)nam_none, -1, 497, 190, 560, MUTED, 0);
#else
    (void)empty;
#endif
}

#define BUTTON C5(5, 5, 7)              /* a type's button, its outline, and those of one with no room */
#define BUTTON_EDGE C5(12, 12, 15)
#define BUTTON_OFF_EDGE C5(6, 6, 8)

static u32 keyed[2][4] __attribute__((section(".data"))) = { { 0 } };   /* what each frame's button shows */
static u32 pressed[2][4] __attribute__((section(".data"))) = { { 0 } }; /* its marks as we left it */

/* the types as buttons in the bar: outlined, the chosen one in the category's colour, edged purple with the joystick on
 * it. With the joystick on the categories the stock takes the types away: they come from its table then, the one whose
 * models the grid shows as chosen */
FAR static void type_buttons(u16 *fb, int n)
{
    if (R32(FONT) != 0x3546414c)
        return;
    int type, cat = listed(&type), column = R8(KEYS_VIEW + 0x43), gone = column == 0 && cat >= 0;
    for (int i = 0; i < 4; i++) {
        int x, y, w, h, length = 0, width, sel = 0, can = 0;
        cell(1, i, &x, &y, &w, &h);
        u32 widget = TYPES + 0x30 * i, s = R32(widget), hash = 5381;
        if (gone) {
            s = TYPE_NAMES + 0x68 * cat + 26 * i;
            if (i >= (int)R32(TYPE_COUNTS + 4 * cat))
                s = 0;
            else
                sel = i == type, can = type_fits(cat, i);
        } else if (R8(widget + 0x2a) != 1 || s - 0x28000000 >= 0x2000000) {
            s = 0;
        } else {
            sel = R8(widget + 0x18) == BOLD, can = offered(widget);
        }
#ifdef NAM_RAIL
        if (cat == AMP_CAT && type == NAM_TYPE && column <= 2) {     /* NAM: its tabs, those with entries */
            int first[TABS_NAM], count[TABS_NAM], kind, t = -1, n = nam_parts(first, count, &kind), k = i;
            int part = column < 2 ? nam_preview_tab(column, count, kind) : nam_chosen_part(KEYS_VIEW);
            while (k >= 0 && ++t < TABS_NAM)
                if (nam_shown(t, count, kind))
                    k--;
            s = 0;
            if (t < TABS_NAM && n) {
                u32 m;
                nam_full(&m);
                s = (u32)nam_tab_names[t];
                sel = t == part;
                can = 0;
                for (int j = first[t]; j >= 0 && j < first[t] + count[t] && !can; j++)
                    can = R8(m + 48 * j + FITS) != 0;
            }
        } else if (cat == AMP_CAT && i == NAM_TYPE && column <= 2) {
            s = 0;                      /* Amp: Guitar and Bass; NAM is a row of the rail */
        }
#endif
        while (s && length < 16 && R8(s + length))
            hash = hash * 33 + R8(s + length++);
        u16 ground = TOPBAR, edge = TOPBAR;
        if (length) {
            int row = category();
            ground = sel ? tint[row] : can ? BUTTON : CARD;
            edge = sel && column == 1 ? CHOSEN_EDGE : sel ? edge_of[row] : can ? BUTTON_EDGE : BUTTON_OFF_EDGE;
        } else {
            hash = 0;
        }
        volatile u16 *p = fb + y * 800 + x;
        u32 now = ((hash * 31 + ground) * 31 + edge) * 31 + can + 1;
        if (keyed[n][i] == now && pressed[n][i] == marks(p, w, h))
            continue;
        keyed[n][i] = now;
        plain(fb + y * 800 + x, w, h, TOPBAR);
        if (length) {
            rounded(fb, x, y, w, h, ground, edge, 0);
            int shown = fits(s, length, 139, &width);
            ink = can ? C5(31, 31, 31) : C5(12, 12, 13);
            line_of(fb, s, shown, x + w / 2 - width / 2, 27, ground);
            ink = C5(31, 31, 31);
        }
        pressed[n][i] = marks(p, w, h);
    }
}

FAR static void label(u16 *fb, u32 s, int len, int cx, int y, int wide, u16 colour, u16 ground);

FAR static void page_text(u16 *fb, int n, int fresh);

/* the grid's title over the bar */
FAR static void grid_bar(u16 *fb, int n)
{
    bar(fb, BAR_ROWS - 1);
    mark(fb);
    if (R32(FONT) != 0x3546414c)
        return;
    static const char titles[4][13] = { "Change model", "Split", "Input", "Output" };
    int column = R8(KEYS_VIEW + 0x43), k = column >= SPLITS && column <= OUTPUTS ? column - SPLITS + 1 : 0, length = 0;
    while (titles[k][length])
        length++;
    line_of(fb, (u32)titles[k], length, 44, 27, TOPBAR);
    if (k)
        page_text(fb, n, 1);
}

static void place_models(void);

#define CATEGORY_ICONS 0x28189164u      /* eight pictures, 0x24 apart: +0xc x, +0x10 y */
#define MODEL_ARROWS 0x28188f9cu        /* the columns' scroll arrows and the chosen ones' marks, six pictures */
#define TYPE_ICONS 0x281893ecu

/* the model list's widgets where the shown layout has them: each is set when it is elsewhere. Before each of the list's
 * paints, and with the frames shown: the stock draws some names before the first paint */
FAR static void place_models(void)
{
    ((void (*)(void))0x2808ee39)();
    for (int i = 0; i < 8; i++) {
        int low = 25 + 39 * i, grid = GRID != 0;
        for (int k = 0; k < 4; k++) {
            u32 w = k == 0 ? MODELS + 0x30 * i : k == 1 ? CATEGORIES + 0x30 * i : k == 2 ? TYPES + 0x30 * i
                    : CATEGORY_ICONS + 0x24 * i;
            int kind = k < 3 ? TEXT : IMAGE;
            int x = k == 0 ? NAME_X : k == 1 ? (grid ? 39 : 50) : k == 2 ? 265 : grid ? 20 : 25, y = low;
            if (grid && k == 0)
                y = 100 + 27 * i;                   /* out of the bar, under cards */
            if (grid && (k == 1 || k == 3))
                y = 57 + 33 * i;
            if (grid && k == 2 && i < 4)
                x = 418 + 98 * i, y = 12;
            if (R32(w) && ((int)R32(w + X_AT[kind]) != x || (int)R32(w + X_AT[kind] + 4) != y)) { /* built, elsewhere */
                set(w, kind, (u32)x, y);
                u32 sf = R32(w + SURFACE_AT[kind]);
                if (w < sf && sf <= w + 0x400)
                    ((void (*)(u32))0x2808ee29)(sf);    /* drawn again: the layout may have changed since it last was */
            }
        }
    }
    ((void (*)(void))0x2808ee45)();
}

FAR static void wipes_nothing(u32 w);

/* the pills and cards of the columns drawn as boxes, from side first (the grid's model cards are drawn by model_grid) */
FAR static void model_pills(u16 *fb, int first)
{
    int grid = GRID != 0;
    for (int i = 0; i < 8; i++)
        for (int side = first; side < 3 - grid; side++) {
            int x, y, w, h;
            u16 e, col = model_ground(side, i, &e);
            if (!cell(side, i, &x, &y, &w, &h) || (grid && side == 1))      /* the grid's types: buttons */
                continue;
            /* the grid has no arrows: the joystick's column (categories, types) has its choice edged in purple */
            int column = R8(KEYS_VIEW + 0x43);
            if (grid && column >= SPLITS && column <= OUTPUTS)      /* the pickers draw themselves */
                continue;
            if (grid && col && side == column && R8((side ? TYPES : CATEGORIES) + 0x30 * i + 0x18) == BOLD)
                e = CHOSEN_EDGE;
            volatile u16 *p = fb + y * 800 + x;
            /* the stock writes rows again on black, a box a letter: a row of pixels through them tells. The list draws its
             * category picture and its arrow on black too: their corners tell */
            /* in the grid's bar, just filled, the chosen type's pill is drawn every time */
            /* a pill's own colour goes from ours() when the rail scrolls its category away: what is left of one (the
             * right end of a row no letter or picture reaches tells) goes here */
            u16 old = p[2 * 800 + w - 12];
            if (grid && !side && old && old != col && !ours(old, 1))
                for (int j = 0; j < h; j++)
                    for (int k = 0; k < w; k++)
                        if (p[j * 800 + k] == old)
                            p[j * 800 + k] = 0;
            int hole = col && (holes(p + 8 * 800 + 3, w - 6) ||
                               (grid ? holes(p + (h - 9) * 800 + 3, w - 6)
                                     : side < 2 && (!p[4 * 800 + (side ? 189 : 219)] || (!side && !p[4 * 800 + 8]))));
            for (int k = 2; grid && !side && !col && !hole && k < w - 2; k++)  /* a part of an old pill: */
                hole = p[2 * 800 + k] || p[(h - 3) * 800 + k];                  /* letters do not reach these rows */
            if (hole || p[18 * 800 + 3] != col || p[18 * 800] != e || p[2 * 800 + w / 2] != col)
                list_card(fb, x, y, w, h, col, e, !grid && side == 1 && col);
        }
}

/* the category column's pictures and names, those the stock marked to be drawn again: its paint does this only with
 * the joystick in that column, though it rewrites them (the rail scrolls back) on the way out of it */
FAR static void places(u16 *fb);
FAR static void label(u16 *fb, u32 s, int len, int cx, int y, int wide, u16 colour, u16 ground);

FAR static void paint_rail(u32 canvas)
{
    u32 pictures = KEYS_VIEW + 0x50c, names = KEYS_VIEW + 0xbd4;
    ((void (*)(void))0x2808ee39)();
    ((void (*)(u32, u32, u32))0x2808e7bd)(canvas, canvas, pictures);        /* cleared, */
    ((void (*)(u32, u32, u32))0x2808e22d)(canvas, canvas, names);
    ((void (*)(u32, u32, u32))0x2808e811)(canvas, canvas, pictures);        /* then drawn */
    ((void (*)(u32, u32, u32))0x2808e27d)(canvas, canvas, names);
    ((void (*)(void))0x2808ee45)();
}

/* ---- the input, output, split and merge settings as channel strips ------------------------------------------- */

#define INPUT_NAMES 0x28082e00u         /* the stock's names of the inputs and outputs, 0x40 apart, by the picker's */
#define OUTPUT_NAMES 0x28083240u        /* index (view +0x4f; 0 "None", where a path offers it) */
#define NAMES 0x281b8b5cu               /* the knobs' name widgets, 0x30 apart like their values' */
#define STRIP_Y 60
#define STRIP_H 416
#define MERGED 6                        /* strips() for the merge, which has no column */

#define LOW 240                         /* the strip's row from which the stock draws over it: watched in bands */
#define BAND 24
#define BANDS ((STRIP_H - LOW + BAND - 1) / BAND)
static u32 drew SLOW = 0;                           /* a strip was drawn this time */
static u32 stripped[2][6] SLOW = { { 0 } };         /* each frame's strips: their value, */
static u32 strip_look[2][6] SLOW = { { 0 } };       /* what of them a value does not change, */
static u32 strip_up[2][6] SLOW = { { 0 } };         /* and their marks as we left them: above row LOW, */
static u32 strip_band[2][6][BANDS] SLOW = { { { 0 } } };        /* and each band below */
static u32 merging __attribute__((section(".data"))) = 0;                   /* the merge's strips are up */
static u32 merge_view __attribute__((section(".data"))) = 0;                /* Focus View as it was then, + 1 */
static u32 merge_clear __attribute__((section(".data"))) = 0;               /* frames still to be cleared */
static u32 row_sub __attribute__((section(".data"))) = 0;      /* page 0's second row: its sixth setting's */
static u32 row_extra __attribute__((section(".data"))) = 0;    /* page 0 has that row */
static u32 row_key[2] __attribute__((section(".data"))) = { 0 };    /* what joystick up / down stand for, held */

#define PAGE_BYTE 0x281852b6u           /* the knob panel's page, from 0 */
#define PAGE_LEFT 6                     /* its keys */
#define PAGE_RIGHT 7
#define NO_KNOB 63                      /* a knob no routine acts on */
#define STRIP_X(c) (3 + 131 * (c))
#define BAR_X 791                       /* the rows' bar, right of the sixth strip */

FAR static int pages_now(void)
{
    int w = (int)R32(MARKER + 0xc);
    return w >= 89 && w <= 400 ? (800 + w / 2) / w : 1;
}

#define REPAINT ((void (*)(int, int))0x2808a061)    /* the stock's keys ask for a paint with (1, 0) */

/* the knob panel's widgets marked to be drawn again: the stock draws them only when they change */
FAR static void panel_again(void)
{
    static const u32 sets[][4] = { { 0x281b899cu, 4, 0x24, IMAGE }, { 0x281b8accu, 3, 0x30, TEXT },
                                   { NAMES, 6, 0x30, TEXT }, { VALUES, 6, 0x30, TEXT }, { TOP_RECTS, 2, 0x1c, RECT },
                                   { SLIDERS, 6, 0x5c, SLIDER } };
    ((void (*)(void))0x2808ee39)();
    for (int k = 0; k < 6; k++)
        for (u32 i = 0; i < sets[k][1]; i++) {
            u32 w = sets[k][0] + sets[k][2] * i, surface = R32(w + SURFACE_AT[sets[k][3]]);
            if (w < surface && surface <= w + 0x400)
                ((void (*)(u32))0x2808ee29)(surface);
        }
    ((void (*)(void))0x2808ee45)();
}

/* the screen drawn whole from the next paint; down: from black, the strips having covered what the stock does not
 * paint over. A key routine then asks for the paint (REPAINT, as the stock's keys do); with a frame shown one is under
 * way, and the call, which takes a lock, is not made from there */
FAR static void repaint(int down)
{
    if (down) {
        merging = 0;
        plain((u16 *)FB0 + (STRIP_Y - 5) * 800, 800, 480 - STRIP_Y + 5, 0);             /* both frames, under the */
        plain((u16 *)(FB0 + FB_SIZE) + (STRIP_Y - 5) * 800, 800, 480 - STRIP_Y + 5, 0); /* header: as the installed */
        panel_again();                                                                  /* build blanks them */
    }
    R8(HOME_VIEW + 0x5f) = 1;                   /* the stock draws everything */
}

static int icon_of(int outputs, int i)
{
    if (!i)
        return ICON_NONE;
    if (outputs)
        return i == 1 ? ICON_OUTS : i <= 4 ? ICON_PATH : i == 5 ? ICON_JACK : i == 6 ? ICON_XLR : i <= 8 ? ICON_SEND
               : i == 9 ? ICON_DIGITAL : ICON_USB;
    return i == 1 ? ICON_MULTI : i == 2 ? ICON_GUITAR : i == 3 ? ICON_AUX : i == 4 ? ICON_VARIAX : i == 5 ? ICON_MAGS
           : i == 6 ? ICON_MIC : i <= 12 ? ICON_RETURN : i == 13 ? ICON_DIGITAL : i <= 16 ? ICON_USB : ICON_NONE;
}

static int root(int v);

/* drawing k (look_panel.py) at (x, y) in `colour` over `ground`; flip 1: mirrored, 2: upside down */
FAR static void art_draw(u16 *fb, int k, int x, int y, u16 colour, u16 ground, int flip)
{
    int w = art_w[k], h = art_h[k];
    const u8 *p = art + art_at[k];
    for (int at = 0; at < w * h;) {
        int b = *p++, run = (b >> 4) + 1, v = b & 15;
        if (!v) {
            at += run < 16 ? run : 16 + *p++;       /* a long blank run: how many more is the next byte (runs()) */
            continue;
        }
        u16 c = blend(ground, colour, v);
        for (; run--; at++) {
            int i = at % w, j = at / w;
            u16 *q = fb + (y + (flip & 2 ? h - 1 - j : j)) * 800 + x + (flip & 1 ? w - 1 - i : i);
            if (SHOWN(q))
                *q = c;
        }
    }
}

/* the text at s (len of it, or to its end or " (" if len < 0) in the small face, centred on cx, cut to wide */
FAR static void label(u16 *fb, u32 s, int len, int cx, int y, int wide, u16 colour, u16 ground)
{
    int width;
    if (R32(FONT) != 0x3546414c)
        return;
    if (len < 0)
        for (len = 0; len < 30 && R8(s + len) && !(R8(s + len) == ' ' && R8(s + len + 1) == '('); len++)
            ;
    lettering = (u32)name_font;
    len = fits(s, len, wide, &width);
    ink = colour;
    line_of(fb, s, len, cx - width / 2, y, ground);
    ink = C5(31, 31, 31);
    lettering = 0;
}

FAR static int holds(u32 s, const char *word)       /* word anywhere in the text at s */
{
    for (int k = 0; k < 30 && R8(s + k); k++) {
        int j = 0;
        while (word[j] && R8(s + k + j) == (u8)word[j])
            j++;
        if (!word[j])
            return 1;
    }
    return 0;
}

FAR static int says(u32 s, const char *word)        /* the text at s is word */
{
    int j = 0;
    while (word[j] && R8(s + j) == (u8)word[j])
        j++;
    return !word[j] && !R8(s + j);
}

#define KEEP 0xffffu                    /* slab()'s `under`: what is there already */

/* a rounded box of colour c with an edge `t` wide, smooth corners of radius r (one of look_panel.py's) over `under`.
 * The straight parts are rectangles; only the corners are mixed pixel by pixel */
FAR static void slab(u16 *fb, int x, int y, int w, int h, int r, int t, u16 c, u16 edge, u16 under)
{
    u16 *p = fb + y * 800 + x;
    const u8 *outer = corner_cover + corner_at[r], *inner = corner_cover + corner_at[r - t];
    for (int j = 0; j < r; j++) {
        u16 *top = p + j * 800, *bottom = p + (h - 1 - j) * 800;
        if (!SHOWN(top) && !SHOWN(bottom)) {
            outer += r;
            continue;
        }
        for (int i = 0; i < r; i++) {
            int a = *outer++;
            int in = !t ? 15 : i < t || j < t ? 0 : inner[(j - t) * (r - t) + i - t];
            if (!a && under == KEEP)
                continue;
            u16 over = !a ? 0 : in >= 15 ? c : !in ? edge : blend(edge, c, in);
            if (under != KEEP) {                    /* one colour for the four corners' pixel */
                over = !a ? under : a >= 15 ? over : blend(under, over, a);
                if (SHOWN(top))
                    top[i] = top[w - 1 - i] = over;
                if (SHOWN(bottom))
                    bottom[i] = bottom[w - 1 - i] = over;
                continue;
            }
            for (int q = 0; q < 4; q++) {
                u16 *at = (q & 2 ? bottom : top) + (q & 1 ? w - 1 - i : i);
                if (SHOWN(at))
                    *at = blend(*at, over, a);
            }
        }
    }
    for (int low = 0; low < 2; low++) {                 /* between the corners, along the top and the bottom */
        plain(p + (low ? h - t : 0) * 800 + r, w - 2 * r, t, edge);
        plain(p + (low ? h - r : t) * 800 + r, w - 2 * r, r - t, c);
    }
    p += r * 800;
    plain(p, t, h - 2 * r, edge);
    plain(p + t, w - 2 * t, h - 2 * r, c);
    plain(p + w - t, t, h - 2 * r, edge);
}

/* a round dot of radius r on what is there */
FAR static void disc(u16 *fb, int cx, int cy, int r, u16 c)
{
    slab(fb, cx - r, cy - r, 2 * r, 2 * r, r, 0, c, c, KEEP);
}

/* an arrow pointing up or down, 32 wide, centred on cx */
FAR static void chevron(u16 *fb, int cx, int y, int down, u16 c, u16 ground)
{
    art_draw(fb, ART_CHEVRON, cx - 16, y, c, ground, down ? 2 : 0);
}

/* where a pan or a route stands: a smooth half ring from left over the top to right, lit from the middle to the value
 * (0..256), and a needle */
FAR static void arc_of(u16 *fb, int cx, int cy, int value, u16 colour)
{
    int at = value / 4;                             /* 0..64 over the half turn */
    int n = 2 * at - 64, s = dial_sin[n < 0 ? -n : n], co = dial_sin[64 - (n < 0 ? -n : n)];    /* from the top */
    for (int j = -48; j < 4; j++)
        for (int i = -48; i < 48; i++) {
            int hx = 2 * i + 1, hy = 2 * j + 1, v = hx * hx + hy * hy;      /* in half pixels */
            if (v < 78 * 78 || v > 98 * 98)
                continue;
            int d = root(v / 4) * 2;                                        /* root() reaches 127 */
            d += (d + 1) * (d + 1) <= v;
            int a = (97 - d) * 8, b = (d - 79) * 8;
            a = a < b ? a : b;
            if (a <= 0)
                continue;
            u16 *q = fb + (cy + j) * 800 + cx + i;
            int ax = hx < 0 ? -hx : hx;
            int lit = (at < 30 || at > 34) && (n < 0) == (hx < 0) && hy < 0 && ax * co <= -hy * s;
            if (SHOWN(q))
                *q = blend(*q, lit ? colour : DARK, a > 15 ? 15 : a);
        }
    for (int r = 0; r <= 34; r += 2)
        disc(fb, cx + (n < 0 ? -r : r) * s / 16384, cy - r * co / 16384, 2, PALE);
    disc(fb, cx, cy, 7, PALE);
}

/* a switch: a pill, its round handle up and the pill lit when on */
FAR static void toggle(u16 *fb, int cx, int y, int on, u16 colour)
{
    u16 pill = on ? colour : DARK;
    slab(fb, cx - 23, y, 46, 96, 23, on ? 0 : 2, pill, on ? colour : MUTED, CARD);
    disc(fb, cx, y + (on ? 23 : 73), 17, on ? PALE : MUTED);
}

/* the value at v reads as a number with its unit ("100 ms"), not as a choice ("57 Dynamic") */
FAR static int measured(u32 v)
{
    int first = R8(v);
    if (!((first >= '0' && first <= '9') || first == '-' || first == '+' || first == '['))
        return 0;
    for (int k = 0; k < 20 && R8(v + k); k++)
        if (R8(v + k) == ' ') {
            int n = 0;
            while (R8(v + k + 1 + n) && n < 8)
                n++;
            return n <= 3;
        }
    return 1;
}

/* a fader at cx, its cap at the value (0..256) */
FAR static void fader(u16 *fb, int cx, int at, u16 colour)
{
    int y = 402 - 270 * at / 256;
    for (int k = 0; k <= 6; k++)
        plain(fb + (132 + 270 * k / 6) * 800 + cx - 26, 11, 2, C5(6, 7, 9));
    slab(fb, cx - 3, 129, 6, 277, 3, 0, DARK, DARK, CARD);
    slab(fb, cx - 3, y - 3, 6, 409 - y, 3, 0, colour, colour, DARK);
    slab(fb, cx - 23, y - 11, 46, 28, 8, 0, C5(0, 0, 1), C5(0, 0, 1), CARD);                /* the cap's shadow */
    slab(fb, cx - 23, y - 14, 46, 28, 8, 2, C5(9, 10, 13), C5(18, 19, 23), CARD);
    slab(fb, cx - 13, y - 2, 26, 4, 2, 0, PALE, PALE, C5(9, 10, 13));
}

enum { EMPTY, ARC, SWITCH, FADER, LIST };

/* the rows of strip c in frame n drawn over since we left it: bands, a bit each */
FAR static u32 damaged(const volatile u16 *p, int n, int c)
{
    u32 mask = 0;
    for (int b = 0; b < BANDS; b++) {
        int y = LOW + BAND * b, h = STRIP_H - y < BAND ? STRIP_H - y : BAND;
        if (strip_band[n][c][b] != watched(p + y * 800, h, 4))
            mask |= 1u << b;
    }
    return mask;
}

/* drawing kept to the bands from the first to the last of mask; with none, anywhere */
FAR static void clip_to(u16 *fb, u32 mask)
{
    int first = 0, end = BANDS;
    while (mask && !(mask >> first & 1))
        first++;
    while (mask && !(mask >> (end - 1) & 1))
        end--;
    int y = LOW + BAND * first - 4, under = LOW + BAND * end + 4;     /* the rows beside a band's watched ones */
    under = under < STRIP_H ? under : STRIP_H;
    clip_lo = mask ? (u32)(fb + (STRIP_Y + y) * 800) : 0;
    clip_span = mask ? (u32)(under - y) * 1600 : 0xffffffffu;
}

/* a strip as we leave it */
FAR static void remember(const volatile u16 *p, int n, int c)
{
    strip_up[n][c] = watched(p, LOW, 8);
    for (int b = 0; b < BANDS; b++) {
        int y = LOW + BAND * b, h = STRIP_H - y < BAND ? STRIP_H - y : BAND;
        strip_band[n][c][b] = watched(p + y * 800, h, 4);
    }
}

/* setting i (none if i < 0) as a strip in column at: its name, a fader, switch, arc or picker by what it is, its
 * value. Drawn again only where it must: whole for another setting, its lower part where the stock drew over that,
 * its control and value where only the value changed */
FAR static void strip(u16 *fb, int n, int i, int at_column)
{
    int x = STRIP_X(at_column), cx = x + 62;
    u32 slider = SLIDERS + 0x5c * i, name = NAMES + 0x30 * i, value = VALUES + 0x30 * i;
    u32 s = i < 0 ? 0 : R32(name), v = i < 0 ? 0 : R32(value);
    int there = i >= 0 && R8(slider + 0x3d) == 1 && R8(name + 0x2a) == 1 && s - 0x28000000 < 0x2000000 &&
                v - 0x28000000 < 0x2000000;
    int dim = there && (R32(name + 0x1c) >> 16 & 255) < 0x90, at = 0, kind = EMPTY, on = 0;
    u32 look = 5381, hash = 0;
    u16 colour = MUTED;
    if (there) {
        at = q8(R32(slider + 0x30));
        at = at < 0 ? 0 : at > 256 ? 256 : at;
        for (int k = 0; k < 20 && R8(s + k); k++)
            look = look * 33 + R8(s + k);
        for (int k = 0; k < 20 && R8(v + k); k++)
            hash = hash * 33 + R8(v + k);
        hash = hash * 31 + (u32)at;
        on = says(v, "On") || holds(v, "Invert");
        int list = holds(s, "In-Z") || holds(s, "Pad");     /* choices, though some read as numbers or On / Off */
        kind = !list && (holds(s, "Pan") || holds(s, "Balance") || holds(s, "Route")) ? ARC
               : !list && (on || says(v, "Off") || says(v, "Normal")) ? SWITCH : !list && measured(v) ? FADER : LIST;
        if (!dim)
            colour = R8(s) == 'B' && R8(s + 1) == ' ' ? SECOND : says(s, "Level") ? PALE : CHOSEN_EDGE;
    }
    look = (look * 31 + (u32)kind) * 31 + (u32)dim * 2 + 1;
    volatile u16 *p = fb + STRIP_Y * 800 + x;
    int whole = strip_look[n][at_column] != look || strip_up[n][at_column] != watched(p, LOW, 8);
    u32 mask = whole ? 0 : damaged(p, n, at_column);
    int low = whole || mask, changed = whole || stripped[n][at_column] != hash;
    if (!low && !changed)
        return;
    drew = 1;
    strip_look[n][at_column] = look, stripped[n][at_column] = hash;
    if (low) {                                              /* the card: all of it, or where the stock drew */
        clip_to(fb, mask);
        slab(fb, x, STRIP_Y, 124, STRIP_H, 10, 0, CARD, CARD, 0);
    }
    if (there) {
        if (whole) {
            int split = 0;
            while (split < 20 && R8(s + split) && R8(s + split) != '\n')
                split++;
            if (R8(s + split) == '\n') {                    /* a two-line name */
                label(fb, s, split, cx, 74, 116, dim ? MUTED : PALE, CARD);
                label(fb, s + split + 1, -1, cx, 95, 116, dim ? MUTED : PALE, CARD);
            } else {
                label(fb, s, -1, cx, 78, 116, dim ? MUTED : PALE, CARD);
            }
        }
        if (changed) {                                      /* the control from nothing, wherever it lies */
            clip_to(fb, 0);
            if (!whole && kind == FADER)
                plain(fb + 116 * 800 + cx - 27, 54, 306, CARD);
            if (!whole && kind == ARC)
                plain(fb + 196 * 800 + cx - 52, 104, 90, CARD);
            if (!whole && kind == SWITCH)
                plain(fb + 164 * 800 + cx - 56, 112, 172, CARD);
        }
        if (kind == ARC) {
            arc_of(fb, cx, 250, at, colour);
            int route = holds(s, "Route");
            label(fb, (u32)(route ? "A" : "L"), 1, cx - 46, 272, 30, MUTED, CARD);
            label(fb, (u32)(route ? "B" : "R"), 1, cx + 46, 272, 30, MUTED, CARD);
        } else if (kind == SWITCH) {
            int polarity = holds(s, "Polarity");
            label(fb, (u32)(polarity ? "Invert" : "On"), -1, cx, 176, 110, on ? colour : MUTED, CARD);
            toggle(fb, cx, 200, on, colour);
            label(fb, (u32)(polarity ? "Normal" : "Off"), -1, cx, 322, 110, on ? MUTED : colour, CARD);
        } else if (kind == FADER) {
            fader(fb, cx, at, colour);
        } else {
            chevron(fb, cx, 186, 0, MUTED, CARD);
            slab(fb, cx - 52, 216, 104, 80, 8, 2, DARK, colour, CARD);
            art_draw(fb, holds(s, "In") ? ART_GUITAR : ART_JACK, cx - SMALL_PX / 2, 228, colour, DARK, 0);
            label(fb, v, -1, cx, 276, 96, PALE, DARK);
            chevron(fb, cx, 312, 1, MUTED, CARD);
        }
        slab(fb, x + 10, 426, 104, 36, 8, 0, DARK, DARK, CARD);
        label(fb, v, -1, cx, 444, 100, colour, DARK);
    }
    clip_to(fb, 0);
    remember(p, n, at_column);
}

/* the first strip, like the others: what the block is, the one before and after, changed by the first knob. The merge
 * has the one kind. With one highlighted that is not the loaded one (browsing settings) its box has a border in dashes, its
 * drawing and number are dimmed, and the loaded one's name stands out when it is the one before or after */
FAR static void kind_strip(u16 *fb, int n, int column)
{
#ifdef BROWSE
    int waiting = column != MERGED && MODEL_WAITS, loaded = MARKS->model_row;
    u16 line = waiting ? blend(CARD, CHOSEN_EDGE, 9) : CHOSEN_EDGE, second = waiting ? blend(CARD, SECOND, 9) : SECOND;
#define BESIDE(i) (waiting && loaded == (i) ? PALE : MUTED)
#define PICKED(i, w) (waiting ? (i) == (int)R32(PICKER_LIST(COL_SPLIT) + 4) : R8((w) + 0x18) == BOLD)  /* two are bold then */
#else
    u16 line = CHOSEN_EDGE, second = SECOND;
#define BESIDE(i) MUTED
#define PICKED(i, w) (R8((w) + 0x18) == BOLD)
#endif
    int x = STRIP_X(0), cx = x + 62, k = 0, count = 0, at = 0;
    u32 names = 0, s = 0, before = 0, after = 0;
    if (column == MERGED) {
        s = (u32)"Mixer";
    } else if (column == SPLITS) {
        for (int i = 0; i < 4; i++) {
            u32 w = MODELS + 0x30 * i, t = R32(w);
            if (R8(w + 0x2a) != 1 || t - 0x28000000 >= 0x2000000)
                continue;
            count++;
            if (PICKED(i, w))
                k = i, s = t;
        }
        at = k + 1;
        for (int d = -1; d <= 1; d += 2) {
            u32 w = MODELS + 0x30 * (k + d), t = k + d >= 0 && k + d < count ? R32(w) : 0;
            *(d < 0 ? &before : &after) = t;
        }
    } else {
        int outputs = column == OUTPUTS, last = outputs ? 12 : 16;
        k = R8(KEYS_VIEW + 0x4f);
        names = outputs ? OUTPUT_NAMES : INPUT_NAMES;
        if (k <= 17)
            s = names + 0x40 * k;
        at = k, count = last;
        before = k > 1 && k <= last ? names + 0x40 * (k - 1) : 0;
        after = k < last ? names + 0x40 * (k + 1) : 0;
    }
    u32 hash = 5381;
    for (int i = 0; s && i < 20 && R8(s + i); i++)
        hash = hash * 33 + R8(s + i);
    hash = (hash * 31 + (u32)k) * 31 + (u32)column + 7;
#ifdef BROWSE
    if (waiting)
        hash = hash * 31 + (u32)loaded + 2;
#endif
    volatile u16 *p = fb + STRIP_Y * 800 + x;
    int whole = strip_look[n][0] != hash || strip_up[n][0] != watched(p, LOW, 8);
    u32 mask = whole ? 0 : damaged(p, n, 0);
    if (!whole && !mask)
        return;
    drew = 1;
    strip_look[n][0] = hash;
    clip_to(fb, mask);
    slab(fb, x, STRIP_Y, 124, STRIP_H, 10, 0, CARD, CARD, 0);
    label(fb, (u32)(column == SPLITS ? "Split" : column == INPUTS ? "Source" : column == OUTPUTS ? "Output" : "Merge"),
          -1, cx, 78, 116, PALE, CARD);
    u32 skip = column == SPLITS ? 6 : 0;            /* "Split ..." */
    if (column != MERGED) {
        chevron(fb, cx, 104, 0, MUTED, CARD);
        chevron(fb, cx, 394, 1, MUTED, CARD);
    }
    if (before)
        label(fb, before + skip, -1, cx, 142, 112, BESIDE(k - 1), CARD);
#ifdef BROWSE
    slab(fb, x + 6, 160, 112, 196, 8, 2, DARK, waiting ? DARK : line, CARD);
    if (waiting)
        dashes(fb, x + 6, 160, 112, 196, 8, br_faint(DARK, CHOSEN_EDGE), DARK);
#else
    slab(fb, x + 6, 160, 112, 196, 8, 2, DARK, line, CARD);
#endif
    if (column == MERGED || (s && column == SPLITS)) {
        int shape = column == MERGED ? 0 : k, flip = column == MERGED;
        art_draw(fb, ART_SPLIT + 2 * shape, cx - SPLIT_W / 2, 196, line, DARK, flip);
        art_draw(fb, ART_SPLIT + 2 * shape + 1, cx - SPLIT_W / 2, 196, second, DARK, flip);
        label(fb, s + skip, -1, cx, 318, 106, PALE, DARK);
    } else if (s) {
        art_draw(fb, icon_of(column == OUTPUTS, k), cx - ICON_PX / 2, 212, line, DARK, 0);
        label(fb, s, -1, cx, 318, 106, PALE, DARK);
    }
    if (after)
        label(fb, after + skip, -1, cx, 376, 112, BESIDE(k + 1), CARD);
    if (at && count) {
        char t[8] = { 0 };
        int j = 0;
        if (at >= 10)
            t[j++] = (char)('0' + at / 10);
        t[j++] = (char)('0' + at % 10);
        t[j++] = ' ', t[j++] = '/', t[j++] = ' ';
        if (count >= 10)
            t[j++] = (char)('0' + count / 10);
        t[j++] = (char)('0' + count % 10);
        slab(fb, x + 10, 426, 104, 36, 8, 0, DARK, DARK, CARD);
        label(fb, (u32)t, j, cx, 444, 100, line, DARK);
    }
    clip_to(fb, 0);
    remember(p, n, 0);
}

static u32 page_shown[2] __attribute__((section(".data"))) = { 0 };    /* the page and pages in each title */

/* "Page n of m" at the right of a picker's title: with the title (fresh), and again when the page is another */
FAR static void page_text(u16 *fb, int n, int fresh)
{
    int pages = pages_now(), at = R8(PAGE_BYTE);
    u32 now = (u32)(at * 16 + pages);
    if (R32(FONT) != 0x3546414c || (!fresh && page_shown[n] == now))
        return;
    page_shown[n] = now;
    plain(fb + 14 * 800 + 686, 108, 27, TOPBAR);
    if (pages > 1 && at < pages) {
        char page[] = "Page 1 of 2";
        page[5] = (char)('1' + at);
        page[10] = (char)('0' + pages);
        label(fb, (u32)page, 11, 740, 27, 100, MUTED, TOPBAR);
    }
}

/* more rows above or below: arrows, and a track with a thumb at row r of `rows` */
FAR static void rows_bar(u16 *fb, int r, int rows)
{
    art_draw(fb, ART_TRIANGLE, BAR_X - 7, 68, r > 0 ? CHOSEN_EDGE : MUTED, 0, 0);
    art_draw(fb, ART_TRIANGLE, BAR_X - 7, 460, r < rows - 1 ? CHOSEN_EDGE : MUTED, 0, 2);
    int tall = 366 / rows;
    slab(fb, BAR_X - 3, 85, 6, 366, 3, 0, C5(3, 4, 5), 0, 0);
    slab(fb, BAR_X - 3, 85 + tall * r, 6, tall, 3, 0, CHOSEN_EDGE, 0, C5(3, 4, 5));
}

/* what the strips are laid out from: the page and each setting's presence and name (a value's change comes with a paint
 * of its own) */
FAR static u32 panel_now(void)
{
    u32 hash = R8(PAGE_BYTE) + 1;
    for (int i = 0; i < 6; i++) {
        u32 w = R32(NAMES + 0x30 * i);
        hash = hash * 33 + R8(SLIDERS + 0x5c * i + 0x3d);
        for (int k = 0; w - 0x28000000 < 0x2000000 && k < 20 && R8(w + k); k++)
            hash = hash * 33 + R8(w + k);
    }
    return hash;
}

FAR static void strips_once(u16 *fb, int n, int column, int fresh);

/* the strips, drawn again if the panel changed under them: a page turn comes from another task while they are drawn,
 * and no paint may follow it */
FAR static void strips(u16 *fb, int n, int column, int fresh)
{
    for (int k = 0; k < 3; k++) {
        u32 before = panel_now();
        strips_once(fb, n, column, fresh && !k);
        if (panel_now() == before)
            break;
    }
}

/* the strips over frame n for the picker of column 3, 4 or 5, or the merge; fresh: from a cleared screen. Six a row:
 * the type, then the page's settings (a sixth setting of the first page alone on a second row), a page a row after */
FAR static void strips_once(u16 *fb, int n, int column, int fresh)
{
    if (R32(FONT) != 0x3546414c)
        return;
    if (fresh) {
        plain(fb + (STRIP_Y - 5) * 800, 800, 5, 0);   /* the strips and the gaps cover the rest */
        for (int i = 0; i < 6; i++)
            strip_look[n][i] = 0;
    }
    drew = 0;
    int page = R8(PAGE_BYTE), pages = pages_now();
    if (!page) {
        row_extra = R8(SLIDERS + 0x5c * 5 + 0x3d) == 1;
        if (!row_extra)
            row_sub = 0;
    }
    int first = !page && !row_sub;
    if (first)
        kind_strip(fb, n, column);
    for (int c = first; c < 6; c++)
        strip(fb, n, first ? c - 1 : page ? c : c ? -1 : 5, c);
    if (!fresh && !drew)                    /* nothing of the stock's showed: what lies between the strips stands */
        return;
    for (int i = 0; i <= 6; i++) {          /* between the strips, where the stock's names and line show through */
        int x = i ? STRIP_X(i) - 7 : 0;
        plain(fb + STRIP_Y * 800 + x, !i ? 3 : i < 6 ? 7 : 800 - x, 480 - STRIP_Y, 0);
    }
    plain(fb + (STRIP_Y + STRIP_H) * 800, 800, 480 - STRIP_Y - STRIP_H, 0);
    int rows = pages + (int)row_extra, r = page ? page + (int)row_extra : (int)row_sub;
    if (rows > 1 && r < rows)
        rows_bar(fb, r, rows);
}

/* the merge is the block chosen: the knob panel's title says so */
FAR static int merge_chosen(void)
{
    for (int i = 0; i < 3; i++) {
        u32 s = R32(TITLE_TEXTS + 0x30 * i);
        if (s - 0x28000000 < 0x2000000 && says(s, "Merge"))
            return 1;
    }
    return 0;
}

/* in front of the UI event post (every event passes, from whichever task: only this state and the event itself). While
 * strips are up: on the first row the first knob turns the type (as the joystick's ring does; the merge has one) and
 * knob k + 1 is setting k; on the first page's second row knob 1 is setting 5. Joystick up / down go a row: within the
 * first page at once, else as the panel's page keys. Left and right have nothing to do */
FAR __attribute__((used)) static void moved(volatile u8 *event)
{
    int kind = event[0], code = event[1], column;
    volatile u32 *value = (volatile u32 *)(event + 4);
    if (kind != 1 && kind != 2)
        return;
    if (kind == 1)
        slid = 0;                                   /* the listener after takes it, or no one */
    if (kind == 1 && (code == 2 || code == 19))
        row_sub = 0;                                /* opened or left: the first row next */
    if (!GRID)
        return;
    if (R32(MODELS_NODE) & 1) {
        column = R8(KEYS_VIEW + 0x43);
        if (column < SPLITS || column > OUTPUTS)
            return;
    } else if (merging && R32(HOME_VIEW) == 1 && merge_chosen()) {
        column = MERGED;
    } else {
        return;
    }
    int page = R8(PAGE_BYTE);
    if (!page) {
        row_extra = R8(SLIDERS + 0x5c * 5 + 0x3d) == 1;
        if (!row_extra)
            row_sub = 0;
    }
    if (kind == 2) {
        if (code == 7) {
            if (column == MERGED)
                event[1] = NO_KNOB;                 /* else it would move over the home screen's blocks */
            else
                row_sub = 0;                        /* another type: from its first row */
        } else if (code < 6 && !page) {
            event[1] = (u8)(row_sub ? code ? NO_KNOB : 5 : code ? code - 1 : column == MERGED ? NO_KNOB : 7);
        }
    } else if (code >= 12 && code <= 17) {
        if (page)
            return;
        int to = row_sub ? code == 12 ? 17 : 0 : code > 12 ? code - 1 : 0;
        if (to)
            event[1] = (u8)to;
        else
            *value = 0;
    } else if (code == LEFT || code == RIGHT) {
        *value = 0;
    } else if (code == UP || code == DOWN) {
        int down = code == DOWN;
        if (*value == 1) {
            int to = 0;
            if (!down) {
                if (page)
                    to = PAGE_LEFT, row_sub = page == 1 && row_extra;
                else if (row_sub)
                    row_sub = 0, slid = 1;
            } else if (!page && !row_sub && row_extra) {
                row_sub = 1, slid = 1;
            } else if (page + 1 < pages_now()) {
                to = PAGE_RIGHT, row_sub = 0;
            }
            row_key[down] = (u32)to;
        }
        if (row_key[down])
            event[1] = (u8)row_key[down];           /* its release too */
        else
            *value = 0;
    }
}

static volatile u8 *focus_byte(void)
{
    u32 settings = R32(VA + 152);
    return settings ? (volatile u8 *)(settings + 2) : 0;
}

/* in place of the home view's key routine: a joystick press on the merge puts its strips up; another key takes them
 * down (Home too, in draw: the installed build turns it into Focus View before it gets here) */
FAR __attribute__((used)) static void lp_hkeys(u32 event, u32 view)
{
    u32 settings = R32(VA + 152);
    int key = R8(event + 1), posted = settings && (R8(settings + 3) & 2);
    if (slid) {                                 /* the rows moved: only drawn again */
        slid = 0;
        REPAINT(1, 0);
        return;
    }
    if (GRID && R32(event + 4) == 1 && !posted) {
        if (merging) {
            if (key == 19)
                return;
            repaint(1);
            REPAINT(1, 0);
            if (key == 2) {                     /* Home only leaves: Focus View stays as it was */
                volatile u8 *focus = focus_byte();
                if (merge_view && focus)
                    *focus = (u8)(merge_view - 1);
                return;
            }
        } else if (key == 19 && merge_chosen()) {
            volatile u8 *focus = focus_byte();
            merging = 1, merge_clear = 3;
            merge_view = focus ? *focus + 1u : 0;
            repaint(0);
            REPAINT(1, 0);                      /* nothing else changes: ask, so the strips show now */
            return;
        }
    }
    send(HOME_KEYS_STOCK, event, view, key, 1);
}



/* the model list's paint, its widgets placed first, then its cards and pictures (or the title bar and the grid) */
FAR __attribute__((used)) static u32 lp_models(u32 frame, u32 b, u32 c, u32 d)
{
    place_models();
#ifdef NAM_RAIL
    nam_sync();
    nam_rail();
#endif
#ifdef NAM_VIOLET
    violet_panel();
#endif
    wipes_nothing(MODEL_ARROWS + 0x24);         /* the lower scroll arrows, which would lie on the panel's top line */
    wipes_nothing(MODEL_ARROWS + 5 * 0x24);
#ifdef NAM_RAIL
    if (GRID) {                                 /* the list's chosen marks (x 222 and 440), hidden in the grid: moved by a */
        wipes_nothing(MODEL_ARROWS + 2 * 0x24); /* pick, each erased a 12 x 11 place over a card */
        wipes_nothing(MODEL_ARROWS + 3 * 0x24);
    }
#endif
    u32 result = ((u32 (*)(u32, u32, u32, u32))R32(VA + 80))(frame, b, c, d);
    if (frame != FB0 && frame != FB0 + FB_SIZE)
        return result;
    u16 *fb = (u16 *)frame;
    int grid = GRID != 0;
    int column = R8(KEYS_VIEW + 0x43), picking = column >= SPLITS && column <= OUTPUTS;
    if (grid && column && !picking)
        paint_rail(frame);
    colours();
    if (grid)
        plain(fb, 800, BAR_ROWS - 1, TOPBAR);
    else if (column == SPLITS || column > OUTPUTS) {              /* the names the stock wrote left of the cards when it */
        int x = column == SPLITS ? 344 : 296;                       /* showed the list (over 5: favorites, to load or replace) */
        plain(fb + 14 * 800 + x, 472 - x, 316, 0);
    }
    model_pills(fb, 0);
    if (grid) {
        grid_bar(fb, frame != FB0);
        if (!picking)
            type_buttons(fb, frame != FB0);
        model_grid(fb, frame != FB0);
        if (picking)
            strips(fb, frame != FB0, column, 1);
        else
            places(fb);
        for (int k = 0; k < 2 && !picking; k++) {   /* the lower ends of the stock's lines between the columns, across the */
            u32 at = R32(KEYS_VIEW + 0x60 + 0x1c * k);          /* panel's top line: as it is beside them */
            for (u16 *p = fb + 330 * 800 + at; at - 1 < 799 && p < fb + DIAL_Y * 800; p += 800)
                *p = p[-1];
        }
        plain(fb + 54 * 800, 800, 2, 0);        /* and the ends of the stock's lines above the cards */
    }
    else
        model_pictures(fb);
    return result;
}

/* a picture drawn as hidden still erases its place: shrink that to the frame's corner pixel */
FAR static void wipes_nothing(u32 w)
{
    u32 s = R32(w + 0x20);
    if (w < s && s <= w + 0x400)
        for (int i = 0; i < 8; i++)
            R32(s + 4 * i) = (i & 3) < 2 ? 1 : (i & 3) == 2 ? 0 : 479;
}

/* the preset list's paint, then its cards */
FAR __attribute__((used)) static u32 lp_presets(u32 frame, u32 b, u32 c, u32 d)
{
    /* the pictures not drawn still erase their places, over rail and cards: shrink that to the frame's corner pixel */
    for (u32 w = PL_ICONS; w <= PL_ARROW; w += w == PL_ICONS + 7 * 0x24 ? PL_ARROW - w : 0x24)
        wipes_nothing(w);
    u32 result = ((u32 (*)(u32, u32, u32, u32))R32(VA + 64))(frame, b, c, d);
    if (frame != FB0 && frame != FB0 + FB_SIZE)
        return result;
    volatile u16 *top = (u16 *)frame;
    /* the title's picture and texts are drawn on black over the header: two rows through them and a corner tell */
    if (!top[2 * 800 + 4] || holes(top + 12 * 800, 800) || holes(top + 28 * 800, 800))
        bar((u16 *)frame, PL_BAR);
    for (int i = 0; i < 8; i++) {
        row_card((u16 *)frame, 0, i);
        row_card((u16 *)frame, 1, i);
    }
    return result;
}

/* in place of the preset list's show / hide handler, which it calls. The title goes back to the panel before a hide;
 * as the list shows, its widgets are placed and the title moves up */
FAR __attribute__((used)) static u32 lp_pl(u32 event, u32 shown, u32 view)
{
    if (!event && !shown && PL_ON) {
        PL_ON = 0;
        replace();
    }
    if (!event && shown)                        /* first: the stock handler draws the lines as it shows the list */
        place_presets();
    u32 result = ((u32 (*)(u32, u32, u32))R32(VA + 100))(event, shown, view);
    if (!event && shown) {
        PL_ON = 1;
        replace();
    }
    return result;
}

#define METER_SCALE 0x281b9518u         /* the level meter's scale, a picture beside the knobs' title */
#define BUTTONS 0x281b8e28u             /* the six button picture widgets, 0x24 apart: +0xc x, +0x10 y, +0x14 w,
                                         * +0x18 h, +0x1c anchor, +0x1d shown, +0x20 surface (+0x24 to be drawn) */
#define GREY(l) ((u16)((l) << 10 | (l) << 5 | ((l) < 30 ? (l) + 2 : 31)))  /* no pure grey but white, none of the dial's */
#define BORDER ((u16)(6 << 10 | 6 << 5 | 8))

/* the four corners of the w x h box at p rounded (radius 9): the pixels outside become c, only the black ones if
 * `black` */
FAR static void corners(u16 *p, int w, int h, u16 c, int black)
{
    for (int j = 0; j < 9; j++)
        for (int i = 0; i < 9; i++) {
            int cx = 17 - 2 * i, cy = 17 - 2 * j;
            if (cx * cx + cy * cy <= 324)
                continue;
            for (int q = 0; q < 4; q++) {
                volatile u16 *at = p + (q & 2 ? h - 1 - j : j) * 800 + (q & 1 ? w - 1 - i : i);
                if (!black || !*at)
                    *at = c;
            }
        }
}

/* the button just drawn at (x, y) made a card. Doing it again changes nothing: it changes pure greys only */
static void card(u16 *fb, int x, int y)
{
    u16 side = fb[(y + 40) * 800 + x + 2];
    int ground = side & 31;                             /* 9 on a button that can be pressed, 4 on a dimmed one */
    int on = ground > 6;
    if (!ground && side)                                /* a coloured one (OK is green): its corners only */
        corners(fb + y * 800 + x, 128, 85, 0, 0);
    if (!ground || ground > 12)
        return;                                         /* not the stock's button (drawn over, or a card already) */
    for (int j = 0; j < 85; j++) {
        volatile u16 *p = fb + (y + j) * 800 + x;
        int base = on ? 5 - j / 43 : 3;
        for (int i = 0; i < 128; i++) {
            int v = p[i] & 31;
            if (p[i] == (v << 10 | v << 5 | v)) {
                int level = v >= ground ? base + (v - ground) * (31 - base) / (31 - ground) : base * v / ground;
                p[i] = GREY(level);
            }
            int cx = i < 8 ? 8 - i : i - 119, cy = j < 8 ? 8 - j : j - 76;
            if (cx > 0 && cy > 0) {                     /* a corner: radius 8 */
                int d2 = (2 * cx - 1) * (2 * cx - 1) + (2 * cy - 1) * (2 * cy - 1);
                if (d2 > 256)
                    p[i] = 0;
                else if (d2 > 188)
                    p[i] = BORDER;
            } else if (!i || !j || i == 127 || j == 84) {
                p[i] = BORDER;
            }
        }
    }
}

__attribute__((naked, used)) static void stock_picture(u32 canvas, u32 clip, u32 w)
{
    __asm__("push {r4, r5, r6, lr}\n mov r4, r2\n sub sp, #0x18\n mov r5, r0\n ldr.w pc, 1f\n .p2align 2\n"
            " 1: .word 0x2808e575\n");
}

#define SOFT C5(9, 9, 11)               /* the signal paths' colour (recolour's 0x4a4e59) */

/* a path corner picture just drawn: its greys to the lines' colour (the stock's line grey, 16, becomes SOFT). Doing it
 * again changes nothing that shows */
FAR static void soften(u16 *fb, u32 w)      /* a few small pictures a paint: slow memory will do */
{
    int a = R8(w + 0x1c), wide = (int)R32(w + 0x14), high = (int)R32(w + 0x18);
    int x = (int)R32(w + 0xc) - a % 3 * wide / 2, y = (int)R32(w + 0x10) - a / 3 * high / 2;
    if (a > 8 || wide > 16 || high > 16 || x < 0 || x > 800 - wide || y < 0 || y > 480 - high)
        return;
    for (int j = 0; j < high; j++) {
        u16 *p = fb + (y + j) * 800 + x;
        for (int i = 0; i < wide; i++) {
            int v = p[i] & 31;
            if (v && p[i] == (v << 10 | v << 5 | v)) {
                int to = v > 16 ? 16 : v;
                p[i] = (u16)C5(to * 9 / 16, to * 9 / 16, to * 11 / 16);
            }
        }
    }
}

/* move mode, each lifted block: the rows its picture leaves black under it where a line runs on both sides; its
 * outline's sides; its corners in the title bar's rows */
static void bridge(u16 *fb)
{
    for (u32 w = HOME_VIEW + 0x64; w < HOME_VIEW + 0x64 + 32 * 0x4c; w += 0x4c) {
        if (R8(w + 0x1d) != 1 || R32(w + 0x14) != 52 || R32(w + 0x18) != 68)
            continue;
        int x = (int)R32(w + 0xc) - 26, y = (int)R32(w + 0x10);
        if (x < 1 || x > 800 - 53 || y < 40 || y > 300 - 34)
            continue;
        u16 white = fb[(y - 28) * 800 + x];                     /* the left side, just under the top corner */
        for (int j = y - 27; white && j <= y + 19; j++) {      /* the sides, then the lower curve's pixels */
            static const u8 curve[7][4] = { { 25, 31, 31, 25 }, { 17, 31, 31, 17 }, { 12, 27, 27, 14 }, { 4, 16, 16, 6 },
                                            { 0, 15, 16, 0 }, { 0, 12, 14, 0 }, { 0, 3, 6, 0 } };
            u16 *p = fb + j * 800 + x;
            for (int i = 0; i < 4; i++) {                       /* columns 0, 1, 50, 51 */
                int v = j < y + 13 ? 31 : curve[j - y - 13][i];
                u16 *at = p + (i < 2 ? i : 48 + i);
                if (v && (!*at || *at == SOFT))
                    *at = (u16)(v << 10 | v << 5 | v);
            }
        }
        for (int j = y - 34; j < 58; j++) {                     /* in the title bar: black in from each edge */
            u16 *p = fb + j * 800 + x;
            for (int i = 0; i < 12 && !p[i]; i++)
                p[i] = p[-1];
            for (int i = 51; i > 39 && !p[i]; i--)
                p[i] = p[52];
        }
        for (int j = y + 24; j < y + 34; j++) {
            u16 *p = fb + j * 800 + x;
            if (p[-1] == SOFT && p[52] == SOFT)
                for (int i = 0; i < 52; i++)
                    if (!p[i])
                        p[i] = SOFT;
        }
    }
}

/* the stock picture widget's drawing, then the card if it drew a button; the preset list's folders and setlist arrow
 * are drawn as hidden widgets (the stock then only passes on their cleared area) */
__attribute__((used)) static void lp_picture(u32 canvas, u32 clip, u32 w)
{
    if (R32(TUNER_NODE) & 1) {
        if (w == TUNER_CHEV_L || w == TUNER_CHEV_R || w == TUNER_LIT_L || w == TUNER_LIT_R)
            return;
        /* the note and its sharp move down for good (the tuner's setup puts them back at each open): the stock also
         * erases them by their place, which must be the place they are drawn at */
        if ((w == TUNER_NOTE_IMG || w == TUNER_SHARP_IMG) && R32(w + 0x10) < TUNER_SHIFT_Y)
            R32(w + 0x10) += TUNER_SHIFT_Y;
    }
    if (w == METER_SCALE && ML_ON)      /* the panel's level meter has no place over the model list's dials */
        return;
    /* as a grid the model list's arrows and type pictures have no place */
    if (w - PL_ICONS < 8 * 0x24 || w == PL_ARROW || w == GEQ_RACK || w == MODEL_ARROWS + 0x24 ||
        w == MODEL_ARROWS + 5 * 0x24 ||
        (GRID && (w - MODEL_ARROWS < 6 * 0x24 || w - TYPE_ICONS < 8 * 0x24))) {
        u8 shown = R8(w + 0x1d);
        R8(w + 0x1d) = 0;
        stock_picture(canvas, clip, w);
        R8(w + 0x1d) = shown;
        return;
    }
    int button = w - BUTTONS < 6 * 0x24 && R32(w + 0x14) == 128 && R32(w + 0x18) == 85 && R8(w + 0x1d) == 1 &&
                 R8(w + 0x1c) == 1 && R32(w + 0x20) && R8(R32(w + 0x20) + 0x24) == 1;
    stock_picture(canvas, clip, w);
    TR_AFTER(canvas, w);                /* a NAM block's title icon and chain tile (the title row) */
#ifdef NAM_VIOLET
    if (w == TITLE_PICTURES || w - CATEGORY_ICONS < 8 * 0x24)     /* a NAM block's sign, NAM's in the rail */
        violet_picture(canvas, w);
#endif
    if (w - HOME_VIEW < HOME_SIZE && R32(w) - 563 < 6)          /* the six corner pictures */
        soften((u16 *)canvas, w);
    if (button) {
        int x = (int)R32(w + 0xc) - 64, y = (int)R32(w + 0x10);
        if (x >= 0 && x <= 800 - 128 && y >= 0 && y <= 480 - 85)
            card((u16 *)canvas, x, y);
    }
}

static u16 blend(u16 under, u16 over, int a)    /* a 0..15 */
{
    if (a >= 15)                                /* most pixels: no arithmetic */
        return over;
    u32 out = 0;
    for (int sh = 0; sh <= 10; sh += 5) {
        int u = under >> sh & 31, o = over >> sh & 31;
        out |= (u32)((u * (15 - a) + o * a + 7) / 15) << sh;
    }
    return (u16)out;
}

static int root(int v)
{
    int r = 0;
    for (int b = 64; b; b >>= 1)
        if ((r + b) * (r + b) <= v)
            r += b;
    return r;
}

/* sine of a (256 a turn) in 1/16384, from the quarter table */
static int sine(int a)
{
    int q = a & 127;
    int v = dial_sin[q > 64 ? 128 - q : q];
    return a & 128 ? -v : v;
}

/* the value 0..255 as the pointer's place, 0..192 of 256 a turn */
static int place(int value) { return (value * 192 + 127) / 255; }

/* the dial's quarter at (qx, qy) from the centre */
static u16 quarter(int qx, int qy) { return dial_q[qy * (DIAL / 2) + qx]; }

/* rows first..last of one dial into the frame at (x, y): value 0..255 along the 270 degrees from bottom left clockwise.
 * erase: black instead, only where the frame still holds this dial's pixel (what the stock drew since stays) */
static void dial(u16 *fb, int x, int y, int value, u16 colour, int first, int last, int erase)
{
    int end = place(value);
    int sx = sine(96 + 64 + end), sy = sine(96 + end);      /* from 135 degrees past three o'clock, y down */
    for (int j = first; j <= last; j++) {
        u32 line[DIAL / 2];                     /* a row built in fast memory, stored a word (two pixels) at a time */
        u16 *p = (u16 *)line;
        int low = j >= DIAL / 2, qy = low ? j - DIAL / 2 : DIAL / 2 - 1 - j;
        int py = 2 * j + 1 - DIAL;              /* half pixels from the centre */
        for (int i = 0; i < DIAL; i++) {
            int right = i >= DIAL / 2, qx = right ? i - DIAL / 2 : DIAL / 2 - 1 - i;
            u16 q = quarter(qx, qy), c = 0;
            int ring = q & 15, disc = q >> 4 & 15;
            if (ring) {
                int a = q >> 8 & 127;           /* 0..64 from straight down or up towards the side */
                /* the angle clockwise from bottom left */
                int ang = low ? (right ? 224 - a : a - 32) : (right ? 96 + a : 96 - a);
                if (ang >= 0 && ang <= 192)
                    c = blend(0, end && ang <= end ? colour : DIAL_TRACK, ring);   /* nothing lit at zero */
            } else if (disc) {
                c = blend(0, q & 0x8000 ? DIAL_RIM : dial_face[j][i & 1], disc);
                int wide = ((2 * qx + 1) * DIAL_ASPECT + 128) >> 8, px = right ? wide : -wide;
                int t = (px * sx + py * sy) >> 14;      /* along the pointer, half pixels */
                t = t < 2 * DIAL_FROM ? 2 * DIAL_FROM : t > 2 * DIAL_LEN ? 2 * DIAL_LEN : t;
                int ex = px - (t * sx >> 14), ey = py - (t * sy >> 14);
                int d2 = ex * ex + ey * ey;
                if (d2 < 36) {
                    int cover = (5 - root(d2)) * 8 + 7;
                    c = blend(c, DIAL_INK, cover > 15 ? 15 : cover);
                }
            }
            p[i] = c;
        }
        volatile u32 *to = (volatile u32 *)(fb + (y + j) * 800 + x);    /* x is even */
        if (erase) {
            volatile u16 *at = (volatile u16 *)to;
            for (int i = 0; i < DIAL; i++)
                if (p[i] && at[i] == p[i])
                    at[i] = 0;
            continue;
        }
        for (int i = 0; i < DIAL / 2; i++)
            to[i] = line[i];
    }
}

/* the slider's value, a float 0..1, as 0..255 (in integers: no soft-float routines here) */
static int scale(u32 bits)
{
    if (bits >> 31)
        return 0;
    u32 e = bits >> 23;
    if (e >= 127)
        return 255;
    u32 shift = 150 - e;                        /* 24 and up */
    if (shift > 31)
        return 0;
    return (int)((((bits & 0x7fffff) | 0x800000) * 255 + (1u << (shift - 1))) >> shift);
}

/* a few pixels of dial i's box, mixed, away from the stock slider's track: the ring left, right and top, two inside */
static u32 probe(const u16 *fb, int i)
{
    const u16 *p = fb + DIAL_Y * 800 + DIAL_X(i);
    int mid = DIAL / 2 * 800;
    u32 h = p[mid + 4];
    h = h * 31 + p[mid + DIAL - 5];
    h = h * 31 + p[2 * 800 + DIAL / 2];
    h = h * 31 + p[mid + 12];
    return h * 31 + p[mid + 800 + DIAL - 13];
}

/* the track's own pixels: a change there alone means the stock slider painted */
static u32 probe_track(const u16 *fb, int i)
{
    const u16 *p = fb + (SLIDER_Y + 1) * 800 + DIAL_X(i);
    u32 h = p[-STRIP + 4];
    h = h * 31 + p[2];
    h = h * 31 + p[DIAL - 3];
    h = h * 31 + p[4 * 800 + 2];                /* and the row under the track, which the stock clears */
    h = h * 31 + p[4 * 800 + DIAL / 2];
    return h * 31 + p[DIAL + STRIP - 5];
}

/* the rows that differ between the dial at places a and b: both pointers and the stretch of ring between them */
static void changed(int a, int b, int *first, int *last)
{
    int lo = DIAL / 2 - 4, hi = DIAL / 2 + 4;
    int from = a < b ? a : b, to = a < b ? b : a;
    for (int n = from;; n += 4) {
        if (n > to)
            n = to;
        int s = sine(96 + n);
        int y[3] = { DIAL / 2 + (s * (DIAL / 2 - DIAL_RING - 1) >> 14), DIAL / 2 + (s * (DIAL / 2) >> 14),
                     DIAL / 2 + (s * DIAL_LEN >> 14) };
        for (int k = 0; k < (n == a || n == b ? 3 : 2); k++) {  /* the pointer only at the two ends */
            if (y[k] - 4 < lo) lo = y[k] - 4;
            if (y[k] + 4 > hi) hi = y[k] + 4;
        }
        if (n == to)
            break;
    }
    *first = lo < 0 ? 0 : lo;
    *last = hi > DIAL_ROWS - 1 ? DIAL_ROWS - 1 : hi;
}

/* black either side of dial i where the stock slider's track shows */
static void hide_track(u16 *fb, int i)
{
    for (int j = TRACK_FIRST; j <= TRACK_LAST; j++) {
        volatile u32 *p = (volatile u32 *)(fb + (SLIDER_Y + j) * 800 + DIAL_X(i));
        for (int k = 1; k <= STRIP / 2; k++) {
            p[-k] = 0;
            p[DIAL / 2 + k - 1] = 0;
        }
    }
}

/* the shown menu button (a favorite's Clear, Rename, ..) that covers the pixel, or 0 */
FAR static u32 button_at(int x, int y)
{
    for (u32 w = BUTTONS; w < BUTTONS + 6 * 0x24; w += 0x24) {
        int top = (int)R32(w + 0x10);
        if (R8(w + 0x1d) == 1 && x - (int)R32(w + 0xc) + 64 >= 0 && x - (int)R32(w + 0xc) < 64 && y >= top && y < top + 85)
            return w;
    }
    return 0;
}

static u32 seen[2][6][3] __attribute__((section(".data"))) = { { { 0 } } };

/* dial i left frame n: black the pixels that are still ours, from either frame's drawing (the stock may copy across).
 * here: the box's probe when it matches a drawing's (0 none): that drawing is erased too, its frame's bit set or not */
static void gone(u16 *fb, int n, int i, u32 here)
{
    int x = DIAL_X(i), last = DIAL_ROWS - 1;
    u32 button = button_at(x + DIAL / 2, DIAL_Y + last);
    if (button)                                 /* a menu's button covers the lowest rows: its picture is not ours */
        last = (int)R32(button + 0x10) - DIAL_Y - 1;
    /* a stock slider's track there now (it shows beside our dial's place): its rest has the ring's colour, its rows stand */
    const volatile u16 *track = fb + (SLIDER_Y + 1) * 800 + x;
    int from = track[-STRIP / 2] && track[DIAL + STRIP / 2] ? SLIDER_Y - DIAL_Y : last + 1;
    for (int m = 0; m < 2; m++)
        if (m == n || DRAWN >> (8 * m + i) & 1 || (here && seen[m][i][1] == here)) {
            int value = (int)(seen[m][i][0] >> 16);
            dial(fb, x, DIAL_Y, value, (u16)seen[m][i][0], 0, from - 1, 1);
            if (from + 4 <= last)
                dial(fb, x, DIAL_Y, value, (u16)seen[m][i][0], from + 4, last, 1);
        }
}

#define PRESET_OBJ ((u32 (*)(void))0x28114a1d)
#define BLOCK_DESC ((int (*)(u32, u32, void *))0x28148ccd)
#define THUMB_X 8
#define THUMB_Y 303

static u32 thumbed[2] __attribute__((section(".data"))) = { 0, 0 };     /* the picture each frame shows */

static u32 thumbside[2] __attribute__((section(".data"))) = { 36, 36 };    /* the side of the picture each frame shows */

/* the selected block's picture (its address and side), or 0 */
FAR static u32 picture_of_selected(int *side)
{
    if (R8(TITLE_PICTURES + 0x1d) != 1)
        return 0;
    u32 st = R32(TR_STATE);
    if (st >> 16 == (R32(TITLE_PICTURES) & 0xffffu)) {
        if (st & 1)
            return TR_PICTURE(side);
        if (st & 4)                     /* a NAM model that waits: its sign, not the loaded block's picture */
            return 0;
    }
    if (R32(ICONS) != 0x49505848u)
        return 0;
    u32 half = 0, d[13];
    for (int k = 0; k < 13; k++)
        ((volatile u32 *)d)[k] = 0;
    u32 id = SEL_BLOCK(&half);
    if (BLOCK_DESC(PRESET_OBJ(), id, d) < 0)
        return 0;
    u32 pid = d[0] >> 8 | (u32)((u8 *)d)[4] << 24;
    if (pid - 147 < 2 || pid == 181 ||  /* an input or an output: the stock's icon says which, the store has one for all */
        (half && (id % 20 == 10 || id % 20 == 19)))    /* (row B's own: on its split's or merge's id) */
        return 0;
    return stored_picture(pid, side);
}

/* another screen or none: black what is still our picture (what the stock drew over it stays), and on the home view's
 * menus ask for the stock icon again */
FAR static int no_picture(void);

FAR static void unthumb(u16 *fb, int n, int home)      /* home: the home screen itself is drawn, under no menu */
{
    if (!thumbed[n])
        return;
    const volatile u16 *src = (const volatile u16 *)thumbed[n];
    u16 *at = fb + THUMB_Y * 800 + THUMB_X;
    int s = (int)thumbside[n];
    int all = 0, same = 0, other = 0;
    for (int j = 0; j < s && s <= 38; j++)
        for (int i = 0; i < s; i++) {
            u16 ours = src[j * s + i], is = at[j * 800 + i];
            all += ours != 0;
            same += ours && is == ours;
            other += is && is != ours;
        }
    /* under a quarter of it left off the home screen: another screen is drawn there now, and a pixel like ours is not
     * ours to erase. On the home screen it is the title's own icon drawn over ours (a block without a picture, the
     * hand of an empty one, or what its Action menu, Menu and assign pages show there): the rest of ours shows round it,
     * so goes. SCREEN0 is off in the Menu and on the assign pages: an icon on black there, not a drawing that fills it */
    home |= R32(HOME_VIEW) == 1 && (R8(SCREEN0) & 1 || 2 * other < s * s);
    for (int j = 0; (home || 4 * same >= all) && j < s && s <= 38; j++)
        for (int i = 0; i < s; i++)
            if (at[j * 800 + i] == src[j * s + i])
                at[j * 800 + i] = 0;
    thumbed[n] = 0;
    if (R32(HOME_VIEW) == 1 && R8(TITLE_PICTURES + 0x1d) == 1) {     /* (hidden: a notice's own icon stands there, and stays) */
        ((void (*)(void))0x2808ee39)();
        ((void (*)(u32))0x2808ee29)(R32(TITLE_PICTURES + 0x20));
        ((void (*)(void))0x2808ee45)();
        if (pictures_off())             /* gone by the setting: nothing else asks for the paint that draws the icon */
            ((void (*)(int, int))0x2808a061)(0, 1);
    }
}

static void thumbnail(u16 *fb, int n)
{
    int s = 36;
    u32 from = picture_of_selected(&s);
    u16 *at = fb + THUMB_Y * 800 + THUMB_X;
    if (!from) {                                /* ours goes, what the stock drew there since stays */
        unthumb(fb, n, 1);
        return;
    }
    const volatile u16 *src = (const volatile u16 *)from;
    int q = s / 4;
    if (thumbed[n] == from && at[q * 800 + q] == src[q * s + q] && at[2 * q * 800 + 2 * q] == src[2 * q * s + 2 * q] &&
        at[3 * q * 800 + 3 * q] == src[3 * q * s + 3 * q])
        return;
    for (int j = 0; j < 38; j++)
        for (int i = 0; i < 38; i++)
            at[j * 800 + i] = i < s && j < s ? src[j * s + i] : 0;
    thumbed[n] = from;
    thumbside[n] = (u32)s;
}

/* the model list has no room for the panel's title over its dials (the chosen model is marked in the list): what the
 * stock draws in the dials' rows, between the dials and where there is none, black */
NEAR static void untitle(u16 *fb)
{
    for (int i = -1; i < 6; i++) {
        int from = i < 0 ? 0 : DIAL_X(i) + (R8(SLIDERS + 0x5c * i + 0x3d) == 1 ? DIAL : 0);
        int to = i < 5 ? DIAL_X(i + 1) : 800;
        volatile u16 *p = fb + DIAL_Y * 800;
        for (int j = 0; j < DIAL_ROWS; j++, p += 800)
            for (int k = from; k < to; k++)
                if (p[k]) {
                    u32 button = button_at(k, DIAL_Y + j);
                    if (button)                 /* on to its right edge */
                        k = (int)R32(button + 0xc) + 63;
                    else
                        p[k] = 0;
                }
    }
}

#define TRACK C5(4, 4, 6)
#define THUMB C5(15, 15, 19)

/* a thin bar h rows down from (x, y): where the shown of total items from first stand; black when all show */
FAR static void position(u16 *fb, int x, int y, int h, int first, int total, int shown)
{
    if (total <= shown || total > 4000 || first < 0) {
        plain(fb + y * 800 + x, 3, h, 0);
        return;
    }
    int size = h * shown / total, at = h * first / total;
    if (size < 12)
        size = 12;
    if (at > h - size || first + shown >= total)
        at = h - size;
    plain(fb + y * 800 + x, 3, h, TRACK);
    plain(fb + (y + at) * 800 + x, 3, size, THUMB);
}

/* beside the grid's columns, as the stock's arrows told it: how far down the categories (or a picker's rows) and the
 * models stand; under them the knobs' page */
FAR static void places(u16 *fb)
{
    int type, cat = listed(&type), column = R8(KEYS_VIEW + 0x43), first = R8(KEYS_VIEW + 0x47);
    if (column < SPLITS || column > OUTPUTS) {
        position(fb, 195, 57, 260, first, CATEGORY_COUNT, 8);
        int count = 0, from = column < 2 ? 0 : R8(KEYS_VIEW + 0x49), bar = 0;
        if (column == 6)
            count = FAVORITE_COUNT;
        else if (cat >= 0)
            count = (int)R32(MODEL_COUNTS + 4 * (4 * cat + type));      /* (on NAM's models: the tab's part) */
#ifdef NAM_RAIL
        if (column < 2 && cat == AMP_CAT && type == NAM_TYPE)
            nam_bar_cards(column, &bar, &count);    /* the cards NAM's preview shows (model_grid): the tab's */
#else
        (void)bar;
#endif
        if (cat == FAVORITES && column < 2)
            count = FAVORITE_COUNT;
        position(fb, 796, 60, 272, from >> 2, (count + 3) >> 2, 2);     /* in lines of four, two shown */
    }
    page_number(fb, 2, 132, 326, 9, 1);      /* the box to the g's tail */
}

/* the level meter's bar (an input block's, beside the title it has no more) lies across the last two dials' rows and
 * shows inside their boxes, where a dial draws nothing: such a dial is blacked and drawn whole again */
FAR static void unmetered(u16 *fb, int n)
{
    for (int i = 4; i < 6; i++) {
        u16 *row = fb + SLIDER_Y * 800 + DIAL_X(i);
        if (R8(SLIDERS + 0x5c * i + 0x3d) == 1 && (row[1] || row[801])) {
            plain(fb + DIAL_Y * 800 + DIAL_X(i), DIAL, SLIDER_Y - DIAL_Y + TRACK_LAST + 1, 0);
            DRAWN &= ~(1u << (8 * n + i));
        }
    }
}

/* with every frame shown too: the stock paints only what it changed, so one of the two frames can keep an old pill */
FAR static void keep_grid(u16 *fb, int n)
{
    colours();
    int column = R8(KEYS_VIEW + 0x43);
    if (column >= SPLITS && column <= OUTPUTS) {
        model_grid(fb, n);
        strips(fb, n, column, 0);
        page_text(fb, n, 0);
        return;
    }
    model_pills(fb, 0);
    type_buttons(fb, n);
    model_grid(fb, n);
    places(fb);
}

static void timed(u32 began)
{
    u32 took = TICK() - began;
    LAST_TICKS = took;
    if (took > MAX_TICKS)
        MAX_TICKS = took;
}

/* ---- the keyboard on the Rename and Save screens ----------------------------------------------------------------- */

#define SLOW_CONST __attribute__((section(".far.rodata")))
#define EDIT_CHAR ((void (*)(int, u32))0x280cf529)      /* the character under the cursor moved on by r0, shown */
#define EDIT_DELETE ((void (*)(u32))0x280cf669)         /* the character under the cursor taken out */

#define KB_SHIFT 1                      /* the keys that are no character */
#define KB_CAPS 2
#define KB_BACK 3
#define KB_LEFT 4                       /* the cursor along the name */
#define KB_RIGHT 5
#define KB_ROWS 5
#define KB_KEYS 49
#define KB_Y 136
#define KB_STEP 51
#define KB_HIGH 48
#define KB_BIG 0                        /* the header font's atlases: the preset name's, for the characters, */
#define KB_WORD 1                       /* and the snapshot name's, for the keys with words */

/* the rows' keys, plain and shifted; every character is one a name can hold */
static const char kb_plain[KB_ROWS][14] SLOW_CONST = { "1234567890-=\3", "qwertyuiop", "\2asdfghjkl'", "\1zxcvbnm,./",
                                                       "\4 \5" };
static const char kb_other[KB_ROWS][14] SLOW_CONST = { "!@#$56&8()_+\3", "QWERTYUIOP", "\2ASDFGHJKL\"", "\1ZXCVBNM:.?",
                                                       "\4 \5" };
static const u8 kb_count[KB_ROWS] SLOW_CONST = { 13, 10, 11, 11, 3 };
static const char kb_word[4][6] SLOW_CONST = { "Shift", "Caps", "Back", "space" };

__attribute__((used)) static u8 kb_row SLOW = 1, kb_at SLOW = 4;   /* the key chosen: t; +180 says where (the test) */
static u8 kb_shift SLOW = 0, kb_caps SLOW = 0;
static u8 kb_full SLOW = 0;             /* the last place was typed: back takes that one, not the one before */
static u32 kb_drawn[2][KB_KEYS] SLOW = { { 0 } };       /* each frame's keys as drawn */
static u32 kb_name[2] SLOW = { 0 };                     /* and its name field */
static u32 kb_hid SLOW = 0;             /* the stock's widgets we hid: 1 bit a widget (22 letters, 1 picture) */

/* widget k of those, its shown flag: the name's 16 letters, the wheel's 6, its picture */
FAR static volatile u8 *kb_flag(int k)
{
    u32 at = k < 16 ? 0xb4 + 0x30 * k + 0x2a : k < 22 ? 0x634 + 0x30 * (k - 16) + 0x2a : 0x870 + 0x1d;
    return (volatile u8 *)(EDIT_VIEW + at);
}

/* the stock's widgets drawn again as it opens the screen next, or with the keyboard off */
FAR static void kb_restore(void)
{
    for (int k = 0; k < 23; k++)
        if (kb_hid >> k & 1)
            *kb_flag(k) = 1;
    kb_hid = 0;
}

FAR static int kb_width(int c)
{
    return c == ' ' ? 420 : c == KB_BACK ? 88 : c >= KB_SHIFT && c <= KB_RIGHT ? 96 : 54;     /* the numbers' row fits */
}

/* key (row, at): its character now, and its box's left edge */
FAR static int kb_key(int row, int at, int *x)
{
    int wide = 5 * (kb_count[row] - 1), left = 0;
    for (int k = 0; k < kb_count[row]; k++) {
        if (k == at)
            left = wide - 5 * (kb_count[row] - 1);
        wide += kb_width((u8)kb_plain[row][k]);
    }
    left = 0;
    for (int k = 0; k < at; k++)
        left += kb_width((u8)kb_plain[row][k]) + 5;
    *x = (800 - wide) / 2 + left;
    int c = (u8)kb_plain[row][at];
    int letter = c >= 'a' && c <= 'z';
    return (letter ? kb_shift ^ kb_caps : kb_shift) ? (u8)kb_other[row][at] : c;
}

/* n characters at s in the header font's atlas k, centred on (cx, cy) */
FAR static void kb_text(u16 *fb, int k, const char *s, int cx, int cy, u16 colour, u16 ground)
{
    u32 atlas = FONT + R32(FONT + 24 + 4 * k);
    int wide = 0, top = cy - R8(FONT + 16 + k);
    for (int i = 0; s[i]; i++)
        wide += R8(atlas + 4 + 8 * (s[i] - 32));
    int x = cx - wide / 2;
    ink = colour;
    for (int i = 0; s[i]; i++) {
        u32 g = atlas + 4 + 8 * (s[i] - 32);
        if (R8(g + 3))
            glyph(fb + (top + R8(g + 2)) * 800 + x, (const volatile u32 *)(FONT + R32(g + 4)), R8(g + 1), R8(g + 3), ground);
        x += R8(g);
    }
    ink = C5(31, 31, 31);
}

FAR static void kb_draw_key(u16 *fb, int row, int at, int c, int x, int chosen)
{
    int w = kb_width(c), y = KB_Y + KB_STEP * row, lit = (c == KB_SHIFT && kb_shift) || (c == KB_CAPS && kb_caps);
    u16 ground = lit ? CHOSEN_EDGE : chosen ? CHOSEN : CARD;
    plain(fb + (y + KB_HIGH) * 800 + x, w, KB_STEP - KB_HIGH, 0);       /* a letter's tail may reach under */
    slab(fb, x, y, w, KB_HIGH, 8, chosen ? 2 : 0, ground, chosen ? (lit ? PALE : CHOSEN_EDGE) : ground, 0);
    char one[2] = { (char)(c == KB_LEFT ? '<' : c == KB_RIGHT ? '>' : c), 0 };
    const char *s = c == KB_SHIFT ? kb_word[0] : c == KB_CAPS ? kb_word[1] : c == KB_BACK ? kb_word[2]
                    : c == ' ' ? kb_word[3] : one;
    kb_text(fb, s == one ? KB_BIG : KB_WORD, s, x + w / 2, y + (s == one ? 22 : 24), c == ' ' ? MUTED : PALE, ground);
}

/* the name in cells, the cursor's lit */
FAR static void kb_draw_name(u16 *fb)
{
    int length = R8(EDIT_VIEW + 0x3c), cursor = R8(EDIT_VIEW + 1);
    length = length > 16 ? 16 : length;
    slab(fb, 10, 62, 780, 67, 10, 0, CARD, CARD, 0);
    for (int i = 0; i < length; i++) {
        int x = 400 - 24 * length + 48 * i + 24;
        u16 ground = CARD;
        if (i == cursor) {
            ground = CHOSEN;
            slab(fb, x - 20, 70, 40, 51, 8, 2, ground, CHOSEN_EDGE, CARD);
        }
        char one[2] = { (char)R8(EDIT_VIEW + 0x48 + i), 0 };
        if (one[0] > ' ')
            kb_text(fb, KB_BIG, one, x, 90, PALE, ground);
        plain(fb + 119 * 800 + x - 14, 28, 2, i == cursor ? PALE : MUTED);
    }
}

/* over the stock's wheel and its Delete button (Back does that), what changed since this frame was last drawn */
FAR static void keyboard(u16 *fb, int n)
{
    if (R32(FONT) != 0x3546414c)
        return;
    for (int k = 0; k < 23; k++)            /* the stock's letters and picture: not drawn by the stock any more */
        if (*kb_flag(k) == 1) {
            *kb_flag(k) = 0;
            kb_hid |= 1u << k;
        }
    if (fb[66 * 800 + 20] != CARD || fb[124 * 800 + 780] != CARD || fb[134 * 800 + 400]) {   /* not ours: all of it */
        plain(fb + 55 * 800, 800, 336, 0);
        kb_name[n] = 0;
        for (int i = 0; i < KB_KEYS; i++)
            kb_drawn[n][i] = 0;
    }
    if (fb[440 * 800 + 197])                /* the Delete button */
        plain(fb + 391 * 800 + 133, 130, 89, 0);
    u32 hash = 5381 + R8(EDIT_VIEW + 1) * 31 + R8(EDIT_VIEW + 0x3c);
    for (int i = 0; i < 16; i++)
        hash = hash * 33 + R8(EDIT_VIEW + 0x48 + i);
    if (kb_name[n] != hash || fb[66 * 800 + 400] != CARD) {
        kb_draw_name(fb);
        kb_name[n] = hash;
    }
    for (int row = 0, k = 0; row < KB_ROWS; row++)
        for (int at = 0; at < kb_count[row]; at++, k++) {
            int x, c = kb_key(row, at, &x), chosen = row == kb_row && at == kb_at;
            int y = KB_Y + KB_STEP * row, lit = (c == KB_SHIFT && kb_shift) || (c == KB_CAPS && kb_caps);
            u32 state = 0x10000u | (u32)(c << 2) | (u32)(chosen << 1) | (u32)lit;
            u16 ground = lit ? CHOSEN_EDGE : chosen ? CHOSEN : CARD;
            if (kb_drawn[n][k] != state || fb[(y + 5) * 800 + x + 6] != ground ||
                fb[(y + KB_HIGH - 5) * 800 + x + kb_width(c) - 7] != ground) {
                kb_draw_key(fb, row, at, c, x, chosen);
                kb_drawn[n][k] = state;
            }
        }
}

/* the key of row `row` nearest under the middle of the one chosen */
FAR static void kb_move_row(int row)
{
    int x, best = 0, off = 10000;
    int middle = (kb_key(kb_row, kb_at, &x), x) + kb_width((u8)kb_plain[kb_row][kb_at]) / 2;
    for (int at = 0; at < kb_count[row]; at++) {
        kb_key(row, at, &x);
        int d = x + kb_width((u8)kb_plain[row][at]) / 2 - middle;
        d = d < 0 ? -d : d;
        if (d < off)
            off = d, best = at;
    }
    kb_row = (u8)row, kb_at = (u8)best;
}

FAR static void kb_press(u32 event, u32 view)
{
    int x, c = kb_key(kb_row, kb_at, &x), cursor = R8(view + 1), length = R8(view + 0x3c);
    if (c == KB_SHIFT) {
        kb_shift ^= 1;
        return;
    }
    if (c == KB_CAPS) {
        kb_caps ^= 1;
        return;
    }
    if (c == KB_LEFT || c == KB_RIGHT) {          /* the stock's own cursor keys: round at the ends */
        send(EDIT_KEYS_STOCK, event, view, c == KB_LEFT ? LEFT : RIGHT, 1);
        kb_full = 0;
        return;
    }
    if (c == KB_BACK) {
        if (kb_full && cursor == length - 1) {
            EDIT_DELETE(view);
        } else if (cursor > 0) {
            send(EDIT_KEYS_STOCK, event, view, LEFT, 1);
            EDIT_DELETE(view);
        }
        kb_full = 0;
        return;
    }
    if (cursor >= length || cursor >= 16)
        return;
    R8(view + 0x48 + cursor) = (u8)c;
    EDIT_CHAR(0, view);
    if (cursor < length - 1)
        send(EDIT_KEYS_STOCK, event, view, RIGHT, 1);   /* on a place, the stock filling any gap */
    kb_full = cursor == length - 1;
    kb_shift = 0;
}

/* in place of the name editor's key routine: with the keyboard the joystick moves over its keys and a press types the
 * one chosen; every other key is the stock's */
FAR __attribute__((used)) static void lp_ekeys(u32 event, u32 view)
{
    int key = R8(event + 1), press = R32(event + 4) == 1;
    if (!KB_ON || view != EDIT_VIEW || !((key >= UP && key <= RIGHT) || key == JOY_PRESS)) {
        ((void (*)(u32, u32))EDIT_KEYS_STOCK)(event, view);
        return;
    }
    if (!press)
        return;
    if (key == LEFT || key == RIGHT) {
        int n = kb_count[kb_row];
        kb_at = (u8)((kb_at + (key == RIGHT ? 1 : n - 1)) % n);
    } else if (key == UP || key == DOWN) {
        kb_move_row((kb_row + (key == DOWN ? 1 : KB_ROWS - 1)) % KB_ROWS);
    } else {
        kb_press(event, view);
    }
    REPAINT(1, 0);
}

__attribute__((used)) static void draw(u32 frame)
{
    int n = frame == FB0 ? 0 : frame == FB0 + FB_SIZE ? 1 : -1;
    if (n < 0)
        return;
    u32 began = TICK();
    titled((u16 *)frame);
    take_keys();
    if ((R32(EDIT_NODE) & 1) && KB_ON) {            /* the name editor: the keyboard, nothing of the rest */
        keyboard((u16 *)frame, frame != FB0);
        DRAWN &= ~(63u << (8 * n));
        timed(began);
        return;
    }
    if (kb_hid)
        kb_restore();
    if ((R32(MODELS_NODE) & 1) && GRID)
        keep_grid((u16 *)frame, frame != FB0);
    place_models();
    if ((R32(MODELS_NODE) & 1) && GRID && R8(KEYS_VIEW + 0x43) >= SPLITS && R8(KEYS_VIEW + 0x43) <= OUTPUTS) {
        DRAWN &= ~(63u << (8 * n));
        timed(began);
        return;
    }
    if (merging) {
        volatile u8 *focus = focus_byte();
        if (merge_view && focus && *focus + 1u != merge_view) {     /* Home: Focus View stays as it was */
            *focus = (u8)(merge_view - 1);
            repaint(1);
        } else if (R32(HOME_VIEW) == 1 && (R8(SCREEN0) & 1) && merge_chosen()) {
            unthumb((u16 *)frame, n, 0);
            DRAWN &= ~(63u << (8 * n));
            strips((u16 *)frame, n, MERGED, merge_clear != 0);
            if (merge_clear)
                merge_clear--;
            if (!merging) {                 /* left while we drew (the key's task): over the screen it cleared, */
                repaint(1);                 /* so cleared and asked for again */
                REPAINT(1, 0);
            }
            timed(began);
            return;
        } else if (R32(HOME_VIEW) != 1 || !merge_chosen()) {
            repaint(1);
        }
    }
    if (R8(STATE60) && R32(HOME_VIEW) == 1)
        bridge((u16 *)frame);
    int settings = R32(SETTINGS_NODE) & GS_ON;
    page_number((u16 *)frame, 660, 788, 319, 13, 0);    /* off the settings too: it takes its number away */
    /* Bypass and Controller Assign are the home view under another title, the knob panel raised: dials there too */
    if (R32(HOME_VIEW) == 1 && (R8(TITLES[3] + 0x2a) == 1 || R8(TITLES[4] + 0x2a) == 1))
        settings = 1;                   /* drawn as on the settings: no title picture, purple dials */
    int list = R32(MODELS_NODE) & ML_ON;
    if (!settings && !list && (!(R8(SCREEN0) & 1) || R32(HOME_VIEW) != 1 || R8(STATE60))) {
        for (int i = 0; i < 6; i++)             /* a menu leaves parts of the panel unpainted */
            if (DRAWN >> (8 * n + i) & 1)
                gone((u16 *)frame, n, i, 0);
        DRAWN &= ~(63u << (8 * n));
        unthumb((u16 *)frame, n, 0);
        return;
    }
    u32 start = TICK();
    u32 had = DRAWN >> (8 * n) & 63, now = 0;
    u16 *fb = (u16 *)frame;
    if (settings || list)
        unthumb(fb, n, 0);
    else
        thumbnail(fb, n);
    if (list) {
        untitle(fb);
        unmetered(fb, n);
        had = DRAWN >> (8 * n) & 63;
    }
    for (int i = 0; i < 6; i++) {
        u32 s = SLIDERS + 0x5c * i;
        u32 *c = seen[n][i];                    /* what we drew, and a few of its pixels */
        int ours = had >> i & 1 && probe(fb, i) == c[1];
        int x = DIAL_X(i);
        if (R8(s + 0x3d) == 1) {
            int value = scale(R32(s + 0x30));
            u32 rgb = R32(s + 0x1c);
            /* one step off in blue, as DIAL_INK is: no stock text has these exact colours, so erasing ours spares it */
            u16 colour = (u16)(((rgb >> 19 & 31) << 10 | (rgb >> 11 & 31) << 5 | (rgb >> 3 & 31)) ^ 1);
            if (settings)
                colour = (u16)(C5(22, 14, 28) ^ 1);     /* Unbound's purple: the stock's sliders there are grey */
            u32 key = (u32)value << 16 | colour;
            int painted = ours && probe_track(fb, i) != c[2];
            if (!ours || (c[0] & 0xffff) != colour) {   /* new here, or the stock painted over it: the whole dial */
                hide_track(fb, i);
                dial(fb, x, DIAL_Y, value, colour, 0, DIAL_ROWS - 1, 0);
            } else {                                    /* else only the rows that differ */
                if (c[0] != key) {
                    int first, last;
                    changed(place((int)(c[0] >> 16)), place(value), &first, &last);
                    dial(fb, x, DIAL_Y, value, colour, first, last, 0);
                }
                if (painted) {
                    hide_track(fb, i);
                    dial(fb, x, DIAL_Y, value, colour, SLIDER_Y - DIAL_Y + TRACK_FIRST,
                         SLIDER_Y - DIAL_Y + TRACK_LAST, 0);
                }
            }
            c[0] = key;
            c[1] = probe(fb, i);
            c[2] = probe_track(fb, i);
            now |= 1u << i;
        } else {                                /* the slider went, perhaps after the stock painted over part of the dial */
            /* the box can hold our dial with this frame's bit clear: the stock copied it in from the other frame (a
             * Global Settings page left by Page >: slots 5 and 6 stayed, half-erased, on the Floor, 2026-12-19). Its
             * probe still matches that drawing's, so that drawing is erased too */
            u32 p = probe(fb, i);
            u32 here = p && (p == seen[0][i][1] || p == seen[1][i][1]) ? p : 0;
            if (had >> i & 1 || here)
                gone(fb, n, i, here);
        }
    }
    DRAWN = (DRAWN & ~(63u << (8 * n))) | now << (8 * n);
    u32 took = TICK() - start;
    LAST_TICKS = took;
    if (took > MAX_TICKS)
        MAX_TICKS = took;
}

/* the Grid switch's value as words. The stock has none for a spare id: it calls itself until its stack overflows (the
 * Floor froze, 2026-11-30), so the entry must be in place before the switch is */
FAR __attribute__((used)) static int grid_text(u32 id, const volatile u32 *value, char *out, int size)
{
    static const char words[4][7] __attribute__((section(".far.rodata"))) = { "List", "Grid", "Wheel", "QWERTY" };
    const char *s = words[(id == KB_ID ? 2 : 0) + (value[1] != 0)];
    int k = 0;
    for (; k < size - 1 && s[k]; k++)
        out[k] = s[k];
    if (size > 0)
        out[k] = 0;
    return 0;
}

FAR static int no_picture(void)          /* the selection has no Focus View picture, as the meter module has it (shown) */
{
    u32 spare, d[13];
    for (int k = 0; k < 13; k++)
        ((volatile u32 *)d)[k] = 0;
    u32 id = SEL_BLOCK(&spare);
    if (BLOCK_DESC(PRESET_OBJ(), id, d) < 0)
        return 1;                               /* no description at all */
    return (d[0] >> 8 | (u32)((u8 *)d)[4] << 24) == 0xffffffffu;     /* no model in it */
}

#ifdef FULL_NOTE
/* NAM_FULL_NOTE (builds with NAM Full and Look A): while the engine lock holds (fullnam_lock.py's LOCKED, read only:
 * DSP 0 holds the Full, DSP 1 the engine, Spillover off, its UNLOCK word 0), path 2's row, which the lock shows as an
 * empty path, carries "Used by NAM Full" centred on its line. Per buffer (the render loop paints the two in turn) the
 * box drawn is kept: a box that goes or moves is taken away before the stock paint (note_undo); the note is drawn
 * after it, every home paint. The box goes
 * by the row's slot places (x 103 + 85 k, the row's y), not by its pictures: the lock leaves every slot of path 2 empty
 * and an empty slot's picture is hidden. The stock lays path 2's row out at y 270, or 234 / 306 split (0x280d38a0,
 * table 0x280d8544), always inside the home view, so a row laid out is a row shown. Nothing is drawn when the row is
 * not laid out as one (positions not set yet), in Focus View, or when the build left note_locked 0 */
#define PAINT_FRAME 0x28173654u         /* the render loop's buffer: it paints FB0 + FB_SIZE x this, then swaps */
#define P2_SLOTS (HOME_VIEW + 0x64 + 0x4c0)     /* path 2's 16 slot pictures (row A 0..7): +0xc x, +0x10 y (centres);
                                                 * an empty slot's is hidden (+0x1d 0): all eight while locked */
#define NOTE_W 168
#define NOTE_H 22
#define NOTE_CAT (0x280f87d4u + 0x2c * 12 + 0x1c)       /* Amp's colour, NAM's on the Floor (the stock's categories) */
__attribute__((section(".far.data"), used)) u32 note_locked = 0;        /* LOCKED's address: full_note.py writes it */
__attribute__((section(".far.data"), used)) u32 noted[2] = { 0, 0 };    /* each buffer's box, (x << 16 | y) + 1 */
static const char note_text[17] __attribute__((section(".far.rodata"))) = "Used by NAM Full";

FAR static u32 note_box(void)           /* the note's box now, x << 16 | y; 0: none */
{
    if (!note_locked || !((u32 (*)(void))(note_locked | 1))())
        return 0;
    int lo = 800, hi = -1, y = (int)R32(P2_SLOTS + 0x10);
    for (int k = 0; k < 8; k++) {       /* every slot of the row, empty ones too (their pictures are hidden: +0x1d 0) */
        u32 w = P2_SLOTS + 0x4c * k;
        int x = (int)R32(w + 0xc);
        if ((int)R32(w + 0x10) != y || x < 0 || x > 800)
            return 0;                   /* not laid out as one row */
        lo = x < lo ? x : lo;
        hi = x > hi ? x : hi;
    }
    int x = (lo + hi) / 2 - NOTE_W / 2, top = y - NOTE_H / 2;
    if (hi <= lo || x < 0 || x + NOTE_W > 800 || top < 60 || top + NOTE_H > 340)
        return 0;
    return (u32)x << 16 | (u32)top;
}

/* the box as we left it, by a few pixels the letters never reach (all black): its first and last columns on the line's
 * row (the stock's line runs through there), and its second and second-last rows at both ends and under path 2's slots
 * (where the stock's slot pictures reach). Any stock drawing over the box touches one of them */
FAR static int note_kept(u16 *fb, u32 box)
{
    int x = (int)(box >> 16), y = (int)(box & 0xffff);
    u16 *p = fb + y * 800 + x;
    if (p[(NOTE_H / 2) * 800] | p[(NOTE_H / 2) * 800 + NOTE_W - 1] | p[800] | p[800 + NOTE_W - 1] |
        p[(NOTE_H - 2) * 800] | p[(NOTE_H - 2) * 800 + NOTE_W - 1])
        return 0;
    for (int k = 0; k < 8; k++) {
        int c = (int)R32(P2_SLOTS + 0x4c * k + 0xc) - x;
        if (c > 0 && c < NOTE_W && (p[800 + c] | p[(NOTE_H - 2) * 800 + c]))
            return 0;
    }
    return 1;
}

/* the box and what of the letters hangs under it as they were without the note: path 2's line, which is on both sides of the
 * box, through black. Before the stock's paint, once: the finished frame is copied into the other one, and the stock draws an
 * item only while it is marked to be drawn, once, so what a second wipe took away would stay away */
#define NOTE_TAIL 6
FAR static void note_undo(u16 *fb, u32 box)
{
    u16 *p = fb + (box & 0xffff) * 800 + (box >> 16);
    for (int j = 0; j < NOTE_H + NOTE_TAIL; j++, p += 800)
        plain(p, NOTE_W, 1, p[-1] == p[NOTE_W] ? p[-1] : 0);
}

FAR static void note_draw(u16 *fb, u32 box)
{
    int x = (int)(box >> 16), y = (int)(box & 0xffff);
#ifdef NAM_VIOLET
    u32 rgb = VIOLET;
#else
    u32 rgb = R32(NOTE_CAT);
#endif
    u16 ink = (u16)C5((rgb >> 19 & 31) * 3 / 4, (rgb >> 11 & 31) * 3 / 4, (rgb >> 3 & 31) * 3 / 4);   /* quiet */
    plain(fb + y * 800 + x, NOTE_W, NOTE_H, 0);
    label(fb, (u32)note_text, 16, x + NOTE_W / 2, y + NOTE_H / 2, NOTE_W - 8, ink, 0);
}
#endif

#ifdef NAM_VIOLET
/* ---- NAM in violet (NAM_VIOLET: with NAM_AMP_LIST and NAM_FULL_NOTE) --------------------------------------------------
 * A NAM block (its preset id one of violet_ids, the NAM blocks the build has) takes the Amp category's colours wherever
 * the stock draws it: red (0xff0000, dim 0x660000), and in the title the IR's pink (0xf12f91, 0x8f4168), which ir_title
 * gives it. Only the selected block's screens and Look A's own drawings change, nothing the stock keeps:
 *   - the knob panel (home, Bypass / Controller Assign, the model list): before each paint of those views the colours
 *     the stock gave the selected block's panel widgets (the knobs' sliders and values, the top line and page marker,
 *     the title's texts) are made violet, the widget marked to be drawn (the stock's setters set red again whenever
 *     they run; the next paint makes it violet again before it is drawn). Look A's dials take the slider's colour;
 *   - the title's sign (a picture) and NAM's in the rail: drawn by the stock, their red or pink pixels then made
 *     violet in the same proportion (anti-aliased edges included); other pixels stay;
 *   - the home view's block tiles (the header module's underline, dot and the selected block's ring, drawn in the
 *     picture store's colour for the frame image, which a NAM block shares with Amp): after the home paint a NAM
 *     block's tile is drawn again in violet, the dot's blend over the picture undone first;
 *   - the rail's NAM row (nam_rail) and "Used by NAM Full" (note_draw) take VIOLET directly. */
#define VIOLET5 C5(15, 12, 31)
#define TILE_ICONS_MAGIC 0x49505848u
#define LH_TILES_ON (LH + 72)
#define DIRTY ((void (*)(u32))0x2808ee29)
#define WLOCK ((void (*)(void))0x2808ee39)
#define WUNLOCK ((void (*)(void))0x2808ee45)
#include "look_violet.h"                /* the header module's tile tables (look_panel.py, from look_header.py) */

static const u16 violet_ids[6] __attribute__((section(".far.rodata"))) = { 380, 383, 516, 517, 572, 768 };

FAR static u32 violet_pid(u32 id)       /* block id's preset id; -1: none */
{
    u32 d[13];
    for (int k = 0; k < 13; k++)
        ((volatile u32 *)d)[k] = 0;
    if (BLOCK_DESC(PRESET_OBJ(), id, d) < 0)
        return 0xffffffffu;
    return d[0] >> 8 | (u32)((u8 *)d)[4] << 24;
}

FAR static int violet_nam(u32 pid)
{
    for (int k = 0; k < 6; k++)
        if (pid == violet_ids[k])
            return 1;
    return 0;
}

FAR static int violet_selected(void)
{
    u32 spare;
    return violet_nam(violet_pid(SEL_BLOCK(&spare)));
}

FAR static u32 violet_of(u32 c)         /* Amp's and IR's colours as a NAM block's */
{
    c &= 0xffffff;
    return c == 0xff0000 || c == 0xf12f91 ? VIOLET : c == 0x660000 || c == 0x8f4168 ? VIOLET_DIM : c;
}

/* The stock gives the panel's widgets their colours through five setters (widget, colour): a text's (+0x1c), a slider's
 * (+0x1c), its dim one (+0xc) and the one between (+0x10), a rect's (+0). Each begins push {r3, r4, r5, lr}; mov r4, r0;
 * mov r5, r1; bl WLOCK (10 bytes), then compares and stores the colour and marks the widget to be drawn. In front of
 * each (patched in at the first home or list paint, as look_boot patches its hooks): violet_colour, then those
 * instructions and on into the setter. So a NAM block's panel is violet from the stock's own setting on, whatever then
 * paints it, and a stock block's stays as the stock sets it */
#define VS_N 5
static const u32 violet_setter[VS_N][4] __attribute__((section(".far.rodata"))) = {    /* at, its first words, +8 */
    { 0x2808e080, 0x4604b538, 0xf000460d, 0xfed7 }, { 0x2808dd50, 0x4604b538, 0xf001460d, 0xf86f },
    { 0x2808dc90, 0x4604b538, 0xf001460d, 0xf8cf }, { 0x2808dcc0, 0x4604b538, 0xf001460d, 0xf8b7 },
    { 0x2808ea84, 0x4604b538, 0xf000460d, 0xf9d5 } };
#define LDR_PC_PC 0xf000f8dfu           /* ldr.w pc, [pc, #0]: the next word */

/* colour c for widget w as a NAM block's: Amp's red and IR's pink (the title, ir_title) to violet; else c */
FAR __attribute__((used)) static u32 violet_colour(u32 w, u32 c)
{
    u32 v = violet_of(c);
    if (w - PANEL_LO >= PANEL_HI - PANEL_LO || v == (c & 0xffffff) || !violet_selected())
        return c;
    return (c & 0xff000000u) | v;
}

#define VIOLET_HOOK(name, back)                                                                                       \
    __attribute__((naked, used, section(".far"))) void name(void)                                                    \
    {                                                                                                                 \
        __asm__("push {r0, r2, r3, lr}\n bl violet_colour\n mov r1, r0\n pop {r0, r2, r3, lr}\n"                     \
                " push {r3, r4, r5, lr}\n mov r4, r0\n mov r5, r1\n ldr.w r3, 2f\n blx r3\n ldr.w pc, 1f\n"         \
                " .p2align 2\n 1: .word " #back "\n 2: .word 0x2808ee39\n");                                          \
    }
VIOLET_HOOK(violet_text, 0x2808e08b)
VIOLET_HOOK(violet_slider, 0x2808dd5b)
VIOLET_HOOK(violet_slider_dim, 0x2808dc9b)
VIOLET_HOOK(violet_slider_mid, 0x2808dccb)
VIOLET_HOOK(violet_rect, 0x2808ea8f)

static u32 violet_hooked __attribute__((section(".data"))) = 0;

/* once: each setter found as the stock has it (or as patched) is patched, interrupts off, as look_boot's patch */
FAR static void violet_hooks(void)
{
    static const u32 hook[VS_N] __attribute__((section(".far.rodata"))) = {
        (u32)violet_text, (u32)violet_slider, (u32)violet_slider_dim, (u32)violet_slider_mid, (u32)violet_rect };
    if (violet_hooked)
        return;
    violet_hooked = 1;
    for (int k = 0; k < VS_N; k++) {
        u32 at = violet_setter[k][0], to = hook[k] | 1;
        if (R32(at) == LDR_PC_PC && R32(at + 4) == to)
            continue;
        if (R32(at) != violet_setter[k][1] || R32(at + 4) != violet_setter[k][2] ||
            *(volatile u16 *)(at + 8) != violet_setter[k][3])
            continue;                           /* not the stock's: left alone (violet_panel still does what it can) */
        u32 mask;
        __asm__ volatile("mrs %0, primask\n cpsid i" : "=r"(mask) :: "memory");
        R32(at) = LDR_PC_PC;
        R32(at + 4) = to;
        __asm__ volatile("dsb\n isb\n msr primask, %0" :: "r"(mask) : "memory");
    }
}

/* the fallback, before the home view's and the list's paints: a red or pink colour word of a NAM block's panel (set
 * before the hooks were in) set again through its own setter, so it is drawn */
FAR static void violet_set(u32 setter, u32 w, u32 at)
{
    u32 c = R32(at), want = (c & 0xff000000u) | violet_of(c);
    if (want != c)
        ((void (*)(u32, u32))(setter | 1))(w, want);
}

FAR static void violet_panel(void)
{
    violet_hooks();
    if (!violet_selected())
        return;
    for (int i = 0; i < 6; i++) {
        u32 v = VALUES + 0x30 * i, s = SLIDERS + 0x5c * i;
        violet_set(0x2808e080, v, v + 0x1c);
        violet_set(0x2808dd50, s, s + 0x1c);
        violet_set(0x2808dc90, s, s + 0xc);
        violet_set(0x2808dcc0, s, s + 0x10);
    }
    for (int i = 0; i < 3; i++)
        violet_set(0x2808e080, TITLE_TEXTS + 0x30 * i, TITLE_TEXTS + 0x30 * i + 0x1c);
    for (int i = 0; i < 2; i++)                 /* the top line and the page marker */
        violet_set(0x2808ea84, TOP_RECTS + 0x1c * i, TOP_RECTS + 0x1c * i);
}

/* pixel p of the family of `from` (5-bit parts: p = from x t, t 0..1, give or take 2 in a part) -> `to` x t */
FAR static u16 violet_tint(u16 p, int fr, int fg, int fb, u16 to)
{
    int r = p >> 10 & 31, g = p >> 5 & 31, b = p & 31;
    if (!r)
        return p;
    int dg = g * fr - fg * r, db = b * fr - fb * r;
    if (dg < -2 * fr || dg > 2 * fr || db < -2 * fr || db > 2 * fr)
        return p;
    int tr = ((to >> 10 & 31) * r + fr / 2) / fr, tg = ((to >> 5 & 31) * r + fr / 2) / fr, tb = ((to & 31) * r + fr / 2) / fr;
    return (u16)((tr > 31 ? 31 : tr) << 10 | (tg > 31 ? 31 : tg) << 5 | (tb > 31 ? 31 : tb));
}

/* after the stock drew picture widget w: the title's sign of a NAM block, and NAM's sign in the rail, red or pink
 * pixels to violet. (The rail's signs are not pure red: their art is 29, 3, 4 in 5-bit parts and darker shades of it,
 * which the first test, pure red give or take 2, did not take: NAM's sign stayed red on the Floor) */
FAR static void violet_picture(u32 canvas, u32 w)
{
    if (R8(w + 0x1d) != 1 || (canvas != FB0 && canvas != FB0 + FB_SIZE))
        return;
    if (w == TITLE_PICTURES) {
        if (!violet_selected())
            return;
#ifdef BROWSE
        if (MARKS->magic == BR_MAGIC && MARKS->wheel_faded)     /* a waiting model's sign: the title row's to colour */
            return;
#endif
    } else {
        u32 s = R32(CATEGORIES + 0x30 * ((w - CATEGORY_ICONS) / 0x24));
        if (!(R32(MODELS_NODE) & 1) || s - 0x28000000 >= 0x2000000 || !same_text(s, (u32)nam_label))
            return;
    }
    int pw = (int)R32(w + 0x14), ph = (int)R32(w + 0x18), anchor = R8(w + 0x1c);
    int x = (int)R32(w + 0xc) - (anchor % 3) * pw / 2, y = (int)R32(w + 0x10) - (anchor / 3) * ph / 2;
    if (anchor > 8 || pw <= 0 || ph <= 0 || pw > 128 || ph > 128 || x < 0 || y < 0 || x + pw > 800 || y + ph > 480)
        return;
    u16 *p = (u16 *)canvas + y * 800 + x;
    for (int j = 0; j < ph; j++, p += 800)
        for (int i = 0; i < pw; i++) {
            u16 v = p[i];
            if (v) {                            /* pure red; the category signs' red (29, 3, 4: 0xef1821, read on a
                                                 * Floor); IR's pink */
                u16 to = violet_tint(v, 31, 0, 0, VIOLET5);
                if (to == v)
                    to = violet_tint(v, 29, 3, 4, VIOLET5);
                p[i] = to != v ? to : violet_tint(v, 30, 5, 18, VIOLET5);
            }
        }
}

FAR static u16 violet_cover(u16 b, u16 c, int n)     /* the header's cover(): c at n / 16 over b */
{
    int out = 0;
    for (int sh = 10; sh >= 0; sh -= 5) {
        int from = b >> sh & 31, to = c >> sh & 31;
        out |= ((from * (16 - n) + to * n + 8) >> 4) << sh;
    }
    return (u16)out;
}

FAR static u16 violet_uncover(u16 v, u16 c, int n)   /* what was under c at n / 16, as near as it can be told */
{
    if (n >= 16)
        return v;
    int out = 0;
    for (int sh = 10; sh >= 0; sh -= 5) {
        int b = ((v >> sh & 31) * 16 - (c >> sh & 31) * n + (16 - n) / 2) / (16 - n);
        out |= (b < 0 ? 0 : b > 31 ? 31 : b) << sh;
    }
    return (u16)out;
}

/* a block's tile again in violet, as the header's tile() draws it: the selected block's ring (its margin), then the
 * underline and the dot (grey when bypassed); was: the dot's colour the header used */
FAR static void violet_tile(u16 *fb, int x, int y, int sel, u16 mark, u16 was)
{
    for (int j = 0; j < 6 && mark != was; j++)  /* first what the header's dot lies on (a grey one stays) */
        for (int i = 0; i < 6; i++) {
            u16 *p = fb + (y + 4 + j) * 800 + x + 4 + i;
            *p = violet_uncover(*p, was, vt_dot[j][i]);
        }
    if (sel) {
        int n = 54, side = 9;
        u16 *top = fb + (y - 3) * 800 + x - 3;
        for (int j = 0; j < n; j++) {
            u16 *row = top + j * 800;
            int m = j < n / 2 ? j : n - 1 - j, full = m < side, upto = full ? 12 : side;
            for (int i = 0; i < upto; i++) {
                u16 v = i < 12 && m < 12 ? violet_cover(violet_cover(0, VIOLET5, vt_ring_out[m][i]), 0, vt_ring_in[m][i])
                                         : i < 4 || m < 4 ? VIOLET5 : 0;
                row[i] = v;
                row[n - 1 - i] = v;
            }
            if (full)
                for (int i = 12; i < n - 12; i++)
                    row[i] = m < 4 ? VIOLET5 : 0;
        }
    }
    for (int j = 0; j < 3; j++) {
        u16 *row = fb + (y + 43 + j) * 800 + x + 6;
        for (int i = 0; i < 2; i++) {
            u16 v = violet_cover(0, mark, vt_line_end[j][i]);
            row[i] = v;
            row[35 - i] = v;
        }
        for (int i = 2; i < 34; i++)
            row[i] = mark;
    }
    for (int j = 0; j < 6 && mark != was; j++) {
        u16 *row = fb + (y + 4 + j) * 800 + x + 4;
        for (int i = 0; i < 6; i++)
            if (vt_dot[j][i])
                row[i] = violet_cover(row[i], mark, vt_dot[j][i]);
    }
}

/* after a home paint that drew the chain (the header module's tiles() in it): each NAM block's tile again in violet,
 * under the same conditions and at the same place as tiles() */
FAR static void violet_tiles(u16 *fb, u32 view)
{
    if (view != HOME_VIEW || !R32(LH_TILES_ON) || R32(ICONS) != TILE_ICONS_MAGIC || *(volatile u16 *)(ICONS + 4) > 36)
        return;
    u32 spare, selected = SEL_BLOCK(&spare);
    for (int i = 0; i < 32; i++) {
        u32 w = HOME_VIEW + 0x64 + 0x4c0 * (u32)(i >> 4) + 0x4c * (u32)(i & 15);
        if (!R8(w + 0x1d) || R32(w + 0x14) != 48 || R32(w + 0x18) != 48)
            continue;
        u32 image = R32(w);
        if (image >= 1024)
            continue;
        u16 colour = *(volatile u16 *)(ICONS + 2304 + 2 * image);
        if (!colour)
            continue;
        int anchor = R8(w + 0x1c);
        int x = (int)R32(w + 0xc) - (anchor % 3) * 24, y = (int)R32(w + 0x10) - (anchor / 3) * 24;
        if (anchor > 8 || x < 3 || x > 800 - 51 || y < 61 + 3 || y > 480 - 51)
            continue;
        u32 id = 10 * (u32)(2 * (i >> 4) + ((i & 15) >> 3)) + (u32)(i & 7) + 1, pid = violet_pid(id);
        if (!violet_nam(pid))
            continue;
        int off = R8(ICONS + 16 + (image >> 3)) >> (image & 7) & 1;
        int sel = id == selected;
        if (off && !sel)
            continue;                           /* grey underline and dot, no ring: nothing of it is violet */
        violet_tile(fb, x, y, sel, off ? VT_GREY : VIOLET5, off ? VT_GREY : colour);
    }
}
#endif

/* the picture module's 32 words (fe_rows, m4/focus_emmc.s), one list for both frame buffers: where the border round a
 * slot's frame is drawn, from the buffer's start, which it wipes before the next paint (fe_old). It notes the borders of the
 * blocks it has a picture for; the header module rings the selected block without one too (Block Pictures at Off, a NAM block
 * whose capture has none), so the selected block's is noted here, after the paint */
#define FE_ROWS 0x1008c2ecu
FAR static void note_ring(void)
{
    u32 spare, id = SEL_BLOCK(&spare) - 1, slot = id % 10, i = id / 10 * 8 + slot;
    if (id >= 40 || slot > 7 || R32(ICONS) != 0x49505848u)
        return;
    u32 w = HOME_VIEW + 0x64 + 0x4c0 * (i >> 4) + 0x4c * (i & 15);
    int anchor = R8(w + 0x1c);
    int x = (int)R32(w + 0xc) - (anchor % 3) * 24, y = (int)R32(w + 0x10) - (anchor / 3) * 24;
    if (!R8(w + 0x1d) || R32(w + 0x14) != 48 || R32(w + 0x18) != 48 || anchor > 8 || x < 3 || x > 800 - 51 || y < 64 ||
        y > 480 - 51)
        return;                                 /* (the header's own conditions for a tile) */
    R32(FE_ROWS + 4 * i) = 2 * (u32)(y * 800 + x);
}

/* in place of the home view's paint, which it calls: Focus View (the installed build's, the meter's settings byte 2)
 * has no picture for an empty block and showed black where the paths are, and the Action menu moves a block, so for
 * such a paint it reads off: the paths are drawn, and the block chosen can be seen. (An input or an output has a picture:
 * the scene stays.) The byte at FOCUS_LENT from the settings says so meanwhile: Home pressed during the paint takes it
 * (plain_home, m4/floor_dsp_meter.s), and the switch is left as pressed */
#define FOCUS_LENT 140
FAR __attribute__((used)) static u32 lp_home(u32 a, u32 b, u32 c, u32 d)
{
#ifdef NAM_RAIL
    nam_closed();                       /* (the list gone some other way than its hide) */
#endif
    u32 settings = R32(VA + 152);
    volatile u8 *focus = (volatile u8 *)(settings + 2);
    int hidden = settings && *focus == 1 && (R8(STATE60) - 1u < 2u || no_picture());
#ifdef FULL_NOTE
    int n = R32(PAINT_FRAME) & 1;
    u16 *fb = (u16 *)(FB0 + FB_SIZE * (u32)n);
    u32 box = settings && *focus == 1 && !hidden ? 0 : note_box();
    if (noted[n] && noted[n] != box + 1) {      /* gone or moved */
        note_undo(fb, noted[n] - 1);
        noted[0] = noted[1] = 0;
    }
#endif
    if (hidden) {
        __asm__ volatile("cpsid i" ::: "memory");
        focus[FOCUS_LENT - 2] = *focus;         /* (pressed since it was read: off already, so nothing to put back) */
        *focus = 0;
        __asm__ volatile("cpsie i" ::: "memory");
    }
#ifdef NAM_VIOLET
    violet_panel();
#endif
    u32 result = ((u32 (*)(u32, u32, u32, u32))R32(VA + 148))(a, b, c, d);
    int chain = settings && !*focus;            /* the chain was drawn, not Focus View's scene: the switch as the paint
                                                 * saw it, so before it is put back */
    if (hidden) {
        __asm__ volatile("cpsid i" ::: "memory");
        if (focus[FOCUS_LENT - 2])              /* (pressed meanwhile: left as pressed) */
            *focus = 1;
        focus[FOCUS_LENT - 2] = 0;
        __asm__ volatile("cpsie i" ::: "memory");
    }
    if (chain && (a == FB0 || a == FB0 + FB_SIZE)) {
        note_ring();
#ifdef NAM_VIOLET
        violet_tiles((u16 *)a, b);
#endif
    }
#ifdef FULL_NOTE
    if (box && (noted[n] != box + 1 || !note_kept(fb, box))) {     /* drawn again only where the stock drew */
        note_draw(fb, box);
        noted[n] = box + 1;
    }
#endif
    return result;
}

__attribute__((naked, used)) void lp_post(void)       /* r0 the event */
{
    __asm__("push {r0, r1, r2, r3, r4, lr}\n bl moved\n pop.w {r0, r1, r2, r3, r4, lr}\n"
            " ldr.w r12, 1f\n ldr.w pc, [r12]\n .p2align 2\n 1: .word " XSTR(VA) " + 160\n");
}

/* in place of the value-text routine's first jump (the DSP meter's hook): ours for the switch, else that one */
__attribute__((naked, used)) void lp_text(void)
{
    __asm__("cmp r0, #" XSTR(GRID_ID) "\n it ne\n cmpne r0, #" XSTR(KB_ID) "\n bne 2f\n b.w grid_text\n"
            " 2: ldr.w r12, 1f\n ldr.w pc, [r12]\n .p2align 2\n"
            " 1: .word " XSTR(VA) " + 112\n");
}

__attribute__((naked, used)) void lp_present(void)   /* r0 the finished frame */
{
    __asm__("push {r0, r1, r2, r3, r4, lr}\n bl draw\n pop.w {r0, r1, r2, r3, r4, lr}\n"
            " ldr.w r12, 1f\n ldr.w pc, [r12]\n .p2align 2\n 1: .word " XSTR(VA) " + 24\n");
}
