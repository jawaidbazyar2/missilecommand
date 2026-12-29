# Native Apple IIgs build

Run from the project root after placing the [local inputs](../README.md#build-from-source).
`make iigs` assembles a relocatable S16 application with Merlin32 and builds
a bootable 800 KiB GS/OS disk. The native build uses
Python 3, a C++20 compiler and libpng for the title encoder. The following
make variables select the local toolchain.

| Setting | Default |
| --- | --- |
| `MERLIN32` | `~/src/Merlin32_v1.2_b2/MacOs/Merlin32` |
| `MERLIN_LIB` | `~/src/Merlin32_v1.2_b2/Library` |
| `CP2` | `~/src/cp2_1.0.5_osx-x64_sc/cp2` |
| `TEMPLATE` | `assets/template.2mg` |
| `GS` | `~/src/gssquared` |
| `GSSQUARED` | `$(GS)/build/GSSquared` |
| `GS2_PY` | `$(GS)/clients/python/src` |
| `PNG_PREFIX` | `/opt/homebrew` if present with libpng, otherwise `/usr/local` |

`assets/template.2mg` is the clean [GS/OS startup template from Ms. Pac-Man
for the IIgs](https://github.com/jawaidbazyar2/mspacman/blob/v0.9/assets/template.2mg).
Its SHA-256 is
`cb06190722d23d72b9cde549af9d503c2f707af0491aa3ba9e1f56a09d477989`.
The template stays local. To use an existing checkout of that project,
run `make iigs TEMPLATE="$HOME/src/mspacman/assets/template.2mg"`.
`disk.py` copies the template, renames the volume to `MISSILECOMMAND` and
creates the empty `System:Fonts` directory the Font Manager needs when the
System 6 Program Launcher starts. Without it, quitting a game on this
minimal system leads to error `$0046 FF0F`. The build adds `MISSILE.SYS16`
to the root with type `$B3` and auxiliary type `$0000`. It checks the
catalog and extracts the installed file for a byte
comparison before replacing the output disk. An existing mounted disk
must be remounted to see a newly published file.

The defaults are `READS=shr CLEAR=dp WARN=sprite PROFILE=0`. This gives
direct SHR reads, the fastest measured clear, compiled LOW and OUT labels
and a black border. Use `PROFILE=1` for border timing. Use the same options
on the check and timing targets to test that exact build.

```sh
make iigs-app                  # build/iigs/gsos/MISSILE.SYS16
make iigs                      # build/iigs/MissileCommand.2mg
make iigs-image                # also copy and verify the selected disk in build/
make iigs-run                  # boot slot 7, drive 1 in GSSquared
make iigs-run WARN=base        # use amber/red silo colors instead of text
make iigs-run WARN=rom         # reference path with original offscreen text
make iigs-run READS=arcade     # compatibility pixel reads
make iigs-run CLEAR=loop       # original indexed loop clear
make iigs-run PROFILE=1        # show timing markers and count misses
make iigs-check                # boot test and arcade pixel comparison
make iigs-scores               # credit count, both players and the initials table
make iigs-handoff              # play, check system state, quit and relaunch on ROM 01
make iigs-handoff PLATFORM=6   # repeat on ROM 03
make iigs-relocate             # occupy the usual game bank and direct page
make iigs-audio                # verify real SDL output and save effects.wav
make iigs-timing               # time 360 updates without markers
make iigs-timing PROFILE=1     # repeat with border markers and check the counters
make iigs-profile              # trace setup and representative border writes
make iigs-timing PROFILE=0 TIMING_ARGS='--no-fire --frames 360'
make iigs-timing PROFILE=0 TIMING_ARGS='--speed 7.159'
make iigs-clears               # verify and time all four clears
```

Boot the disk from slot 7, drive 1, or launch the S16 from GS/OS. The
template starts the single root-level application automatically. The opening
card shows the controls for 600 refreshes (about ten seconds). Press any key
to continue. **5** on the card also inserts a coin. In attract mode or during
play, tap **5** for each additional credit. Press **1** to spend one credit
on a single-player game or **2** to spend two on a two-player game.
Aim with the ADB mouse or arrow keys. Fire left, center and right
with **A**, **S** and **D**. The game plays its effects through the Ensoniq
DOC. Start a credited game to hear the first wave alert.
**Open Apple–Q** returns to GS/OS from the card or the game.
On the supplied boot disk this opens the System 6 Program Launcher with
`MISSILE.SYS16` selected. Press **Return** to play again.

For a Finder installation, copy the application from the boot disk to the
destination volume so GS/OS retains its file type. The raw host file in
`build/iigs/gsos/` needs type `$B3`, auxiliary type `$0000` when imported
separately. The game has no external data files. Open Apple–Q returns to
Finder when launched from there.

## Title card

The original photograph stays outside the repository. The perspective
and edge cleanup in [the restored marquee](../assets/marquee-restored.png)
used image generation. Only the cleaned PNG is needed to regenerate the
screen. Run `make build/iigs/title-card.shr`
for the packed 32 KiB file and a 2× proof in `build/iigs/title-card.png`.

`title.cpp` samples the marquee at 320 × 140 and calibrates the orange,
magenta and navy against the photograph. It fits sixteen 12-bit RGB entries
at a time, then reassigns each scan line to the palette with the smallest
color error. The top uses 15 palettes. The bottom 60 lines use a separate
palette for the pixel font and keyboard diagram. The current card shows
141 distinct colors across the 16 palettes.

On launch `system.s` saves both banks' palettes and scan-line controls,
blanks the screen, then exchanges the 32,000 picture bytes in `Screen`
with the original VGC pixels. This needs no additional screen-sized
allocation. `title.s` sets the SCBs and reveals the palette at vertical
blank. It uses the game's input decoder for a keypress, blanks all 16
palettes and clears the SCBs before the normal screen clear and IRQ setup.

## Scores and credits

The 256 × 200 playfield stays centered. **1UP** is above **HIGH SCORE** on
the left. **2UP** is above **CREDITS** on the right. The active player's
label pulses on the original 50/10-frame cycle. The bottom arcade ticker
remains outside the crop.

`scores.py` compiles the archived player glyphs and narrow captions for
the 32-pixel margins. `scores.s` reads the interleaved packed BCD scores
at `Game:$01d6–$01db`. The normal dirty flag selects which seven-line
strip needs updating. A new record updates the display immediately, leaving
the initials table to the arcade code. Scores up to five digits use 5 × 7
numerals. Six-digit scores switch to 4 × 7. The high-score table heading
sits four lines lower so its top row is visible.

The coin token and caption light up while the board validates a coin. On
the opening black sky they change from yellow to white, then green when
credit is available. The number comes from the same binary count at
`D+$66` used by Start. Each change converts to BCD once. A queue separates
closely spaced **5** presses by released switch intervals. The start
buttons can survive the original half-second coin delay and slow redraws.

## Sound

The original IRQ calls `UpdateAudio` at `$7a37` four times per refresh
(about 239.7 Hz on the IIgs). `sound.s` then compares the four AUDF/AUDC
pairs at `$4000–$4007` with their previous values. A changed voice updates
only the required DOC frequency bytes, volume or waveform page. The sound
GLU waits for BUSY to clear and preserves the system volume at `$e100ca`.
An oscillator with zero volume stays running, so changes in pitch or gain
do not restart its phase.

`doc.py` generates 6 KiB of waveform RAM at `$8000–$97ff` in the DOC and
four pitch tables for the game's fixed `AUDCTL=$20`. Channels 1 and 2
play low-rate explosion noise. Channel 3 uses the fast clock for launches.
The other effects use square waves, including the wave alert and the
fourth channel's silo warnings. The bonus effect uses a gated square wave.
The noise is a finite repeating table, so it approximates the original
POKEY polynomial sequence. There is no sample recording in the disk.

Four mono oscillators play the effects. Oscillator 4 stays halted but
scanned, giving a scan rate of 7,159,090 / (8 × 7) Hz. This keeps the four
voices out of the final slot, which GSSquared weights three times in its
mix. [MAME's DOC notes](https://github.com/mamedev/mame/blob/master/src/devices/sound/es5503.cpp#L14-L19)
report the same behavior. We have not measured it on a physical IIgs.

`make iigs-audio` routes this test process through SDL's disk output
driver. It checks the DOC registers during paid play and saves a short
`effects.wav` in the build directory with long pauses and the boot beep
omitted. It leaves the computer's sound settings untouched.

## Layout

* `port.py` translates the listing produced by `listing.py` to Merlin32.
  `assemble.py` first assembles the unmodified version and verifies all
  12,288 bytes against the supplied archive. The glyph compiler reads that
  assembly. The native pass emits the adapted game and out-of-line pixel
  routines in `stage/game.s` and `stage/pixels.s`. The GS/OS disk requires
  no ACME invocation. The separate SDL3 reference in `make iigs-check`
  still uses ACME.
* `link.s` builds an OMF v2 load file with three relocatable segments.
  `Main` contains `entry.s` and a saved copy of the fast SHR shadow.
  `Screen` holds the title pixels on disk and the saved VGC display during
  play. The loader places `Game` on
  a bank boundary so split pointers and jump tables keep their original
  offsets. Merlin32 v1.2 beta 2 writes the ALI BANK enum value 2 to the
  OMF alignment field. The build checks the headers and sets this field
  to 65,536 bytes. It also checks the surviving arcade label offsets.
* `entry.s` keeps the loader stack, allocates a page-aligned, fixed,
  locked bank-zero page with NewHandle, and calls `Boot` by a relocated
  JSL. D points into that allocation. DBR and PBR select `Game`, with the
  arcade code at offsets `$5000–$7fff` and the native host at `$8000`.
  The old absolute zero-page references use direct-page instructions or
  small indexed helpers. The self-test is bypassed. Four SCB interrupts
  per refresh at lines 0, 65, 130 and 195 drive the original IRQ work.
  One of the four sets the game refresh flag. The random-byte source
  advances a 16-bit Galois LFSR eight times per read.
* `system.s` and `save_doc.s` preserve the two displays, IRQ vector,
  interrupt enables, speed, video registers, programmable DOC state and
  the 6 KiB of wave RAM used by the game. The IRQ handler passes BRK and
  unrelated requests to the original vector. The main loop handles a quit
  request at a stack-safe boundary, restores hardware, returns to Main,
  restores D and DBR, disposes the handle and calls QuitGS.
* `shr.s` maps arcade raster lines 45–244 to SHR lines 0–199, centered at
  columns 32–287 of the 320-pixel screen. This drops 20 lines from the top
  of the 231-line visible arcade image and 11 from the bottom. The margins
  hold the scores and credits. Even X uses the high nibble. Every SHR pixel uses
  four bits. The arcade design determines which colors the game can write
  on either side of raster 224, corresponding to SHR line 179.
  Bank 1 writes shadow to `$e1`. Offscreen rows have private storage at
  `Game:$c000–$dbff` so edge operations leave bank 1 above SHR alone.
  The original image uses palette 0, entries 0–7. Above raster 224 only
  indices 0, 2, 4 and 6 occur before overlays. The margins use palette 0
  entries 8, A, C, E and F. The border has a separate fixed palette.
* `input.s` feeds signed ADB deltas into the game's motion accumulators.
  The switch pulses go through the game's debounce and fire latches. An
  eligible Start press persists across a slow title animation.

## Pixel reads

Every build draws directly into shadowed SHR. There is no frame conversion
or blit. The visible byte address is `$012010 + 160*(raster-45) + (X >> 1)`.
The game reads fast RAM in bank `$01` using long indexed addressing while
DBR normally selects the game bank. The native read/modify/write paths use the same X
for `LDA $012000,X` and `STA $012000,X`. Shadowing mirrors the store to
bank `$E1` and incurs a synchronized Mega II write. The debugger reads
`$E1` to verify the mirror. An offscreen address is used only for a row
that the crop excludes.

`READS=arcade` keeps the reference adapters. They read a nibble and return
an arcade-style byte to the caller. Sky explosion rings already bypass the
unneeded read in both native warning modes.

`READS=shr` replaces the ten gameplay reads with operations in `reads.s`.
It emits no generic arcade pixel reader. The generated program retains
the same entry points.

| Arcade site | Native operation |
| --- | --- |
| `$5ecd` (four reads at `$5ee1`, `$5ef0`, `$5f01`, `$5f0d`) | Draw the four reflected points with one shared nibble mask and two row addresses. Preserve neighboring pixels, warning bits and terrain. |
| `$636d` | A smart bomb tests for colors 4 or 5, excluding tagged bases and ignoring the warning overlay. |
| `$651c`, `$6529` | Restore an arm of the old crosshair only if it still has foreground color 6 in the sky or 7 near the ground. |
| `$6541`, `$654c` | Save the existing nibble in position and draw the new arm at the same byte address. |
| `$665f` | Advance past transparent glyph pixels without touching the framebuffer. A scaled transparent run preserves every underlying pixel. |

## Launcher warnings

The original messages occupy raster 248–255, entirely below the crop. The
native builds keep the arcade triggers. A launcher goes low when it fires
its seventh missile. Firing the last one or losing the silo triggers OUT.

* `WARN=sprite` is the default. `sprites.py` reads the assembled English
  strings, X coordinates and glyphs. It groups equal word masks to reuse A
  and emits straight-line 16-bit TSB/TRB instructions for each position.
  There is no runtime font lookup or pixel loop. The eight rows at SHR
  Y 176–183 use palette 1. Entries 0–7 mirror the playfield and 8–15 show
  the message foreground. The overlay owns only bit 3 of each nibble.
  Ordinary game writes preserve that bit, reads ignore it, and removing
  LOW reveals the current pixels. Palette 0 entries 9, B and D and palettes
  2–15 are free during play.
* `WARN=base` uses palette 0 entries 9, B and D for the three pads. They
  initially match the ground. The warning path writes one palette word,
  amber for LOW and red for OUT. All three read back as logical terrain
  color 1. Restoring terrain after an explosion or erasing an ammo icon
  chooses the original pad's index. All 16 entries in palette 0 are in use.
* `WARN=rom` keeps the original generic text renderer, including its
  offscreen work. Pair it with `READS=arcade` for the original ring
  read/modify/write sequence used in the timing comparison.

Default outputs live under `build/iigs/`. Other read, warning or clear
choices go in `build/iigs/variants/<reads>-<warn>-<clear>/`. A profiling
build adds `profile/` to its output path.
`make iigs-run` and `make iigs-check` use that same boot disk by default.
Profiling disks always use `MissileCommand-Profile.2mg`, including when
copied to `build/` by `make iigs-image PROFILE=1`.

## Reading the border

The optional `PROFILE=1` build writes these indices to `$e0c034`. Each timed call
restores its parent color. Interrupts independently save and restore the
foreground color. Time in a nested routine therefore appears only once.

| Index | Color | Work |
| --- | --- | --- |
| 0 | Black | Waiting for the next refresh |
| 1 | Deep red | UpdateAudio, POKEY register values and DOC writes |
| 2 | Dark blue | Launch, fire buttons, flier update |
| 3 | Purple | Missile trail erasure |
| 4 | Dark green | Explosion update and collision checks |
| 5 | Dark gray | IRQ dispatch, timers, debounce and other IRQ work |
| 6 | Blue | ADB input |
| 7 | Light blue | SHR palette copy |
| 8 | Brown | Outgoing missile update |
| 9 | Orange | State machine and other game logic |
| A | Light gray | Incoming missile update |
| B | Pink | Reticle movement and drawing |
| C | Bright green | Screen drawing including terrain, glyphs, targets and trails |
| D | Yellow | Drawing and erasing explosion rings |
| E | Aquamarine | Full or partial clear |
| F | White | Status, scrolling and Start processing |

In the debugger, `Game:$4120` holds the current phase. Four little-endian
16-bit counters wrap at 65,536. `$4122` counts refresh requests, `$4124`
completed game updates, `$4126` refreshes during foreground work, and
`$4128` refreshes arriving while an earlier request is still pending.
Use differences over the interval of interest. The title and wave setup alone
produce many missed refreshes.

## Reproducing the measurements

The tests boot a temporary copy in a separate headless GSSquared process.
They require its private local debug socket. Each test locates the relocated
game by the startup language register read, checks the original code offsets
against the installed OMF, then resolves the calling JSL and live direct page.
All elapsed times come from the emulator's 14,318,180 Hz clock. A 262-line
NTSC frame takes 238,944 clocks, or 16.688 ms. The debugger can slow the
host greatly without changing these clock counts.

* `iigs-handoff` dismisses the instructions with Space, checks the displaced
  IRQ jump, starts a game with keyboard input, checks that plain Q stays
  in play and sends Open Apple–Q. It compares
  the original and restored machine state just before QuitGS, including both
  32 KiB display images and DOC wave RAM. It waits for the System 6 Program
  Launcher, sends Return and repeats the quit test from the title card.
  The second relaunch must reproduce both the card and the arcade title.
  The test saves `quit.png` and `relaunch.png`.
* `iigs-scores` inserts one coin from the card and two in quick succession,
  then starts two players. It verifies the remaining credit and tests the
  decimal display across the one- and two-digit boundary. The debugger
  passes controlled point awards to the original BCD adder on the normal
  game-loop stack. The test compares both complete margins, checks that
  point updates leave the playfield untouched and follows a turn change,
  six-digit scores, both sets of initials and all ten wave palettes.
  Captures include `coin.png`, `credits.png`, `scores.png`, `initials.png`
  and `high-table.png`.
* `iigs-relocate` first boots the normal disk. It then relinks the same
  sources with a bank-sized test segment that reserves a bank-zero page
  before jumping to Start. The second boot must move both Game and D,
  then pass the play, quit and relaunch checks. The extra segment and
  test image exist only in a temporary directory.
* `iigs-check` verifies the boot-loaded bytes. With markers off, it watches
  writes to `$C034` from program entry through gameplay and the sound tests.
  The program must set black once at boot and leave it alone.
  The test checks all 32 KiB of the card in both banks and its 600-refresh
  timeout. It compares all 51,200 playfield palette indices on the arcade
  title and ready screens with the SDL3 reference. It also checks
  the VGC shadow, SCBs, coin, Start during a title redraw, ADB motion and
  consumption of one missile per launcher. In the native warning modes,
  it fires until the left, center and right silos have 0, 3 and 9 missiles.
  It saves `warnings.png`, then exercises each warning in isolation.
  The sprite oracle is the game's generic renderer drawing into hidden
  rows. The tests change the underlying pixels between LOW and OUT and
  verify the result in both banks. They also check both pixel positions
  in a byte when a ring is drawn and erased across the plane boundary,
  coincident points and wrapping at the screen and crop edges,
  smart-bomb probes, and conditional crosshair restoration after an
  overlapping write. With `READS=shr` they check transparent glyph runs
  at 1×, 2× and 4× in both directions. The check verifies the uploaded
  DOC waves, pitch, volume and page settings for all eight effect triggers,
  plus silence after resetting the sound engine.
* `iigs-timing` records `timing.tsv` with one row per game update. `work` is
  the time from `$5017` through the state machine and status work to `$501d`,
  including intervening IRQs. `interval` includes any wait before the next
  update. Both use 14 MHz clocks. `busy` counts game syncs at `$7b74` during
  work. `skipped` counts syncs between successive starts beyond the first.
  A late tick can consume the next pending request immediately and lose no
  refresh. The marked build checks these measurements against native counters.
  Play tick numbers start at 1 and object counts are sampled on entry.
  The default stress case leaves the mouse still and requests A, S, D in turn
  every eight game updates from tick 9 through 241. `--no-fire` omits these
  requests. `--attract` leaves the machine in demo mode. Both save separate
  traces. Use `TIMING_ARGS='--frames 120'` for a shorter sample.
  The optional `--speed` selects a GSSquared CPU mode in a temporary ROM 01
  configuration. It leaves the disk and NTSC video clock unchanged. The
  trace, screenshot and log include the speed, for example
  `timing-7.159mhz.tsv`. These modes model faster CPU cycles and retain
  synchronized shadow writes. They do not emulate a specific accelerator
  card's cache.
* `iigs-profile` selects `PROFILE=1`. Run `iigs-timing PROFILE=1` with the same
  options first so the profiler can find the first loss and the peak in
  the first 360 play updates. With no full trace it uses fixed probes.
  It also samples ticks 8, 71 and 218, plus 219 with native warnings.
  It writes `setup.tsv` for initialization
  and `samples.tsv` for the selected play updates. The files
  `*-raster.tsv` contain border transitions and the associated PC.
  `*-phases.tsv` totals each color, including IRQ and idle time between updates.
  The corresponding `*-border.png` images capture the scanner at the end of
  each interval. A single screenshot can only show a portion of a long update.

## Screen clears

`CLEAR=loop` retains the original native baseline. `CLEAR=sta` uses DBR 1 and
80 unrolled word stores per row. `CLEAR=pea` pushes 80 zero words per row
through RAMWRT. `CLEAR=dp` uses 128 direct-page word stores per aligned page.
The latter two restore RAMWRT, the borrowed register and the original IRQ mask
between rows or pages. All variants clear 32,000 bytes for the full screen
or 22,880 bytes for initials entry, preserving the bottom 57 rows in that case.

`make iigs-clear CLEAR=dp` tests just one variant. The test seeds both banks
with a nonzero pattern, exercises the partial and full entry points, verifies
the guard bytes, SCBs and CPU state, and records the scanline IRQ sequence
during a live clear. Each build writes `clear.tsv` in its own output directory.

## Measurements in GSSquared

The measurements used GSSquared `79e495ed`, platform 5, NTSC, and the
stock fast CPU unless specified. Each row covers 360 paid gameplay updates, excluding
the title, wave setup and countdown. The unmarked firing runs and the
arcade model each launched 23 missiles. The exact update when each
switch latched varied slightly. Rates
use elapsed refresh requests. "Late" counts updates over 16.688 ms, "Lost"
counts updates that lost at least one request, and "Skipped" counts every
request lost.

### GS/OS application

With scores, credit feedback and sound enabled and markers off, the ROM 01
run completed 360 updates in 373 refreshes for **57.83 updates/s**.
The mean update took 10.99 ms. Of 97 updates over budget, 13 lost a
refresh. The first loss occurred at tick 101 with eight active explosions.
The peak was 40.54 ms at tick 126 with eleven explosions. All 13 skipped
refreshes occurred with explosions active at entry. Earlier GS/OS tests
used 372–373 refreshes. This firing schedule can latch shots on different
ticks between runs.

The normal launch placed Main at `$04/0000`, Game at `$05/0000` and D at
`$1800`. The relocation test put Main at `$05/0000`, Game at `$06/0000`
and D at `$1900`.
The launcher reloaded the normal Game segment at `$09/0000` on ROM 01 and
`$07/0000` on ROM 03. Both runs produced identical title screens.
Launching the same file from the System 6.0.4 Finder placed Game at
`$0A/0000`. Open Apple–Q returned to the original disk window.
These are observed addresses, and the application leaves placement to GS/OS.

### Earlier standalone renderer

With `READS=shr CLEAR=dp WARN=sprite`, the game now computes both columns
and both rows of a four-point group once. Since the X positions differ by
twice the horizontal offset, the same nibble mask works for both columns,
even on wraparound. A zero vertical offset needs only one row. The game
still reads each byte from bank 1 immediately before modifying it.

| Ring renderer | Markers | Mean ms | Peak ms | Late | Lost | Skipped | Updates/s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Four points with DOC output | off | 10.84 | 36.42 | 95 | 12 | 12 | 57.99 |
| Four points before DOC output | off | 10.74 | 36.81 | 95 | 11 | 11 | 58.15 |
| Four points before DOC output | on | 11.99 | 36.56 | 114 | 15 | 15 | 57.53 |
| Earlier single-pixel version | off | 13.58 | 43.99 | 122 | 51 | 55 | 51.98 |

The standalone build with sound used 372 refreshes. The first missed
refresh came at tick 101. The longest update took 36.42 ms at tick 173.
Missed refreshes occurred at ticks 101, 122, 127, 143, 147, 152, 167,
173, 178, 194, 219 and 239.

Before DOC output was added the renderer used 371 refreshes, down from 415.
The first lost refresh came at tick 101 with eight explosions. The peak
was tick 173 with fourteen. The eleven losses occurred at ticks 101, 122,
127, 142, 147, 153, 167, 173, 219, 239 and 245. Object and ammo counts
matched the earlier version on 352 of the 360 ticks.

In that earlier build with markers enabled the first loss and the peak
both came at tick 101.
The rings took 16.82 ms on that tick, down from 24.94 ms in the earlier
marked trace. Trail erasure took 10.03 ms in both traces.
The marked version latched one additional shot for 24 launches. Timing
differences therefore include a small change in workload.
The in-game refresh, game tick and missed request counters agreed with
the independent debugger trace. The marked build needed 375 refreshes.

At 7.159 MHz the earlier single-pixel version completed 360 updates in 360
refreshes. Four updates ran long but recovered without losing a request.
The peak was 19.47 ms. This test covered one firing schedule in GSSquared.

### Earlier renderers

These measurements used `CLEAR=loop` before the four-point change.
SHR rows in this table used a separate address calculation at every
explosion pixel. The arcade rows use compatibility reads on the IIgs.

| Reads, warnings and input | Markers | Mean ms | Peak ms | Late | Lost | Skipped | Updates/s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SHR, compiled text | off | 13.55 | 43.99 | 123 | 51 | 55 | 51.98 |
| SHR, compiled text | on | 14.54 | 45.95 | 128 | 57 | 64 | 50.88 |
| Arcade, compiled text | off | 18.73 | 54.77 | 165 | 94 | 129 | 44.11 |
| Arcade, compiled text | on | 19.74 | 63.99 | 170 | 98 | 138 | 43.32 |
| Arcade, colored pads | off | 18.79 | 62.54 | 167 | 96 | 128 | 44.21 |
| Arcade, original text | off | 26.66 | 91.43 | 187 | 125 | 289 | 33.24 |
| Arcade, original text | on | 28.03 | 94.44 | 192 | 131 | 309 | 32.25 |
| Arcade, compiled text, no fire | off | 4.63 | 19.27 | 11 | 0 | 0 | 59.92 |

With compiled text and markers off, direct reads cut the run from 489 to
415 refreshes. The first late native update was tick 53 at 16.98 ms. The
first lost request came on tick 96 at 31.08 ms with seven active explosions.
All 55 skipped requests occurred with explosions already active at entry.
Wave preparation fell from 1,103.28 ms to 864.68 ms.

With native reads and markers on, tick 8 took 2.35 ms. Tick 101 peaked at
45.95 ms, including 24.94 ms drawing rings and 10.03 ms erasing trails.
The compiled right-hand LOW took 0.248 ms on tick 218, including 0.216 ms
of drawing. The original generic message took 20.52 ms of drawing. With
arcade reads and compiled warnings, the peak was tick 142 at 63.99 ms,
including 39.44 ms of rings and 10.30 ms of trail erasure. Full-screen
clears only affect transitions in these samples.

### Arcade reference

The [arcade raster](https://github.com/mamedev/mame/blob/master/src/mame/atari/missile.cpp#L418-L425)
is 5 MHz divided by 320 × 256, giving 61.035 Hz or 16.384 ms per refresh.
The interrupt at `$7b74` increments `$9f` once per vertical blank. The main
loop at `$500f` consumes the pending flag and clears it. Multiple requests
can therefore collapse into one update. The game even checks for a late
frame at `$5101` and defers score and flashing 1UP work if another vertical
blank has already arrived.

After `make all`, run `./build/board --timing` for the same 360-update firing
schedule on the local 6502 reference. It writes `build/arcade-timing.tsv` in
5 MHz clocks. The board model took 407 refreshes for 360 updates, or 53.99/s.
The first loss was tick 101 and the peak was 49.46 ms at tick 218. There
were 47 skipped requests across 45 updates. Input latching, the random
sources and instruction-level IRQ timing can differ between machines.
These measurements are from emulators.

### Clear timings

This GS/OS benchmark uses `make iigs-clears` with compiled warnings and
markers off. The boot column measures only the visible buffer with IRQs
disabled. Live measurements include IRQs. The total includes the game
arrays and the cropped rows.

| CLEAR | Boot SHR ms | Live SHR ms | Total ms | Longest IRQ gap in lines |
| --- | ---: | ---: | ---: | ---: |
| loop | 109.75 | 124.73 | 148.09 | 67.06 |
| sta | 64.10 | 73.02 | 96.38 | 67.03 |
| pea | 66.64 | 75.56 | 98.92 | 69.82 |
| dp | 59.02 | 67.14 | 90.50 | 70.89 |

All four kept the IRQ sequence intact. The page-aligned clear saved
57.59 ms overall, about 3.45 refreshes. Its visible portion takes
4.02 refreshes.
