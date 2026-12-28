# SPDX-License-Identifier: GPL-3.0-or-later
"""Industrial and glitch sounds: alarm siren, metal percussion (VSCO 2 CE samples), stutters, extratone (kicks so
fast that they become a tone), FM neurofunk bass, tape stop, robot voice and vocoder."""
import glob
import os

import numpy as np

from . import engines as E
from . import synth as Y
from .synth import SR, bitcrush

PERC_DIR = os.path.join(E.LIBS, "VSCO-2-CE", "Percussion")
METAL = {"anvil": "Anvil_Hit1_v", "brake": "BrakeDrum1_Hammer_v", "ratchet": "Ratchet1-Crank_v"}


def metal(kind, vel=100, k=0, shift=0.0):
    """Metal percussion sample (anvil, brake, ratchet); velocity picks the layer (_v1.._v3), k = index of the hit
    (varies the layer), shift in semitones (varispeed)."""
    fs = sorted(glob.glob(os.path.join(PERC_DIR, METAL[kind] + "*.wav")))
    if not fs:
        raise E.missing(os.path.join(PERC_DIR, METAL[kind] + "*.wav"))
    if kind == "anvil":
        # always the strongest layer with a normalised peak, otherwise the hits sound uneven; scale it by velocity
        x = E.load(fs[-1])
        x = x / (np.abs(x).max() + 1e-9) * 0.9
    else:
        i = min(len(fs) - 1, int(vel / 128 * len(fs)))
        if len(fs) > 1 and k % 3 == 2:      # another layer now and then instead of identical hits
            i = max(0, i - 1)
        x = E.load(fs[i])
    if shift:
        r = 2 ** (shift / 12)
        x = E.read_varispeed(x, 0, int(len(x) / r), r)
    return x.astype(np.float32)


