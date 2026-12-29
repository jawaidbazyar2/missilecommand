* The original POKEY sequencer writes $4000..$4007 in our bank.
* Refresh only changed DOC registers at the four scan-line interrupts.
SoundCtl  equ $E0C03C
SoundData equ $E0C03D
SoundLo   equ $E0C03E
SoundHi   equ $E0C03F
SysVolume equ $E100CA
LastVoice equ $4130
DocPage   equ $4138
DocLevel  equ $413C
DocFreqLo equ $4140
DocFreqHi equ $4144

docReady mac
mBusy
    lda >SoundCtl
    bmi mBusy
    <<<

docWrite mac
    pha
    docReady
    txa
    ora #]1
    sta >SoundLo
    pla
    sta >SoundData
    <<<

    mx %11
InitDOC
    jsr WaveMode
    rep #$10
    ldx #0
:wave
    docReady
    lda DocWaves,x
    sta >SoundData
    inx
    cpx #$1800
    bne :wave
    sep #$10
    jsr RegisterMode
    ldx #0
    lda #8                  ; five scanned slots, last one halted
    docWrite $E1
    ldx #3
:osc
    lda #0
    docWrite $00
    docWrite $20
    docWrite $40
    lda #$17                ; 1 KiB at resolution 7
    cpx #2
    bne :size
    lda #$27                ; 4 KiB launch noise
:size
    docWrite $C0
    lda NoisePages,x
    sta DocPage,x
    docWrite $80
    lda #0
    docWrite $A0
    dex
    bmi :done
    jmp :osc
:done
    docReady
    rts

syncVoice mac
    lda 2*]1+$4000
    cmp 2*]1+LastVoice
    beq mUnchanged
    sta 2*]1+LastVoice
    ldx #]1
    jsr WriteVoice
mUnchanged
    <<<

UpdateDOC
    jsr L7a37
    rep #$20
    syncVoice 0
    syncVoice 1
    syncVoice 2
    syncVoice 3
    sep #$20
DocUpdated
    rts

setPitch mac
    lda ]1,y
    cmp DocFreqLo,x
    beq mHigh
    sta DocFreqLo,x
    docWrite $00
mHigh
    lda ]2,y
    cmp DocFreqHi,x
    beq mEnd
    sta DocFreqHi,x
    docWrite $20
mEnd
    <<<

    mx %01
WriteVoice
    sep #$20
    tay
    xba
    pha
    and #$1F
    beq :mute
    cmp #$10
    bcc :active
:mute
    pla
    lda #0
    jmp :volume
:active
    pla
    pha
    cpx #2
    bne :other
    jmp :launch
:other
    cmp #$A0
    bcs :tone
    bit #$20
    bne :gate
    jmp :noise
:gate
    setPitch GateLo;GateHi
    lda #$94
    jmp :page
:tone
    setPitch ToneLo;ToneHi
    lda #$90
    jmp :page
:noise
    setPitch NoiseLo;NoiseHi
    lda NoisePages,x
    bra :page
:launch
    setPitch LaunchLo;LaunchHi
    lda #$80
:page
    cmp DocPage,x
    beq :same
    sta DocPage,x
    docWrite $80
:same
    pla
    and #15
    asl
    asl
:volume
    cmp DocLevel,x
    beq :done
    sta DocLevel,x
    docWrite $40
:done
    rep #$20
    rts

NoisePages db $80,$84,$80,$8C
    put doc.s
