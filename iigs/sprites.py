"""Compile the supplied English launcher messages into native SHR bit sets."""
from collections import defaultdict
from pathlib import Path
import sys

ROM = Path(sys.argv[1]).read_bytes()


def byte(addr):
    return ROM[addr - 0x5000]


def word(addr):
    return byte(addr) | byte(addr + 1) << 8


def masks(number, text):
    # GetMessageN reads a horizontal center and a string pointer. Glyph rows
    # are stored bottom first and the last character has its high bit set.
    message = word(0x6a95) + 3*number
    start_x = byte(message) - 4
    string = word(message + 1)
    assert byte(0x6cc5 + number) == 0x11 and start_x % 4 == 0
    pixels = defaultdict(int)
    for i, char in enumerate(text):
        code = byte(string + i)
        assert code == ord(char) | (0x80 if i == len(text)-1 else 0)
        glyph = word(0x6a20) + 8*(code & 0x3f)
        for row in range(8):
            bits = byte(glyph + 7 - row)
            for col in range(8):
                if bits & (0x80 >> col):
                    x = start_x + 8*i + col
                    assert 0 <= x < 256
                    # Two big-nibble-first pairs in one little-endian word.
                    offset = row*160 + (x//4)*2
                    pixels[offset] |= (0x0080, 0x0008, 0x8000, 0x0800)[x % 4]
    groups = defaultdict(list)
    for offset, mask in sorted(pixels.items()):
        groups[mask].append(offset)
    return groups


def emit(name, text, first, operation):
    # The 65816 reads the indexed jump table in the program bank. DBR=1
    # makes each absolute TSB/TRB a direct write into shadowed video RAM.
    print("    mx %11")
    print(name)
    print(f"    sec\n    sbc #${first:02x}\n    asl\n    tax")
    print("    phb\n    pea $0101\n    plb\n    plb\n    rep #$20")
    print(f"    jmp ({name}Table,x)")
    print(name + "Table dw " + ",".join(name + str(i) for i in range(3)))
    for silo in range(3):
        print(name + str(silo))
        for mask, offsets in masks(first + silo, text).items():
            print(f"    lda #${mask:04x}")
            for offset in offsets:
                print(f"    {operation} WarningY*160+$2010+{offset}")
        print("    jmp EndWarning")


if __name__ == "__main__":
    print("; Generated from the assembled message and glyph tables.")
    emit("PaintLow", "LOW", 0x16, "tsb")
    emit("RemoveLow", "LOW", 0x16, "trb")
    emit("PaintOut", "OUT", 0x0f, "tsb")
