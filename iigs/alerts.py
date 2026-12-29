"""Exercise every launcher through the real JSRs after the gameplay test."""
import struct

from gs2debug import MEM_MAIN, REG_A, REG_P, REG_PC, REG_X, REG_Y


def test_warnings(c, syms, run_to):
    # This disposable machine is already in paid play. Point the CPU at
    # the game's own call sites without changing code or the return stack.
    # Mask IRQs here only, to isolate each update from unrelated work.
    sprite = syms["WARN"] == 1
    y = syms["WarningY"]
    regs = c.get_regs()

    def trigger(pc, value, end, entry=None):
        c.set_regs(REG_PC | REG_A | REG_X | REG_Y | REG_P, pc=pc,
                   a=value, x=value, y=0x24, p=regs[13] | 4)
        if entry is not None:
            start = run_to(c, entry)
        finish = run_to(c, end)
        if entry is not None:
            state = c.get_regs()
            assert state[14:16] == regs[14:16] and state[24:28] == regs[24:28]
            assert struct.unpack_from("<HH", state, 20) == (value, 0x24)
            return (finish.c14m - start.c14m) / 14.31818

    def screen():
        frame = c.read_mem(MEM_MAIN, 0x012000, 32000)
        assert frame == c.read_mem(MEM_MAIN, 0xe12000, 32000)
        return frame

    def text_mask(index):
        # Use PrintMessagePr itself as the oracle. Its original lines
        # 248..255 live in the private row buffer outside the visible crop.
        c.write_mem(MEM_MAIN, 0xd800, bytes(1024))
        trigger(0x5f1f, index, 0x5f22)
        source = c.read_mem(MEM_MAIN, 0xd800, 1024)
        assert any(source)
        result = bytearray(32000)
        for i, pair in enumerate(source):
            row, x = divmod(i, 128)
            result[(y+row)*160+16+x] = (0x80 if pair & 0xf0 else 0) | (8 if pair & 15 else 0)
        return result

    scbs = c.read_mem(MEM_MAIN, 0xe19d00, 200)
    assert [i for i,v in enumerate(scbs) if v & 15] == (list(range(y, y+8)) if sprite else [])
    expected = bytearray(screen())
    if sprite:
        # Bit 3 belongs to the warning layer only on the eight palette-1
        # rows. On palette 0 the side scores also use indices above seven.
        layer = slice(y*160, (y+8)*160)
        live = bytes(b & 0x88 for b in expected[layer])
        want = bytes(a | b for a,b in zip(text_mask(0x0f), text_mask(0x17)))
        assert live == want[layer], "Expected OUT at left and LOW at center during gameplay"
        # Clear just the warning layer for the isolated comparisons below.
        expected[layer] = bytes(v & 0x77 for v in expected[layer])
        c.write_mem(MEM_MAIN, 0x012000, expected)
    else:
        pal = struct.unpack("<16H", c.read_mem(MEM_MAIN, 0xe19e00, 32))
        assert (pal[9], pal[11], pal[13]) == (0xf03, 0xf80, pal[1]), "Live pad colors"
    for message, first, pc, entry, end, tint in (
            ("LOW", 0x16, 0x52fb, 0x6824, 0x52fe, 0xf80),
            ("OUT", 0x0f, 0x5311, 0x6836, 0x5314, 0xf03)):
        timings = []
        for silo in range(3):
            if sprite:
                if message == "OUT":
                    old = text_mask(0x16 + silo)
                    # Vary the playfield under LOW before replacing it.
                    for i, mask in enumerate(old):
                        expected[i] = (expected[i] ^ ((mask >> 3) * 7)) & ~mask
                    c.write_mem(MEM_MAIN, 0x012000,
                                bytes(a | b for a, b in zip(expected, old)))
                ink = text_mask(first + silo)
                for i, mask in enumerate(ink):
                    expected[i] |= mask
            else:
                palette = bytearray(c.read_mem(MEM_MAIN, 0xe19e00, 32))
                struct.pack_into("<H", palette, 18 + 4*silo, tint)
            timings.append(trigger(pc, silo, end, entry))
            assert screen() == expected, f"{message} changed unexpected pixels at silo {silo}"
            if not sprite:
                assert c.read_mem(MEM_MAIN, 0xe19e00, 32) == palette
        print(f"{message} verified, left/middle/right µs with IRQ masked:",
              [round(t, 2) for t in timings])

    # Hit the native ring path on both sides of the two/three-plane boundary.
    # Verify both halves of the byte, including a warning and a tagged pad.
    cases = [(223, 8, 6, 4, 0), (224, 8, 1, 5, 1)]
    if sprite:
        cases = [(row, x, before|8, lit|8, after|8) for row,x,before,lit,after in cases]
    else:
        cases = cases[:1] + [(240, x, ink, 5, ink)
                             for x,ink in [(8,9), (112,11), (228,13)]]
    for row, x, before, lit, after in cases:
        addr = 0x012010 + (row-45)*160 + x//2
        for side in (0, 1):
            c.write_mem(MEM_MAIN, addr, bytes([before * 17]))
            c.write_mem(MEM_MAIN, 0xb0, bytes([x+side, row]))
            c.write_mem(MEM_MAIN, 0x9b, bytes([x+side, 255-row, 0, 0]))
            for color, pixel in [(0x80, lit), (0, after)]:
                c.write_mem(MEM_MAIN, 0xb6, bytes([color]))
                trigger(0x5ea7, 0, 0x5eaa)
                want = (before << 4 | pixel) if side else (pixel << 4 | before)
                assert c.read_mem(MEM_MAIN, addr, 1)[0] == want, (row,x,side,color)
    print("Explosion overlay and terrain restoration OK")

    # Exercise DrawFourPix as a unit. Include both parities, coincident
    # points, the extra terrain plane, both crop edges and 8-bit wrapping.
    crosses = [(128, 124, 17, 5), (128, 223, 8, 1), (30, 239, 10, 4),
               (248, 241, 11, 5), (2, 46, 7, 4), (0, 0, 3, 1),
               (112, 227, 0, 3), (112, 227, 13, 0)]
    visible = bytearray(b"\x24" * 32000)
    hidden = bytearray(b"\x24" * (56*128))

    def reflected(x, row, color):
        if 45 <= row < 245:
            buf, base = visible, (row-45)*160 + 16
        else:
            buf, base = hidden, (row if row < 45 else row-200)*128
        i, shift = base + x//2, 0 if x & 1 else 4
        terrain = int(row >= 224)
        index = color | terrain
        if sprite and y <= row-45 < y+8:
            index |= 8
        if not sprite and index == 1:
            index = 9 if x < 36 else 11 if 107 <= x < 137 else 13 if x >= 222 else 1
        buf[i] = (buf[i] & ~(15 << shift)) | (index << shift)

    for color in (6, 4, 0):
        for xc, row, dx, dy in crosses:
            for x in (xc+dx, xc-dx):
                for r in (row-dy, row+dy):
                    reflected(x & 255, r & 255, color)
            if color != 6:
                c.write_mem(MEM_MAIN, 0x9b, bytes([xc, 255-row, dx, dy]))
                c.write_mem(MEM_MAIN, 0xb6, bytes([color << 5]))
                trigger(0x5ea7, 0, 0x5eaa)
                assert c.read_mem(MEM_MAIN, 0xb0, 2) == bytes([(xc+dx)&255, (row+dy)&255])
        if color == 6:
            c.write_mem(MEM_MAIN, 0x012000, visible)
            c.write_mem(MEM_MAIN, 0xc000, hidden)
        else:
            assert screen() == visible, f"Visible reflected ring pixels, color {color}"
            assert c.read_mem(MEM_MAIN, 0xc000, len(hidden)) == hidden, "Hidden ring pixels"
    print("Reflected points, coincident points, crop edges and wrapping OK")

    # The smart bomb must see a blast under a text overlay and must never
    # mistake a tagged pad (notably index D) for the logical blast color 5.
    for side in (0, 1):
        c.write_mem(MEM_MAIN, 0xb0, bytes([8+side, 240]))
        for index in (1, 4, 5, 6, 7, 9, 11, 13):
            blast = index & 7 in (4, 5) if sprite else index in (4, 5)
            neighbor = 0 if blast else 4
            pair = (neighbor << 4 | index) if side else (index << 4 | neighbor)
            c.write_mem(MEM_MAIN, 0x012010 + (240-45)*160 + 4, bytes([pair]))
            trigger(0x636d, 0, 0x6373)
            assert bool(c.get_regs()[13] & 2) == blast, (index, side)

    # Move the 7x7 cross across the 223/224 boundary, then to an even X.
    # One arm pixel has been overwritten since drawing and must survive.
    backing = bytearray([0x24])*(160*200)
    if sprite:
        backing[y*160:(y+8)*160] = bytes([0xac])*(160*8)
    c.write_mem(MEM_MAIN, 0x012000, backing)
    c.write_mem(MEM_MAIN, 9, bytes([40, 120]))

    def plot(buf, x, row, color):
        i = (row-45)*160 + 16 + x//2
        shift = 0 if x & 1 else 4
        buf[i] = (buf[i] & ~(7 << shift)) | (color << shift)
        return i

    for x, row in ((61, 223), (98, 210)):
        c.write_mem(MEM_MAIN, 0xa5, bytes([x, 255-row]))
        trigger(0x5151, 0, 0x5154)
        expected = backing.copy()
        for d in range(-3, 4):
            plot(expected, x+d, row, 6 if row < 224 else 7)
            plot(expected, x, row+d, 6 if row+d < 224 else 7)
        actual = screen()
        assert len(expected) == len(actual)
        if actual != expected:
            diff = [(i, a, b) for i,(a,b) in enumerate(zip(actual,expected)) if a != b]
            raise AssertionError(f"Crosshair at {x},{row}: {diff[:8]}")
        i = plot(backing, x+1, row, 4)
        plot(expected, x+1, row, 4)
        c.write_mem(MEM_MAIN, 0x012000+i, expected[i:i+1])
    print("Smart bomb probes, reticle save, conditional erase and redraw OK")

    if syms["SHRREADS"]:
        # Enter at the transparent-pixel branch and stop before PLA. The
        # original renderer duplicated the first pixel across a scaled run.
        # Vary both nibbles so that any such write changes the image.
        original = screen()
        for flip, step in ((0, 1), (0x40, -1)):
            c.write_mem(MEM_MAIN, 0xfc, bytes([flip]))
            for scale in (1, 2, 4):
                c.write_mem(MEM_MAIN, 3, bytes([scale]))
                c.write_mem(MEM_MAIN, 6, bytes([27, 223]))
                trigger(0x665f, 0, 0x6677)
                assert c.read_mem(MEM_MAIN, 3, 1) == b"\0"
                assert c.read_mem(MEM_MAIN, 6, 2) == bytes([27+step*scale, 223])
                assert screen() == original, (flip, scale)
        print("Transparent scaled glyphs preserve every background pixel OK")
