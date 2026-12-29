"""Emit the Merlin32 reference assembly and the relocatable game bank.

The listing has jump tables, split pointers and references to the insides of
instructions. Keep offsets in $5000-$7fff stable in the loader's bank.
A two-byte MADSEL opcode
can't hold a JSR, so move a short straight-line sequence to the end of the
program. The first instruction of each sequence remains callable in place.
"""
import re
from pathlib import Path

# Half-open ranges of original instructions. Each covers one or more pixel
# accesses, with no interior branch targets or control transfers.
PIXELS = [
    (0x5ee1, 0x5ee9), (0x5ef0, 0x5ef8), (0x5f01, 0x5f09), (0x5f0d, 0x5f15), # explosions
    (0x61d4, 0x61d8), (0x636d, 0x6371),                                  # flier, smart bomb
    (0x651c, 0x6520), (0x6524, 0x6529), (0x6529, 0x652d), (0x6531, 0x6536), # reticle
    (0x6541, 0x6546), (0x6546, 0x654a), (0x654c, 0x6551), (0x6551, 0x6555),
    (0x65bb, 0x65bf), (0x665f, 0x6662), (0x6666, 0x666a),                   # target X, glyphs
    (0x66c1, 0x66c5), (0x66e7, 0x66eb), (0x6713, 0x6717),                  # trails
    (0x67ef, 0x680f), (0x688a, 0x688e), (0x77cd, 0x77d1),                  # ammo, land, bomb
]

# Replace board-only operations. The ROM's hardware self-test is unreachable.
HOOKS = {
    0x5017: (0x501a, "jsr TickStart"),
    0x501a: (0x501d, "jsr TickFinish"),
    0x501d: (0x5026, "lda QuitRequest\n    beq L500f\n    jmp LeaveGame"),
    # The arcade score line is outside the crop. Keep its BCD arithmetic
    # and dirty flag. Only the top-of-screen draws move to the margins.
    0x5a99: (0x5a9c, "jsr ClearWithScores"),  # title
    0x5fe1: (0x5ffc, "jmp DrawScores"),      # game over
    0x5ffc: (0x6011, "jmp UpdateScore"),     # dirty player, Y = 0/1
    0x65ce: (0x65f0, "rts"),                 # DrawScores sets the initial highlight
    0x65f0: (0x65ff, "jmp FlashPlayer"),
    0x672c: (0x672f, "jsr WavePalette"),
    0x6833: (0x6836, "jmp ShowLow"),      # A = message number, silo already selected
    0x6847: (0x684a, "jsr HideLow"),      # OUT replaces LOW or follows a silo hit
    0x6856: (0x6859, "jsr ShowOut"),
    0x6980: (0x6984, "jmp ClearPartial"),
    0x6986: (0x698a, "jmp ClearFull"),
    0x6b75: (0x6b79, "jsr EraseFour"),  # packed 2-bit store via ($1f),y
    0x6bfd: (0x6c03, "jsr SpecialChar"),  # ticker variable is in D, not DBR
    0x7523: (0x753e, "jmp DrawScores"),      # wave, initials, high-score table
    0x771d: (0x7720, "jsr StatusPalette"),   # restore wave colors after game over
    0x778c: (0x778f, "jsr ClearWithScores"),  # half credit
    0x7793: (0x7796, "jsr StatusPalette"),
    0x7b4b: (0x7b4e, "jmp LeaveGame"),
    0x7bad: (0x7bf5, "lda Buttons\n    sta $ed\n    jmp L7bf5"), # ADB supplies $94/$95
    0x7bfd: (0x7c00, "lda SwitchR8"),  # independent of writes to AUDCTL
    0x7c70: (0x7c7e, "rts"),  # VGC acknowledged in native interrupt wrapper
}
MADSEL = re.compile(r"(lda|sta) \(\$([0-9a-f]{2}),x\)")

# Replace whole read/modify/write operations, including the tests and the
# reticle's saved background. Preserve all externally branched-to addresses.
NATIVE = {
    # Replace DrawFourPix as a unit so all four sites can share addresses.
    0x5ecd: (0x5f16, "jmp NativeRing"),
    0x636d: (0x6373, "jsr ProbeExplosion"),
    0x651c: (0x6536, "jsr RestoreH\n    jsr RestoreV\n    jmp L6536"),
    0x6541: (0x6555, "jsr SaveV\n    inc $01\n    jsr SaveH\n    jmp L6555"),
    0x665f: (0x6664, "jmp SkipTransparent"),
}


