.syntax unified
.cpu arm7tdmi
.thumb

/*
 * KTF handset client entry.  The loader checks the two identification words,
 * enters at file offset zero, and passes the decimal client.bin BSS suffix in
 * r0.  The table appended at __wipi_ktf_relocation_count lists body-relative
 * R_ARM_ABS32 words.  The five-word body header then supplies the optional
 * secondary range, BSS bounds, and returned WipiExe pointer.
 */
.section .text.ktf_reloc_stub, "ax", %progbits
.balign 4
.global _start
.type _start, %function
.thumb_func
_start:
    b .Lrelocate
    nop
    .long 0x20040224
    .long 0x00020001

.Lrelocate:
    push {r4, r5, lr}
    movs r4, r0
    adr r1, __wipi_ktf_relocation_count
    ldr r2, [r1]
    adds r1, #4
    lsls r3, r2, #2
    adds r0, r1, r3
    cmp r2, #0
    beq .Lsecondary

.Labsolute_loop:
    ldr r3, [r1]
    ldr r5, [r0, r3]
    adds r5, r5, r0
    str r5, [r0, r3]
    adds r1, #4
    subs r2, #1
    bne .Labsolute_loop

.Lsecondary:
    ldr r1, [r0, #0]
    ldr r2, [r0, #4]
.Lsecondary_loop:
    cmp r1, r2
    bhs .Lbss
    ldr r3, [r1]
    adds r3, r3, r0
    str r3, [r1]
    adds r1, #4
    b .Lsecondary_loop

.Lbss:
    ldr r1, [r0, #8]
    ldr r2, [r0, #12]
    subs r3, r2, r1
    cmp r4, r3
    bne .Lfail
    movs r5, #0
.Lbss_loop:
    cmp r1, r2
    bhs .Ldone
    str r5, [r1]
    adds r1, #4
    b .Lbss_loop

.Ldone:
    ldr r0, [r0, #16]
    pop {r4, r5}
    pop {r3}
    bx r3

.Lfail:
    movs r0, #0
    pop {r4, r5}
    pop {r3}
    bx r3
.size _start, .-_start

.balign 4
.global __wipi_ktf_relocation_count
.type __wipi_ktf_relocation_count, %object
__wipi_ktf_relocation_count:
    .long 0xffffffff
.size __wipi_ktf_relocation_count, 4
