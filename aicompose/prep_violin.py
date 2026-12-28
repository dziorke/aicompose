# SPDX-License-Identifier: GPL-3.0-or-later
"""Cuts the Iowa MIS violin recordings (several chromatic notes in one file) into single notes:

    python -m aicompose.prep_violin

Input:   libs/iowa_violin/*.aif
Output:  libs/iowa_violin/notes/<midi>_<dynamics>_<string>_<articulation>.wav   (48 kHz)
Every note is checked with pitch detection.
"""
import glob
import os
import re

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from . import engines as E

SRC = os.path.join(E.LIBS, "iowa_violin")
OUT = os.path.join(SRC, "notes")
NOTE = {"C": 0, "Db": 1, "D": 2, "Eb": 3, "E": 4, "F": 5, "Gb": 6, "G": 7, "Ab": 8, "A": 9, "Bb": 10, "B": 11}


def midi_of(s):
    m = re.fullmatch(r"([A-G]b?)(\d)", s)
    return NOTE[m.group(1)] + 12 * (int(m.group(2)) + 1)


def acf_f0(y, sr):
    """Pitch from the autocorrelation, or None if unclear."""
    y = y - y.mean()
    w = y * np.hanning(len(y))
    ac = np.fft.irfft(np.abs(np.fft.rfft(w, 2 * len(w))) ** 2)[:len(w)]
    lo, hi = int(sr / 2700), int(sr / 170)
    if ac[0] <= 0:
        return None
    seg = ac[lo:hi] / ac[0]
    i = int(np.argmax(seg))
    # prefer the first clear peak (avoids octave errors downwards)
    pk = seg[i]
    cand = [j for j in range(1, len(seg) - 1) if seg[j] > 0.85 * pk and seg[j] >= seg[j - 1] and seg[j] >= seg[j + 1]]
    j = cand[0] if cand else i
    if seg[j] < 0.3:
        return None
    a, b, c = ac[lo + j - 1], ac[lo + j], ac[lo + j + 1]
    return sr / (lo + j + 0.5 * (a - c) / (a - 2 * b + c + 1e-12))


def active_segments(x, hop):
    """Active parts as (start, end) in hops; gaps under 0.15 s are joined, parts under 0.15 s dropped."""
    n = len(x) // hop
    env = 20 * np.log10(np.sqrt(np.mean(x[:n * hop].reshape(n, hop) ** 2, 1)) + 1e-9)
    act = env > env.max() - 45
    segs, i = [], 0
    while i < n:
        if act[i]:
            j = i
            while j < n and (act[j] or (j + 15 < n and act[j:j + 15].any())):
                j += 1
            if j - i > 15:
                segs.append((i, j))
            i = j
        else:
            i += 1
    return segs


def main():
    ok = bad = 0
    rep = []
    hop = 480
    files = sorted(glob.glob(os.path.join(SRC, "*.aif*")))
    if not files:
        raise SystemExit(f"no recordings (*.aif) in {SRC}; python -m aicompose.doctor shows where to get them")
    for f in files:
        b = os.path.basename(f)
        m = re.match(r"Violin\.(arco|pizz)\.(pp|mf|ff)\.sul([GDAE])\.([A-G]b?\d)([A-G]b?\d)?\.", b)
        if not m:
            rep.append("skipped " + b)
            continue
        art, dyn, st, n0, n1 = m.groups()
        lo = midi_of(n0)
        hi = midi_of(n1) if n1 else lo
        x, sr = sf.read(f, dtype="float32", always_2d=True)
        x = x.mean(1)
        g = np.gcd(E.SR, sr)
        x = resample_poly(x, E.SR // g, sr // g).astype(np.float32)
        sr = E.SR
        best = {}
        for s0, e0 in active_segments(x, hop):
            y = x[max(0, s0 * hop - 960): min(len(x), e0 * hop + 4800)]
            core = y[int(0.15 * sr): int(0.15 * sr) + int(0.6 * sr)]
            if len(core) < int(0.3 * sr):
                continue
            f0 = acf_f0(core, sr)
            if not f0:
                continue
            det = 69 + 12 * np.log2(f0 / 440)
            cands = [c for c in (det + 12 * k for k in (-2, -1, 0, 1, 2)) if lo - 0.5 <= c <= hi + 0.5]
            if not cands:
                rep.append(f"{b}: pitch {det:.2f} outside the range {lo}-{hi}")
                continue
            c = cands[0]
            midi = int(round(c))
            if abs(c - midi) > 0.4:
                rep.append(f"{b}: uncertain pitch {c:.2f}")
                continue
            if midi not in best or len(y) > len(best[midi]):
                best[midi] = y
        os.makedirs(OUT, exist_ok=True)
        for midi, y in best.items():
            y = y / (np.abs(y).max() + 1e-9) * {"pp": 0.25, "mf": 0.55, "ff": 0.95}[dyn]
            sf.write(os.path.join(OUT, f"{midi}_{dyn}_{st}_{art}.wav"), y, sr, subtype="PCM_24")
            ok += 1
        if len(best) < hi - lo + 1:
            bad += 1
    print("notes written:", ok, " files with missing notes:", bad)
    print("\n".join(rep[:40]))


if __name__ == "__main__":
    main()