def siren(dur, f_lo=520.0, f_hi=880.0, rate=0.45, seed=0):
    """Alarm siren: filtered sine and square waves moved by a slow LFO."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    lfo = 0.5 - 0.5 * np.cos(2 * np.pi * rate * t)
    f = f_lo + (f_hi - f_lo) * lfo
    ph = 2 * np.pi * np.cumsum(f) / SR
    y = 0.6 * np.sin(ph) + 0.25 * np.sign(np.sin(ph)) + 0.15 * np.sin(2 * ph + 0.3)
    y = Y.lp(y, 3000)
    env = np.minimum(1, t / 0.5) * np.minimum(1, (dur - t) / 0.8)
    return (y * np.clip(env, 0, 1)).astype(np.float32)


def glitchify(y, seed=0, stut=0.5, drop=0.25, crush=0.5):
    """Digital stutters: 30-120 ms pieces repeated 2-6 times, dropouts (silence), pieces through a bitcrusher.
    stut, drop, crush are probabilities."""
    rg = np.random.default_rng(seed)
    out, i = [], 0
    while i < len(y):
        L = int(rg.uniform(0.03, 0.12) * SR)
        seg = y[i: i + L]
        r = rg.random()
        if r < stut:
            seg = np.concatenate([seg[: max(1, int(len(seg) * rg.uniform(0.3, 0.7)))]] * int(rg.integers(2, 7)))
        elif r < stut + drop:
            seg = np.zeros_like(seg)
        if rg.random() < crush:
            seg = bitcrush(seg, int(rg.integers(4, 9)), int(rg.integers(2, 9)))
        f = min(len(seg) // 2, int(0.0015 * SR))                     # short fades at the edges (no clicks)
        if f > 1:
            seg = seg.copy()
            seg[:f] *= np.linspace(0, 1, f)
            seg[-f:] *= np.linspace(1, 0, f)
        out.append(seg)
        i += L
    z = np.concatenate(out)[: len(y)]
    return np.pad(z, (0, len(y) - len(z))).astype(np.float32)


def blip(seed=0):
    """Short digital beep: random pitch, a square wave through a bitcrusher."""
    rg = np.random.default_rng(seed)
    n = int(rg.uniform(0.02, 0.07) * SR)
    t = np.arange(n) / SR
    f = rg.choice([660, 990, 1320, 1760, 2640]) * (1 + rg.uniform(-0.02, 0.02))
    y = np.sign(np.sin(2 * np.pi * f * t)) * np.exp(-t * 30)
    return bitcrush(0.5 * y, 6, 3)


def extratone(dur, r0=20.0, r1=110.0, f_tail=55.0, seed=0):
    """Extratone: a train of hard kicks whose rate grows exponentially from r0 to r1 Hz. At a few dozen kicks per
    second they merge into a tone (pitch = kick rate)."""
    n = int(dur * SR)
    out = np.zeros(n + SR, np.float32)
    t, k = 0.0, 0
    while t < dur:
        rate = r0 * (r1 / r0) ** (t / dur)
        L = 1.0 / rate
        y = Y.hc_kick(f_tail, dur=max(0.012, min(0.2, L * 0.98)), drive=9.0, seed=k % 7)
        s = int(t * SR)
        out[s: s + len(y)] += y[: len(out) - s]
        t += L
        k += 1
    out = out[:n]
    return (out / (np.abs(out).max() + 1e-9)).astype(np.float32)


def kick_train(freq, f_tail=41.2, seed=0):
    """The same generator as extratone, but the kick rate is given sample by sample (freq in Hz, 0 = silence).
    A melody written as such a rate curve sounds exactly like extratone. The level is not normalised."""
    n = len(freq)
    out = np.zeros(n + SR, np.float32)
    i, k = 0.0, 0
    while i < n:
        r = float(freq[int(i)])
        if r <= 0:
            i += 0.001 * SR
            continue
        L = 1.0 / r
        y = Y.hc_kick(f_tail, dur=max(0.012, min(0.2, L * 0.98)), drive=9.0, seed=k % 7)
        s = int(i)
        out[s: s + len(y)] += y[: len(out) - s]
        i += L * SR
        k += 1
    return out[:n]


def kick_tone(m, dur, glide_from=None, vib=0.0, rel=0.03, seed=0):
    """A tone built from squeezed kicks: one period = the start of a kick (click + pitch drop) as long as one period
    of the note. A cleaner relative of kick_train; plays leads or bass."""
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    pitch = np.full(n, float(m))
    if glide_from is not None:
        pitch = m + (glide_from - m) * np.exp(-t / 0.03)
    if vib:
        pitch = pitch + vib * np.sin(2 * np.pi * 6.0 * t) * np.clip((t - 0.15) / 0.2, 0, 1)
    f = Y.midi_hz(pitch)
    ph = np.cumsum(f) / SR                                      # period number (integer part) + phase in the period
    tau = ph % 1.0                                              # 0..1 inside the period
    # one period = a kick: a sine falling from about 8x to 1x the note frequency, distorted
    inst = 2 * np.pi * (tau + 3.5 * (1 - np.exp(-tau * 4.0)) / 4.0 * 2)
    y = np.tanh(4.0 * np.sin(inst) * (1.0 - 0.6 * tau))
    y = Y.lp(y, 7000) + 0.35 * Y.sine(f / 2, n)
    env = Y.adsr(n, 0.004, 0.08, 0.85, rel, gate=int(dur * SR))
    return (y * env / 1.3).astype(np.float32)


def neuro_fm(m, dur, kind="M", bpm=174, rel=0.02, seed=0):
    """Neurofunk bass: FM synthesis with an inharmonic modulator, comb filter and distortion.
    kind: M metallic (falling index), R rising, Z two-octave drop (zap), S stuttering (1/32 gate), T torn (fast index
    LFO, tearout)."""
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    rg = np.random.default_rng(seed)
    pitch = np.full(n, float(m))
    if kind == "Z":
        pitch = m + 24 * np.exp(-t * 18) - 2 * t / max(dur, 1e-3)
    f = Y.midi_hz(pitch)
    x = np.clip(t / max(dur, 1e-3), 0, 1)
    ratio = {"M": 1.414, "R": 2.0, "Z": 1.5, "S": 1.414, "T": 0.707}[kind]
    idx = {"M": 7 * np.exp(-x * 3) + 1, "R": 1 + 7 * x ** 1.5, "Z": 5 + 0 * x, "S": 4 + 2 * np.sin(2 * np.pi * 3 * x),
           "T": 4 + 4 * np.sin(2 * np.pi * (bpm / 60 * 3) * t)}[kind]
    mod = np.sin(2 * np.pi * np.cumsum(f * ratio) / SR + rg.random())
    car = np.sin(2 * np.pi * np.cumsum(f) / SR + idx * mod)
    car2 = np.sin(2 * np.pi * np.cumsum(f * 1.007) / SR + idx * 0.8 * mod)
    y = car + 0.6 * car2
    d = max(8, int(SR / (Y.midi_hz(m) * 3.0)))                 # comb tuned to the note (metallic resonance)
    yc = y.copy()
    yc[d:] += 0.7 * y[:-d]
    y = np.tanh(3.0 * yc)
    y = Y.hp(Y.lp(y, 8000), 70)
    if kind == "S":
        gate = ((t * bpm / 60 * 8) % 1.0 < 0.55).astype(np.float32)
        y = y * Y.lp(gate, 300)
    sub = Y.sine(Y.midi_hz(pitch - (12 if m > 40 else 0)), n)
    out = 0.6 * y + 0.7 * sub
    return (out * Y.adsr(n, 0.003, 0.05, 1.0, rel, gate=int(dur * SR))).astype(np.float32)


def drone(m, dur, seed=0):
    """Dark drone: detuned saws through a slowly opening filter, with a sub-octave."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    rg = np.random.default_rng(seed)
    f = Y.midi_hz(m)
    y = sum(Y.saw(f * (1 + d), n, rg.random()) for d in (-0.006, 0.0, 0.0045))
    cut = 200 + 900 * (0.5 - 0.5 * np.cos(2 * np.pi * 0.07 * t))
    lo, hi = Y.lp(y, 250), Y.lp(y, 1100)
    w = (cut - 200) / 900
    y = (1 - w) * lo + w * hi + 0.6 * Y.sine(f / 2, n)
    env = np.minimum(1, t / 2.0) * np.minimum(1, np.maximum(0, dur - t) / 2.0)
    return (np.tanh(1.5 * y / 3) * env).astype(np.float32)


