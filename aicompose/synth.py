# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthesizers in numpy: leads, pads, basses, growls, electronic kicks and effects.

Every function returns one mono sound (float32, 48 kHz). m = MIDI pitch, dur = length in seconds, rel = release in
seconds added after dur. Saw oscillators use polyBLEP (less aliasing).
"""
from functools import lru_cache

import numpy as np
from scipy.signal import butter, sosfilt

from .engines import SR


@lru_cache(maxsize=4096)
def _sos(order, wn, kind):
    """Cached Butterworth design (a render asks for the same filters tens of thousands of times)."""
    return butter(order, wn, kind, fs=SR, output="sos")


def midi_hz(m):
    """Frequency of a MIDI pitch."""
    return 440.0 * 2 ** ((m - 69) / 12)


def saw(freq, n, phase0=0.0):
    """polyBLEP saw; freq is a scalar or an array (n,)."""
    f = np.broadcast_to(np.asarray(freq, np.float64), (n,))
    dt = f / SR
    ph = (phase0 + np.cumsum(dt)) % 1.0
    y = 2 * ph - 1
    # polyBLEP
    t = ph
    m1 = t < dt
    x = t[m1] / dt[m1]
    y[m1] -= x + x - x * x - 1
    m2 = t > 1 - dt
    x = (t[m2] - 1) / dt[m2]
    y[m2] -= x * x + x + x + 1
    return y.astype(np.float32)


def sine(freq, n, phase0=0.0):
    """Sine wave; freq is a scalar or an array (n,)."""
    f = np.broadcast_to(np.asarray(freq, np.float64), (n,))
    return np.sin(2 * np.pi * (phase0 + np.cumsum(f / SR))).astype(np.float32)


def adsr(n, a=0.01, d=0.1, s=0.8, r=0.2, gate=None):
    """Envelope: attack, decay, sustain level and release; the release starts at gate."""
    gate = n if gate is None else min(n, gate)
    e = np.zeros(n, np.float32)
    A, D, R = int(a * SR), int(d * SR), int(r * SR)
    i = 0
    k = min(A, gate)
    e[:k] = np.linspace(0, 1, max(1, A))[:k]
    i = k
    k = min(D, gate - i)
    if k > 0:
        e[i:i + k] = np.linspace(1, s, max(1, D))[:k]
        i += k
    if gate > i:
        e[i:gate] = s
    lvl = e[gate - 1] if gate > 0 else 0
    k = min(R, n - gate)
    if k > 0:
        e[gate:gate + k] = np.linspace(lvl, 0, max(1, R))[:k]
    return e


def lp(x, fc, order=2):
    """Low-pass filter."""
    return sosfilt(_sos(order, float(min(fc, SR * 0.45)), "low"), x).astype(np.float32)


def hp(x, fc, order=2):
    """High-pass filter."""
    return sosfilt(_sos(order, float(fc), "high"), x).astype(np.float32)


def bp(x, f, q):
    """Band-pass filter around f; a higher q is narrower."""
    lo, hi = f / (1 + 0.5 / q), f * (1 + 0.5 / q)
    return sosfilt(_sos(2, (float(lo), float(min(hi, SR * 0.45))), "band"), x).astype(np.float32)


def noise(n, seed=0):
    """White noise."""
    return np.random.default_rng(seed).standard_normal(n).astype(np.float32)


def blend(versions, pos):
    """Crossfades between versions of one signal; pos (n,) is a position on their list (e.g. 1.5 = halfway between
    the second and the third). Used for moving filters."""
    out = np.zeros_like(versions[0])
    for i, v in enumerate(versions):
        out += np.clip(1 - np.abs(pos - i), 0, 1).astype(np.float32) * v
    return out


def bitcrush(x, bits=10, down=2):
    """Fewer bits and a lower sample rate (digital dirt)."""
    q = 2 ** (bits - 1)
    y = np.round(x * q) / q
    if down > 1:
        y = np.repeat(y[::down], down)[: len(x)]
    return y.astype(np.float32)


# ------------------------------------------------------------------ pads, leads, basses
def supersaw(m, dur, rel=1.2, voices=7, detune=0.18, cutoff=2600, rng=None):
    """Wide pad of detuned saws with a slow attack (0.35 s)."""
    rng = rng or np.random.default_rng(0)
    n = int((dur + rel) * SR)
    f0 = midi_hz(m)
    y = np.zeros(n, np.float32)
    for v in range(voices):
        d = (v - (voices - 1) / 2) / ((voices - 1) / 2) * detune  # in semitones
        y += saw(f0 * 2 ** (d / 12), n, rng.random())
    y /= voices
    y = lp(y, cutoff, 2)
    return y * adsr(n, 0.35, 0.6, 0.85, rel, gate=int(dur * SR))


def fm_bell(m, dur, rel=1.6, ratio=3.5, index=2.2):
    """Bell or glass sound (FM), dies away by itself."""
    n = int((dur + rel) * SR)
    f = midi_hz(m)
    t = np.arange(n) / SR
    ienv = index * np.exp(-t * 5.0)
    mod = np.sin(2 * np.pi * f * ratio * t) * ienv
    y = np.sin(2 * np.pi * f * t + mod).astype(np.float32)
    y += 0.25 * np.sin(2 * np.pi * 2 * f * t + 0.5 * mod).astype(np.float32)
    env = np.exp(-t * 1.6).astype(np.float32) * adsr(n, 0.003, 0.05, 1.0, rel, gate=int(dur * SR))
    return y * env


def soft_lead(m, dur, rel=0.4, glide_from=None, vib=0.12):
    """Soft singing lead (two saws + sine) with optional portamento and vibrato."""
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    pitch = np.full(n, float(m))
    if glide_from is not None:
        g = np.clip(t / 0.06, 0, 1)
        pitch = glide_from + (m - glide_from) * g
    pitch = pitch + vib * np.clip((t - 0.25) / 0.3, 0, 1) * np.sin(2 * np.pi * 5.5 * t)
    f = midi_hz(pitch)
    y = 0.5 * saw(f * 1.003, n) + 0.5 * saw(f * 0.997, n, 0.37) + 0.6 * sine(f, n)
    y = lp(y, 3200)
    return y * adsr(n, 0.02, 0.2, 0.75, rel, gate=int(dur * SR))


def sub_bass(m, dur, rel=0.08):
    """Round sub bass: a sine with light saturation."""
    n = int((dur + rel) * SR)
    y = sine(midi_hz(m), n) + 0.15 * sine(midi_hz(m + 12), n)
    return np.tanh(1.6 * y).astype(np.float32) * adsr(n, 0.004, 0.1, 0.9, rel, gate=int(dur * SR))


def reese(m, dur, rel=0.1, cutoff=700):
    """Reese bass: two detuned saws with a slowly moving filter."""
    n = int((dur + rel) * SR)
    f = midi_hz(m)
    y = saw(f * 2 ** (0.12 / 12), n) + saw(f * 2 ** (-0.12 / 12), n, 0.5)
    t = np.arange(n) / SR
    # filter movement: two bands with a changing share (approximates a sweep)
    a = lp(y, cutoff)
    b = lp(y, cutoff * 2.2)
    w = (0.5 + 0.5 * np.sin(2 * np.pi * 0.7 * t)).astype(np.float32)
    y = (1 - w) * a + w * b
    y = np.tanh(2.2 * y) * 0.6 + 0.8 * sine(f / 2 if m > 40 else f, n)
    return y.astype(np.float32) * adsr(n, 0.005, 0.1, 0.9, rel, gate=int(dur * SR))


FORMANTS = {"a": [(800, 1.0), (1150, 0.5), (2900, 0.25)], "o": [(450, 1.0), (800, 0.4), (2830, 0.1)],
            "u": [(325, 1.0), (700, 0.3), (2530, 0.08)], "e": [(400, 1.0), (1600, 0.5), (2700, 0.3)]}


def voice_pad(m, dur, vowel="o", rel=1.5, rng=None):
    """Ethereal 'choir': 3 detuned saws -> vowel formant filters, slow vibrato and attack."""
    rng = rng or np.random.default_rng(1)
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    y = np.zeros(n, np.float32)
    for d in (-0.08, 0.0, 0.07):
        pitch = m + d + 0.1 * np.sin(2 * np.pi * (4.8 + rng.random()) * t + rng.random() * 6)
        y += saw(midi_hz(pitch), n, rng.random())
    out = np.zeros(n, np.float32)
    for f, g in FORMANTS[vowel]:
        out += g * bp(y, f, 6)
    out += 0.05 * lp(np.asarray(rng.standard_normal(n), np.float32), 3000)  # breath
    return out * adsr(n, 0.6, 0.5, 0.9, rel, gate=int(dur * SR))


def growl(m, dur, rate, vowels=("u", "o", "a", "e"), rise=0.0, rel=0.02, seed=0):
    """Dubstep growl/wobble: saws -> formant filters switched by an LFO (rate in Hz), distortion, sub.
    rise = pitch movement in semitones over the note (the 'yoi' sound)."""
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    pitch = m + rise * np.clip(t / max(dur, 1e-3), 0, 1) ** 1.5
    f = midi_hz(pitch)
    rg = np.random.default_rng(seed)
    osc = saw(f * 1.004, n, rg.random()) + saw(f * 0.996, n, rg.random()) + 0.5 * saw(f * 2, n, rg.random())
    lfo = 0.5 - 0.5 * np.cos(2 * np.pi * rate * t)
    vers = []
    for v in vowels:
        y = np.zeros(n, np.float32)
        for F, g in FORMANTS[v]:
            y += g * bp(osc, F, 4)
        vers.append(y)
    out = blend(vers, lfo * (len(vowels) - 1))
    out = out / (np.percentile(np.abs(out), 99.5) + 1e-9)
    out = np.tanh(3.5 * out)
    out = hp(lp(out, 9000), 90)
    sub = sine(midi_hz(pitch - (12 if m > 40 else 0)), n)
    y = 0.55 * out + 0.75 * sub
    return y.astype(np.float32) * adsr(n, 0.003, 0.05, 1.0, rel, gate=int(dur * SR))


def whistle(m, dur, rel=0.08, seed=0):
    """Tin whistle: sine + weak harmonics + breath, vibrato after a moment."""
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    pitch = m + 0.16 * np.clip((t - 0.15) / 0.2, 0, 1) * np.sin(2 * np.pi * 5.6 * t)
    pitch = pitch + 0.5 * np.exp(-t * 60)  # slight overblow on the attack
    f = midi_hz(pitch)
    y = sine(f, n) + 0.12 * sine(2 * f, n) + 0.04 * sine(3 * f, n)
    br = bp(noise(n, seed), float(midi_hz(m)) * 1.5, 2.5) * 0.10 + hp(noise(n, seed + 1), 5000) * 0.01
    return ((y + br) * adsr(n, 0.02, 0.06, 0.9, rel, gate=int(dur * SR))).astype(np.float32)


def theremin(m, dur, rel=0.25, glide_from=None):
    """Ghostly lead: sine with wide vibrato and portamento."""
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    pitch = np.full(n, float(m))
    if glide_from is not None:
        pitch = glide_from + (m - glide_from) * np.clip(t / 0.09, 0, 1) ** 0.7
    pitch = pitch + 0.32 * np.clip((t - 0.1) / 0.3, 0, 1) * np.sin(2 * np.pi * 6.3 * t)
    f = midi_hz(pitch)
    y = sine(f, n) + 0.18 * sine(2 * f, n) + 0.07 * saw(f, n)
    return (lp(y, 5000) * adsr(n, 0.08, 0.1, 0.9, rel, gate=int(dur * SR))).astype(np.float32)


def saw_lead(m, dur, rel=0.12, detune=0.22, cutoff=6500, voices=7, seed=0):
    """Bright supersaw lead (hardcore/J-core) with a layer one octave below."""
    n = int((dur + rel) * SR)
    rg = np.random.default_rng(seed)
    f0 = midi_hz(m)
    y = np.zeros(n, np.float32)
    for v in range(voices):
        d = (v - (voices - 1) / 2) / ((voices - 1) / 2) * detune
        y += saw(f0 * 2 ** (d / 12), n, rg.random())
    y = y / voices + 0.35 * saw(f0 / 2, n, rg.random())
    y = lp(y, cutoff, 2)
    return y * adsr(n, 0.004, 0.12, 0.8, rel, gate=int(dur * SR))


def stab(notes, dur, cutoff=5000, seed=0):
    """Short supersaw chord (offbeat stab); notes = list of MIDI pitches."""
    y = None
    for i, m in enumerate(notes):
        s = saw_lead(m, dur, rel=0.08, detune=0.18, cutoff=cutoff, voices=5, seed=seed + i)
        y = s if y is None else y + s
    n = len(y)
    return (y / len(notes) * adsr(n, 0.002, 0.14, 0.35, 0.08, gate=int(dur * SR))).astype(np.float32)


def psy_bass(m, dur, seed=0):
    """Rolling psytrance bass: a saw with a quickly closing filter."""
    n = int((dur + 0.02) * SR)
    t = np.arange(n) / SR
    f = midi_hz(m)
    y = saw(f * 1.003, n) + saw(f * 0.997, n, 0.4)
    cuts = [180, 450, 1100, 2400]
    pos = (len(cuts) - 1) * np.exp(-t * 35)
    y = blend([lp(y, c) for c in cuts], pos)
    y = np.tanh(2.0 * y) + 0.6 * sine(f, n)
    return (y * adsr(n, 0.001, 0.05, 0.55, 0.02, gate=int(dur * SR))).astype(np.float32)


def acid(m, dur, peak=1.0, glide_from=None, seed=0):
    """Acid line (303 style): saw -> resonant filter (a band at the cutoff frequency), distortion."""
    n = int((dur + 0.03) * SR)
    t = np.arange(n) / SR
    pitch = np.full(n, float(m))
    if glide_from is not None:
        pitch = glide_from + (m - glide_from) * np.clip(t / 0.04, 0, 1)
    y = saw(midi_hz(pitch), n)
    cuts = [250, 500, 1000, 2000, 4000]
    pos = np.clip(peak * (len(cuts) - 1) * (0.25 + 0.75 * np.exp(-t * 18)), 0, len(cuts) - 1)
    low = blend([lp(y, c, 2) for c in cuts], pos)
    res = blend([bp(y, c, 8) for c in cuts], pos)
    out = np.tanh(2.5 * (low + 1.6 * res))
    return (out * adsr(n, 0.002, 0.08, 0.7, 0.03, gate=int(dur * SR))).astype(np.float32)


def riddim(m, dur, rate, seed=0):
    """Riddim: a pulse (two saws) through a filter cut by a square LFO, strong distortion, sub."""
    n = int((dur + 0.02) * SR)
    t = np.arange(n) / SR
    f = midi_hz(m)
    y = saw(f, n) - saw(f, n, 0.33) + 0.5 * saw(f * 1.01, n, 0.1)
    sq = 0.5 + 0.5 * np.tanh(6 * np.sin(2 * np.pi * rate * t))
    cuts = [150, 500, 1300, 3200]
    y = blend([lp(y, c) for c in cuts], sq * (len(cuts) - 1))
    y = np.tanh(5.0 * y / (np.percentile(np.abs(y), 99.5) + 1e-9))
    y = hp(lp(y, 8000), 100)
    sub = sine(midi_hz(m - 12 if m > 40 else m), n)
    return ((0.5 * y + 0.75 * sub) * adsr(n, 0.002, 0.04, 1.0, 0.02, gate=int(dur * SR))).astype(np.float32)


def rev_bass(m, dur, seed=0):
    """Hardstyle reverse bass: a distorted tone that swells until the end of the note, then stops."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = midi_hz(m + 0.3 * t / max(dur, 1e-3))
    y = np.tanh(6 * sine(f, n)) + 0.3 * saw(f, n)
    y = lp(y, 2500)
    env = (t / max(dur, 1e-3)) ** 1.8
    y = y * env
    y[-int(0.006 * SR):] *= np.linspace(1, 0, int(0.006 * SR))
    return y.astype(np.float32)


