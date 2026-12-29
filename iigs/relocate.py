"""Exercise relocation with the usual game bank and direct page occupied."""
from pathlib import Path
import shutil
import sys
import tempfile

import assemble
import check
import disk
from handoff import handoff


def test(emulator, merlin, library, cp2, template):
    # Observe the ordinary load address, even on a machine with a different
    # memory layout. Do not encode a preferred bank in the assertion.
    with check.machine(emulator) as c:
        normal, normal_dp = c.base, c.dp
        check.run_to(c, 0x5ab9, 2)
    old = check.labels()
    with tempfile.TemporaryDirectory(dir=check.OUT) as tmp:
        out = Path(tmp)
        stage = out/'stage'
        stage.mkdir()
        for src in (check.OUT/'stage').glob('*.s'):
            shutil.copyfile(src, stage/src.name)
        # Reserve a bank and a separate bank-zero page. The page belongs to
        # this application's UserID and is reclaimed by GS/OS on QuitGS.
        # Pass the incoming UserID, D and S through to the real entry point.
        (stage/'reserve.s').write_text("""    rel
    xc
    xc
    mx %00
    ext Start
    pha
    pha
    pha
    pea $0000
    pea $0100
    lda 9,s
    pha
    pea $C005
    pea $0000
    pea $0000
    ldx #$0902
    jsl $E10000
    plx
    ply
    pla
    jmp >Start
    ds $10000-*
""")
        link = stage/'link.s'
        link.write_text(link.read_text().replace('    asm entry.s',
            '    asm reserve.s\n    knd #$1100\n    ali BANK\n    sna Reserve\n\n    asm entry.s'))
        assemble.assemble(stage, Path(merlin).resolve(), Path(library).resolve(),
                          'link.s', assemble.APP)
        config = {k:old[k] for k in ('WARN','PROFILE','WIPE','SHRREADS')}
        assemble.finish(stage, out, config, relocation_test=True)
        check.OUT = out
        check.DISK = out/'Relocated.2mg'
        disk.build(cp2, Path(template), out/'gsos'/assemble.APP, check.DISK)
        with check.machine(emulator) as c:
            assert c.base != normal, 'Game did not move'
            assert c.dp != normal_dp, 'Direct page did not move'
            print(f'Game moved from ${normal:06X} to ${c.base:06X}, '
                  f'D from ${normal_dp:04X} to ${c.dp:04X}')
            handoff(c)


if __name__ == '__main__':
    test(*sys.argv[1:])
