* The playfield occupies columns 32..287. Each seven-line strip below
* spans exactly one 16-byte margin. All destinations are offsets from
* Pixels in fast RAM, with the usual shadow to bank $E1.
ScoreLeft    equ 6*160
ScoreRight   equ ScoreLeft+144
PointsLeft   equ 17*160
PointsRight  equ PointsLeft+144
HighLine     equ 37*160
CaptionLine  equ 46*160
BestLine     equ 57*160
CreditLine   equ BestLine+144

* Private to the foreground. The arcade player scores are interleaved in
* Game:$01D6..$01DB. The last three bytes of the high-score list are in D.
ScoreBCD     equ $4150
BestBCD      equ $4153
ScoreDigits  equ $4156
ScoreByte    equ $415C
ScoreDest    equ $415D
HotInk       equ $415F
PulseInk     equ $4161
LastCredit   equ $4163
ScoreStrip   equ $4200

    mx %11
ClearWithScores
    do PROFILE
    jsr Timed6986
    else
    jsr L6986
    fin
DrawScores
    stz $D4
    jsr ScoreColors
    rep #$30
    ldx #ScoreLeft
    ldy #Score1UP
    jsr CopyStrip
    ldx #ScoreRight
    ldy #Score2UP
    jsr CopyStrip
    ldx #HighLine
    ldy #ScoreHigh
    jsr CopyStrip
    ldx #CaptionLine
    ldy #ScoreCaption
    jsr CopyStrip
    ldx #HighLine+144
    ldy #CoinIcon
    jsr CopyStrip
    ldx #CaptionLine+144
    ldy #CreditLabel
    jsr CopyStrip
    lda <$59
    sta BestBCD
    sep #$30
    lda <$5B
    sta BestBCD+2
    ldx #1
    jsr DrawPlayer
    ldx #0
    jsr DrawPlayer
    jsr DrawBest
    jmp DrawCredits

* Called instead of the offscreen PrintPlyrScore on the original dirty
* path. A scoring tick normally writes just one strip. There is no idle
* polling, and live records do not modify the game's initials table.
UpdateScore
    stz $D4
    tyx
    jsr DrawPlayer
    bcs DrawBest
    rts

DrawBest
    lda BestBCD+2
    sta ScoreBCD+2
    rep #$30
    lda BestBCD
    sta ScoreBCD
    ldx #BestLine
    jmp ScoreNumber

    mx %11
DrawPlayer
    lda $01D6,x
    sta ScoreBCD
    lda $01D8,x
    sta ScoreBCD+1
    lda $01DA,x
    sta ScoreBCD+2
    txa
    asl
    tay
    rep #$30
    ldx PointsAt,y
    jsr ScoreNumber
    mx %11
    ldx #2
:compare
    lda ScoreBCD,x
    cmp BestBCD,x
    bcc :same
    bne :higher
    dex
    bpl :compare
:same
    clc
    rts
:higher
    ldx #2
:copy
    lda ScoreBCD,x
    sta BestBCD,x
    dex
    bpl :copy
    sec
    rts
PointsAt dw PointsLeft,PointsRight

* $66 is binary, updated by the arcade coin handler and start buttons.
* Take one snapshot. An IRQ during conversion is picked up next tick.
CheckCredits
    lda $66
    cmp LastCredit
    bne DrawCredits
    rts
DrawCredits
    lda $66
    sta LastCredit
    sta ScoreByte
    stz ScoreBCD
    stz ScoreBCD+1
    stz ScoreBCD+2
    ldx #8
    sed
:bit
    asl ScoreByte
    rep #$20
    lda ScoreBCD
    adc ScoreBCD
    sta ScoreBCD
    sep #$20
    dex
    bne :bit
    cld
    rep #$30
    ldx #CreditLine
    jmp ScoreNumber

* Light up the token on the very first poll of 5. During the original
* half-second coin delay the count still shows spendable credits only.
    mx %11
CoinColor
    lda $4B00
    and #$0E
    tax
    lda CoinTicks
    ora $60
    ora CoinGap
    bne :pending
    lda $66
    rep #$20
    beq :empty
    lda PaidInk,x
    bra :store
:empty
    lda RecordInk,x
    bra :store
:pending
    rep #$20
    lda ScoreInk,x
:store
    sta >Palette+16
    sep #$20
    rts

* High-score and half-credit pages choose the sky after drawing the scores.
StatusPalette
    jsr L6921