def screech(m, dur, bend=-5.0, seed=0):
    """Rawstyle screech: a sharp, distorted lead with 'e/i' formants and a pitch drop at the end."""
    n = int((dur + 0.03) * SR)
    t = np.arange(n) / SR
    pitch = m + bend * np.clip((t - dur * 0.6) / (dur * 0.4 + 1e-3), 0, 1) ** 2
    f = midi_hz(pitch)
    rg = np.random.default_rng(seed)
    y = saw(f * 1.01, n, rg.random()) + saw(f * 0.99, n, rg.random()) + saw(f * 2, n, rg.random()) * 0.5
    lfo = 0.5 + 0.5 * np.sin(2 * np.pi * 9 * t)
    y = (1 - lfo) * bp(y, 1800, 2) + lfo * bp(y, 3200, 2) + 0.4 * lp(y, 900)
    y = np.tanh(6 * y / (np.percentile(np.abs(y), 99) + 1e-9))
    y = lp(hp(y, 300), 9000)
    return (y * adsr(n, 0.004, 0.05, 0.9, 0.03, gate=int(dur * SR))).astype(np.float32)


# ------------------------------------------------------------------ kicks and snare
def kick_tail(m, lo=45.0, hi=72.0):
    """Frequency of the pitch m moved by octaves into [lo, hi] Hz: the tail of a kick tuned to the chord."""
    f = midi_hz(m)
    while f > hi:
        f /= 2
    while f < lo:
        f *= 2
    return f


