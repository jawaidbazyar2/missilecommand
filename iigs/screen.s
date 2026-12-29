* Exchange the one-use title picture with slow video RAM at startup.
* The last 768 bytes receive the old SCBs and palettes.
    rel
SavedVGC ent
    put card_pixels.s
    ds $300
    end
