* Visible offsets are positive indexes from $01/2000. For cropped rows,
* bit 15 selects private storage at Game:$C000..DBFF. Never use $01/A000.
FirstRow equ 45
EndRow   equ 245
Paint    equ $4102
Saved    equ $4103
Row      equ $4104

RowAddr
    put rows.s
WriteMask
    ds 224,$C0
    ds 32,$E0
    do SHRREADS=0
ReadFill
    ds 224,$3F
    ds 32,$1F
    fin

* Entry immediately after TAX (or SEP after TAX), with X16.
fetchPixel mac
    bmi mPrivate
    lda >Pixels,x
    bra mFetched
mPrivate
    lda |0,x
mFetched
    <<<

putPixel mac
    cpx #Hidden
    bcs mPrivate
    sta >Pixels,x
    bra mStored
mPrivate
    sta |0,x
mStored
    <<<

* The original ($nn,X) uses X=0. Preserve the store's A and flags,
* and the load's non-NZ flags, including carry and overflow.
writeAt mac
    mx %11
    php
    phx
    pha
    ldx <]1+1
    and WriteMask,x
    lsr
    do WARN=2
    cmp #$10
    bne mPlain
    ldx <]1
    lda SiloInk,x
mPlain
    fin
    sta Paint
    rep #$30
    lda <]1
    jmp StorePixel
    <<<

readAt mac
    mx %11
    php
    phx
    ldx <]1+1
    lda ReadFill,x
    sta Saved
    rep #$30
    lda <]1
    jmp LoadPixel
    <<<

Write00 writeAt $00
Write03 writeAt $03
Write06 writeAt $06
Write0d writeAt $0D
Writeb0 writeAt $B0
    do SHRREADS=0
Read00 readAt $00
Read03 readAt $03
Read06 readAt $06
Read0d readAt $0D
Readb0 readAt $B0

    do WARN
    mx %11
RingPixel
    php
    lda $B1
    cmp #224
    bcs :ground
    plp
    lda #$20
    ora $B6
    php
    phx
    pha
    and #$C0
    lsr
    sta Paint
    rep #$30
    lda $B0
    jmp StorePixel
:ground
    mx %11
    plp
    jsr Readb0
    and #$20
    ora $B6
    jmp Writeb0
    fin
    fin

splitXY mac
    sta Row
    xba
    and #$00FF
    asl
    tax
    lda Row
    and #$00FF
    lsr
    <<<

shiftInk mac
    lda Paint
    lsr
    lsr
    lsr
    lsr
    sta Paint
    <<<

keepLeft mac
    do WARN=1
    and #$F8
    else
    and #$F0
    fin
    <<<

keepRight mac
    do WARN=1
    and #$8F
    else
    and #$0F
    fin
    <<<

* TAX selects the destination once. The visible path has no further
* branches for memory selection between the load and the shadowed store.
    mx %00
StorePixel
    splitXY
    bcc :left
    clc
    adc RowAddr,x
    tax
    sep #$20
    bmi :offright
    shiftInk
    lda >Pixels,x
    keepLeft
    bra :draw
:left
    mx %00
    adc RowAddr,x
    tax
    sep #$20
    bmi :offleft
    lda >Pixels,x
    keepRight
:draw
    ora Paint
    sta >Pixels,x
:finish
    sep #$10
    pla
    plx
    plp
    rts
    mx %10
:offright
    shiftInk
    lda |0,x
    keepLeft
    bra :save
:offleft
    lda |0,x
    keepRight
:save
    ora Paint
    sta |0,x
    bra :finish

    do SHRREADS=0
    mx %00
LoadPixel
    splitXY
    php
    clc
    adc RowAddr,x
    tax
    sep #$20
    fetchPixel
    plp
    sep #$20
    bcc :shift
    asl
    asl
    asl
    asl
:shift
    do WARN=2
    bpl :normal
    lda #$10
:normal
    fin
    asl
    and #$E0
    ora Saved
    sta Saved
    sep #$10
    plx
    plp
    lda Saved
    rts
    fin

* Four adjacent arcade pixels. Retain terrain and the LOW/OUT overlay.
    mx %11
EraseFour
    phx
    tya
    rep #$30
    and #$00FF
    clc
    adc $1F
    asl
    asl
    splitXY
    adc RowAddr,x
    tax
    fetchPixel
    do WARN=1
    and #$9999
    else
    and #$1111
    fin
    putPixel
    sep #$30
    plx
    lda #0
    rts

ClearPartial
    ldx #$2F
    bra ClearCommon
ClearFull
    ldx #$40
ClearCommon
    stx $07
    stz $06
    rep #$30
    lda #0
    ldx #$3E
:increments
    sta $0600,x
    dex
    dex
    bpl :increments
    ldx #$1BFE
:cropped
    sta Hidden,x
    dex
    dex
    bpl :cropped
    ldx #22878              ; 143 rows, ending before raster 188
    ldy $06
    cpy #$4000
    bne ClearSHR
    do WARN=2
    sta >Palette+18
    sta >Palette+22
    sta >Palette+26
    fin
    ldx #$03FE
:arrays
    sta $0200,x
    dex
    dex
    bpl :arrays
    ldx #31998
ClearSHR
    mx %00
    do WIPE=0
:loop
    sta >Pixels,x
    dex
    dex
    bpl :loop
    fin
    do WIPE=1
    phb
    pea $0101
    plb
    plb
    txa
    sec
    sbc #158
    tax
:storeLine
    lda #0
    put sta.s
    txa
    sec
    sbc #160
    tax
    bmi :last
    jmp :storeLine
:last
    plb
    fin
    do WIPE=2
    txa
    clc
    adc #$2001
    tay
:pushLine
    php
    sei
    tsx
    tya
    tcs
    sep #$20
    sta >$E0C005
* PEA always pushes a word. Stay in M8 so the RAMWRT-off store below
* cannot touch $C005 with a second byte and turn it right back on.
    lup 80
    pea $0000
    --^
    sta >$E0C004
    rep #$20
    tsc
    tay
    txs
    plp
    cpy #$2000
    bcc :last
    jmp :pushLine
:last
    fin
    do WIPE=3
* 125 pages, or 89 pages followed by $60 bytes. Allow IRQs between pages.
    cpx #31998
    bne :partial
    ldx #125
    bra :start
:partial
    ldx #89
:start
    lda #$2000
:page
    php
    sei
    phd
    tcd
    sep #$20
    sta >$E0C005
    rep #$20
    cpx #0
    bne :whole
    jmp :last96
:whole
    put stz_high.s
:last96
    put stz_low.s
    sep #$20
    sta >$E0C004
    rep #$20
    pld
    plp
    clc
    adc #$0100
    cmp #$9D00
    beq :last
    dex
    bmi :last
    jmp :page
:last
    fin
ClearSHREnd
    mx %00
    do WIPE
    lda #0
    fin
    sep #$30
    ldy #0
    ldx #$FF
ClearReturn
    rts

* The board latches are active low RGB in bits 3..1.
SetPalette
    ldx #14
    ldy #7
:next
    lda $4B00,y
    and #$0E
    phx
    tax
    rep #$20
    lda RGB,x
    plx
    sta >Palette,x
    do WARN=1
    sta >Palette+32,x
    fin
    sep #$20
    dex
    dex
    dey
    bpl :next
    do WARN=1
    rep #$20
    lda >Palette+14
    ldx #14
:overlay
    sta >Palette+48,x
    dex
    dex
    bpl :overlay
    sep #$20
    fin
    jmp CoinColor
RGB dw $FFF,$FF0,$F0F,$F00,$0FF,$0F0,$00F,$000
