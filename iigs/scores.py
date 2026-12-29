"""Make the 32-pixel side labels and packed SHR digit strips for Merlin32."""
from pathlib import Path
import sys

# Seven rows, top first. Scores up to 99999 use five-pixel digits.
# Keep an open counter in 0/6/8/9 even at the six-digit width.
NORMAL = [
    (14,17,17,17,17,17,14), (4,12,4,4,4,4,14),
    (14,17,1,2,4,8,31),     (30,1,1,14,1,1,30),
    (2,6,10,18,31,2,2),     (31,16,16,30,1,1,30),
    (6,8,16,30,17,17,14),   (31,1,2,4,8,8,8),
    (14,17,17,14,17,17,14), (14,17,17,15,1,2,12),
]
COMPACT = [
    (6,9,9,9,9,9,6),  (2,6,2,2,2,2,7),
    (6,9,1,2,4,8,15), (14,1,1,6,1,1,14),
    (2,6,10,10,15,2,2), (15,8,8,14,1,1,14),
    (6,8,8,14,9,9,6), (15,1,1,2,4,4,4),
    (6,9,9,6,9,9,6),  (6,9,9,7,1,1,6),
]
LETTERS = {
    'H': (17,17,17,31,17,17,17), 'I': (31,4,4,4,4,4,31),
    'G': (14,17,16,23,17,17,14), 'S': (15,16,16,14,1,1,30),
    'C': (14,17,16,16,16,17,14), 'O': (14,17,17,17,17,17,14),
    'R': (30,17,17,30,20,18,17), 'E': (31,16,16,30,16,16,31),
}
# Width and bitmap for the narrower caption in the right margin.
CREDITS = [
    (4,(7,8,8,8,8,8,7)),    (4,(14,9,9,14,10,9,9)),
    (4,(15,8,8,14,8,8,15)), (4,(14,9,9,9,9,9,14)),
    (1,(1,1,1,1,1,1,1)),    (3,(7,2,2,2,2,2,2)),
    (4,(7,8,8,6,1,1,14)),
]
TOKEN = (28,62,119,119,119,62,28)


def player_glyph(rom, char):
    # GetGlyphPtr uses separate bases for digits and letters. The arcade
    # stores these seven visible scan lines bottom first, then one blank.
    table, index = (0x6a1e, int(char)) if char.isdigit() else (0x6a20, ord(char) & 63)
    start = int.from_bytes(rom[table-0x5000:table-0x5000+2], 'little') + index*8 - 0x5000
    row = rom[start:start+8]
    assert len(row) == 8 and not row[7]
    return row[:7][::-1]


def label_rows(rom, text):
    if text.endswith('UP'):
        glyphs = [player_glyph(rom, ch) for ch in text]
        return [int.from_bytes(bytes(row), 'big') << 4 for row in zip(*glyphs)]
    rows = []
    for line in zip(*(LETTERS[ch] for ch in text)):
        bits = 0
        for glyph in line:
            bits = bits << 6 | glyph
        rows.append(bits << (17 - 3*len(text)))
    return rows


def packed(bits, width, color):
    return ''.join(f'{color:x}' if bits & (1 << n) else '0' for n in reversed(range(width)))


def emit(rom):
    for name, text, color in [('Score1UP','1UP',10), ('Score2UP','2UP',12),
                               ('ScoreHigh','HIGH',14), ('ScoreCaption','SCORE',14)]:
        print(name)
        for row in label_rows(rom, text):
            print('    hex ' + packed(row, 32, color))
    print('CoinIcon')
    for row in TOKEN:
        print('    hex ' + packed(row << 13, 32, 8))
    print('CreditLabel')
    for y in range(7):
        print('    hex 0' + '0'.join(packed(rows[y], w, 8) for w,rows in CREDITS) + '0')
    # Each 7x3-byte bitmap can be copied with two overlapping word stores
    # per row. Six-digit numbers alternate byte and half-byte alignment.
    print('DigitPointers')
    for name in ('Normal', 'Odd', 'Even'):
        print('    dw ' + ','.join(f'Digit{name}{i}' for i in range(10)))
    for name, glyphs, shift in [('Normal', NORMAL, 1), ('Even', COMPACT, 2), ('Odd', COMPACT, 1)]:
        for i, rows in enumerate(glyphs):
            print(f'Digit{name}{i} hex ' + ''.join(packed(row << shift, 6, 15) for row in rows))


if __name__ == '__main__':
    emit(Path(sys.argv[1]).read_bytes())
