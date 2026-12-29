"""Boot and exercise the assembled disk in GSSquared via gs2debug."""
from contextlib import contextmanager
from dataclasses import replace
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time

from gs2debug import BP_ACCESS_R, BP_ACCESS_W, BP_KIND_EXEC, BP_KIND_IO, Client, MEM_MAIN
from gs2debug import keys

OUT = Path(os.getenv("IIGS", "build/iigs"))
DISK = Path(os.getenv("IIGS_DISK", OUT / "MissileCommand.2mg"))


def labels():
    return {name: int(addr,16) for name,addr in
            re.findall(r"^\s*(\w+)\s*= \$([0-9a-f]+)", (OUT/"labels.txt").read_text(), re.M)}


class Game:
    """Expose board offsets to the probes. Physical addresses stay 24-bit."""
    def __init__(self, c, base, dp, main):
        self.raw, self.base, self.dp, self.main = c, base, dp, main

    def __getattr__(self, name):
        return getattr(self.raw, name)

    def address(self, domain, offset):
        if domain != MEM_MAIN or offset >= 0x10000:
            return offset
        return (self.dp if offset < 256 else self.base) + offset

    def read_mem(self, domain, addr, size):
        return self.raw.read_mem(domain, self.address(domain, addr), size)

    def write_mem(self, domain, addr, data):
        return self.raw.write_mem(domain, self.address(domain, addr), data)

    def bp_set(self, *, kind, address, **kwargs):
        if kind == BP_KIND_EXEC and address < 0x10000:
            address += self.base
        return self.raw.bp_set(kind=kind, address=address, **kwargs)

    def wait_stopped(self, **kwargs):
        event = self.raw.wait_stopped(**kwargs)
        if event.pc & 0xff0000 == self.base:
            return replace(event, pc=event.pc & 0xffff)
        return event


def loaded_game(c):
    """Find the relocated JSL and D from a real GS/OS launch, without injection."""
    from assemble import segments
    syms = labels()
    file = (OUT/'gsos/MISSILE.SYS16').read_bytes()
    game = next(off for off, name, _ in segments(file) if name == 'Game')
    start = game + struct.unpack_from('<H', file, game+42)[0]
    assert file[start] == 0xf2
    original = file[start+5+0x5000:start+5+0x8000]
    bp = c.bp_set(kind=BP_KIND_IO, address=0xc02b, access=BP_ACCESS_R)
    for _ in range(100):
        c.continue_()
        try:
            ev = c.wait_stopped(timeout=45)
        except TimeoutError:
            c.pause()
            ev = c.wait_stopped()
            snapshot(c, "boot-failure")
            raise RuntimeError(f"GS/OS boot timeout at ${ev.pc:06x}")
        if ev.bp_id != bp or int.from_bytes(ev.trace[16:18], 'little') != syms['ReadLang']:
            continue
        base = ev.trace[15] << 16
        if c.read_mem(MEM_MAIN, base+0x5000, len(original)) == original:
            break
    else:
        snapshot(c, "boot-failure")
        raise RuntimeError("Did not find the relocated Merlin32 game")
    c.bp_clear(bp)
    sp, dp = struct.unpack_from('<HH', c.get_regs(), 24)
    ret = c.read_mem(MEM_MAIN, sp+1, 3)
    main = int.from_bytes(ret, 'little') - 3 - syms['GameCall']
    assert c.read_mem(MEM_MAIN, main+syms['GameCall'], 4) == (
        b'\x22' + (base+syms['Boot']).to_bytes(3, 'little'))
    assert dp and not dp & 255 and base >= 0x20000 and c.get_regs()[14] == base >> 16
    assert c.read_mem(MEM_MAIN, main+syms['PlayDP'], 2) == dp.to_bytes(2, 'little')
    print(f"GS/OS Main ${main:06x}, Game ${base:06x}, D ${dp:04x}, S ${sp:04x}")
    return Game(c, base, dp, main)