* Palette 0 uses 8 for credits, A and C for player labels, E for HIGH
* SCORE and F for digits. Avoid the optional silo colors at 9, B and D.
ScoreColors
    lda $E4
    and #$0E
    tax
    rep #$20
    lda ScoreInk,x
    sta >Palette+30
    lda RecordInk,x
    sta >Palette+28
    lda ActiveInk,x
    sta HotInk
    lda FlashInk,x
    sta PulseInk
    lda IdleInk,x
    sta >Palette+20
    sta >Palette+24
    sep #$20
    lda $93
    beq :done
    lda $91
    cmp #$06                ; final scores have no active player
    beq :done
    lda #0
    bra PlayerInk
:done
    rts

* The original 50/10-frame flash changes a single palette entry. Keep
* the label legible in both phases and the numbers steady.
FlashPlayer
    lda $D7
PlayerInk
    ldx $B9
    beq :first
    ldx #4
:first
    cmp #0
    rep #$20
    bne :pulse
    lda HotInk
    bra :write
:pulse
    lda PulseInk
:write
    sta >Palette+20,x
    sep #$20
    rts

* Background order matches RGB in shr.s.
*             white yellow magenta red cyan green blue black
ScoreInk  dw $000,$000,$000,$FFF,$000,$000,$FFF,$FFF
RecordInk dw $706,$706,$000,$FF0,$706,$506,$FF0,$FF0
ActiveInk dw $B00,$B00,$000,$FF0,$B00,$800,$FF0,$F33
FlashInk  dw $000,$000,$FFF,$FFF,$000,$000,$FFF,$FFF
IdleInk   dw $046,$046,$103,$000,$014,$014,$8EF,$5CF
PaidInk   dw $074,$054,$024,$0FF,$042,$104,$4FA,$4FA

scorePair mac
    lda ScoreBCD+]1
    and #$0F
    sta ScoreDigits+]2+1
    lda ScoreBCD+]1
    lsr
    lsr
    lsr
    lsr
    sta ScoreDigits+]2
    <<<

* Enter with X = destination offset, A16 X16. Build a centered strip in
* fast memory, including all the blanks that erase a previous longer score.
    mx %00
ScoreNumber
    stx ScoreDest
    ldx #14
    lda #0
:clear
]row = 0
    lup 7
    sta 16*]row+ScoreStrip,x
]row = ]row+1
    --^
    dex
    dex
    bpl :clear
    sep #$30
    scorePair 2;0
    scorePair 1;2
    scorePair 0;4
    ldx #0
    lda ScoreDigits
    bne :six
:skip
    inx
    cpx #5
    beq :ready
    lda ScoreDigits,x
    beq :skip
    bra :ready
:six
* Digit pairs take five bytes. Select table 20 for the even nibble and
* table 10 for the odd nibble. Neither addition can carry across a byte.
    rep #$20
    ldx #4
:pair
    lda ScoreDigits,x
    clc
    adc #$0A14
    sta ScoreDigits,x
    dex
    dex
    bpl :pair
    sep #$20
    ldx #0
:ready
    lda DigitStart,x
    sta ScoreByte
:digit
    lda ScoreDigits,x
    phx
    ldx ScoreByte
    cmp #20
    bcc :normal
    dec ScoreByte           ; compact even digit advances by two bytes
:normal
    asl
    tay
    rep #$30
    lda DigitPointers,y
    tay
]row = 0
    lup 7
    lda |3*]row,y
    sta 16*]row+ScoreStrip,x
    lda |3*]row+1,y
    sta 16*]row+ScoreStrip+1,x
]row = ]row+1
    --^
    sep #$30
    inc ScoreByte
    inc ScoreByte
    inc ScoreByte
    plx
    inx
    cpx #6
    bcs :send
    jmp :digit
:send
    rep #$30
    ldx ScoreDest
    ldy #ScoreStrip
    jsr CopyStrip
    sep #$30
    rts
DigitStart db 1,1,2,4,5,7

* One pass over a packed strip. Write each shadowed SHR word just once.
    mx %00
CopyStrip
    txa
    clc
    adc #16
    pha
:word
]row = 0
    lup 7
    lda |16*]row,y
    sta >160*]row+Pixels,x
]row = ]row+1
    --^
    iny
    iny
    inx
    inx
    txa
    cmp 1,s
    bne :word
    pla
    rts
