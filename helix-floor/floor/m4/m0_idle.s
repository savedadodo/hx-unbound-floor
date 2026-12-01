@ Audio core (Cortex-M0) hooks: keep I2S receiving while the PC has no audio stream.
@
@ RAM trial on a Floor (v3.80), for the level meters (io_meter.c). Assembled for cortex-m0 and written to the unused
@ 0x200066d0: the word at 0x200034b4 (the stream start's mutex take) becomes `bl pre` (0xf003 0xf90c), and the USB audio
@ context's I2S stop pointer (0x20006b5c) becomes `idle`, 0x200066f4 | 1. Idle receive starts after the next PC stream
@ closes. A build would have to start it at audio start-up instead. Its loader and emulator test need a RAM snapshot of
@ the owner's unit and are not part of the repository.
        .syntax unified
        .thumb
        .text
pre:                            @ in place of start()'s mutex take; r0 = r4 = USB audio context
        push {r4, lr}
        movs r4, r0
        ldr r3, =0x200007a9
        blx r3
        movs r3, #0x81
        ldrb r3, [r4, r3]
        cmp r3, #0
        bne 1f
        ldr r3, =0x200045c9     @ I2S stop: start() then finds it as stock leaves it
        blx r3
        movs r2, #0
        movs r3, #0x40
        strb r2, [r4, r3]       @ receive ring index
        movs r3, #0x46
        strh r2, [r4, r3]       @ offset in the entry
        movs r3, #0x80
        strb r2, [r4, r3]       @ the sync guard, as stock leaves it
1:      pop {r4, pc}

        .balign 4
        .global idle
idle:                           @ in place of the context's I2S stop pointer (called at the end of stop())
        push {r4, lr}
        ldr r3, =0x200045c9
        blx r3
        ldr r4, =0x20006af8
        ldr r0, =0x20007ba0     @ receive ring: 8 entries of 32 bytes
        ldr r1, =0x200058c4     @ their data, 0xe0 apart
        movs r2, #0
2:      str r1, [r0, #0x10]
        str r2, [r0, #0x14]
        movs r3, #0xc0
        str r3, [r0, #0x18]
        adds r1, #0xe0
        adds r0, #32
        ldr r3, =0x20007ca0
        cmp r0, r3
        bne 2b
        movs r3, #0x40
        strb r2, [r4, r3]
        movs r3, #0x46
        strh r2, [r4, r3]
        movs r2, #1
        movs r3, #0x80
        strb r2, [r4, r3]       @ a lost frame sync must not wake the resync task (it would start the stream)
        ldr r3, =0x20004569     @ I2S start
        blx r3
        pop {r4, pc}
        .pool
