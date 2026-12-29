"""Exercise the Open Apple-Q path on a booted GS/OS disk."""
import struct
import sys

from gs2debug import BP_KIND_EXEC, DEVICE_ID_ENSONIQ, MEM_ENSONIQ, MEM_MAIN, keys
from check import check_card, labels, loaded_game, machine, run_to, snapshot


def doc(c):
    state = c.state_get(DEVICE_ID_ENSONIQ)
    # Frequency, size, control, volume, table address and resolution.
    # Accumulator phases and the instantaneous sample are not writable.
    return (state[10], [state[p:p+6] + state[p+8:p+14] for p in range(16, 16+32*24, 24)])


def hardware(c):
    def reg(addr, mask=255):
        return c.read_mem(MEM_MAIN, 0xe00000+addr, 1)[0] & mask

    return dict(irq=c.read_mem(MEM_MAIN, 0xe10010, 4),
                video=reg(0xc029), shadow=reg(0xc035), border=reg(0xc034, 15),
                language=reg(0xc02b), speed=reg(0xc036), vgc=reg(0xc023, 7),
                keyboard=reg(0xc027, 0x54), interrupts=reg(0xc041, 0x1f),
                store80=reg(0xc018, 128), ramwrt=reg(0xc014, 128), text=reg(0xc01a, 128),
                fast=c.read_mem(MEM_MAIN, 0x012000, 0x8000),
                screen=c.read_mem(MEM_MAIN, 0xe12000, 0x8000),
                extra=c.read_mem(MEM_MAIN, 0x01a000, 0x1c00),
                waves=c.read_mem(MEM_ENSONIQ, 0x8000, 0x1800), doc=doc(c))


def launcher(c, quit_pc):
    # QuitGS can succeed yet the Program Launcher can fail while starting
    # the Toolbox. Wait for a stable 640-mode dialog before sending Return.
    bp = c.bp_set(kind=BP_KIND_EXEC, address=quit_pc+10)
    previous = None
    try:
        for _ in range(60):
            c.continue_()
            try:
                ev = c.wait_stopped(timeout=0.35)
            except TimeoutError:
                c.pause()
                ev = c.wait_stopped()
            if ev.bp_id == bp:
                raise RuntimeError(f'QuitGS returned an error, A={c.get_regs()[18:20].hex()}')
            if not c.read_mem(MEM_MAIN, 0xe0c029, 1)[0] & 0x80:
                continue
            scbs = c.read_mem(MEM_MAIN, 0xe19d00, 200)
            if not all(v & 0x80 for v in scbs):
                continue
            # Ignore the menu bar, mouse pointer and desktop margins.
            dialog = c.read_mem(MEM_MAIN, 0xe12000+160*50, 160*100)
            if (dialog == previous and b'\xff'*16 in dialog and b'\0'*16 in dialog
                    and b'\xdd'*16 in dialog):
                snapshot(c, 'quit')
                return
            previous = dialog
    finally:
        c.bp_clear(bp)
    snapshot(c, 'quit-failure')
    raise RuntimeError(f'GS/OS launcher did not appear, PC ${ev.pc:06x}')


def handoff(c):
    s = labels()
    initial = hardware(c)
    check_card(c)
    c.key_down(keys.SCANCODE_SPACE)
    run_to(c, s['CardDismiss'])
    c.key_up(keys.SCANCODE_SPACE)
    run_to(c, 0x5ab9, 4)
    title = c.read_mem(MEM_MAIN, 0xe12000, 32000)
    run_to(c, 0x5017, 3)
    assert c.read_mem(MEM_MAIN, 0xe10010, 4) == (
        b'\x5c' + (c.base+s['ScanIRQ']).to_bytes(3, 'little'))
    assert initial['extra'] == c.read_mem(MEM_MAIN, 0x1a000, 0x1c00)
    c.key_down(keys.SCANCODE_5)
    run_to(c, 0x5017, 2)
    c.key_up(keys.SCANCODE_5)
    run_to(c, 0x5017, 43)
    c.key_down(keys.SCANCODE_1)
    run_to(c, 0x5017)
    c.key_up(keys.SCANCODE_1)
    run_to(c, 0x5b9d)
    assert c.read_mem(MEM_MAIN, 0x93, 1) == b'\xff'
    # Q alone must never quit. The Open Apple modifier is latched with Q.
    c.key_down(keys.SCANCODE_Q)
    run_to(c, 0x5017, 2)
    c.key_up(keys.SCANCODE_Q)
    run_to(c, 0x5017, 3)
    again = quit_and_restart(c, initial, 0x5017)
    restored = hardware(again)
    check_card(again)
    again = quit_and_restart(again, restored, s['CardWait'])
    check_card(again)
    again.key_down(keys.SCANCODE_Q)
    run_to(again, s['CardDismiss'])
    again.key_up(keys.SCANCODE_Q)
    run_to(again, 0x5ab9, 4)
    snapshot(again, 'relaunch')
    assert again.read_mem(MEM_MAIN, 0xe12000, 32000) == title, 'Relaunch title differs'
    print('Return relaunched the S16 with identical instructions and arcade title.')


def quit_and_restart(c, initial, next_pc):
    s = labels()
    d, sp = struct.unpack('<HH', c.read_mem(MEM_MAIN, c.main+s['LoaderDP'], 4))
    assert sp < c.dp or c.dp + 256 <= d, "Direct page overlaps the loader's stack"
    c.key_down(227, 0x400)  # SDL left GUI (Open Apple)
    run_to(c, next_pc)
    c.key_down(keys.SCANCODE_Q, 0x400)
    run_to(c, s['LeaveGame'], timeout=5)
    c.key_up(keys.SCANCODE_Q)
    c.key_up(227)
    stopped = run_to(c.raw, c.main+s['QuitGSOS'])
    assert struct.unpack_from('<HH', c.get_regs(), 24) == (sp, d)
    assert stopped.trace[14] == c.main >> 16
    final = hardware(c)
    errors = []
    for name, value in initial.items():
        got = final[name]
        if value == got:
            continue
        if isinstance(value, bytes):
            diffs = [i for i, (a,b) in enumerate(zip(value, got)) if a != b]
            errors.append(f'{name}: {len(diffs)} differences, first at {diffs[:6]}')
        elif name == 'doc':
            errors.append(f'DOC scans {value[0]} -> {got[0]}, oscillator differences ' +
                          repr([(i, a.hex(), b.hex()) for i, (a,b) in
                                enumerate(zip(value[1], got[1])) if a != b][:5]))
        else:
            errors.append(f'{name}: {value:#x} -> {got:#x}')
    if errors:
        raise AssertionError('\n'.join(errors))
    print('Open Apple-Q restored D/S, IRQ, speed, video, both screens, DOC and waveform RAM.')
    launcher(c.raw, c.main+s['QuitGSOS'])
    print('GS/OS opened the System 6 Program Launcher.')
    c.key_down(keys.SCANCODE_RETURN)
    again = loaded_game(c.raw)
    again.key_up(keys.SCANCODE_RETURN)
    return again


if __name__ == '__main__':
    with machine(sys.argv[1]) as client:
        handoff(client)
