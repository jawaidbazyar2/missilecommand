* Operate directly on packed SHR nibbles. Keep carry for left/right,
* keep Y as the crosshair counter and return with an eight-bit accumulator.
locatePixel mac
    rep #$30
    lda <]1
    splitXY
    php
    clc
    adc RowAddr,x
    tax
    sep #$20
    fetchPixel
    plp
    sep #$20
    <<<

RingMinus    equ $4106
RingPlus     equ $4108
RingMinusTag equ $410A
RingPlusTag  equ $410B
RingTerrain  equ $410C

* Choose the target bank just once per row. Both X offsets are < 128.
* The same masks work on the private cropped rows and the visible SHR.
ringPoint mac
    clc
    adc ]1
    tax
    sep #$20
    do ]3
    lda |0,x
    else
    lda >Pixels,x
    fin
    and Saved
    do WARN=2
    bit RingTerrain
    beq mNormal
    bit $B6
    bmi mNormal
    ora ]2
    bra mStore
mNormal
    fin
    ora Paint
mStore
    do ]3
    sta |0,x
    else
    sta >Pixels,x
    fin
    rep #$20
    <<<

ringRow mac
    txa
    asl
    tax
    lda RowAddr,x
    bpl mVisible
    jsr HiddenPair
    bra mDone
mVisible
    pha
    ringPoint RingPlus;RingPlusTag;0
    pla
    ringPoint RingMinus;RingMinusTag;0
mDone
    <<<

    mx %00
HiddenPair
    pha
    ringPoint RingPlus;RingPlusTag;1
    pla
    ringPoint RingMinus;RingMinusTag;1
    rts

* Reflect both coordinates with eight-bit wrap. The two points on a row
* have the same parity, so one mask and two offsets serve both rows.
    mx %11
NativeRing
    phy
    lda $9B
    sec
    sbc $9D
    do WARN=2
    sta $B0
    fin
    lsr
    tax
    lda $9B
    clc
    adc $9D
    sta $98
    lsr
    tay
    rep #$10
    stx RingMinus
    sty RingPlus
    sep #$10
    bcs :odd
    do WARN=2
    ldx $B0
    lda SiloInk,x
    sta RingMinusTag
    ldx $98
    lda SiloInk,x
    sta RingPlusTag
    lda #$10
    sta RingTerrain
    lda #$1F
    else
    lda #$9F
    fin
    sta Saved
    lda $B6
    lsr
    bra :ink
:odd
    do WARN=2
    ldx $B0
    lda SiloInkRight,x
    sta RingMinusTag
    ldx $98
    lda SiloInkRight,x
    sta RingPlusTag
    lda #1
    sta RingTerrain
    lda #$F1
    else
    lda #$F9
    fin
    sta Saved
    lda $B6
    lsr
    lsr
    lsr
    lsr
    lsr
:ink
    sta Paint
    lda $98
    sta $B0
    lda $9C
    clc
    adc $9E
    eor #$FF
    tax
    lda $9C
    sec
    sbc $9E
    eor #$FF
    sta $B1
    tay
    rep #$30
    ringRow
    sep #$20
    lda $9E
    beq :done
    rep #$20
    tyx
    ringRow
:done
    sep #$30
    ply
    ldx #0
    rts

* Only logical colors 4 and 5 are dangerous to a smart bomb.
ProbeExplosion
    locatePixel $B0
    bcc :left
    asl
    asl
    asl
    asl
:left
    sep #$10
    ldx #0
    do WARN=2
    and #$E0
    else
    and #$60
    fin
    cmp #$40
    rts

* Save and restore the exact nibble. The background bytes are in D,
* so use dp,X with the Y loop index temporarily moved into X.
armHalf mac
    mx %10
    lda Paint
    and #]3
    sta Paint
    lda Saved
    and #]3
    do ]2
    cmp Paint
    bne mSkip
    phx
    tyx
    lda <]1,x
    plx
    sta Paint
    else
    phx
    tyx
    sta <]1,x
    plx
    fin
    lda Saved
    and #$FF-]3
    ora Paint
    putPixel
mSkip
    sep #$10
    ldx #0
    rts
    <<<

crossArm mac
    mx %11
    ldx <]1+1
    lda #$66
    cpx #224
    bcc mMask
    lda #$77
mMask
    do ]3=0
    bit $98
    bmi mVisible
    lda #0
mVisible
    fin
    sta Paint
    locatePixel ]1
    sta Saved
    bcs mRight
    do WARN=1
    armHalf ]2;]3;$70
    else
    armHalf ]2;]3;$F0
    fin
mRight
    do WARN=1
    armHalf ]2;]3;$07
    else
    armHalf ]2;]3;$0F
    fin
    <<<

RestoreH crossArm $03;$16;1
RestoreV crossArm $06;$0F;1
SaveV    crossArm $00;$0F;0
SaveH    crossArm $0D;$16;0

    mx %11
SkipTransparent
    lda $06
    bit $FC
    bvs :back
    clc
    adc $03
    bra :advance
:back
    sec
    sbc $03
:advance
    sta $06
    stz $03
    clv
    jmp L6677
