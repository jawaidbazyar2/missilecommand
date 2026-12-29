"""Measure the actual IIgs program with emulator clock stamps, never host time."""
import argparse
from collections import defaultdict
import csv
from statistics import mean
import struct

from gs2debug import BP_KIND_EXEC, MEM_MAIN, keys
from check import machine, OUT, snapshot

LINE = 912
REFRESH = 262 * LINE
TICKS_MS = 14318.18
BEGIN, DONE, SYNC = 0x5017, 0x501d, 0x7b74
STATES = ["init", "prepare", "play", "game_over", "wave_end", "ammo_bonus",
          "city_check", "city_bonus", "next_wave", "end_times", "title",
          "title_fx", "score_check", "initials", "scores", "half", "wait", "pause"]


def sample(c, out, frames, attract, fire):
    for pc in (BEGIN, DONE, SYNC):
        c.bp_set(kind=BP_KIND_EXEC, address=pc, domain=MEM_MAIN)
    rows = []
    current = None
    refresh = 0
    playing = 0
    key = None
    sync_time = None
    # An IRQ can preempt an instruction at a breakpoint and return to the
    # same PC. Accept one BEGIN/DONE pair per pass through the main loop.
    while True:
        c.continue_()
        e = c.wait_stopped(timeout=20)
        t = e.c14m
        if e.pc == SYNC:
            if sync_time is not None and t - sync_time < REFRESH // 2:
                continue
            refresh += 1
            sync_time = t
            continue
        if e.pc == BEGIN:
            if current is not None:
                continue
            if rows:
                last = rows[-1]
                last["interval"] = t - last["start"]
                last["skipped"] = refresh - last["refresh"] - 1
            if playing >= frames:
                break
            ram = c.read_mem(MEM_MAIN, 0, 256)
            state = STATES[ram[0x91]//2]
            if state == "title_fx" and ram[0xb2]:
                state = "title_hold"
            if state == "pause" and ram[0xaf] == 1 and ram[0xca]&3 == 0:
                state = "unpause"
            if key is not None:
                c.key_up(key)
                key = None
            if not attract:
                if len(rows)==4:
                    key = keys.SCANCODE_5
                if len(rows)==52:
                    if not ram[0x66]:
                        raise RuntimeError("No coin registered")
                    key = keys.SCANCODE_1
            if state == "play":
                if not attract and not ram[0x93]:
                    raise RuntimeError("Expected paid play")
                if playing % 120 == 0:
                    print(f"Play tick {playing}, refresh {refresh}", flush=True)
                if fire and 8 <= playing < 248 and playing % 8 == 0:
                    key = [keys.SCANCODE_A, keys.SCANCODE_S, keys.SCANCODE_D][(playing//8-1)%3]
                playing += 1
            if key is not None:
                c.key_down(key)
            current = dict(tick=len(rows)+1, state=state, play=playing, wave=ram[0xa7],
                           icbm=ram[0x8c], abm=ram[0xbc], explosions=ram[0x8e],
                           ammo=sum(ram[0xa0:0xa3]), refresh=refresh, start=t,
                           latency=t-sync_time)
        elif e.pc == DONE:
            if current is None:
                continue
            current.update(work=t-current["start"], busy=refresh-current["refresh"])
            rows.append(current)
            current = None
        else:
            raise RuntimeError(f"Unexpected stop at {e.pc:06x}")
    if any(r["skipped"] < 0 for r in rows):
        raise RuntimeError("Missed a display interrupt in the trace")
    counters = struct.unpack("<4H", c.read_mem(MEM_MAIN, 0x4122, 8))
    if any(counters):
        expected = (refresh, len(rows), sum(r["skipped"] for r in rows))
        if (counters[0], counters[1], counters[3]) != expected:
            raise RuntimeError(f"Native counters {counters} disagree with refresh/tick/loss {expected}")
        print(f"Native counters verified: {counters}")
    snapshot(c, out.stem)
    with out.open("w") as f:
        writer = csv.DictWriter(f, list(rows[0]), delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)
    summary(rows)


def summary(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["state"]].append(r)
    print(f"{'state':14} ticks    avg ms   peak ms  >budget   busy at sync   skipped")
    for label, group in groups.items():
        work = [r["work"] for r in group]
        over = sum(t>REFRESH for t in work)
        busy = sum(r['busy']>0 for r in group)
        skipped = sum(r['skipped'] for r in group)
        print(f"{label:14} {len(work):5}  {mean(work)/TICKS_MS:8.2f}  {max(work)/TICKS_MS:8.2f} "
              f" {over:7}  {busy:13}  {skipped:8}")
    active = groups['play']
    if active:
        elapsed = sum(1+r["skipped"] for r in active)
        rate = len(active)*TICKS_MS*1000/(elapsed*REFRESH)
        print(f"{len(active)} play updates in {elapsed} refreshes ({rate:.2f}/s), "
              f'{sum(r["skipped"]>0 for r in active)} updates lost at least one refresh')
        for field, row in (("First over budget", next((r for r in active if r["work"] > REFRESH), None)),
                           ("First skipped refresh", next((r for r in active if r["skipped"]), None)),
                           ("Longest", max(active, key=lambda r: r["work"]))):
            if row:
                print(f'{field}: play tick {row["play"]}, {row["work"]/TICKS_MS:.2f} ms, '
                      f'{row["explosions"]} explosions, {row["skipped"]} skipped')
        for flag in (False, True):
            subset = [r for r in active if bool(r["explosions"]) == flag]
            if subset:
                print(f'{"With" if flag else "Without"} explosions at entry: {len(subset)} ticks, '
                      f'{mean(r["work"] for r in subset)/TICKS_MS:.2f} ms mean, '
                      f'{sum(r["skipped"] for r in subset)} skipped')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("emulator")
    parser.add_argument("--frames", type=int, default=360)
    parser.add_argument("--speed", choices=("2.8", "7.159", "14.3"),
                        help="GSSquared CPU clock mode in MHz, leaving video timing unchanged")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--attract", action="store_true", help="watch the automatic demo")
    mode.add_argument("--no-fire", action="store_true", help="paid play with no launches")
    args = parser.parse_args()
    if args.frames <= 0:
        parser.error("--frames must be positive")
    with machine(args.emulator, args.speed) as client:
        filename = "attract" if args.attract else "no-fire" if args.no_fire else "timing"
        if args.speed:
            filename += f"-{args.speed}mhz"
            print(f"GSSquared CPU mode {args.speed} MHz")
        sample(client, OUT/(filename+".tsv"), args.frames, args.attract, not (args.no_fire or args.attract))
