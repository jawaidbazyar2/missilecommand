"""Translate the supplied SourceGen HTML export into fixed-layout ACME source."""
import html
import re
from pathlib import Path


def translate(line):
    pc = int(line[:4], 16)
    raw = bytes.fromhex(line[6:18].rstrip('+ '))
    op = line[35:43].strip().rstrip(':')
    arg = line[43:].split(';')[0].strip()
    if op == '.bulk':
        return '!byte ' + arg
    if op == '.dstr':
        return '!text "' + arg[1:-2] + '",' + str(ord(arg[-2]) | 0x80)
    if op == '.junk':
        return '!fill ' + arg + ',0'
    if op.startswith('.dd'):
        width = int(op[-1])
        value = int.from_bytes(raw, 'little')
        if width == 2 and value in addresses:
            return f'!word L{value:04x}'
        return f'!{width*8} ${value:0{width*2}x}'
    if len(raw) == 1:
        return op
    if op in 'bcc bcs beq bmi bne bpl bvc bvs'.split():
        target = pc + 2 + int.from_bytes(raw[1:], 'little', signed=True)
        return f'{op} L{target:04x}'
    value = int.from_bytes(raw[1:], 'little')
    operand = f'${value:02x}'
    if len(raw) == 3:
        op += '+2'
        if value in addresses:
            operand = f'L{value:04x}'
    if arg.startswith('#'):
        operand = '#' + operand
    elif arg.startswith('('):
        operand = '(' + operand + (',x)' if arg.endswith(',x)') else '),y' if arg.endswith('),y') else ')')
    elif arg.endswith((',x', ',y')):
        operand += arg[-2:]
    return op + ' ' + operand


lines = [html.unescape(re.sub('<[^>]*>', '', line)).rstrip()
         for line in re.sub(r"\n {36}\+ {6}", ",", Path("MissileCommand.html").read_text()).splitlines()
         if re.match(r'^[0-9a-f]{4}:', line)]
addresses = {int(line[:4], 16) for line in lines}
print('; Missile Command rev 3, Atari 1980. Disassembly by Andy McFadden.')
print('* = $5000')
for line in lines:
    print(f'L{line[:4]}   {translate(line):25} ; {line[19:]}')