# ------------------------------------------------------------------ processing of existing audio
def tape_stop(y, dur):
    """Tape stop: the playback speed falls to zero within dur seconds (pitch and tempo)."""
    n = int(dur * SR)
    sp = np.linspace(1, 0, n) ** 1.3
    pos = np.cumsum(sp)
    pos = pos[pos < len(y) - 1]
    i0 = pos.astype(int)
    fr = pos - i0
    z = y[i0] * (1 - fr) + y[i0 + 1] * fr
    z *= np.linspace(1, 0.3, len(z))
    return z.astype(np.float32)


def robot(y, ring_hz=60.0, mix=0.35):
    """Robot voice: ring modulation + a light bitcrusher. Lower mix = easier to understand."""
    t = np.arange(len(y)) / SR
    r = y * np.sin(2 * np.pi * ring_hz * t)
    z = (1 - mix) * y + mix * r
    return bitcrush(z, 10, 2)


def vocoder(v, carrier_midi=(40, 47, 52, 55, 59), bands=22, dry=0.35, seed=0):
    """Channel vocoder: the band envelopes of the voice v on a chord of saws (carrier_midi). Noise in the high bands
    keeps the consonants; dry = share of the original voice."""
    n = len(v)
    rg = np.random.default_rng(seed)
    car = sum(Y.saw(Y.midi_hz(p), n, rg.random()) for p in carrier_midi) / len(carrier_midi)
    car = car + 0.25 * rg.standard_normal(n)
    edges = np.geomspace(90, 9000, bands + 1)
    out = np.zeros(n, np.float32)
    for lo, hi in zip(edges[:-1], edges[1:]):
        fc, q = np.sqrt(lo * hi), np.sqrt(lo * hi) / (hi - lo)
        vb = Y.bp(v, fc, q)
        envb = Y.lp(np.abs(vb), 40)
        cb = Y.bp(car if fc < 4000 else rg.standard_normal(n), fc, q)
        cb = cb / (np.sqrt(np.mean(cb ** 2)) + 1e-9)
        out += (envb * cb).astype(np.float32)
    out = out / (np.abs(out).max() + 1e-9)
    vv = v / (np.abs(v).max() + 1e-9)
    return ((1 - dry) * out + dry * vv).astype(np.float32)
