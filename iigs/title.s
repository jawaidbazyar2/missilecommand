* The marquee is already in both SHR banks, with the palettes black.
* Select the scan-line palettes and reveal them on a blanking edge.
* This runs once per launch, before game scan interrupts are enabled.
CardFrames   equ 600
    mx %11
ShowCard
    rep #$20
    ldx #198
:scb
    lda CardControl,x
    sta >SCB,x
    dex
    dex
    cpx #$FE
    bne :scb
    sep #$20
    jsr CardVBL
    rep #$20
    ldx #62
:colors
]block = 0
    lup 8
    lda 64*]block+CardControl+256,x
    sta >64*]block+Palette,x
]block = ]block+1
    --^
    dex
    dex
    bpl :colors
    sep #$20
    rep #$10
    ldx #CardFrames
CardWait
    jsr CardVBL
    lda >$E0C000
    bmi :key
    dex
    bne CardWait
    bra CardDismiss
:key
* Use the regular decoder so 5 starts one real coin pulse and Open Apple-Q
* can return straight to GS/OS. Any key also dismisses the instructions.
    sep #$10
    jsr PollInput
CardDismiss
    sep #$10
    rep #$20
    lda #0
    ldx #126
:blank
]block = 0
    lup 6
    sta >128*]block+SCB,x
]block = ]block+1
    --^
    dex
    dex
    bpl :blank
    sep #$20
    rts

    mx %10
CardVBL
:visible
    lda >$E1C019
    bmi :visible
:blanking
    lda >$E1C019
    bpl :blanking
    rts
