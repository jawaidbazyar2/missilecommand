* GS/OS passes our Memory Manager ID in A with native M16/X16, D and S
* already initialized. Keep its stack, but give the 6502 its own aligned D.
    rel
    xc
    xc
    mx %00
    ext Boot

Start ent
    phk
    plb
    sta |UserID
    tdc
    sta |LoaderDP
    tsc
    sta |LoaderSP
    pha
    pha
    pea $0000
    pea $0100
    lda |UserID
    pha
    pea $C005             ; locked, fixed, page aligned, bank specified
    pea $0000             ; bank zero
    pea $0000
    ldx #$0902            ; NewHandle
    jsl $E10000
    bcs NoPage
    pla
    sta |DPHandle
    sta <0
    pla
    sta |DPHandle+2
    sta <2
    lda [0]
    sta |PlayDP
    php
    sei
    cld
    phb
    phd
    tcd
GameCall
    jsl Boot
    rep #$30
    pld
    plb
    plp
    lda |DPHandle+2
    pha
    lda |DPHandle
    pha
    ldx #$1002            ; DisposeHandle
    jsl $E10000
    bra QuitGSOS
NoPage
    pla
    pla
QuitGSOS
    jsl $E100A8
    dw $2029              ; QuitGS, return to the launcher
    adrl QuitPB
:halt bra :halt
QuitPB dw 0
UserID ds 2
DPHandle ds 4
LoaderDP ds 2
LoaderSP ds 2
PlayDP ds 2

* Preserve the fast side of the display separately from the VGC.
SavedFast ent
    ds $8000
    end
