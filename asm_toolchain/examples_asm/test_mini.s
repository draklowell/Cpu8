
.rodata
number:
    .byte 0x12

data:
    .byte 0x15

.global main
.text
main:
    ldi sp, 0xFFFE
    push ac
    ld zl, [number]

    ld ac, [number]
    hlt
