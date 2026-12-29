* The original code has selected the launcher and the message number.
    mx %11
    do WARN=1
    put messages.s
EndWarning
    sep #$20
    plb
    rts
    fin

    do WARN=2
padMap mac
    ds 36,9*]1
    ds 71,]1
    ds 30,11*]1
    ds 85,]1
    ds 34,13*]1
    <<<
SiloInk padMap 16
SiloInkRight padMap 1
    mx %11
WavePalette
    jsr L6921
    lda $E5
    and #$0E
    tax
    rep #$20
    lda RGB,x
    sta >Palette+18
    sta >Palette+22
    sta >Palette+26
    sep #$20
    rts
HideLow
    rts
TintLow
    sec
    sbc #$16
    asl
    asl
    tax
    rep #$20
    lda #$F80
    bra SetTint
    mx %11
TintOut
    sec
    sbc #$0F
    asl
    asl
    tax
    rep #$20
    lda #$F03
SetTint
    sta >Palette+18,x
    sep #$20
    rts
    fin
