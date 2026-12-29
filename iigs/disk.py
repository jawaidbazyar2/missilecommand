"""Build a fresh GS/OS startup disk and check the installed S16 before publishing."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


def build(cp2, template, app, image):
    if template.resolve() == image.resolve():
        raise ValueError("Refusing to overwrite the GS/OS template")
    with tempfile.TemporaryDirectory(dir=image.parent) as tmp:
        work = Path(tmp).resolve()
        disk = work / 'assembling.2mg'
        shutil.copyfile(template, disk)

        def run(command, *args, cwd=work):
            return subprocess.run([cp2, command, *args], cwd=cwd, check=True,
                                  stdout=subprocess.PIPE, text=True).stdout

        run('rename', disk, '/', 'MISSILECOMMAND')
        # The System 6 Program Launcher starts the Font Manager on QuitGS.
        # It can use the ROM font, but needs this directory even when empty.
        run('mkdir', disk, 'System:Fonts')
        run('add', '--strip-paths', '--no-strip-ext', disk, app.name, cwd=app.parent)
        run('set-attr', disk, 'type=0xb3,aux=0x0000', app.name)
        catalog = run('catalog', disk)
        entries = [s for s in catalog.splitlines() if s.startswith('S16 ')]
        if (len(entries) != 1 or not entries[0].endswith(app.name)
                or '$0000' not in entries[0] or 'System:Start.GS.OS' not in catalog
                or not re.search(r'^DIR .* System:Fonts$', catalog, re.M | re.I)
                or not re.search(r'ProDOS "MISSILECOMMAND"', catalog)):
            raise ValueError(catalog)
        run('extract', '--preserve=none', disk, app.name)
        if (work/app.name).read_bytes() != app.read_bytes():
            raise ValueError("The installed SYS16 differs from the Merlin32 output")
        (app.parent/'catalog.txt').write_text(catalog.replace(str(disk), str(image)))
        print(entries[0])
        disk.replace(image)
        print(f'{image} verified')


if __name__ == '__main__':
    build(sys.argv[1], *(Path(s) for s in sys.argv[2:]))
