"""Generate DOC effect waves and pitch tables for the board's AUDCTL=$20."""
from fractions import Fraction

COUNT = 5
RATE = Fraction(7_159_090, 8 * (COUNT + 2))
POKEY = 1_250_000
PERIOD = 1 << (17 + 7)  # resolution 7, independent of table size
BASE = 0x8000
TONE = 0x90
GATED = 0x94


def waves():
    # The DOC halts on a zero sample. Center the two DAC levels around $80.
    result = bytearray()
    state = 0x1ffff
    for _ in range(4096):
        result.append(0xff if state & 1 else 1)
        state = (state >> 1) | (((state ^ (state >> 5)) & 1) << 16)
    # 64 square cycles per table retain useful pitch precision across AUDF.
    result.extend(bytes([0xff]*8 + [1]*8)*64)
    # The sole gated tone in this set is the bonus effect (AUDF=$10).
    # A 31-step gate advances at master clock, sampled once per divider.
    gate, state = [], 31
    for _ in range(31):
        gate.append(state & 1)
        state = (state >> 1) | (((state ^ (state >> 2)) & 1) << 4)
    high, cycle = False, []
    for i in range(31):
        high ^= bool(gate[(i*28*17) % 31])
        cycle.append(0xff if high else 1)
    result.extend(bytes(cycle[i*31//256] for i in range(256))*4)
    assert len(result) == 6144 and 0 not in result
    return bytes(result)


def pitch(kind, divider):
    # Number of master clocks in a complete trip around the wavetable.
    clocks = {"Tone": 28*(divider+1)*2*64,
              "Gate": 28*(divider+1)*31*4,
              "Noise": 28*(divider+1)*1024,
              "Launch": (divider+4)*4096}[kind]
    return round(POKEY*PERIOD / (clocks*RATE))


def voice(n, divider, control):
    """Expected oscillator frequency, volume, table page when audible."""
    if control & 0x10 or not control & 15:
        return None
    if n == 2:
        kind, page = "Launch", 0x80
    elif control & 0x20:
        kind, page = ("Tone", TONE) if control & 0x80 else ("Gate", GATED)
    else:
        kind, page = "Noise", 0x80 + 4*n
    return pitch(kind, divider), (control & 15)*4, page


def doc_state(c):
    from gs2debug import DEVICE_ID_ENSONIQ, ProtocolError
    try:
        return c.state_get(DEVICE_ID_ENSONIQ)
    except ProtocolError as error:
        # Older gs2debug clients report 22, but the IIgs core registers the DOC as 21.
        if DEVICE_ID_ENSONIQ != 22 or (error.code, error.message) != (6, "unknown device"):
            raise
        return c.state_get(21)


def check_doc(c, init=False):
    import struct
    from gs2debug import MEM_ENSONIQ, MEM_MAIN
    state = doc_state(c)
    assert state[10] == COUNT, ("DOC scan count", state[:16].hex())
    assert struct.unpack_from("<I", state, 12)[0] == int(RATE)
    if init:
        data = c.read_mem(MEM_ENSONIQ, BASE, len(waves()))
        assert data == waves(), "DOC waveform upload differs"
        volume = c.read_mem(MEM_MAIN, 0xe100ca, 1)[0] & 15
        print(f"DOC waveform RAM verified, system volume {volume}, scan rate {int(RATE)}")
    regs = c.read_mem(MEM_MAIN, 0x4000, 9)
    assert regs[8] == 0x20, regs
    for n in range(COUNT):
        offset = 16 + 24*n
        freq, size, ctl, vol, sample, ptr, code, res = struct.unpack_from("<HHBBBxIBB", state, offset)
        if n == 4:
            assert ctl & 1
            continue
        assert (ctl, size, res) == (0, 4096 if n == 2 else 1024, 7), (n, ctl, size, res)
        expected = voice(n, regs[2*n], regs[2*n+1])
        if expected:
            assert (freq, vol, ptr >> 8) == expected, (n, regs.hex(), freq, vol, ptr, expected)
        else:
            assert not vol, (n, regs.hex(), vol)
    return regs


def check_effects(c, run_to):
    """Call every effect through the board's own entry and IRQ in a disposable VM."""
    from gs2debug import REG_PC, REG_A, REG_P, MEM_MAIN
    flags = c.get_regs()[13] | 4

    def invoke(pc, end, a=0):
        c.set_regs(REG_PC | REG_A | REG_P, pc=pc, a=a, p=flags)
        run_to(c, end)

    def tick():
        invoke(0x7c08, 0x7c0b)
        return check_doc(c)

    c.write_mem(MEM_MAIN, 0x8a, b"\0")  # suppress the continuous flier when isolating effects
    for effect, mask in [(1, 8), (2, 3), (4, 4), (8, 1), (16, 1),
                         (32, 3), (64, 1), (128, 8)]:
        invoke(0x5b14, 0x5b17)
        assert not any(tick()[1:8:2]), "Reset did not mute the DOC"
        invoke(0x5305, 0x5308, effect)
        controls = tick()[1:8:2]
        got = sum(1 << i for i, ctrl in enumerate(controls) if ctrl & 15)
        assert got == mask, (effect, controls.hex(), mask)
    print("All eight effect triggers, pitch, gain, wave selection and mute verified")


def emit(name, data):
    print(name)
    for i in range(0, len(data), 16):
        print("    hex " + bytes(data[i:i+16]).hex())


if __name__ == "__main__":
    for kind in ("Tone", "Gate", "Noise", "Launch"):
        values = [pitch(kind, n) for n in range(256)]
        assert all(0 < v < 65536 for v in values)
        emit(kind + "Lo", [v & 255 for v in values])
        emit(kind + "Hi", [v >> 8 for v in values])
    emit("DocWaves", waves())
    print("DocWavesEnd")
