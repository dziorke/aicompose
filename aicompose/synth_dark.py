# SPDX-License-Identifier: GPL-3.0-or-later
"""Cinematic and dark sounds: ensemble choir (5 formants), sea, hard techno kick, darksynth bass."""
import numpy as np

from .synth import SR, adsr, blend, bp, hp, lp, midi_hz, noise, saw, sine

VOWELS = {  # formants (Hz, relative amplitude, bandwidth in Hz)
    "a": [(800, 1.0, 80), (1150, 0.5, 90), (2900, 0.25, 120), (3900, 0.1, 130), (4950, 0.05, 140)],
    "o": [(450, 1.0, 70), (800, 0.35, 80), (2830, 0.12, 100), (3800, 0.08, 130), (4950, 0.04, 135)],
    "u": [(325, 1.0, 50), (700, 0.25, 60), (2530, 0.05, 170), (3500, 0.03, 180), (4950, 0.02, 200)],
    "e": [(400, 1.0, 60), (1600, 0.45, 80), (2700, 0.3, 120), (3300, 0.15, 150), (4950, 0.05, 200)],
}


def choir(m, dur, vowel="a", voices=6, rel=1.2, seed=0):
    """Choir (ensemble): several voices with random detune, vibrato and entry time, a saw filtered by the five
    formants of the vowel, plus breath."""
    rg = np.random.default_rng(seed)
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    src = np.zeros(n, np.float32)
    for v in range(voices):  # voices differ in tuning, vibrato and entry; formants run once on the sum (faster)
        det = rg.uniform(-0.12, 0.12)
        vib = (rg.uniform(0.12, 0.28) * np.clip((t - 0.3) / 0.5, 0, 1) *
               np.sin(2 * np.pi * rg.uniform(4.6, 5.8) * t + rg.random() * 6))
        drift = 0.05 * np.sin(2 * np.pi * rg.uniform(0.1, 0.3) * t + rg.random() * 6)
        y = saw(midi_hz(m + det + vib + drift), n, rg.random())
        off = int(rg.uniform(0, 0.06) * SR)
        src += np.concatenate([np.zeros(off, np.float32), y[: n - off]]) * rg.uniform(0.8, 1.1)
    src = lp(src / voices, 5000) + 0.03 * noise(n, seed + 99)
    out = np.zeros(n, np.float32)
    for F, g, bw in VOWELS[vowel]:
        out += g * bp(src, F, F / bw)
    return (hp(out, 90) * adsr(n, 0.45, 0.4, 0.9, rel, gate=int(dur * SR))).astype(np.float32)


def sea(n, seed=0):
    """Sea: low-pass noise with slow waves + hissing foam on the crests. n = length in samples."""
    x = noise(n, seed)
    t = np.arange(n) / SR
    wave = (0.5 + 0.5 * np.sin(2 * np.pi * 0.11 * t) * np.sin(2 * np.pi * 0.037 * t + 1)) ** 1.5
    low = lp(x, 700) * (0.4 + 0.6 * wave)
    foam = hp(lp(noise(n, seed + 1), 9000), 2500) * wave ** 3 * 0.25
    return ((low + foam) * 0.5).astype(np.float32)


def techno_kick(f_tail=50.0, dur=0.38, seed=0):
    """Hard techno kick: a hard click + distorted body (make the rumble in the mix from the reverb of the kick)."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f_tail + (380 - f_tail) * np.exp(-t * 45)
    env = np.exp(-t * 7.0)
    y = np.tanh(5 * sine(f, n) * env)
    y = lp(y, 5000) + lp(hp(noise(n, seed), 3000), 10000) * np.exp(-t * 700) * 0.3
    y[-int(0.01 * SR):] *= np.linspace(1, 0, int(0.01 * SR))
    return (y / (np.abs(y).max() + 1e-9)).astype(np.float32)


def dark_bass(m, dur, seed=0):
    """Darksynth bass: two saws with a quickly closing filter, strong distortion."""
    n = int((dur + 0.03) * SR)
    t = np.arange(n) / SR
    f = midi_hz(m)
    y = saw(f, n) + saw(f * 1.006, n, 0.3)
    cuts = [200, 600, 1600, 3500]
    y = blend([lp(y, c) for c in cuts], (len(cuts) - 1) * np.exp(-t * 22))
    y = np.tanh(3.5 * y) + 0.5 * sine(f, n)
    return (y * adsr(n, 0.002, 0.08, 0.6, 0.03, gate=int(dur * SR))).astype(np.float32)
