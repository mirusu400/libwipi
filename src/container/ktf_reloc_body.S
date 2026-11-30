.syntax unified
.cpu arm7tdmi
.thumb

.section .ktf_body_header, "a", %progbits
.balign 4
.global __wipi_ktf_body_header
.type __wipi_ktf_body_header, %object
__wipi_ktf_body_header:
    /* Empty secondary relocation range; all absolute words are explicit. */
    .long __image_end
    .long __image_end
    .long __bss_start
    .long __bss_end
    .long __wipi_ktf_wipi_exe
.size __wipi_ktf_body_header, .-__wipi_ktf_body_header
