* Translate ADB deltas and key strobes into four arcade polls per refresh.
CoinTicks  equ $4110
StartTicks equ $4111
TwoTicks   equ $4112
LeftTicks  equ $4113
MidTicks   equ $4114
RightTicks equ $4115
CoinQueue  equ $4118
CoinGap    equ $4119
PollPending equ $411A

    mx %11
PollInput
    lda #$FF
    sta Buttons
    lda #$67
    sta $4900
    lda >KMSTATUS
    bpl :keys
    and #2
    bne :discard
    lda >MouseData           ; X, signed seven-bit
    asl
    cmp #$80
    ror
    clc
    adc $94
    sta $94
    lda >MouseData           ; Y, positive down. Game Y increases upwards.
    asl
    cmp #$80
    ror
    eor #$FF
    sec
    adc $95
    sta $95
    bra :keys
:discard
    lda >MouseData
:keys
    lda >$E0C000
    bpl :switches
    and #$7F
    cmp #'Q'
    beq :modifier
    cmp #'q'
    bne :key
:modifier
    lda >$E0C025             ; Open Apple is latched until KBDSTRB
    bpl :consume
    inc QuitRequest
:consume
    lda >$E0C010
    bra :switches
:key
    sta >$E0C010
    cmp #$08
    bne :right
    lda $94
    sec
    sbc #4
    sta $94
    bra :switches
:right
    cmp #$15
    bne :up
    lda $94
    clc
    adc #4
    sta $94
    bra :switches
:up
    cmp #$0B
    bne :down
    lda $95
    clc
    adc #4
    sta $95
    bra :switches
:down
    cmp #$0A
    bne :other
    lda $95
    sec
    sbc #4
    sta $95
    bra :switches
:other
    and #$5F
    ldx #5
:find
    cmp KeyCodes,x
    beq :pressed
    dex
    bpl :find
    bra :switches
:pressed
    sta PollPending
    cpx #0
    bne :button
    lda CoinQueue
    cmp #40
    bcs :switches
    inc CoinQueue
    bra :switches
:button
    lda Durations,x
    sta CoinTicks,x
:switches
* Buttons and IN1 were released above. Skip the six countdowns as long
* as no start, coin or fire pulse is pending. Mouse polling is unaffected.
    lda PollPending
    bne :scan
    rts
:scan
    stz PollPending
* Give consecutive 5 presses distinct open and closed switch intervals.
* The board requires at least eight released polls between two coins.
    lda CoinTicks
    bne :buttons
    lda CoinGap
    beq :queued
    sta PollPending
    dec CoinGap
    bra :buttons
:queued
    lda CoinQueue
    beq :buttons
    dec CoinQueue
    lda Durations
    sta CoinTicks
    lda #12
    sta CoinGap
:buttons
    ldx #5
:poll
    lda CoinTicks,x
    beq :next
* A short start must survive a long title redraw until it can be accepted.
    cmp #1
    bne :decay
    cpx #0
    beq :decay
    cpx #3
    bcs :decay
    lda $93
    bne :decay
    cpx $66
    beq :active
    bcc :active
    lda CoinGap             ; start pressed while coin is being validated
    ora $60
    bne :active
:decay
    dec CoinTicks,x
:active
    lda ButtonMasks,x
    sta PollPending
    cpx #3
    bcs :fire
    trb Buttons
    bra :next
:fire
    trb $4900
:next
    dex
    bpl :poll
    rts
KeyCodes db $15,$11,$12,$41,$53,$44
Durations db 24,48,48,6,6,6
ButtonMasks db $20,$10,$08,4,2,1
