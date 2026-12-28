# SPDX-License-Identifier: GPL-3.0-or-later
"""Flamenco and Middle Eastern sounds: darbuka (modal synthesis), cajon, castanets, palmas (flamenco clapping), a
taiko layer, ney (reed flute), zurna (folk oboe), and a sampler for VSCO 2 CE percussion."""
import glob
import os
import re

import numpy as np

from . import engines as E
from .synth import SR, adsr, bp, hp, lp, midi_hz, noise, saw, sine
from .synth_chip import clap


def _modes(f0, ratios, amps, decays, n, glide=0.0):
    t = np.arange(n) / SR
    y = np.zeros(n, np.float32)
    bend = 1 + glide * np.exp(-t * 30)
    for r, a, d in zip(ratios, amps, decays):
        ph = 2 * np.pi * np.cumsum(f0 * r * bend) / SR
        y += (a * np.sin(ph) * np.exp(-t * d)).astype(np.float32)
    return y


def darbuka(kind="D", seed=0, f0=98.0):
    """D = doum (centre of the skin, low, long), T = tek (edge, bright, short), K = ka (quieter tek, other hand)."""
    rg = np.random.default_rng(seed)
    if kind == "D":
        n = int(0.6 * SR)
        y = _modes(f0 * rg.uniform(0.99, 1.01), (1, 1.59, 2.14, 2.30, 2.65), (1, 0.45, 0.3, 0.22, 0.15),
                   (7, 13, 18, 22, 27), n, glide=0.12)
        t = np.arange(n) / SR
        y += lp(noise(n, seed), 1800) * np.exp(-t * 90) * 0.5
        return (np.tanh(1.3 * y) / 1.3).astype(np.float32)
    n = int(0.25 * SR)
    t = np.arange(n) / SR
    f1 = (690 if kind == "T" else 620) * rg.uniform(0.98, 1.02)
    y = _modes(f1, (1, 1.48, 2.12, 2.9), (1, 0.6, 0.4, 0.25), (38, 46, 60, 75), n)
    y += lp(hp(noise(n, seed), 2200), 6500) * np.exp(-t * 300) * (0.45 if kind == "T" else 0.25)
    return (y * (1.0 if kind == "T" else 0.55)).astype(np.float32)


def cajon(kind="B", seed=0):
    """B = bass (centre of the plate), S = slap (upper edge, with snares), G = ghost (quiet slap)."""
    rg = np.random.default_rng(seed)
    if kind == "B":
        n = int(0.4 * SR)
        t = np.arange(n) / SR
        f = 68 + 70 * np.exp(-t * 35)
        y = sine(f, n) * np.exp(-t * 14) + lp(noise(n, seed), 400) * np.exp(-t * 40) * 0.4
        return (np.tanh(1.5 * y) / np.tanh(1.5)).astype(np.float32)
    n = int(0.3 * SR)
    t = np.arange(n) / SR
    y = lp(bp(noise(n, seed), 2000 * rg.uniform(0.95, 1.05), 1.0), 5000) * np.exp(-t * 32)
    y += lp(hp(noise(n, seed + 7), 3500), 7000) * np.exp(-t * 18) * 0.25          # snares
    y += sine(np.full(n, 230.0), n) * np.exp(-t * 45) * 0.5                       # plate
    return (y * (1.0 if kind == "S" else 0.35)).astype(np.float32)


def castanet(roll=False, seed=0):
    """Castanets: a click (band noise + wood resonance); roll = 4 clicks every 28 ms, getting louder."""
    def click(s, g):
        n = int(0.06 * SR)
        t = np.arange(n) / SR
        y = bp(noise(n, s), 3600, 2.0) * np.exp(-t * 420) + sine(np.full(n, 2750.0), n) * np.exp(-t * 140) * 0.35
        return (y * g).astype(np.float32)
    if not roll:
        return click(seed, 1.0)
    out = np.zeros(int(0.2 * SR), np.float32)
    for i in range(4):
        c = click(seed + i, 0.5 + 0.17 * i)
        s = int(i * 0.028 * SR)
        out[s: s + len(c)] += c
    return out


def palma(sorda=False, seed=0):
    """Palmas: 'fuertes' (bright, sharp) or 'sordas' (muffled, cupped hands)."""
    y = clap(seed=seed)
    if sorda:
        return (lp(y, 1100) * 1.6).astype(np.float32)
    # fuertes: hand body at 1-3 kHz, treble cut (plain white noise sounds like hiss, spectral centre 11 kHz)
    return (lp(lp(hp(y, 700), 4500), 7000) * 1.4 + bp(y, 1800, 1.2) * 0.8).astype(np.float32)


