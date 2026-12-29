# Missile Command for the Apple IIgs

[**Download Release 0.9 · MissileCommand.2mg**](https://github.com/jawaidbazyar2/missilecommand/releases/download/v0.9/MissileCommand.2mg) · [Release notes](https://github.com/jawaidbazyar2/missilecommand/releases/tag/v0.9) · [Technical guide](iigs/README.md)

![Restored Missile Command arcade marquee](assets/marquee-restored.png)

This native Apple IIgs port runs the 1980 arcade game's revision 3 logic on
the 65816. It draws directly into Super Hi-Res memory, uses the ADB mouse
as a trackball, and plays the four sound channels through the Ensoniq DOC.

## Play

1. Mount `MissileCommand.2mg` as your startup disk. In [GSSquared](https://github.com/jawaidbazyar2/gssquared), use slot 7, drive 1 and cold boot. GS/OS launches the game automatically.
2. Press **5** on the title card to insert a coin. The credit indicator under **2UP** lights up while the game counts it. Press **1** to start.
3. Aim ahead of an incoming missile and fire. Each silo starts with ten missiles. Missiles from the center silo travel faster.

| Control | Action |
| --- | --- |
| **5** | Insert a coin, including during play |
| **1** or **2** | Start one or two players, one credit per player |
| Mouse or arrow keys | Aim |
| **A** · **S** · **D** | Fire from the left, center or right silo |
| **Open Apple–Q** | Quit to GS/OS |

Any key dismisses the instructions. After ten seconds the arcade title and
demo begin on their own. The demo is quiet. Listen for the alert at the
start of a paid wave.

![Gameplay in GSSquared with a 50-point score on the left and one credit remaining on the right](docs/gameplay.png)

The 256 × 200 playfield leaves room for scores and credits on both sides.
**LOW** and **OUT** appear over the affected silo. The arcade palette changes
every two waves. The sky stays black through wave 8 and first turns blue on
wave 9.

To install on an existing GS/OS volume, copy `MISSILE.SYS16` from the disk
with Finder so it keeps file type `$B3` and auxiliary type `$0000`. The
application contains the title artwork and sound data. On the included
startup disk, press **Return** in the Program Launcher to play again.

## Build from source

The repository contains the native code, ROM translation tools, restored
marquee and debugger tests. The original listing, ROM and startup template
are local build inputs. Place them relative to the project root.

| Path | Input |
| --- | --- |
| `MissileCommand.html` | Andy McFadden's [annotated SourceGen listing](https://6502disassembly.com/va-missile-command/MissileCommand.html), saved as HTML |
| `va-missile-command/MissileCommand` | The 12,288-byte combined revision 3 ROM from the [archival project](https://6502disassembly.com/va-missile-command/) |
| `assets/template.2mg` | [Clean GS/OS template](https://github.com/jawaidbazyar2/mspacman/blob/v0.9/assets/template.2mg) for disk packaging only |

The native build uses Make, Python 3, Merlin32, a C++20 compiler and
libpng. Disk packaging also uses CiderPress II's `cp2`. The
[build guide](iigs/README.md) lists the default paths and Make overrides.

```sh
make iigs-app      # build/iigs/gsos/MISSILE.SYS16
make iigs-image    # build/MissileCommand.2mg
make iigs-run      # boot the image in GSSquared
```

Merlin32 first assembles the original listing and compares every byte with
the combined ROM. The second pass assembles the adapted game as a
relocatable GS/OS application. The disk builder extracts the installed
application and checks it against the linker output.

## How the port is tested

The [SDL3 reference board](docs/arcade.md) runs the arcade ROM with the
GSSquared 6502 core. It supplies reference pixels for the IIgs tests.
The native tests boot temporary copies of the disk in GSSquared and use its
debugger to inspect the running game.

```sh
make test          # ACME ROM comparison and SDL3 board tests
make iigs-check    # compare the playfield, input, warnings and effects
make iigs-scores   # credits, two players, records and initials
make iigs-handoff  # quit, restore hardware and relaunch
make iigs-relocate # load into a different bank and direct page
make iigs-audio    # capture wave alert, launch and explosion
make iigs-timing   # measure 360 gameplay updates
```

Release 0.9 was tested in GSSquared on ROM 01 and ROM 03. The
[stock-speed firing test](iigs/README.md#gsos-application) averaged 57.83
game updates per second with sound enabled. Heavy explosions can cost a
refresh. Physical IIgs testing is still pending.

## Credits

Atari created Missile Command. This independent archival port builds on
Andy McFadden's annotated disassembly. Aaron Giles's
[MAME driver](https://github.com/mamedev/mame/blob/master/src/mame/atari/missile.cpp)
provided the hardware reference. [GSSquared](https://github.com/jawaidbazyar2/gssquared)
provides the reference CPU core, IIgs emulation and debugger. The title
card uses an AI-assisted restoration of a photograph of the original arcade
marquee.
