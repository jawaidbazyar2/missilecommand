* Preserve the GLU settings, all programmable DOC registers, and exactly
* the 6 KiB of waveform RAM that the game replaces. A DOC read returns the
* preceding transfer. Prime the pipeline before a sequential read.
SavedDoc      equ $0800
SavedWave     equ $1000
SavedScan     db 0
SavedAddr     dw 0
SavedMode     db 0

    mx %11
RegisterMode
    docReady
    lda >SysVolume
    and #$0F
    sta >SoundCtl
    lda #0
    sta >SoundHi
    rts

WaveMode
    docReady
    lda >SysVolume
    and #$0F
    ora #$60
    sta >SoundCtl
    lda #0
    sta >SoundLo
    lda #$80
    sta >SoundHi
    rts

DocPeek
    docReady
    tya
    sta >SoundLo
    lda >SoundData
    docReady
    lda >SoundData
    rts

DocPoke
    pha
    docReady
    tya
    sta >SoundLo
    pla
    sta >SoundData
    rts

* Skip the control row and the read-only sample latches.
NextReg
    dey
    cpy #$BF
    bne :sample
    ldy #$9F
:sample
    cpy #$7F
    bne :check
    ldy #$5F
:check
    cpy #$FF
    rts

SaveSound
    docReady
    and #$60
    sta SavedMode
    lda >SoundLo
    sta SavedAddr
    lda >SoundHi
    sta SavedAddr+1
    jsr RegisterMode
    ldy #$BF
:stop
    jsr DocPeek
    sta SavedDoc,y
    lda #1
    jsr DocPoke
    dey
    cpy #$A0
    bcs :stop
    ldy #$E0
    jsr DocPeek
    ldy #$E1
    jsr DocPeek
    sta SavedScan
    ldy #$DF
:reg
    jsr DocPeek
    sta SavedDoc,y
    jsr NextReg
    bcc :reg
    jsr WaveMode
    lda >SoundData
    rep #$10
    ldx #0
:wave
    docReady
    lda >SoundData
    sta SavedWave,x
    inx
    cpx #$1800
    bne :wave
    sep #$10
    rts

RestoreSound
    jsr RegisterMode
    ldy #$BF
:stop
    lda #1
    jsr DocPoke
    dey
    cpy #$A0
    bcs :stop
    jsr WaveMode
    rep #$10
    ldx #0
:wave
    docReady
    lda SavedWave,x
    sta >SoundData
    inx
    cpx #$1800
    bne :wave
    sep #$10
    jsr RegisterMode
    ldy #$DF
:reg
    lda SavedDoc,y
    jsr DocPoke
    jsr NextReg
    bcc :reg
    ldy #$E1
    lda SavedScan
    jsr DocPoke
    ldy #$BF
:ctrl
    lda SavedDoc,y
    jsr DocPoke
    dey
    cpy #$A0
    bcs :ctrl
    docReady
    lda SavedAddr
    sta >SoundLo
    lda SavedAddr+1
    sta >SoundHi
    lda >SysVolume
    and #$0F
    ora SavedMode
    sta >SoundCtl
    rts