@contextmanager
def machine(binary, speed=None, capture=None):
    # Keep preferences, NVRAM, media, and the socket local to this session.
    with tempfile.TemporaryDirectory(prefix="mc-", dir="/tmp") as temp:
        home = Path(temp).resolve()
        (home / "Documents").mkdir()
        disk = home / DISK.name
        shutil.copyfile(DISK, disk)
        socket = home / "debug.sock"
        env = dict(os.environ, HOME=str(home), CFFIXED_USER_HOME=str(home),
                   SDL_VIDEO_DRIVER="dummy", SDL_RENDER_DRIVER="software",
                   SDL_AUDIO_DRIVER="dummy")
        if capture:
            env.update(SDL_AUDIO_DRIVER="disk", SDL_AUDIO_DISK_OUTPUT_FILE=str(capture.resolve()))
        command = [str(Path(binary).resolve()), "--no-quit-confirm", "--debug", str(socket)]
        platform = os.getenv("PLATFORM", "5")
        logfile = OUT / ("audio.log" if capture else f"{Path(sys.argv[0]).stem}-p{platform}.log")
        if speed is None:
            command.extend(["-p", platform, f"-ds7d1={disk}"])
        else:
            # Use a private ROM 01 config so the host clock can change while
            # the same disk, video scan rate and motherboard C036 stay fixed.
            config = home / "timing.gs2"
            config.write_text(
                'gs2_version = 1\nname = "Missile Command timing"\nplatform = "apple2gs"\n'
                f'speed = "{speed}mhz"\n'
                '[[cards]]\nslot = 7\ncard = "bazfast3"\n'
                f'[[storage]]\nslot = 7\ndrive = 1\nimage = "{disk.name}"\n')
            command.append(str(config))
            logfile = OUT / f"emulator-{speed}mhz.log"
        with logfile.open("wb") as log:
            process = subprocess.Popen(command, env=env, stdout=log, stderr=log)
        try:
            deadline = time.monotonic() + 15
            while not socket.exists():
                if process.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError(f"GSSquared startup failed, see {logfile}")
                time.sleep(0.05)
            with Client() as c:
                c.connect(str(socket))
                c.hello()
                try:
                    # GSSquared resets the debugger during cold start. Wait
                    # for ROM initialization, then locate the GS/OS app.
                    time.sleep({"7.159": 0.4, "14.3": 0.2}.get(speed, 1.2))
                    c.pause()
                    c.wait_stopped()
                    yield loaded_game(c)
                finally:
                    c.quit()
                    process.wait(timeout=10)
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


def run_to(c, pc, skip=0, timeout=20):
    bp = c.bp_set(kind=BP_KIND_EXEC, domain=MEM_MAIN, address=pc, ignore_count=skip)
    c.continue_()
    try:
        ev = c.wait_stopped(timeout=timeout)
    except TimeoutError as exc:
        c.pause()
        ev = c.wait_stopped()
        snapshot(c, "failure")
        print("Timeout:", c.get_regs().hex())
        raise RuntimeError(f"Expected ${pc:04x}, stopped at ${ev.pc:06x}, "
                           f"ZP {c.read_mem(MEM_MAIN, 0x90, 16).hex()}") from exc
    c.bp_clear(bp)
    if ev.kind == BP_KIND_IO:
        raise RuntimeError(f"Unexpected I/O write ${ev.value:02x} to ${ev.eaddr:06x} "
                           f"at PC ${ev.pc:06x}")
    if ev.bp_id != bp or ev.pc != pc:
        raise RuntimeError(f"Unexpected stop at ${ev.pc:06x}")
    return ev


def snapshot(c, name):
    (OUT / f"{name}.png").write_bytes(c.video_png())


def check_card(c, name=None):
    """Verify the complete title including all line assignments and palettes."""
    event = run_to(c, labels()['CardWait'], 2)
    card = Path('build/iigs/title-card.shr').read_bytes()
    for addr in (0x012000, 0xe12000):
        data = c.read_mem(MEM_MAIN, addr, 0x8000)
        if data != card:
            i = next(i for i in range(len(card)) if data[i] != card[i])
            raise AssertionError(f'Title at ${addr+i:06x}: {data[i]:02x} != {card[i]:02x}')
    if name:
        snapshot(c, name)
    print('Title pixels, SCBs and palettes match in both banks.')
    return event


