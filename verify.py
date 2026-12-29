"""Check the combined image and MAME missile set independently."""
import zlib
from pathlib import Path

rom = Path('build/missile.bin').read_bytes()
reference = Path('va-missile-command/MissileCommand').read_bytes()
if len(rom) != 12288 or len(reference) != 12288:
    raise SystemExit(f'Wrong size: built {len(rom)}, reference {len(reference)}')
for pc, (a, b) in enumerate(zip(rom, reference), 0x5000):
    if a != b:
        raise SystemExit(f'Mismatch at ${pc:04x}: built {a:02x}, reference {b:02x}')
chips = {
    '035820-02.h1': 0x7a62ce6a, '035821-02.jk1': 0xdf3bd57f,
    '035822-03e.kl1': 0x1a2f599a, '035823-02.lm1': 0x82e552bb,
    '035824-02.np1': 0x606e42e0, '035825-02.r1': 0xf752eaeb,
}
for i, (name, crc) in enumerate(chips.items()):
    data = rom[i*2048:(i+1)*2048]
    if zlib.crc32(data) != crc:
        raise SystemExit(f'{name} CRC mismatch')
    print(name, f'{crc:08x}')
    Path('build', name).write_bytes(data)
print('All 12288 bytes match.')
