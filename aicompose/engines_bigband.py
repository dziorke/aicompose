# SPDX-License-Identifier: GPL-3.0-or-later
"""Big band: trumpet, alto saxophone and pizzicato double bass (University of Iowa MIS), short saxophone notes
(Philharmonia)."""
import glob
import os
import random
import re

import numpy as np

from .engines import LIBS, SR, Buffer, MultiSampler, corrected, env_fade, load, read_varispeed
from .paths import missing

NOTE = {"C": 0, "Cs": 1, "D": 2, "Ds": 3, "E": 4, "F": 5, "Fs": 6, "G": 7, "Gs": 8, "A": 9, "As": 10, "B": 11}


def iowa(inst, layer=None, **options):
    """Iowa sampler. inst: trumpet (E3-Eb6), altosax (Db3-Ab5), bass_pizz (C1-D4). layer: 1 = without vibrato,
    2 = with vibrato, None = picked by velocity. options: those of player.Player. All recordings are loud; a low-pass
    filter that follows the velocity (bright) makes quiet notes of the wind instruments darker.
    Files <midi>_<layer>_<tag>.wav come from prep_bigband.py. Their names are the sounding pitch, so the octave
    detection of MultiSampler is undone here (it fails on low pizzicato)."""
    folder = os.path.join(LIBS, "iowa_bigband", inst + "_wav")
    if not glob.glob(os.path.join(folder, "*.wav")):
        raise missing(folder, "If the Iowa recordings are there already, prepare them: "
                              "python -m aicompose.prep_bigband")
    ms = MultiSampler(os.path.join("iowa_bigband", inst + "_wav"), r"^(?P<midi>\d+)_(?P<layer>\d)_",
                      note_fn=lambda m: (int(m.group("midi")), int(m.group("layer"))))
    for s in ms.samples:
        s[0] -= ms.offset
    if layer is not None:
        ms.samples = [s for s in ms.samples if s[1] == layer] or ms.samples
    if inst == "bass_pizz":
        return corrected(ms, dict(attack=.001, release=.09, sustain=False, dyn=.16, seed=7, attack_pre=0), options)
    return corrected(ms, dict(cuts=(64,), attack=.004, release=.07, mono=True, dyn=.2, slur=.02, seed=6,
                              bright=(2600, 8500) if inst == "altosax" else (2700, 9500)), options)


class PhilSax:
    """Philharmonia saxophone: notes of 0.25/0.5/1/1.5 s in several dynamics, for short, sharp phrases and stabs."""
    ROOT = os.path.join(LIBS, "philharmonia_sax")
    LENS = {"025": 0.25, "05": 0.5, "1": 1.0, "15": 1.5}
    DYN = ["pianissimo", "piano", "mezzo-piano", "mezzo-forte", "forte", "fortissimo"]

    def __init__(self, seed=71):
        self.rng = random.Random(seed)
        self.pool = {}
        for f in glob.glob(os.path.join(self.ROOT, "*.mp3")):
            m = re.match(r"saxophone_([A-G]s?)(\d)_(025|05|1|15)_([a-z-]+)_normal\.mp3", os.path.basename(f))
            if m and m.group(4) in self.DYN:  # the library also has crescendo recordings, not used here
                midi = NOTE[m.group(1)] + 12 * (int(m.group(2)) + 1)
                self.pool.setdefault((m.group(3), m.group(4)), {})[midi] = f
        if not self.pool:
            raise missing(self.ROOT)
        self.lens = {k: v for k, v in self.LENS.items() if any(k == ln for ln, _ in self.pool)}
        self._on = {}

    def onset(self, f, x):
        if f not in self._on:
            a = np.abs(x)
            pk = a.max() + 1e-9
            self._on[f] = max(0, int(np.argmax(a > pk * 0.05)) - int(0.004 * SR))
        return self._on[f]

    def render(self, notes, tempo, total_s, gain=1.0):
        buf = Buffer(total_s)
        for nt in notes:
            t0 = tempo.sec(nt.t)
            dur = max(0.05, tempo.sec(nt.t + nt.dur) - t0)
            ln = min(self.lens, key=lambda k: abs(self.lens[k] - dur) if self.lens[k] >= dur * 0.8
                     else 9 + abs(self.lens[k] - dur))
            want = self.DYN[min(5, int(nt.vel / 128 * 6))]
            dyns = sorted({d for (l_, d) in self.pool if l_ == ln},
                          key=lambda d: abs(self.DYN.index(d) - self.DYN.index(want)))
            d = self.pool[(ln, dyns[0])]
            root = min(d, key=lambda k: abs(k - nt.pitch))
            x = load(d[root])
            st = self.onset(d[root], x)
            rel = 0.06
            n_out = int((dur + rel) * SR)
            y = read_varispeed(x, st, n_out, 2 ** ((nt.pitch - root) / 12))
            y = env_fade(y, 0.002, rel)
            buf.add(t0 + self.rng.gauss(0, 0.004), y, 0, gain * (0.4 + 0.6 * nt.vel / 127))
        return buf.x[0]
