"""Check the actual IIgs DOC signal and capture GSSquared's own SDL output."""
from array import array
import math
from pathlib import Path
import re
import sys
import tempfile
import wave

from gs2debug import MEM_MAIN, keys
from check import machine, OUT, run_to
from doc import check_doc


def play(c, raw):
    run_to(c, 0x5017, 3)
    check_doc(c, init=True)
    c.key_down(keys.SCANCODE_5)
    run_to(c, 0x5017)
    c.key_up(keys.SCANCODE_5)
    run_to(c, 0x5017, 46)
    assert c.read_mem(MEM_MAIN, 0x66, 1) == b"\1"
    c.key_down(keys.SCANCODE_1)
    run_to(c, 0x5017)
    c.key_up(keys.SCANCODE_1)
    run_to(c, 0x5b19)  # before StartSfx, after the power-on beep
    offset = raw.stat().st_size
    run_to(c, 0x5b9d)
    wave_start = check_doc(c)
    print("Wave start", wave_start.hex())
    assert wave_start[1] == 0xa4
    run_to(c, 0x5026, 8)
    assert not any(check_doc(c)[1:8:2])
    c.key_down(keys.SCANCODE_S)
    run_to(c, 0x5026, 4)
    c.key_up(keys.SCANCODE_S)
    launch = check_doc(c)
    print("Launch", launch.hex())
    assert launch[5] & 15
    # An interceptor bursting in empty sky does not play the explosion.
    # The game starts effect 2 on a scored hit or damage to a city or base.
    for _ in range(10):
        run_to(c, 0x7a2b, timeout=45)
        if c.read_mem(MEM_MAIN, 0x69, 1) == b"\2":
            break
    run_to(c, 0x5026, 2)
    blast = check_doc(c)
    print("Explosion", blast.hex())
    assert blast[1] & 15 and blast[3] & 15
    run_to(c, 0x5026, 68)
    tail = check_doc(c)
    print("End of capture", tail.hex())
    return offset


def capture(path, offset):
    log = (OUT / "audio.log").read_text(errors="replace")
    fmt = re.search(r"Writing to file .*format=(\w+) channels=(\d+) freq=(\d+)", log)
    if not fmt or not path.exists():
        raise RuntimeError("SDL disk driver unavailable, see audio.log")
    encoding, channels, rate = fmt.groups()
    channels, rate = int(channels), int(rate)
    print("SDL output", encoding, channels, rate)
    if encoding not in ("S16LE", "S16", "F32LE", "F32"):
        raise RuntimeError("Unexpected SDL encoding " + encoding)
    samples = array("h" if encoding.startswith("S16") else "f", path.read_bytes()[offset:])
    if samples.typecode == "f":
        samples = array("h", (max(-32768, min(32767, round(s*32768))) for s in samples))
    if channels == 2:
        assert samples[::2] == samples[1::2], "Expected the same mono effects on both channels"
    # Keep a compact audition file. Only remove long pauses between events.
    spans = []
    for i, s in enumerate(samples[::channels]):
        if abs(s) <= 60:
            continue
        if not spans or i-spans[-1][1] > rate//2:
            spans.append([i,i])
        spans[-1][1] = i
    print("Audible spans in seconds", [(round(a/rate,2),round(b/rate,2)) for a,b in spans])
    if len(spans) < 3 or any(b-a < rate//4 for a,b in spans[:3]):
        raise RuntimeError("Expected a sustained alert, launch and explosion in SDL capture")
    excerpt = array("h")
    for start, stop in spans[:3]:
        left = max(0, start - rate//20)*channels
        right = (stop + rate//8)*channels
        excerpt.extend(samples[left:right])
    samples = excerpt
    peak = max(map(abs, samples))
    clipped = sum(abs(s) >= 32767 for s in samples)
    rms = math.sqrt(sum(s*s for s in samples)/len(samples))
    print(f"{len(samples)/channels/rate:.2f}s, peak {peak}, RMS {rms:.1f}, clipped {clipped}")
    with wave.open(str(OUT / "effects.wav"), "wb") as dest:
        dest.setnchannels(channels)
        dest.setsampwidth(2)
        dest.setframerate(rate)
        dest.writeframes(samples.tobytes())
    assert not clipped


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-audio-") as folder:
        raw = Path(folder) / "capture.raw"
        with machine(sys.argv[1], capture=raw) as client:
            offset = play(client, raw)
        capture(raw, offset)
