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


class ViolinEngine:
    """Solo violin. The recordings are corrected (see player.py) and get a light vibrato. Notes that touch are joined; mods:
    detache, vib (0 = none, 1 = normal), v2 (velocity at the end), mid, swell, dim, gliss_from (MIDI pitch), rel.
    art='pizz' plays pizzicato. options for bowed notes: firm, phrases, joint (see bow.BowPlayer) and those of player.Player."""
    ROOT = os.path.join(LIBS, "iowa_violin", "notes")
    DYN = ["pp", "mf", "ff"]

    def __init__(self, seed=5, **options):
        self.seed, self.options = seed, options
        self.pool = {("arco", d): {} for d in self.DYN}
        self.pool.update({("pizz", d): {} for d in self.DYN})
        for f in sorted(glob.glob(os.path.join(self.ROOT, "*.wav"))):
            m = re.match(r"(\d+)_(pp|mf|ff)_([GDAE])_(arco|pizz)\.wav", os.path.basename(f))
            if m:
                midi, dyn, st, art = int(m.group(1)), m.group(2), m.group(3), m.group(4)
                self.pool[(art, dyn)].setdefault(midi, []).append((st, f))
        if not any(self.pool.values()):
            raise missing(self.ROOT, "If the Iowa recordings are there already, cut them into notes: "
                                     "python -m aicompose.prep_violin")
        self.players = {}

    def player(self, art):
        """The sampler for arco or pizz; made when it is needed."""
        if art not in self.players:
            from .bow import BowPlayer
            from .player import Player
            items = [(midi, self.DYN.index(d) + 1, f) for (a, d), notes in self.pool.items() if a == art
                     for midi, files in notes.items() for _, f in files]
            if not items:
                raise missing(self.ROOT, f"There are no {art} recordings of the violin.")
            if art == "pizz":
                k = dict(cuts=(60, 100), attack=.001, release=.12, sustain=False, attack_pre=0, level=-20)
            else:
                k = dict(cuts=(52, 100), attack=.03, release=.22, mono=True, vib=17, vib_rate=5.7, dyn=.24, bright=(4500, 12000),
                         jitter=.004, attack_pre=.03)
                k.update(self.options)
            self.players[art] = (Player if art == "pizz" else BowPlayer)(items, seed=self.seed, **k)
        return self.players[art]

    def render(self, notes, tempo, total_s, gain=1.0):
        out = Buffer(total_s).x[0]
        for art in ("arco", "pizz"):
            part = [x for x in notes if (x.art == "pizz") == (art == "pizz")]
            if part:
                out = out + self.player(art).render(part, tempo, total_s, gain)
        return out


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
