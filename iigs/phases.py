"""Sample border transitions and screen setup on the stock IIgs clock."""
import csv
from collections import Counter
import struct
import sys

from gs2debug import BP_KIND_EXEC, BP_KIND_IO, BP_ACCESS_W, MEM_MAIN, keys
from check import OUT, labels, machine, run_to, snapshot
from timing import BEGIN, DONE, LINE, REFRESH, TICKS_MS


COLORS = ["wait", "sound", "launch/fire/flier", "trail erase", "blast logic", "IRQ", "input",
          "palette", "ABMs", "game logic", "ICBMs", "reticle", "draw",
          "blast rings", "clear", "status"]


def counters(c):
    return struct.unpack("<4H", c.read_mem(MEM_MAIN, 0x4122, 8))


def select_samples(syms):
    # Fall back to useful fixed probes on a fresh build. If a full timing
    # trace is available, follow the actual slowest update in this variant.
    record = {8: "quiet", 71: "combat", 218: "tick218", 219: "tick219"}
    peak = 173 if syms["SHRREADS"] else (142 if syms["WARN"] else 218)
    first_loss = 101 if syms["SHRREADS"] else 71
    trace = OUT / "timing.tsv"
    if trace.exists():
        with trace.open() as f:
            active = [r for r in csv.DictReader(f, delimiter="\t") if r["state"] == "play"]
        if len(active) >= 360:
            peak = int(max(active[:360], key=lambda r: int(r["work"]))["play"])
            first_loss = next((int(r["play"]) for r in active[:360] if int(r["skipped"])), None)
    if first_loss is not None:
        record.setdefault(first_loss, f"tick{first_loss}")
    if not syms["WARN"]:
        record.pop(219)
    record[peak] = "peak"
    return record


def measure_loop(c, name, begin):
    """Separate elapsed time by the last color actually written on the bus."""
    start_counts = counters(c)
    bp = c.bp_set(kind=BP_KIND_EXEC, address=BEGIN)
    io = c.bp_set(kind=BP_KIND_IO, address=0xc034, access=BP_ACCESS_W)
    done = c.bp_set(kind=BP_KIND_EXEC, address=DONE)
    low = c.bp_set(kind=BP_KIND_EXEC, address=0x6824)
    end_low = c.bp_set(kind=BP_KIND_EXEC, address=0x52fe)
    warning = None
    phase = 0
    stamps = []
    total = Counter()
    last = begin
    finish = None
    for _ in range(2000):
        c.continue_()
        e = c.wait_stopped(timeout=10)
        if e.bp_id == done:
            finish = e
            continue
        if e.bp_id == low:
            warning = e, total[12]
            continue
        if e.bp_id == end_low:
            start, draw = warning
            print(f"  LOW, silo {start.trace[18]+1}: {(e.c14m-start.c14m)/TICKS_MS:.3f} ms, "
                  f"{(total[12]-draw)/TICKS_MS:.3f} ms drawing without IRQs")
            continue
        duration = e.c14m - last.c14m
        total[phase] += duration
        stamps.append((last.c14m, last.v, last.h, phase, COLORS[phase], duration,
                       f"{last.pc:06x}"))
        if e.bp_id == bp:
            break
        if e.bp_id != io:
            raise RuntimeError(f"Unexpected stop at ${e.pc:06x}")
        phase = e.value & 15
        last = e
    else:
        raise RuntimeError("Missing game loop boundary")
    for ident in (io, done, bp, low, end_low):
        c.bp_clear(ident)
    if finish is None or 1 not in total or 5 not in total or 9 not in total:
        raise RuntimeError("Expected sound, IRQ and foreground border changes")
    work = finish.c14m - begin.c14m
    changes = [(y-x) & 0xffff for x, y in zip(start_counts, counters(c))]
    if changes[1]!=1:
        raise RuntimeError(f"Expected one tick, counter changes {changes}")
    print(f"{name} counts: {changes[0]} refreshes, {changes[2]} busy, {changes[3]} skipped")
    snapshot(c, name+"-border")
    print(f"{name}: foreground incl. IRQs {work/TICKS_MS:.3f} ms, "
          f"iteration {sum(total.values())/REFRESH:.3f} refreshes")
    with (OUT / f"{name}-raster.tsv").open("w") as f:
        data = csv.writer(f, delimiter="\t")
        data.writerow(["c14m", "line", "slot", "color", "phase", "duration", "pc"])
        data.writerows(stamps)
    with (OUT / f"{name}-phases.tsv").open("w") as f:
        data = csv.writer(f, delimiter="\t")
        data.writerow(["color", "phase", "c14m", "ms", "lines", "refresh_fraction"])
        for color, ticks in total.most_common():
            print(f"  {COLORS[color]:14} {ticks/TICKS_MS:7.3f} ms {ticks/LINE:7.1f} lines")
            data.writerow([color, COLORS[color], ticks, f"{ticks/TICKS_MS:.5f}",
                           f"{ticks/LINE:.3f}", f"{ticks/REFRESH:.6f}"])
    return e, (name, work, e.c14m-begin.c14m, changes[0], changes[2], changes[3])