def taiko_layer(seed=0, f_tail=52.0):
    """Low taiko layer to put under a bass drum sample: a tone falling from 95 Hz to f_tail, long decay."""
    n = int(1.2 * SR)
    t = np.arange(n) / SR
    f = f_tail + 45 * np.exp(-t * 12)
    y = sine(f, n) * np.exp(-t * 4.5) + lp(noise(n, seed), 700) * np.exp(-t * 25) * 0.4
    return (np.tanh(1.6 * y) / np.tanh(1.6)).astype(np.float32)


def zurna(m, dur, rel=0.06, glide_from=None, seed=0):
    """Zurna / mizmar (folk oboe): a nasal sound, saw + pulse through formants at about 1.1 and 2.6 kHz, fast
    vibrato, portamento from the previous note, some breath and light saturation."""
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    pitch = np.full(n, float(m))
    if glide_from is not None:
        pitch = glide_from + (m - glide_from) * np.clip(t / 0.05, 0, 1)
    pitch = pitch + 0.2 * np.clip((t - 0.12) / 0.15, 0, 1) * np.sin(2 * np.pi * 6.3 * t)
    f = midi_hz(pitch)
    rg = np.random.default_rng(seed)
    src = saw(f, n, rg.random()) + 0.6 * (saw(f, n, 0.0) - saw(f, n, 0.3))
    y = bp(src, 1100, 1.4) + 0.8 * bp(src, 2600, 2.0) + 0.35 * lp(src, 700)
    y = np.tanh(2.2 * y / (np.percentile(np.abs(y), 99) + 1e-9))
    y = lp(y, 7000) + bp(noise(n, seed), float(midi_hz(m)) * 2, 2.0) * 0.05
    return (y * adsr(n, 0.015, 0.05, 0.92, rel, gate=int(dur * SR))).astype(np.float32)


def ney(m, dur, rel=0.12, seed=0):
    """Ney (reed flute): a lot of breath, soft attack with a pitch scoop, slow and wide vibrato."""
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    pitch = m - 0.6 * np.exp(-t * 14) + 0.22 * np.clip((t - 0.25) / 0.35, 0, 1) * np.sin(2 * np.pi * 4.8 * t)
    f = midi_hz(pitch)
    y = sine(f, n) + 0.25 * sine(2 * f, n) + 0.08 * sine(3 * f, n)
    br = bp(noise(n, seed), float(midi_hz(m)) * 1.1, 1.6) * 0.32 + hp(noise(n, seed + 1), 3000) * 0.025
    return ((y + br) * adsr(n, 0.09, 0.1, 0.9, rel, gate=int(dur * SR))).astype(np.float32)


# ---------------------------------------------------------------- VSCO 2 CE percussion
PERC_DIR = os.path.join(E.LIBS, "VSCO-2-CE", "Percussion")
# note -> file name prefix
PERC_MAP = {60: "Tumba-HitN", 61: "Tumba-Tap1", 62: "Conga-HitN", 63: "Conga-Tap1", 64: "Quinto-HitN",
            65: "Quinto-Tap1", 66: "Tamb1-Hit", 67: "Tamb1-Shake", 68: "Tamb1-Roll", 70: "LogDrumLo",
            71: "LogDrumHi", 75: "Claves1", 35: "BDrumNewhit"}


class Perc:
    """Percussion sampler: the note picks the instrument (PERC_MAP), velocity the layer (_vN), round robin rr1/rr2."""

    def __init__(self):
        self.bank = {}
        for p, pre in PERC_MAP.items():
            fs = sorted(glob.glob(os.path.join(PERC_DIR, pre + "*.wav")))
            lay = {}
            for f in fs:
                m = re.search(r"_v(\d+)", os.path.basename(f))
                lay.setdefault(int(m.group(1)) if m else 1, []).append(f)
            if lay:
                self.bank[p] = lay
        if not self.bank:
            raise RuntimeError("no samples: " + PERC_DIR)
        self.k = 0

    def hit(self, pitch, vel, shift=0.0):
        """One hit as a mono array; shift in semitones."""
        lay = self.bank[pitch]
        ks = sorted(lay)
        L = ks[min(len(ks) - 1, int(vel / 128 * len(ks)))]
        self.k += 1
        x = E.load(lay[L][self.k % len(lay[L])])
        if shift:
            x = E.read_varispeed(x, 0, int(len(x) / 2 ** (shift / 12)), 2 ** (shift / 12))
        return x
