* Save both sides of SHR. Some GS/OS launchers leave different SCBs,
* palettes or pixels in the fast shadow and the VGC's actual video RAM.
    mx %11
TakeOver
    lda >$E0C036
    sta SavedSpeed
    ora #$80
    sta >$E0C036
    lda SavedLang
    and #$EF
    sta >$E0C02B
    lda >$E0C029
    sta SavedVideo
    lda >$E0C035
    sta SavedShadow
    lda >Border
    and #$0F
    sta SavedBorder
    lda >$E0C01A
    sta SavedText
    lda >$E0C018
    sta Saved80Store
    lda >$E0C014
    sta SavedWrite
    lda >$E0C041
    and #$1F
    sta SavedIntEn
    lda >KMSTATUS
    and #$54
    sta SavedKM
    lda >VGCINT
    and #7
    sta SavedVGCInt
    lda #0
    sta >$E0C041
    sta >KMSTATUS
    sta >VGCINT
    sta >$E0C000
    sta >$E0C004
    sta >Border
    lda >$E0C010
    lda #$C1
    sta >$E0C029
    sta >$E0C050
    lda #$B7
    sta >$E0C035
    rep #$30
    lda >IntMgr
    sta SavedIRQ
    lda >IntMgr+2
    sta SavedIRQ+2
* Black out the old palettes and disable all SCBs before exchanging
* the title pixels. Read both banks before the shadowed write to $01.
    ldx #$7FFE
:controls
    lda >Pixels,x
    sta >SavedFast,x
    lda >$E12000,x
    sta >SavedVGC,x
    lda #0
    sta >Pixels,x
    dex
    dex
    cpx #$7D00
    bcs :controls
:save
    lda >Pixels,x
    sta >SavedFast,x
    lda >$E12000,x
    pha
    lda >SavedVGC,x
    sta >Pixels,x
    pla
    sta >SavedVGC,x
    dex
    dex
    bpl :save
    sep #$30
    rts

HandBack
    rep #$30
    lda SavedIRQ
    sta >IntMgr
    lda SavedIRQ+2
    sta >IntMgr+2
    sep #$20
    lda #$BF               ; disable SHR mirroring while restoring both banks
    sta >$E0C035
    rep #$20
    ldx #$7FFE
:restore
    lda >SavedFast,x
    sta >Pixels,x
    lda >SavedVGC,x
    sta >$E12000,x
    dex
    dex
    bpl :restore
    sep #$30
    lda SavedShadow
    sta >$E0C035
    lda SavedVideo
    sta >$E0C029
    lda SavedText
    bpl :graphics
    sta >$E0C051
:graphics
    lda Saved80Store
    bpl :store
    sta >$E0C001
:store
    lda SavedWrite
    bpl :main
    sta >$E0C005
:main
    lda SavedBorder
    sta >Border
    lda SavedLang
    sta >$E0C02B
    lda SavedSpeed
    sta >$E0C036
    lda >$E0C010
    lda #$DF
    sta >VGCACK
    lda SavedIntEn
    sta >$E0C041
    lda SavedKM
    sta >KMSTATUS
    lda SavedVGCInt
    sta >VGCINT
    rts

SavedSpeed    db 0
SavedLang     db 0
SavedVideo    db 0
SavedShadow   db 0
SavedText     db 0
SavedBorder   db 0
Saved80Store  db 0
SavedWrite    db 0
SavedIntEn    db 0
SavedKM       db 0
SavedVGCInt   db 0
