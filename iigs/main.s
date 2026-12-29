* All arcade offsets refer to this bank, selected by the GS/OS loader.
    rel
    xc
    xc
    mx %11
    ext SavedFast,SavedVGC
    put config.s
    put border.s

Buttons     equ $4801
SwitchR8    equ $4A01
Seed        equ $4100
QuitRequest equ $4116
CompareByte equ $4117
VGCINT      equ $E0C023
VGCACK      equ $E0C032
KMSTATUS    equ $E0C027
MouseData   equ $E0C024
IntMgr      equ $E10010
SCB         equ $019D00
Palette     equ $019E00
Pixels      equ $012000
WarningY    equ 176
Hidden      equ $C000

* Score code and graphics fit above the DOC backup ($1000..$27FF).
    ds $2800
    put scores.s
    put score_art.s
    put title.s
CardControl
    put card_ctl.s

* $0100..$063F and $4000..$4D00 are private board RAM and I/O latches.
* Keep the original 16-bit jump tables, split pointers and data offsets.
    ds $4000-*
    ds $1000
    mx %11
    put game.s

    mx %00
Boot ent
    phk
    plb
    sep #$30
ReadLang
    lda >$E0C02B
    sta SavedLang
    jsr TakeOver
    jsr SaveSound
    ldx #0
    txa
:clear
    sta <$00,x
    sta $0100,x
    sta $4000,x
    sta $4100,x
    sta $4B00,x
    inx
    bne :clear
    lda #$80                ; one coin, English
    sta $4A00
    lda #$77                ; six cities, upright, mini trackball
    sta SwitchR8
    eor #$7F
    sta $F4
    lda #$82
    sta $F3
    lda #$FF
    sta $ED
    sta $EF
    sta $F1
    sta Buttons
* The title wait runs before the first scan IRQ. Initialize the coin
* switches as released, just as after eight idle polls at L7847.
    lda #$1F
    sta $5C
    sta $5D
    sta $5E
    lda #$67
    sta $EE
    sta $F0
    sta $F2
    sta $4900
    lda #$40
    sta $F5
    lda #1
    sta Seed
    lda #$AD
    sta Seed+1
    markPhase Sound
    jsr InitDOC
    markPhase Idle
    jsr ShowCard
    lda QuitRequest
    beq :play
    jmp LeaveGame
:play
    markPhase Clear
    jsr ClearFull
    markPhase Idle
    lda #$5C
    sta >IntMgr
    phk
    pla
    sta >IntMgr+3
    rep #$20
    lda #ScanIRQ
    sta >IntMgr+1
    sep #$20
    lda #$40
    sta >SCB
    sta >SCB+65
    sta >SCB+130
    sta >SCB+195
    do WARN=1
    lda #1
    ldx #7
:warn
    sta >SCB+WarningY,x
    dex
    bpl :warn
    fin
    lda #$DF
    sta >VGCACK
    lda #2
    sta >VGCINT
    jmp L5001                ; original CLI and initialization

* Quit is requested by the keyboard IRQ but always taken from the main
* loop with the JSL return address at the top of the loader's stack.
LeaveGame
    sei
    cld
    lda #0
    sta >VGCINT
    lda #$DF
    sta >VGCACK
    jsr RestoreSound
    jsr HandBack
    rep #$30
    rtl

* The native ROM sets overflow for BRK. Chain unrelated interrupts to the
* displaced vector with the incoming widths, flags, DBR and registers.
    mx %11
ScanIRQ
    bvs SavedIRQ
    php
    rep #$30
    pha
    sep #$20
    lda >VGCINT
    and #$22
    cmp #$22
    beq ScanLine
    rep #$20
    pla
    plp
SavedIRQ ds 4
ScanLine
    mx %10
    phx
    phy
    phb
    phk
    plb
    sep #$30
    cld
    do PROFILE
    lda Phase
    pha
    markPhase IRQ
    fin
    lda #$DF
    sta >VGCACK
    markPhase Input
    jsr PollInput
    markPhase IRQ
    lda $FB
    and #3
    bne :tick
    do PROFILE
    rep #$20
    inc Refreshes
    sep #$20
    lda 1,s
    beq :idle
    rep #$20
    inc BusySyncs
    sep #$20
:idle
    lda $9F
    beq :consumed
    rep #$20
    inc LostSyncs
    sep #$20
:consumed
    fin
    lda #$80
    tsb $4900
:tick
    jsr L7b6a
    bit $4900
    bpl :done
    markPhase Colors
    jsr SetPalette
    markPhase IRQ
:done
    do PROFILE
    pla
    sta Phase
    sta >Border
    fin
    plb
    rep #$30
    ply
    plx
    pla
    plp
    rti

    mx %11
SpecialChar
    stz $07
    phx
    ldx $06
    lda <$00,x              ; the ticker table holds direct-page offsets
    plx
    ldy #0
    rts

* Eight Galois steps per byte. Both IRQ and foreground use this state.
Random
    php
    sei
    rep #$20
    lda Seed
    lup 8
    lsr
    bcc *+5
    eor #$B400
    --^
    sta Seed
    plp
    mx %11
    ora #0
    rts

    do PROFILE
TickStart
    markPhase Logic
    lda #0
    jmp L503e
    fin
TickFinish
    markPhase Status
    jsr L50a6
    do PROFILE
    jsr CheckCredits
    rep #$20
    inc Ticks
    sep #$20
    markPhase Idle
    rts
    else
    jmp CheckCredits
    fin

    put system.s
    put input.s
    put shr.s
    do SHRREADS
    put reads.s
    fin
    put pixels.s
    put warnings.s
    put sound.s
    put save_doc.s
EndCode
    ds Hidden-*
HiddenRows ds $1C00
    end