def kick808(dur=0.5, f0=48.0, drive=2.5):
    """Long, soft 808 kick."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f0 + (160 - f0) * np.exp(-t * 28)
    y = sine(f, n) * np.exp(-t * 6.5)
    click = np.exp(-t * 400) * 0.6
    return np.tanh(drive * (y + click)).astype(np.float32)


def dnb_kick(dur=0.32, seed=0):
    """Short, hard DnB kick: fast drop from 230 to 52 Hz + click."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 52 + (230 - 52) * np.exp(-t * 38)
    y = sine(f, n) * np.exp(-t * 8.5)
    click = lp(hp(noise(n, seed), 2500), 8000) * np.exp(-t * 700) * 0.35
    y = np.tanh(2.2 * (y + click)) / np.tanh(2.2)
    y[-int(0.01 * SR):] *= np.linspace(1, 0, int(0.01 * SR))
    return y.astype(np.float32)


def hc_kick(f_tail=60.0, dur=0.25, drive=7.0, seed=0):
    """Distorted hardcore/gabber kick with a tail tuned to f_tail (Hz)."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f_tail + (520 - f_tail) * np.exp(-t * 55)
    env = np.clip(1 - t / dur, 0, 1) ** 0.6
    y = np.tanh(drive * sine(f, n) * env)
    y = lp(y, 6500, 2) + lp(hp(noise(n, seed), 3000), 9000) * np.exp(-t * 500) * 0.25
    y = y * env ** 0.3
    y[-int(0.012 * SR):] *= np.linspace(1, 0, int(0.012 * SR))
    return (y / (np.abs(y).max() + 1e-9)).astype(np.float32)


def psy_kick(dur=0.2, seed=0):
    """Short, dry psytrance kick (leaves room for the rolling bass)."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 48 + (300 - 48) * np.exp(-t * 45)
    y = sine(f, n) * np.exp(-t * 16)
    y += lp(hp(noise(n, seed), 2000), 8000) * np.exp(-t * 900) * 0.3
    y = np.tanh(2.0 * y) / np.tanh(2.0)
    y[-int(0.006 * SR):] *= np.linspace(1, 0, int(0.006 * SR))
    return y.astype(np.float32)