def profile(c):
    syms = labels()
    if "TickStart" not in syms or syms["TickStart"] == 0x503e:
        raise RuntimeError("Select PROFILE=1 for border captures")
    rows = []

    def section(name, a, b):
        ticks = b.c14m - a.c14m
        print(f"{name:24} {ticks/TICKS_MS:8.3f} ms {ticks/REFRESH:7.3f} refreshes")
        rows.append((name, a.c14m, b.c14m, ticks, ticks/TICKS_MS, ticks/REFRESH))

    # Boot clear has IRQs disabled. Game clears include the real IRQ workload.
    boot = run_to(c, syms["ClearFull"])
    assert c.read_mem(MEM_MAIN, 0xe0c036, 1)[0] & 128
    wipe = run_to(c, syms["ClearSHR"])
    cleared = run_to(c, syms["ClearReturn"])
    section("boot clear", boot, cleared)
    section("boot SHR loop", wipe, cleared)
    start = run_to(c, BEGIN)
    title_clear = run_to(c, 0x5a99)
    wipe = run_to(c, syms["ClearSHR"])
    section("title SHR loop", wipe, run_to(c, syms["ClearReturn"]))
    section("title clear", title_clear, run_to(c, 0x5a9c))
    section("title tick", start, run_to(c, DONE))
    run_to(c, BEGIN, 3)
    c.key_down(keys.SCANCODE_5)
    run_to(c, BEGIN)
    c.key_up(keys.SCANCODE_5)
    run_to(c, BEGIN, 46)
    c.key_down(keys.SCANCODE_1)
    run_to(c, BEGIN)
    c.key_up(keys.SCANCODE_1)
    start = run_to(c, 0x5b10)
    if not c.read_mem(MEM_MAIN, 0x93, 1)[0]:
        raise RuntimeError("Start failed")
    prev = run_to(c, 0x6723)
    for addr, name in [(0x6726, "clamp + wave clear"), (0x6729, "terrain"),
                       (0x672c, "cities"), (0x5b81, "wave setup + text"),
                       (0x5b8e, "ammunition")]:
        stop = run_to(c, addr)
        section(name, prev, stop)
        prev = stop
    section("wave preparation", start, run_to(c, DONE))
    with (OUT / "setup.tsv").open("w") as f:
        data = csv.writer(f, delimiter="\t")
        data.writerow(["section", "start", "end", "c14m", "ms", "refreshes"])
        data.writerows(rows)
    # Match the stress run. A faster renderer can shift a debounced shot
    # by a tick. Capture both sides of the right launcher's warning.
    if c.get_scanner().available:
        c.set_scanner(True, dimming=False)
    run_to(c, 0x5026, 6)
    tick = 8
    begin = run_to(c, BEGIN)
    base = counters(c)[1] - tick
    record = select_samples(syms)
    samples = []
    launches = range(9, min(max(record)+1, 242), 8)
    for target in sorted(set(launches) | set(record)):
        if target > tick:
            begin = run_to(c, BEGIN, target - tick - 1)
        if counters(c)[1] != base + target:
            raise RuntimeError(f"Debugger lost alignment at tick {target}")
        if target in launches:
            key = [keys.SCANCODE_A, keys.SCANCODE_S, keys.SCANCODE_D][launches.index(target)%3]
            c.key_down(key)
        if target in record:
            ram = c.read_mem(MEM_MAIN, 0, 256)
            print(f"Play tick {target}, silo counts {list(ram[0xa0:0xa3])}, "
                  f"{ram[0x8e]} explosions")
            begin, result = measure_loop(c, record[target], begin)
            samples.append((target, *result))
        else:
            begin = run_to(c, BEGIN)
        if target in launches:
            c.key_up(key)
        tick = target + 1
    with (OUT / "samples.tsv").open("w") as f:
        data = csv.writer(f, delimiter="\t")
        data.writerow(["play", "name", "work", "interval", "refreshes", "busy", "skipped"])
        data.writerows(samples)
    print("Refreshes, completed ticks, busy syncs, lost syncs:", counters(c))


if __name__ == "__main__":
    with machine(sys.argv[1]) as client:
        profile(client)
