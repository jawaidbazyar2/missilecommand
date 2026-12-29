"""Check the SHR margins independently of the arcade playfield."""
from pathlib import Path
import struct
import sys

from gs2debug import MEM_MAIN, REG_PC, REG_Y, keys
import scores


def check_margins(shr, p1, p2, high, credits=0):
    """Compare both full margins including the blank pixels between strips."""
    expected = bytearray(200*64)
    rom = Path('va-missile-command/MissileCommand').read_bytes()

    def draw(x, y, rows, width, color):
        for r, bits in enumerate(rows):
            for col in range(width):
                if bits & (1 << (width-1-col)):
                    expected[(y+r)*64+x+col] = color

    for player, x in enumerate((0, 32), 1):
        for j, char in enumerate(f'{player}UP'):
            draw(x+4+j*8, 6, scores.player_glyph(rom, char), 8, 8+2*player)
    for y, word in [(37, 'HIGH'), (46, 'SCORE')]:
        for j, char in enumerate(word):
            draw((33-len(word)*6)//2+j*6, y, scores.LETTERS[char], 5, 14)

    draw(44, 37, scores.TOKEN, 7, 8)
    x = 33
    for width, rows in scores.CREDITS:
        draw(x, 46, rows, width, 8)
        x += width+1
    assert x == 64
    for x, y, value in [(0,17,p1), (32,17,p2), (0,57,high), (32,57,credits)]:
        text = str(value)
        font, width = (scores.COMPACT,4) if len(text) == 6 else (scores.NORMAL,5)
        # Round the left edge to the nearest whole SHR byte.
        x += 2*((34-len(text)*(width+1))//4)
        for j, digit in enumerate(text):
            draw(x+j*(width+1), y, font[int(digit)], width, 15)
    actual = bytes(pixel for start in range(0,32000,160)
                   for b in shr[start:start+16]+shr[start+144:start+160]
                   for pixel in (b >> 4, b & 15))
    if actual != expected:
        i = next(i for i,(a,b) in enumerate(zip(actual,expected)) if a != b)
        y, x = divmod(i,64)
        if x >= 32:
            x += 256
        raise AssertionError(f'Score pixels for {p1}/{p2}/{high} at ({x},{y}): '
                             f'got {actual[i]}, wanted {expected[i]}')


def palette(c):
    return struct.unpack('<16H', c.read_mem(MEM_MAIN, 0xe19e00, 32))


def screen(c, p1, p2, high, credits=0):
    shr = c.read_mem(MEM_MAIN, 0x012000, 32000)
    assert shr == c.read_mem(MEM_MAIN, 0xe12000, 32000)
    check_margins(shr, p1, p2, high, credits)
    return b''.join(shr[i+16:i+144] for i in range(0,32000,160))


def bcd(n):
    return bytes.fromhex(f'{n:06d}')[::-1]


def test(c):
    from check import check_card, labels, run_to, snapshot

    check_card(c)
    c.key_down(keys.SCANCODE_5)
    run_to(c, labels()['CardDismiss'])
    c.key_up(keys.SCANCODE_5)
    run_to(c, 0x5017, 43)
    assert c.read_mem(MEM_MAIN, 0x66, 1) == b'\1', '5 on title must count once'
    screen(c, 0, 0, 7500, 1)
    snapshot(c, 'coin')
    for _ in range(2):
        c.key_down(keys.SCANCODE_5)
        run_to(c, 0x5017, 3)
        c.key_up(keys.SCANCODE_5)
        assert palette(c)[8] == 0xfff, 'No coin lamp'
        run_to(c, 0x5017, 2)
    run_to(c, 0x5017, 46)
    assert c.read_mem(MEM_MAIN, 0x66, 1) == b'\x03', c.read_mem(MEM_MAIN, 0x5c, 12).hex()
    screen(c, 0, 0, 7500, 3)
    assert palette(c)[8] == 0x4fa
    snapshot(c, 'credits')
    c.key_down(keys.SCANCODE_2)
    run_to(c, 0x5017)
    c.key_up(keys.SCANCODE_2)
    run_to(c, 0x5b9d)
    assert c.read_mem(MEM_MAIN, 0xae, 1) == b'\x01'
    assert c.read_mem(MEM_MAIN, 0x93, 1) == b'\xff'
    assert c.read_mem(MEM_MAIN, 0xb9, 1) == b'\x00'
    assert palette(c)[10:13:2] == (0xf33, 0x5cf)
    screen(c, 0, 0, 7500, 1)
    assert c.read_mem(MEM_MAIN, 0x66, 1) == b'\1'
    print('One title coin, two rapid coins, two players and remaining credit OK.')
    # Test decimal conversion and erasure of the second digit in paid play.
    for count in (9, 10, 27, 40, 0):
        run_to(c, 0x5017)
        c.write_mem(MEM_MAIN, 0x66, bytes([count]))
        run_to(c, 0x501d)
        screen(c, 0, 0, 7500, count)

    points = [0, 0]
    record = 7500

    def award(player, n):
        nonlocal record
        # Use the normal dispatcher's JSR frame for AddScore. The arcade
        # adder raises the dirty flag, then the normal game loop displays it.
        run_to(c, 0x503e)
        before = screen(c, *points, record)
        assert c.read_mem(MEM_MAIN, 0xb9, 1)[0] == player
        c.write_mem(MEM_MAIN, 0xd1, bcd(n - points[player]))
        c.set_regs(REG_PC | REG_Y, pc=0x6013, y=player)
        run_to(c, 0x501d)
        points[player] = n
        record = max(record, n)
        assert c.read_mem(MEM_MAIN, 0x1d6, 6)[player::2] == bcd(n)
        assert c.read_mem(MEM_MAIN, 0xd4, 1) == b'\0'
        assert screen(c, *points, record) == before, 'Score changed playfield'
        assert c.read_mem(MEM_MAIN, 0x59, 3) == bcd(7500), 'Changed initials table'

    for n in (1, 25, 999, 7500, 7501, 12345, 123456):
        award(0, n)
    for phase in (1, 0):
        run_to(c, 0x5017)
        c.write_mem(MEM_MAIN, 0xd7, bytes([phase, 0]))
        run_to(c, 0x5115)
        assert palette(c)[10:13:2] == ((0xfff if phase else 0xf33), 0x5cf)
    run_to(c, 0x5017)
    c.write_mem(MEM_MAIN, 0x91, b'\x10')  # next wave picks the other player
    run_to(c, 0x5b9d)
    assert palette(c)[10:13:2] == (0x5cf, 0xf33)
    for n in (50, 98765):
        award(1, n)
    run_to(c, 0x5017, 2)
    snapshot(c, 'scores')
    for n in (654321, 789012, 999999):
        award(1, n)
    print('Original BCD adder, 1-6 digits, active player, turn change and live high OK.')
    run_to(c, 0x5017)
    c.write_mem(MEM_MAIN, 0x91, b'\x18')  # evaluate both scores for initials
    run_to(c, 0x762a)
    assert c.read_mem(MEM_MAIN, 0x59, 3) == bcd(record)
    screen(c, *points, record)
    run_to(c, 0x5017, 2)
    snapshot(c, 'initials')
    print('Initials prompt, high score insertion and margin redraw OK.')

    # Finish both sets of initials with the normal fire latch. The table
    # changes its sky *after* the heading and scores have been drawn.
    for _ in range(6):
        run_to(c, 0x7696)
        c.write_mem(MEM_MAIN, 0xfa, b'\x04')
    run_to(c, 0x7785)
    run_to(c, 0x5017, 2)
    field = screen(c, *points, record)
    assert c.read_mem(MEM_MAIN, 0x41, 3) == b'AAA'
    rom = Path('va-missile-command/MissileCommand').read_bytes()
    for j, ch in enumerate('HIGH SCORES'):
        if ch == ' ':
            continue
        for y, row in enumerate(scores.player_glyph(rom, ch)):
            offset = (3+y)*128 + 40 + j*4
            assert field[offset:offset+4] == bytes.fromhex(scores.packed(row, 8, 6)), (ch,y)
    snapshot(c, 'high-table')
    skies = set()
    for wave in range(1, 21, 2):
        run_to(c, 0x503e)
        c.write_mem(MEM_MAIN, 0xa7, bytes([wave]))
        c.set_regs(REG_PC, pc=labels()['StatusPalette'])
        run_to(c, 0x5017, 1)
        pal = palette(c)
        skies.add(pal[0])
        for index in (8, 10, 12, 14, 15):
            assert pal[index] != pal[0], (wave, index, pal)
    assert skies == {0, 0x00f, 0x0ff, 0xf00, 0xf0f, 0xff0, 0xfff}, skies
    print('Both sets of initials, complete heading and all ten wave palettes OK.')


if __name__ == '__main__':
    from check import machine
    with machine(sys.argv[1]) as client:
        test(client)