def raw_kick(f_tail=55.0, dur=0.3, seed=0):
    """Rawstyle kick: a hard 'tok' + a strongly distorted, gated tail with a slight pitch drop."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f_tail * (1 + 0.15 * np.exp(-t * 8)) + (600 - f_tail) * np.exp(-t * 70)
    y = sine(f, n)
    env = np.clip(1 - t / dur, 0, 1) ** 0.4
    y = np.tanh(12 * y * env)
    y = lp(y, 4500, 2)
    y = y + 0.6 * bp(y, 900, 1.2)
    y = np.tanh(2.5 * y)
    y += lp(hp(noise(n, seed), 2500), 9000) * np.exp(-t * 600) * 0.3
    y[-int(0.008 * SR):] *= np.linspace(1, 0, int(0.008 * SR))
    return (y / (np.abs(y).max() + 1e-9) * env ** 0.2).astype(np.float32)


def fc_kick(f_tail=55.0, dur=0.29, seed=0):
    """Frenchcore kick: very distorted, long tuned tail, pushed mids."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f_tail + (450 - f_tail) * np.exp(-t * 50)
    env = np.clip(1 - t / dur, 0, 1) ** 0.5
    y = np.tanh(14 * sine(f, n) * env)
    y = y + 0.8 * bp(y, 1200, 1.0)
    y = np.tanh(3 * y)
    y = lp(y, 7000)
    y += lp(hp(noise(n, seed), 3000), 10000) * np.exp(-t * 500) * 0.3
    y[-int(0.008 * SR):] *= np.linspace(1, 0, int(0.008 * SR))
    return (y / (np.abs(y).max() + 1e-9) * env ** 0.15).astype(np.float32)


