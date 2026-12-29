* Fold timing marks away completely in the normal game.
Border      equ $E0C034
Phase       equ $4120
Refreshes   equ $4122
Ticks       equ $4124
BusySyncs   equ $4126
LostSyncs   equ $4128
Idle        equ 0
Sound       equ 1
Launch      equ 2
Trails      equ 3
BlastLogic  equ 4
IRQ         equ 5
Input       equ 6
Colors      equ 7
Outgoing    equ 8
Logic       equ 9
Incoming    equ 10
Reticle     equ 11
Draw        equ 12
Blasts      equ 13
Clear       equ 14
Status      equ 15

markPhase mac
    do PROFILE
    lda #]1
    sta Phase
    sta >Border
    fin
    <<<

* Parent phase is private to each non-recursive wrapper. The interrupt
* saves its own parent on the stack. Preserve flags and A in both directions.
timeCall mac
    php
    pha
    lda Phase
    sta mParent
    markPhase ]2
    pla
    plp
    jsr ]1
    php
    pha
    lda mParent
    sta Phase
    sta >Border
    pla
    plp
    rts
mParent db 0
    <<<
