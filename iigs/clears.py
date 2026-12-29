"""Test both clear bounds and time the live title clear against the VGC."""
import csv
import sys

from gs2debug import BP_KIND_EXEC, MEM_MAIN, REG_PC
from check import labels, machine, OUT, run_to
from timing import LINE, REFRESH, TICKS_MS

SCANS = [0, 65, 130, 195]
PATTERN = bytes(1 + i % 255 for i in range(32000))


def fill(c):
    for page in (0x012000, 0xe12000):
        c.write_mem(MEM_MAIN, page, PATTERN)
    return (c.get_regs(), c.read_mem(MEM_MAIN, 0xe0c068, 1),
            c.read_mem(MEM_MAIN, 0x019d00, 256),
            c.read_mem(MEM_MAIN, 0x011ff0, 16))


def verify(c, saved, lines):
    regs, state, scbs, guard = saved
    end = c.get_regs()
    assert regs[24:28] == end[24:28], "Stack or direct page changed"
    assert regs[14] == end[14] == c.base >> 16, "Data bank changed"
    assert regs[13] & 0x34 == end[13] & 0x34, "Changed M/X or IRQ mask"
    assert c.read_mem(MEM_MAIN, 0xe0c068, 1) == state and not state[0] & 0x10
    assert c.read_mem(MEM_MAIN, 0x019d00, 256) == scbs
    assert c.read_mem(MEM_MAIN, 0x011ff0, 16) == guard
    want = bytes(lines*160) + PATTERN[lines*160:]
    for page in (0x012000, 0xe12000):
        got = c.read_mem(MEM_MAIN, page, 32000)
        if got != want:
            off = next(i for i, (a,b) in enumerate(zip(got, want)) if a != b)
            raise AssertionError(f"Bad {lines}-line clear at ${page+off:06x}")


def benchmark(c, variant):
    s = labels()
    # Exercise the initials-entry path on the same real JSR stack frame
    # before letting the boot clear run. No binary patches or IRQs here.
    run_to(c, s["ClearFull"])
    c.set_regs(REG_PC, pc=s["ClearPartial"])
    saved = fill(c)
    run_to(c, s["ClearReturn"])
    verify(c, saved, 143)
    c.set_regs(REG_PC, pc=s["ClearFull"])
    saved = fill(c)
    boot = run_to(c, s["ClearSHR"])
    done = run_to(c, s["ClearSHREnd"])
    run_to(c, s["ClearReturn"])
    verify(c, saved, 200)

    # Time the unmodified title-screen call. Stop on each IRQ to check
    # whether borrowing S has masked an entire scanline interrupt.
    start = run_to(c, s["ClearFull"])
    saved = fill(c)
    wipe = run_to(c, s["ClearSHR"])
    irq = c.bp_set(kind=BP_KIND_EXEC, address=s["ScanIRQ"])
    finish = c.bp_set(kind=BP_KIND_EXEC, address=s["ClearSHREnd"])
    events = []
    while True:
        c.continue_()
        e = c.wait_stopped(timeout=10)
        if e.bp_id == finish:
            break
        assert e.bp_id == irq and len(events) < 60
        events.append(e)
    c.bp_clear(irq)
    c.bp_clear(finish)
    end = run_to(c, s["ClearReturn"])
    verify(c, saved, 200)
    seen = [max(i for i, line in enumerate(SCANS) if line <= event.v) for event in events]
    assert events and all((a+1) % 4 == b for a, b in zip(seen, seen[1:])), "Missed IRQ"
    stamps = [wipe.c14m] + [event.c14m for event in events] + [e.c14m]
    gap = max(b-a for a,b in zip(stamps, stamps[1:])) / LINE
    assert gap < 80, f"IRQ gap {gap:.1f} lines"
    elapsed = e.c14m - wipe.c14m
    ms = lambda ticks: round(ticks/TICKS_MS, 3)
    result = dict(mode=variant, code_bytes=s["ClearSHREnd"]-s["ClearSHR"],
                  boot_SHR_ms=ms(done.c14m-boot.c14m), live_SHR_ms=ms(elapsed),
                  total_clear_ms=ms(end.c14m-start.c14m),
                  live_SHR_refreshes=round(elapsed/REFRESH, 3),
                  irqs=len(events), longest_gap_lines=round(gap, 2))
    print(f"{variant}: 143/200 rows, shadow, stack, DBR, RAMWRT, SCBs and IRQs OK")
    print(result)
    with (OUT/"clear.tsv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=result, delimiter="\t")
        writer.writeheader()
        writer.writerow(result)


if __name__ == "__main__":
    with machine(sys.argv[1]) as client:
        benchmark(client, sys.argv[2])