def snare_layer(dur=0.3, seed=0):
    """Synthetic snare layer (noise + a 190 Hz tone) to put under a sample."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    nz = bp(noise(n, seed), 4500, 0.8) * np.exp(-t * 16)
    tone = sine(190 + 60 * np.exp(-t * 40), n) * np.exp(-t * 28)
    return (0.7 * nz + 0.6 * tone).astype(np.float32)


# ------------------------------------------------------------------ effects and atmosphere
def riser(dur, seed=0):
    """Noise with an opening filter and rising loudness (build-up before a drop)."""
    n = int(dur * SR)
    x = noise(n, seed)
    cuts = [300, 900, 2200, 4500, 8000]
    y = blend([lp(x, c) for c in cuts], np.linspace(0, len(cuts) - 1, n))
    y = hp(y, 200)
    return (y * np.linspace(0, 1, n) ** 2.5 * 0.5).astype(np.float32)


def impact(dur=2.5, seed=0):
    """Hit at the start of a drop: a low pitch drop + noise."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 35 + 120 * np.exp(-t * 12)
    y = np.tanh(2.0 * sine(f, n) * np.exp(-t * 1.6))
    y += lp(noise(n, seed), 1800) * np.exp(-t * 3.5) * 0.3
    return y.astype(np.float32)


