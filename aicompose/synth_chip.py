# SPDX-License-Identifier: GPL-3.0-or-later
"""8-bit console style sounds (12.5/25/50 % pulse waves, stepped triangle, sample-and-hold noise), FM electric
piano, future bass chords, clap and a round electronic kick."""
import numpy as np

from .synth import SR, adsr, bp, hp, lp, midi_hz, noise, saw, sine


def _steps(env, levels=15):
    """Volume envelope in 16 steps, like in 8-bit sound chips."""
    return (np.round(env * levels) / levels).astype(np.float32)


def pulse(m, dur, duty=0.25, rel=0.02, vib=0.0, decay=0.0, slide=0.0, arp=None, arp_rate=50.0):
    """Pulse wave (difference of two polyBLEP saws). decay: loudness decay (1/s), slide: pitch movement in semitones
    over the whole note, arp: list of semitones switched arp_rate times per second (a fast arpeggio that imitates
    a chord on one channel)."""
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    pitch = np.full(n, float(m))
    if arp:
        pitch = pitch + np.asarray(arp, np.float64)[(t * arp_rate).astype(int) % len(arp)]
    if slide:
        pitch = pitch + slide * np.clip(t / max(dur, 1e-3), 0, 1)
    if vib:
        pitch = pitch + vib * np.clip((t - 0.12) / 0.1, 0, 1) * np.sin(2 * np.pi * 6.0 * t)
    f = midi_hz(pitch)
    y = saw(f, n, 0.0) - saw(f, n, duty)  # the mean of this difference is zero for every duty cycle
    env = np.exp(-t * decay) if decay else np.ones(n)
    env = _steps(env) * adsr(n, 0.001, 0.01, 1.0, rel, gate=int(dur * SR))
    return (0.5 * y * env).astype(np.float32)


def triangle(m, dur, rel=0.01, slide=0.0):
    """Stepped triangle (16 levels), the bass channel; no volume control, like the original chips."""
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    pitch = m + slide * np.clip(t / max(dur, 1e-3), 0, 1)
    ph = np.cumsum(midi_hz(pitch) / SR) % 1.0
    y = np.round((2 * np.abs(2 * ph - 1) - 1) * 7.5) / 7.5
    return (y * adsr(n, 0.001, 0.01, 1.0, rel, gate=int(dur * SR))).astype(np.float32)


def chip_noise(dur, period=4, decay=30.0, seed=0):
    """Sample-and-hold noise: period = samples per value (larger -> lower, crunchier noise)."""
    n = int(dur * SR)
    v = np.random.default_rng(seed).choice([-1.0, 1.0], n // period + 1)
    y = np.repeat(v, period)[:n]
    t = np.arange(n) / SR
    return (y * _steps(np.exp(-t * decay))).astype(np.float32)


def chip_kick(seed=0):
    """8-bit kick."""
    n = int(0.16 * SR)
    t = np.arange(n) / SR
    ph = np.cumsum((48 + 190 * np.exp(-t * 45)) / SR) % 1.0
    y = np.round((2 * np.abs(2 * ph - 1) - 1) * 7.5) / 7.5 * _steps(np.exp(-t * 16))
    return (y + 0.35 * np.pad(chip_noise(0.03, 12, 120, seed), (0, n - int(0.03 * SR)))).astype(np.float32)


def chip_snare(seed=0):
    """8-bit snare."""
    return chip_noise(0.17, 6, 20, seed) * 0.8


def chip_hat(open_=False, seed=0):
    """8-bit hi-hat, closed or open."""
    return chip_noise(0.16 if open_ else 0.045, 1, 18 if open_ else 70, seed) * 0.5


def epiano(m, dur, rel=0.35, vel=1.0):
    """FM electric piano (tine type): carrier + 1:1 modulator with a falling index, a short chime on the attack.
    vel is 0-1."""
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    f = float(midi_hz(m))
    idx = (0.5 + 1.8 * vel) * np.exp(-t * 6.0) + 0.2
    y = np.sin(2 * np.pi * f * t + idx * np.sin(2 * np.pi * f * t))
    if f * 14 < 0.4 * SR:
        y += 0.22 * vel * np.sin(2 * np.pi * f * 14 * t) * np.exp(-t * 28)
    env = np.exp(-t * 1.3) * adsr(n, 0.003, 0.05, 1.0, rel, gate=int(dur * SR))
    return (y * env).astype(np.float32)


def fb_saw(m, dur, rel=0.16, seed=0):
    """Future bass chord note: a wide supersaw with a filter that opens on the attack ('wah')."""
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    rg = np.random.default_rng(seed)
    f0 = midi_hz(m)
    y = np.zeros(n, np.float32)
    for v in range(7):
        y += saw(f0 * 2 ** ((v - 3) / 3 * 0.28 / 12), n, rg.random())
    y = y / 7 + 0.25 * saw(f0 * 2, n, rg.random())
    w = (np.clip(t / 0.07, 0, 1) ** 0.7).astype(np.float32)
    y = (1 - w) * lp(y, 1500) + w * lp(y, 11000)
    return (y * adsr(n, 0.008, 0.12, 0.85, rel, gate=int(dur * SR))).astype(np.float32)


def clap(seed=0):
    """Electronic clap."""
    n = int(0.32 * SR)
    t = np.arange(n) / SR
    x = bp(noise(n, seed), 1500, 1.0) + 0.5 * hp(noise(n, seed + 1), 4000)
    env = np.zeros(n)
    for d in (0.0, 0.011, 0.022):
        env += (t >= d) * np.exp(-np.clip(t - d, 0, None) * 220)
    env += (t >= 0.03) * np.exp(-np.clip(t - 0.03, 0, None) * 20) * 0.7
    return (x * env).astype(np.float32)


def e_kick(f_tail=46.0, dur=0.34, seed=0):
    """Round kick (disco / future bass / glitch hop): drop from 180 Hz to f_tail, light click."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    y = sine(f_tail + (180 - f_tail) * np.exp(-t * 32), n) * np.exp(-t * 9.0)
    y += lp(hp(noise(n, seed), 2000), 7000) * np.exp(-t * 600) * 0.25
    y = np.tanh(1.8 * y) / np.tanh(1.8)
    y[-int(0.01 * SR):] *= np.linspace(1, 0, int(0.01 * SR))
    return y.astype(np.float32)
