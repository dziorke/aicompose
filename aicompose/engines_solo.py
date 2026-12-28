# SPDX-License-Identifier: GPL-3.0-or-later
"""Solo violin (University of Iowa MIS) and classical guitar (Philharmonia)."""
import glob
import os
import random
import re

import numpy as np

from .engines import LIBS, SR, Buffer, env_fade, load, lowpass, read_varispeed
from .paths import missing

NOTE = {"C": 0, "Cs": 1, "D": 2, "Ds": 3, "E": 4, "F": 5, "Fs": 6, "G": 7, "Gs": 8, "A": 9, "As": 10, "B": 11}


def looped(x, n_need, loop_start=0.45, xfade=0.2):
    """Makes a bowed sample longer by crossfade-looping its stable part (vibrato hides the seams)."""
    if len(x) >= n_need:
        return x
    ls = min(int(loop_start * SR), len(x) // 4)
    le = max(ls + int(0.3 * SR), len(x) - int(0.5 * SR))
    le = min(le, len(x))
    body = x[ls:le]
    xf = max(64, min(int(xfade * SR), len(body) // 3))
    fade_in = np.linspace(0, 1, xf, dtype=np.float32)
    cur = x[:le].astype(np.float32)
    while len(cur) < n_need:
        tail = cur[-xf:] * (1 - fade_in) + body[:xf] * fade_in
        cur = np.concatenate([cur[:-xf], tail, body[xf:]])
    return cur[:n_need]


_ONSET = {}


def attack_onset(path, x):
    """Time (s) after which the bow speaks: the envelope reaches -6 dB of the attack peak (first 0.6 s)."""
    if path not in _ONSET:
        h = int(0.005 * SR)
        n = min(len(x), int(0.6 * SR)) // h
        e = np.sqrt(np.mean(x[: n * h].reshape(n, h) ** 2, 1))
        _ONSET[path] = float(np.argmax(e > 0.5 * e.max()) * h / SR) if n else 0.0
    return _ONSET[path]


class ViolinEngine:
    """Dynamic layers pp/mf/ff are crossfaded by velocity. Notes that touch are played legato; mods: detache,
    vib, swell, dim, gliss_from (MIDI pitch), rel. art='pizz' plays pizzicato."""
    ROOT = os.path.join(LIBS, "iowa_violin", "notes")
    DYN = ["pp", "mf", "ff"]
    DYN_VEL = {"pp": 45, "mf": 85, "ff": 120}

    def __init__(self, seed=51):
        self.rng = random.Random(seed)
        self.pool = {("arco", d): {} for d in self.DYN}
        self.pool.update({("pizz", d): {} for d in self.DYN})
        for f in glob.glob(os.path.join(self.ROOT, "*.wav")):
            m = re.match(r"(\d+)_(pp|mf|ff)_([GDAE])_(arco|pizz)\.wav", os.path.basename(f))
            if m:
                midi, dyn, st, art = int(m.group(1)), m.group(2), m.group(3), m.group(4)
                self.pool[(art, dyn)].setdefault(midi, []).append((st, f))
        if not any(self.pool.values()):
            raise missing(self.ROOT, "If the Iowa recordings are there already, cut them into notes: "
                                     "python -m aicompose.prep_violin")
        self.prev_string = None

    def pick(self, art, dyn, pitch):
        d = self.pool[(art, dyn)]
        root = min(d, key=lambda k: (abs(k - pitch), k > pitch))
        opts = d[root]
        same = [o for o in opts if o[0] == self.prev_string]
        st, f = (same or opts)[0] if same else self.rng.choice(opts)
        return root, st, f

    def render(self, notes, tempo, total_s, gain=1.0):
        buf = Buffer(total_s)
        notes = sorted(notes, key=lambda x: x.t)
        for i, nt in enumerate(notes):
            prev = notes[i - 1] if i > 0 else None
            nxt = notes[i + 1] if i + 1 < len(notes) else None
            art = "pizz" if nt.art == "pizz" else "arco"
            t0 = tempo.sec(nt.t)
            t1 = tempo.sec(nt.t + nt.dur)
            legato_in = (art == "arco" and prev is not None and prev.art != "pizz" and
                         abs(tempo.sec(prev.t + prev.dur) - t0) < 0.03 and not nt.mods.get("detache"))
            legato_out = (art == "arco" and nxt is not None and nxt.art != "pizz" and
                          abs(t1 - tempo.sec(nxt.t)) < 0.03 and not nxt.mods.get("detache"))
            rel = 0.07 if legato_out else (0.12 if art == "pizz" else nt.mods.get("rel", 0.28))
            dur = max(0.05, t1 - t0)
            n_out = int((dur + rel) * SR)
            # crossfade of the two nearest dynamic layers
            v = nt.vel
            layers = []
            for a, b in (("pp", "mf"), ("mf", "ff")):
                va, vb = self.DYN_VEL[a], self.DYN_VEL[b]
                if va <= v <= vb:
                    w = (v - va) / (vb - va)
                    layers = [(a, 1 - w), (b, w)]
            if not layers:
                layers = [("pp", 1.0)] if v < self.DYN_VEL["pp"] else [("ff", 1.0)]
            y = np.zeros(n_out, np.float32)
            st_used = None
            for dyn, w in layers:
                if w < 0.03:
                    continue
                root, st, f = self.pick(art, dyn, nt.pitch)
                st_used = st
                x = load(f)
                # compensate the bow attack (the Iowa samples speak about 90 ms after the recording starts)
                on = attack_onset(f, x)
                start = int((on + 0.10) * SR) if legato_in else int(max(0.0, on - 0.035) * SR)
                ratio0 = 2 ** ((nt.pitch - root) / 12)
                need = start + int(n_out * ratio0 * 1.15) + SR
                x = looped(x, need) if art == "arco" else x
                tt = np.arange(n_out) / SR
                cents = np.full(n_out, (nt.pitch - root) * 100.0)
                if legato_in and abs(prev.pitch - nt.pitch) >= 3:
                    gl = 0.06
                    ph = np.clip(tt / gl, 0, 1)
                    cents += (prev.pitch - nt.pitch) * 100.0 * 0.5 * (1 - ph) ** 2
                if nt.mods.get("gliss_from") is not None:
                    gl = min(0.35, 0.5 * dur)
                    ph = np.clip(tt / gl, 0, 1)
                    cents += (nt.mods["gliss_from"] - nt.pitch) * 100.0 * (1 - ph)
                if nt.mods.get("vib"):  # extra, wider vibrato for climaxes
                    ramp = np.clip((tt - 0.25) / 0.3, 0, 1)
                    cents += ramp * 18 * nt.mods["vib"] * np.sin(2 * np.pi * 6.0 * tt)
                rate = np.power(2.0, cents / 1200.0)
                seg = read_varispeed(x, start, n_out, rate if not np.allclose(rate, rate[0]) else float(rate[0]))
                y += w * seg
            self.prev_string = st_used
            # phrase envelope: crescendo / diminuendo
            env = np.ones(n_out, np.float32)
            if nt.mods.get("swell"):
                k = int(dur * SR)
                env[:k] = np.linspace(0.35, 1.0, k) ** 1.5
            if nt.mods.get("dim"):
                k = int(dur * SR)
                env[:k] = np.linspace(1.0, 0.3, k)
            y *= env
            y = env_fade(y, 0.035 if legato_in else 0.004, rel)
            buf.add(t0, y, 0, gain)
        return buf.x[0]


class ClassicalGuitarEngine:
    """Philharmonia classical guitar: E2-G#5, forte and piano layers and harmonics (44.1 kHz MP3 files).
    mods: rel (release in s, longer = let it ring), offset_s (delay for strums)."""
    ROOT = os.path.join(LIBS, "philharmonia_guitar")

    def __init__(self, seed=61, jitter_ms=5.0):
        self.rng = random.Random(seed)
        self.np_rng = np.random.default_rng(seed)
        self.jitter = jitter_ms / 1000
        self.pool = {"forte": {}, "piano": {}, "harm": {}}
        for f in glob.glob(os.path.join(self.ROOT, "*.mp3")):
            m = re.match(r"guitar_([A-G]s?)(\d)_[^_]+_([a-z]+)_([a-z]+)\.mp3", os.path.basename(f))
            if not m:
                continue
            midi = NOTE[m.group(1)] + 12 * (int(m.group(2)) + 1)
            dyn, art = m.group(3), m.group(4)
            if art == "harmonics":
                self.pool["harm"][midi] = f
            elif dyn in ("forte", "piano"):
                self.pool[dyn][midi] = f
        if not self.pool["forte"]:
            raise missing(self.ROOT)

    def _one(self, layer, pitch, n_out, detune_c):
        d = self.pool[layer]
        root = min(d, key=lambda k: abs(k - pitch))
        x = load(d[root])
        start = self.rng.randint(0, int(0.003 * SR))
        return read_varispeed(x, start, n_out, 2 ** ((pitch - root + detune_c / 100) / 12))

    def render(self, notes, tempo, total_s, gain=1.0):
        buf = Buffer(total_s)
        for nt in notes:
            t0 = tempo.sec(nt.t) + self.np_rng.normal(0, self.jitter) + nt.mods.get("offset_s", 0.0)
            dur = max(0.05, tempo.sec(nt.t + nt.dur) - tempo.sec(nt.t))
            rel = nt.mods.get("rel", 0.18)
            n_out = int((dur + rel) * SR)
            det = self.rng.uniform(-4, 4)
            if nt.art == "harm":
                y = self._one("harm", nt.pitch, n_out, det)
            else:
                w = float(np.clip((nt.vel - 45) / 70, 0, 1))
                y = (1 - w) * self._one("piano", nt.pitch, n_out, det) + w * self._one("forte", nt.pitch, n_out, det)
            fc = 1800 * 10 ** ((nt.vel - 40) / 80.0)
            y = lowpass(y, fc)
            y = env_fade(y, 0.001, rel)
            g = (nt.vel / 127) ** 1.2 * 10 ** (self.rng.uniform(-1, 1) / 20)
            buf.add(t0, y, 0, gain * g)
        return buf.x[0]