# Original call destinations grouped by subsystem. Tail calls to the clear
# routine from ClampWaveNum also run through the same timer.
PHASES = {
    "Launch": "55fb 525a 6146",
    "Outgoing": "53d0",
    "Incoming": "5321",
    "BlastLogic": "5458 62b3",
    "Blasts": "5e71",
    "Reticle": "5132 64d3 64d8",
    "Trails": "6686",
    "Draw": "66f0 66f7 617d 657c 6592 671a 686a 6a49 6a4d 6a51 6a55 6af6 77a8 77ac",
    "Clear": "6980 6986",
    "Sound": "7a37",
}



ABS_ZP = re.compile(r"([a-z]{3})\+2 \$([0-9a-f]{2})(,[xy])?")


def merlin(insn):
    """Merlin spelling of one original line, preserving the encoded width."""
    op, _, arg = insn.partition(' ')
    if op == '!text':
        chars, end = arg[1:].rsplit('",', 1)
        return 'hex ' + (chars.encode('ascii') + bytes([int(end)])).hex()
    if op == '!byte':
        return 'hex ' + arg.replace('$', '').replace(',', '')
    if op in ('!8', '!16', '!24'):
        return 'hex ' + int(arg[1:], 16).to_bytes(int(op[1:])//8, 'little').hex()
    if op == '!word':
        return 'dw ' + arg
    if op == '!fill':
        return 'ds ' + arg.split(',')[0]
    if op.endswith('+2'):
        op = op[:-2]
        if op not in ('jsr', 'jmp'):
            arg = '|' + arg
    return (op + ' ' + arg).rstrip()


def zp_operand(insn, routines, moved=False):
    """Absolute accesses to the arcade zero page must follow the allocated D.

    The 65816 lacks LDA dp,Y and its ALU counterparts. Share a short helper
    per operation and offset. Other sites become DP instructions plus a NOP
    to keep the original three-byte footprint inside the game.
    """
    m = ABS_ZP.fullmatch(insn)
    if not m:
        return merlin(insn)
    op, zp, index = m.groups()
    if index != ',y' or op == 'ldx':
        return f'{op} <${zp}{index or ""}' + ('' if moved else '\n    nop')
    name = f'Dp{op.upper()}{zp}'
    if name not in routines:
        if op == 'sta':
            body = ['php', 'phx', 'tyx', f'sta <${zp},x', 'plx', 'plp']
        elif op == 'cmp':
            body = ['phx', 'tyx', 'pha', f'lda <${zp},x', 'sta CompareByte',
                    'pla', 'plx', 'cmp CompareByte']
        elif op in ('lda', 'and', 'ora'):
            body = ['phx', 'tyx', f'{op} <${zp},x', 'plx', 'ora #0']
        else:
            raise ValueError(insn)
        routines[name] = [name] + ['    ' + line for line in body + ['rts']]
    return 'jsr ' + name


def records():
    lines = {}
    for line in Path("build/missile.asm").read_text().splitlines():
        if line.startswith("L"):
            lines[int(line[1:5], 16)] = line
    return {pc: s[8:].split(";")[0].strip() for pc, s in lines.items()}, lines


def reference(out):
    code, _ = records()
    src = ['    xc', '    xc', '    mx %11', '    org $5000']
    src += [f'L{pc:04x}   {merlin(insn)}' for pc, insn in code.items()]
    (out / 'reference.s').write_text('\n'.join(src) + '\n    end\n')


def emit(out, shr, profile, warn):
    code, lines = records()
    # The first ink row of HIGH SCORES falls one line above the crop.
    # Lower just this heading by four, leaving the table in place.
    assert code[0x6ced].startswith('!byte $90,$d0,')
    code[0x6ced] = code[0x6ced].replace('$d0', '$cc', 1)
    spans = dict(HOOKS)
    if shr:
        spans.update(NATIVE)
    moved, routines = [], {}
    for first, end in PIXELS:
        if shr and any(a <= first < b for a, (b, _) in NATIVE.items()):
            continue
        stub = f"Move{first:04x}"
        spans[first] = (end, "jsr " + stub)
        moved.append(stub)
        if warn and first in (0x5ee1, 0x5ef0, 0x5f01, 0x5f0d):
            assert [code[i] for i in range(first, end, 2)] == [
                "lda ($b0,x)", "and #$20", "ora $b6", "sta ($b0,x)"]
            moved.append("    jmp RingPixel")
            continue
        count = 0
        for pc in range(first, end):
            if pc not in code:
                continue
            insn = code[pc]
            if m := MADSEL.fullmatch(insn):
                action = "Read" if m[1] == "lda" else "Write"
                insn = f"jsr {action}{m[2]}"
                count += 1
            elif insn.startswith(("bne ", "beq ", "bvc ", "bvs ", "bcs ", "bcc ",
                                  "bpl ", "bmi ", "jmp", "rts", "!")):
                raise ValueError(f"Unsafe instruction at {pc:04x}")
            else:
                insn = zp_operand(insn, routines, moved=True)
            moved.append(f"    {insn:20} ; L{pc:04x}")
        if not count:
            raise ValueError(f"No MADSEL access at {first:04x}")
        moved.append("    rts\n")

    timers = {}
    for phase, targets in PHASES.items():
        for addr in targets.split():
            label = "L" + addr
            target = "UpdateDOC" if addr == "7a37" else label
            if profile:
                moved.extend(["Timed" + addr, f"    timeCall {target};{phase}"])
                target = "Timed" + addr
            timers[label] = target
    if warn:
        paint, remove, empty, phase = (
            ('PaintLow', 'RemoveLow', 'PaintOut', 'Draw') if warn == 1
            else ('TintLow', 'HideLow', 'TintOut', 'Colors'))
        if profile:
            moved += ['TimedLow', f'    timeCall {paint};{phase}',
                      'ShowOut', f'    timeCall {empty};{phase}']
            if warn == 1:
                moved += ['HideLow', f'    timeCall {remove};Draw']
            paint = 'TimedLow'
        else:
            spans[0x6847] = (0x684a, 'jsr ' + remove)
            spans[0x6856] = (0x6859, 'jsr ' + empty)
        moved += ['ShowLow', '    jsr ' + paint, '    jmp L6859']
    else:
        spans[0x6833] = (0x6836, 'jmp L6856')
        spans[0x6847] = (0x684a, 'jsr ' + timers['L6a4d'])
        spans[0x6856] = (0x6859, 'jsr ' + timers['L6a55'])
    if not profile:
        spans[0x5017] = (0x501a, 'jsr L503e')
    if warn != 2:
        spans[0x672c] = (0x672f, 'jsr L6921')

    game = ["* Generated from the supplied rev 3 disassembly via iigs/port.py"]
    next_pc = 0x5000
    for pc, insn in code.items():
        if pc < next_pc:
            continue
        if pc in spans:
            next_pc, replacement = spans[pc]
            if next_pc not in code:
                raise ValueError(f"Hook ends inside an instruction at {next_pc:04x}")
            sizes = {'rts': 1, 'inc': 2, 'sta': 2, 'beq': 2, 'lda': 3,
                     'jsr': 3, 'jmp': 3}
            pad = next_pc - pc - sum(sizes[i.split()[0]] for i in replacement.splitlines())
            assert pad >= 0, hex(pc)
            game.append(f"L{pc:04x}   {replacement}")
            if pad:
                game.append("    hex " + "ea"*pad)
            continue
        if insn.startswith(("jsr+2 ", "jmp+2 ")) and insn[6:] in timers:
            result = insn[:3] + " " + timers[insn[6:]]
        elif insn == "lda+2 $400a":
            result = "jsr Random"
        elif pc < 0x7c82 and MADSEL.fullmatch(insn):
            raise ValueError(f"Unhandled pixel access at {pc:04x}")
        else:
            result = zp_operand(insn, routines) if pc < 0x7c82 else merlin(insn)
        note = lines[pc].partition(';')[2].strip().encode('ascii', 'replace').decode()
        game.append(f"L{pc:04x}   {result:20} ; {note}")
    if shr and any("jsr Read" in line for line in moved):
        raise ValueError("Unconverted pixel read")
    for routine in routines.values():
        moved.extend(routine)
    (out / "game.s").write_text("\n".join(game) + "\n")
    (out / "pixels.s").write_text("\n".join(moved) + "\n")
