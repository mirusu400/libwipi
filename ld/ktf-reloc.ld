OUTPUT_FORMAT("elf32-littlearm")
OUTPUT_ARCH(arm)
ENTRY(__wipi_ktf_body_header)

SECTIONS
{
    . = 0;
    .ktf_header : ALIGN(4)
    {
        KEEP(*(.ktf_body_header))
    }

    .text : ALIGN(4)
    {
        *(.text .text.*)
        *(.glue_7 .glue_7t .v4_bx)
    }

    .rodata : ALIGN(4)
    {
        KEEP(*(.rodata.ktf_metadata))
        *(.rodata .rodata.*)
        *(.ARM.extab .ARM.extab.*)
        __exidx_start = .;
        *(.ARM.exidx .ARM.exidx.*)
        __exidx_end = .;
    }

    .data : ALIGN(4)
    {
        *(.data .data.*)
        *(.got .got.*)
        . = ALIGN(8);
        LONG(0)
        LONG(0)
        __image_end = .;
    }

    .bss (NOLOAD) : ALIGN(8)
    {
        __bss_start = .;
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(8);
        __bss_end = .;
    }
    __wipi_bss_size = __bss_end - __bss_start;

    /DISCARD/ :
    {
        *(.comment)
        *(.note .note.*)
        *(.eh_frame .eh_frame.*)
    }
}

ASSERT(__wipi_ktf_body_header == 0, "KTF relocating body header must be first")
ASSERT(__bss_start == __image_end, "KTF BSS must immediately follow the body")
