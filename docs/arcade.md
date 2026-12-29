# SDL3 reference board

The desktop board is a reference for testing the [native Apple IIgs game](../README.md).
Supply the [listing and combined ROM](../README.md#build-from-source), then run
these commands from the project root.

```sh
make verify   # assemble and check the ROM
make test     # verify, build, exercise the board and SDL3
make run      # launch the upright cabinet
./build/board --timing   # time 360 paid updates on the 6502 reference
```

The defaults use Python 3, ACME 0.97.1 at
`~/src/acme/build/bin/acme`, a C++20 compiler, and the GSSquared checkout
at `~/src/gssquared` with SDL3 built in `build/lib`. Override ACME, GS or LIB
on the make command line for other locations. Tested with [GSSquared](https://github.com/jawaidbazyar2/gssquared)
commit `071b25eb214a3cd9e151a51dac6116f0e002b8f8`. The board compiles its GPL
6502 template and EventTimer directly, with a local CPU state constructor
and no debugger, trace buffer or memory cache. No GSSquared edits are needed.

Press **5** to insert one coin, release, wait for credit, then press **1**
or **2** to start. Move the mouse or use the arrow keys. Fire left, center
and right with **A S D** or the corresponding mouse buttons. **Esc** quits.

## Reproduction

The locally supplied [SourceGen listing](https://6502disassembly.com/va-missile-command/MissileCommand.html)
by Andy McFadden is the assembly input. The original
[project files](https://6502disassembly.com/va-missile-command/) stay local.
The verifier needs the combined ROM from that archive.

`listing.py` converts this specific fixed-column HTML export to
`build/missile.asm`. It uses the printed mnemonics and addressing modes,
resolves numeric operands from the listing byte column, labels branches and
in-image references by address, and retains original operand text in comments.
It preserves forced absolute addressing, continued data tables, high-bit
string terminators and padding. This is fixed-layout source. Changes to
symbolic comments alone have no effect. The native build translates this
listing to Merlin32 syntax in `build/iigs/stage/` and checks its unmodified
assembly against the local archive before assembling the adapted game.

For the SDL3 board, ACME emits a headerless image at `$5000–$7FFF`. Verification reads
`va-missile-command/MissileCommand`. It compares every byte and checks the
six 2 KiB chips against the MAME missile set, then leaves chip files in `build/`.
The separate write-mask PROM is modeled with bit masks.

The SHA-256 of `build/missile.bin` is
`81331f4df7111f2fbf340251c119a67f108922e9aef464474d50a366c56b4868`.

## Board and checks

Hardware reference is Aaron Giles's [MAME missile.cpp](https://github.com/mamedev/mame/blob/master/src/mame/atari/missile.cpp)
(BSD-3-Clause). The inspected file had SHA-256
`da0db25fb838451caea1f03344f4314b8f9672150dcfe1179f6b5ef43de2a8f6`.

A 5 MHz pixel clock and 320 × 256 raster give 16.384 ms per frame
(61.035 Hz). The IRQ requests one game update per vertical blank.
See the [IIgs timing comparisons](../iigs/README.md#arcade-reference)
for the measured rate under repeated fire.
Rows 25–255 are visible. The CPU gets 80 cycles per row through row 223
and 40 thereafter. Indexed-indirect video accesses use the full 16-bit
address five cycles after opcode fetch. Ordinary addresses wrap at `$8000`.
The last 32 rows use a third color plane and charge an extra access cycle.

The headless test checks plane aliases, credit, paid play, aim, ammunition,
IRQ activity and watchdog resets. It saves `build/title.png` and `build/play.png`.
The SDL smoke test uses dummy video and audio devices with software rendering.

Remaining limits include instruction-boundary IRQ timing, scanline rendering,
upright controls only, and approximate POKEY effects and random values.
The tests do not establish cycle accuracy, physical mouse feel or audio fidelity.
