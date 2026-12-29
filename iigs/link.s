* GS/OS application. Only Game needs a bank boundary for the 6502 tables.
    dsk MISSILE.SYS16
    typ $B3
    asm entry.s
    knd #$1100
    ali None
    sna Main

    asm main.s
    knd #$1100
    ali BANK
    sna Game

    asm screen.s
    knd #$1101
    ali None
    sna Screen
