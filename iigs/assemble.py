"""Assemble the original listing and the GS/OS load file with Merlin32."""
import argparse
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

import port

APP = 'MISSILE.SYS16'


def assemble(stage, merlin, lib, link, output):
    target = stage / output
    target.unlink(missing_ok=True)
    result = subprocess.run([merlin, '-V', lib, link], cwd=stage,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log = stage / (link + '.log')
    log.write_bytes(result.stdout)
    if result.returncode or b'[Error]' in result.stdout or not target.is_file():
        sys.stderr.buffer.write(result.stdout[-1800:])
        raise SystemExit(f'Merlin32 failed. See {log}')
    return target


def tables(stage):
    # The pixels take the place of the otherwise empty VGC backup. Controls
    # stay in the game bank so we can reveal the picture at vertical blank.
    card = Path('build/iigs/title-card.shr').read_bytes()
    if len(card) != 0x8000 or any(v > 15 for v in card[0x7d00:0x7e00]):
        raise ValueError('Expected a 320-mode SHR screen with no scan interrupts')
    for name, data in [('card_pixels', card[:32000]), ('card_ctl', card[32000:])]:
        (stage/f'{name}.s').write_text(''.join(
            '    hex ' + data[i:i+32].hex() + '\n' for i in range(0, len(data), 32)))
    rows = []
    for r in range(256):
        if 45 <= r < 245:
            rows.append(16 + (r-45)*160)
        else:
            rows.append(0xc000 + (r if r < 45 else r-200)*128)
    (stage/'rows.s').write_text(''.join(
        '    dw ' + ','.join(f'${v:04x}' for v in rows[i:i+8]) + '\n'
        for i in range(0, 256, 8)))
    (stage/'sta.s').write_text(''.join(f'    sta ${0x2000+i:04x},x\n' for i in range(0,160,2)))
    for name, offsets in [('high', range(254,94,-2)), ('low', range(94,-1,-2))]:
        (stage/f'stz_{name}.s').write_text(''.join(f'    stz <${i:02x}\n' for i in offsets))


def segments(data):
    """Yield each OMF v2 header offset, segment name, and memory length."""
    off = 0
    while off < len(data):
        size, _, length = struct.unpack_from('<III', data, off)
        if size < 44 or off+size > len(data) or data[off+15] != 2:
            raise ValueError(f'Invalid OMF segment at {off}')
        i = off + struct.unpack_from('<H', data, off+40)[0] + 10
        n = data[off+13]
        if not n:
            n, i = data[i], i+1
        yield off, data[i:i+n].decode().strip(), length
        off += size


def finish(stage, out, config, *, relocation_test=False):
    data = bytearray((stage/APP).read_bytes())
    seen = []
    for off, name, length in segments(data):
        seen.append(name)
        kind, org, align = struct.unpack_from('<H2xII', data, off+20)
        if org or length > 65536 or not kind & 0x100:
            raise ValueError(f'{name} is not a relocatable single-bank segment')
        if name in ('Game', 'Reserve'):
            # Merlin32 v1.2b2 emits the enum for ALI BANK. GS/OS wants bytes.
            expected = 0xdc00 if name == 'Game' else 0x10000
            if align not in (2, 65536) or length != expected:
                raise ValueError(f'Unexpected game layout {align=} {length=}')
            struct.pack_into('<I', data, off+28, 65536)
        print(f'{name}: {length:,} bytes' + (', bank aligned' if align else ''))
    prefix = ['Reserve'] if relocation_test else []
    if seen != prefix + ['Main', 'Game', 'Screen']:
        raise ValueError(seen)
    symbols = dict(config, WarningY=176)
    for line in (stage/(APP+'_Symbols.txt')).read_text().splitlines()[1:]:
        row = line.split(';')
        name = row[5]
        if row[0] not in ('Main', 'Game') or not name or name.startswith(('ozunid','_')):
            continue
        offset = int(row[4].split('/')[1], 16)
        if re.fullmatch(r'L[0-9a-f]{4}', name) and int(name[1:],16) != offset:
            raise ValueError(f'{name} moved to ${offset:04x}')
        symbols[name] = offset
    if symbols['Boot'] != 0x8000 or symbols['Start'] != 0 or symbols['HiddenRows'] != 0xc000:
        raise ValueError('Incorrect game bank layout')
    (out/'labels.txt').write_text(''.join(f'{k} = ${v:x}\n' for k,v in symbols.items()))
    (out/'gsos').mkdir(exist_ok=True)
    (out/'gsos'/APP).write_bytes(data)
    print(f'{APP}: {len(data):,} bytes')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out', type=Path)
    p.add_argument('merlin', type=Path)
    p.add_argument('lib', type=Path)
    for name in ('profile', 'wipe', 'warn', 'shrreads'):
        p.add_argument('--'+name, type=int, required=True)
    a = p.parse_args()
    config = dict(PROFILE=a.profile, WIPE=a.wipe, WARN=a.warn, SHRREADS=a.shrreads)
    stage = a.out / 'stage'
    stage.mkdir(parents=True, exist_ok=True)
    for f in Path('iigs').glob('*.s'):
        shutil.copyfile(f, stage/f.name)
    (stage/'config.s').write_text(''.join(f'{k} equ {v}\n' for k,v in config.items()))
    merlin, lib = a.merlin.resolve(), a.lib.resolve()
    port.reference(stage)
    rom = assemble(stage, merlin, lib, 'romlink.s', 'reference.bin')
    if rom.read_bytes() != Path('va-missile-command/MissileCommand').read_bytes():
        raise SystemExit('The unmodified Merlin assembly differs from the supplied archive')
    print('Merlin32 reference matches all 12,288 archived bytes.')
    port.emit(stage, a.shrreads, a.profile, a.warn)
    tables(stage)
    for script, target, args in [('sprites.py','messages.s',[rom]), ('scores.py','score_art.s',[rom]),
                                 ('doc.py','doc.s',[])]:
        with (stage/target).open('w') as fp:
            subprocess.run([sys.executable, Path('iigs')/script, *args], check=True, stdout=fp)
    # Merlin32 expands PUT at the segment level only. Inline the generated
    # tables into the staged modules, leaving the checked-in sources small.
    for module in ('shr.s', 'warnings.s', 'sound.s'):
        f = stage/module
        f.write_text(re.sub(r'(?m)^ +put (\w+\.s)$', lambda m: (stage/m[1]).read_text(),
                            f.read_text()))
    assemble(stage, merlin, lib, 'link.s', APP)
    finish(stage, a.out, config)


if __name__ == '__main__':
    main()