def check_image(c, name):
    snapshot(c, name)
    reference = Path(f"build/{name}.idx").read_bytes()
    assert len(reference) == 256 * 231
    shr = c.read_mem(MEM_MAIN, 0x12000, 32000)
    assert shr == c.read_mem(MEM_MAIN, 0xe12000, 32000), "SHR shadow differs from VGC"
    from scorecheck import check_margins
    check_margins(shr, 0, 0, 7500)
    latches = c.read_mem(MEM_MAIN, 0x4b00, 8)
    colors = tuple((0 if v & 8 else 0xf00) | (0 if v & 4 else 0x0f0) |
                   (0 if v & 2 else 0x00f) for v in latches)
    mode = labels()["WARN"]
    if not labels()["PROFILE"]:
        assert c.read_mem(MEM_MAIN, 0xe0c034, 1)[0] & 15 == 0
        assert not any(c.read_mem(MEM_MAIN, 0x4120, 10))
    palette = struct.unpack("<32H", c.read_mem(MEM_MAIN, 0xe19e00, 64))
    assert palette[:8] == colors, "Unexpected SHR palette"
    pad = colors[1] if mode == 2 and name == "ready" else 0
    p1 = 0xf33 if name == "ready" else 0x5cf
    assert palette[8:16] == (0xff0, pad, p1, pad, 0x5cf, pad, 0xff0, 0xfff), palette
    if mode == 1:
        assert palette[16:] == colors + (colors[7],)*8
    got = bytes((shr[y*160+16+x//2] >> (0 if x%2 else 4)) & 15
                for y in range(200) for x in range(256))
    expected = reference[20*256:220*256]
    if mode == 2:
        # Compare the logical arcade pixel while checking the independent
        # palette assignments of each pad.
        if name == "ready":
            for x, color in [(12,9), (117,11), (233,13)]:
                assert got[185*256+x] == color
        got = got.translate(bytes.maketrans(bytes([9,11,13]), bytes([1,1,1])))
    errors = [divmod(i, 256) for i, (a,b) in enumerate(zip(got,expected)) if a != b]
    print(f"{name}: {len(errors)} differing pixels of {len(got)}", errors[:6])
    if errors:
        (OUT / f"{name}.idx").write_bytes(got)
        raise AssertionError("Arcade crop mismatch")


def test(c):
    border = None
    if not labels()["PROFILE"]:
        # Catch brief raster flashes between snapshots. Boot sets black
        # once, then any further write must fail the next run_to().
        border = c.bp_set(kind=BP_KIND_IO, address=0xc034, access=BP_ACCESS_W)
        c.continue_()
        first = c.wait_stopped(timeout=5)
        assert first.bp_id == border and first.value & 15 == 0, first
    card = check_card(c, 'card')
    dismiss = run_to(c, labels()['CardDismiss'], timeout=35)
    elapsed = (dismiss.c14m-card.c14m) / (262*912)
    assert abs(elapsed-598) < .1, elapsed
    print('Title automatically dismissed after 600 refreshes.')
    run_to(c, 0x5ab9, 4)
    from doc import check_doc
    check_doc(c, init=True)
    check_image(c, "title")
    scbs = c.read_mem(MEM_MAIN, 0xe19d00, 200)
    assert [i for i,v in enumerate(scbs) if v==0x40] == [0,65,130,195]
    c.key_down(keys.SCANCODE_5)
    run_to(c, 0x5ab9, 6)
    c.key_up(keys.SCANCODE_5)
    # Start during a long redraw. Even a short press must survive until
    # ScrollAndChkStart checks the debounced switch after the redraw.
    first = run_to(c, 0x5acd)
    drawn = run_to(c, 0x5ad0)
    redraw = run_to(c, 0x5acd)
    assert c.read_mem(MEM_MAIN, 0x66, 1) == b"\1", "No credit"
    c.key_down(keys.SCANCODE_1)
    run_to(c, 0x7b74, 2)
    c.key_up(keys.SCANCODE_1)
    redrawn = run_to(c, 0x5ad0)
    print(f"Title explosions: {(drawn.c14m-first.c14m)/14318.18:.2f} ms to draw, "
          f"{(redrawn.c14m-redraw.c14m)/14318.18:.2f} ms to erase and redraw")
    run_to(c, 0x5b9d)
    assert c.read_mem(MEM_MAIN, 0x66, 1) == b"\0"
    assert c.read_mem(MEM_MAIN, 0x93, 1) == b"\xff"
    check_image(c, "ready")
    run_to(c, 0x5026, 8)
    before = c.read_mem(MEM_MAIN, 0xa5, 2)
    c.mouse_move(48, 36)
    run_to(c, 0x5026, 6)
    after = c.read_mem(MEM_MAIN, 0xa5, 2)
    print("ADB", list(before), "->", list(after))
    assert after[0] > before[0] and after[1] < before[1]
    for key in [keys.SCANCODE_A, keys.SCANCODE_S, keys.SCANCODE_D]:
        c.key_down(key)
        run_to(c, 0x5026, 3)
        c.key_up(key)
        run_to(c, 0x5026, 3)
    snapshot(c, "play")
    check_doc(c)
    ammo = c.read_mem(MEM_MAIN, 0xa0, 3)
    print("Ammo", list(ammo))
    assert ammo == bytes([9, 9, 9])
    run_to(c, 0x5026, 50)
    snapshot(c, "explosions")
    if labels()["WARN"]:
        # Show all three warning states at the same time through real
        # launches. Leave the right silo untouched after its initial shot.
        for silo, key, goal in ((1, keys.SCANCODE_S, 3), (0, keys.SCANCODE_A, 0)):
            for _ in range(15):
                if c.read_mem(MEM_MAIN, 0xa0+silo, 1)[0] == goal:
                    break
                c.key_down(key)
                run_to(c, 0x5026, 1)
                c.key_up(key)
                run_to(c, 0x5026, 10)
        assert c.read_mem(MEM_MAIN, 0xa0, 3) == bytes([0, 3, 9]), "Warning triggers"
        snapshot(c, "warnings")
        from alerts import test_warnings
        test_warnings(c, labels(), run_to)
    from doc import check_effects
    check_effects(c, run_to)
    if border is not None:
        c.bp_clear(border)
        print(f"{DISK}: $C034 set to black once at boot, no subsequent writes")


if __name__ == "__main__":
    with machine(sys.argv[1]) as client:
        test(client)