def zap(dur=0.25, f0=3500, f1=90):
    """Psychedelic zap: a sine falling quickly."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-t * 25)
    return (sine(f, n) * np.exp(-t * 6) * 0.6).astype(np.float32)


def wind(n, seed=0):
    """Wind: band noise with slow modulation. n = length in samples."""
    x = noise(n, seed)
    t = np.arange(n) / SR
    a = bp(x, 500, 1.2)
    b = bp(x, 1400, 1.5)
    w = (0.5 + 0.5 * np.sin(2 * np.pi * 0.09 * t)).astype(np.float32)
    return ((1 - w) * a + w * b) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.05 * t + 1)).astype(np.float32) * 0.3


def vinyl(n, rng=None, crackle=0.004):
    """Vinyl noise: hiss and pops. n = length in samples."""
    rng = rng or np.random.default_rng(7)
    hiss = lp(hp(rng.standard_normal(n).astype(np.float32), 1500), 9000) * 0.02
    pops = np.zeros(n, np.float32)
    idx = rng.random(n) < crackle / SR * 2000
    pops[idx] = rng.uniform(-1, 1, idx.sum()) * rng.uniform(0.1, 0.6, idx.sum())
    pops = lp(hp(pops, 800), 6000) * 0.5
    return hiss + pops
