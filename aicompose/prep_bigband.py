# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepares the Iowa MIS wind and bass recordings (Pitches 2012: one note per file, 44.1 kHz AIFF):

    python -m aicompose.prep_bigband

Input:   libs/iowa_bigband/{trumpet,altosax,bass_pizz}/*.aif
Output:  libs/iowa_bigband/<instrument>_wav/<midi>_<layer>_<tag>.wav   (layer 1 = no vibrato, 2 = vibrato)
Trims the silence before the attack and the tail, resamples to 48 kHz, checks the pitch.
"""
import glob
import os
import re

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from . import engines as E

ROOT = os.path.join(E.LIBS, "iowa_bigband")
NOTE = {"C": 0, "Db": 1, "D": 2, "Eb": 3, "E": 4, "F": 5, "Gb": 6, "G": 7, "Ab": 8, "A": 9, "Bb": 10, "B": 11}


def midi_of(s):
    m = re.fullmatch(r"([A-G]b?)(\d)", s)
    return NOTE[m.group(1)] + 12 * (int(m.group(2)) + 1)


def trim(x):
    mono = np.abs(x).mean(1)
    hop = 96
    m = len(mono) // hop
    env = mono[: m * hop].reshape(m, hop).max(1)
    pk = env.max() + 1e-9
    on = int(np.argmax(env > pk * 0.03))
    s = max(0, on * hop - int(0.006 * E.SR))
    above = np.where(env > pk * 0.001)[0]
    e = min(len(x), (above[-1] + 1) * hop + int(0.05 * E.SR))
    y = x[s:e].copy()
    f = min(len(y) // 4, int(0.03 * E.SR))
    y[-f:] *= np.linspace(1, 0, f)[:, None]
    return y


def main():
    if not glob.glob(os.path.join(ROOT, "*", "*.aif*")):
        raise SystemExit(f"no recordings (*.aif) in the folders of {ROOT}; python -m aicompose.doctor shows where to "
                         "get them")
    rep = []
    for inst, rx in (("trumpet", r"Trumpet\.(vib|novib)\.ff\.([A-G]b?\d)\."),
                     ("altosax", r"AltoSax\.(vib|NoVib)\.ff\.([A-G]b?\d)\."),
                     ("bass_pizz", r"Bass\.pizz\.ff\.sul([CEADG])\.([A-G]b?\d)\.")):
        out = os.path.join(ROOT, inst + "_wav")
        n = 0
        for f in sorted(glob.glob(os.path.join(ROOT, inst, "*.aif*"))):
            m = re.match(rx, os.path.basename(f))
            if not m:
                rep.append("skipped " + os.path.basename(f))
                continue
            tag, note = m.groups()
            midi = midi_of(note)
            layer = 2 if tag.lower() == "vib" else 1
            x, sr = sf.read(f, dtype="float32", always_2d=True)
            if sr != E.SR:
                g = np.gcd(E.SR, sr)
                x = resample_poly(x, E.SR // g, sr // g, axis=0).astype(np.float32)
            y = trim(x)
            f0 = E.detect_f0(y.mean(1))
            det = 69 + 12 * np.log2(max(f0, 20) / 440)
            off = det - midi
            if abs(off - 12 * round(off / 12)) > 0.6:
                rep.append(f"{inst} {note}: detected pitch {det:.2f}, name says {midi}")
            os.makedirs(out, exist_ok=True)
            sf.write(os.path.join(out, f"{midi}_{layer}_{tag}.wav"), y, E.SR, subtype="PCM_24")
            n += 1
        print(inst, n, "notes")
    print("\n".join(rep[:30]) or "all pitches match the file names (up to octaves)")


if __name__ == "__main__":
    main()
