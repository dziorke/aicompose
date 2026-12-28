# SPDX-License-Identifier: GPL-3.0-or-later
"""Measures a finished render (it reads cache/<name>_stems.npz written by Song.export):

    python -m music_engine.analyze <name> [--lead <stem>]

Prints length, loudness, true peak, left/right balance, the loudness of every stem in every section and silent gaps.
--lead compares one stem with the sum of the others per section and lists the third-octave bands in which it is
louder. Saves a spectrogram with stem levels as cache/<name>_overview.png.
"""
import argparse
import json
import os

import numpy as np
import pyloudnorm as pyln
from scipy.signal import butter, sosfilt

from .engines import SR
from .mix import true_peak_env
from .paths import CACHE

_meter = pyln.Meter(SR)


def lufs(x):
    """Integrated loudness; -99 for silence or less than half a second."""
    x = np.asarray(x)
    if x.ndim == 1:
        x = np.stack([x, x])
    if x.shape[1] < SR // 2 or np.sqrt(np.mean(x ** 2)) < 1e-6:
        return -99.0
    v = _meter.integrated_loudness(x.T)
    return float(v) if np.isfinite(v) else -99.0


def true_peak(x):
    """True peak in dBTP (4x oversampling)."""
    return float(20 * np.log10(true_peak_env(x).max() + 1e-12))


def band_rms(x, lo, hi):
    sos = butter(4, [lo, hi], btype="band", fs=SR, output="sos")
    y = sosfilt(sos, x.mean(axis=0) if x.ndim == 2 else x)
    return np.sqrt(np.mean(y ** 2)) + 1e-12


def gaps(x, min_s=2.0, floor_db=-45):
    """Quiet places (start, length) in seconds longer than min_s, except the very end."""
    mono = x.mean(0)
    win = SR // 10
    r = np.sqrt(np.mean(mono[: len(mono) // win * win].reshape(-1, win) ** 2, 1))
    quiet = 20 * np.log10(r + 1e-9) < floor_db
    out, i = [], 0
    while i < len(quiet):
        if quiet[i]:
            j = i
            while j < len(quiet) and quiet[j]:
                j += 1
            if (j - i) / 10 > min_s and j < len(quiet) - 5:
                out.append((round(i / 10, 1), round((j - i) / 10, 1)))
            i = j
        else:
            i += 1
    return out


def louder_bands(lead, rest):
    """Third-octave bands (centre in Hz) in which lead has more energy than rest."""
    out = []
    for f in 1000 * 2 ** (np.arange(-12, 13) / 3):
        lo, hi = f / 2 ** (1 / 6), f * 2 ** (1 / 6)
        if band_rms(lead, lo, hi) > band_rms(rest, lo, hi):
            out.append(int(round(f)))
    return out


def load_render(name):
    """(master, {stem: audio}, [(section, start_s, end_s)])."""
    with np.load(os.path.join(CACHE, name + "_stems.npz")) as z:
        d = {k: z[k] for k in z.files}
    with open(os.path.join(CACHE, name + "_sections.json"), encoding="utf-8") as fh:
        sections = [tuple(s) for s in json.load(fh)]
    return d.pop("master"), d, sections


def report(name, lead=None):
    m, stems, sections = load_render(name)
    print("length %.1f s | %.2f LUFS | true peak %.2f dBTP" % (m.shape[1] / SR, lufs(m), true_peak(m)))
    rl = 20 * np.log10((np.sqrt(np.mean(m[0] ** 2)) + 1e-12) / (np.sqrt(np.mean(m[1] ** 2)) + 1e-12))
    print("left/right balance %+.2f dB | correlation %.2f" % (rl, np.corrcoef(m[0], m[1])[0, 1]))
    keys = list(stems)
    print("\nloudness per section (LUFS; stems before mastering)")
    print("%-24s %7s " % ("section", "MASTER") + " ".join("%9s" % k[:9] for k in keys))
    for nm, t0, t1 in sections:
        s, e = int(t0 * SR), int(t1 * SR)
        print("%-24s %7.1f " % (nm[:24], lufs(m[:, s:e])) + " ".join("%9.1f" % lufs(stems[k][:, s:e]) for k in keys))
    if lead:
        rest = sum(v for k, v in stems.items() if k != lead)
        print(f"\n{lead} against the rest")
        for nm, t0, t1 in sections:
            s, e = int(t0 * SR), int(t1 * SR)
            a, b = lufs(stems[lead][:, s:e]), lufs(rest[:, s:e])
            if a > -60:
                print("%-24s %+5.1f dB | louder at %s Hz" % (nm[:24], a - b, louder_bands(stems[lead][:, s:e], rest[:, s:e])))
    print("\ngaps longer than 2 s (start, length):", gaps(m) or "none")
    print("picture:", picture(name, m, stems, sections))


def picture(name, m, stems, sections):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(2, 1, figsize=(16, 9), sharex=True)
    ax[0].specgram(m.mean(0) + 1e-9, NFFT=4096, Fs=SR, noverlap=2048, cmap="magma", vmin=-120)
    ax[0].set_yscale("symlog", linthresh=200)
    ax[0].set_ylim(30, 20000)
    ax[0].set_title("Spectrogram of the master")
    for nm, t0, _ in sections:
        ax[0].axvline(t0, color="c", lw=0.8)
        ax[0].text(t0, 15000, nm[:14], color="c", fontsize=7)
    hop = SR // 10
    for k, v in stems.items():
        mono = v.mean(axis=0)
        n = len(mono) // hop
        r = np.sqrt(np.mean(mono[: n * hop].reshape(n, hop) ** 2, axis=1))
        ax[1].plot(np.arange(n) * hop / SR, 20 * np.log10(r + 1e-6), label=k, lw=0.8)
    ax[1].set_ylim(-70, 0)
    ax[1].legend(fontsize=7, ncol=4)
    ax[1].set_title("Stem levels (RMS, dBFS, 100 ms)")
    fig.tight_layout()
    path = os.path.join(CACHE, name + "_overview.png")
    fig.savefig(path, dpi=80)
    plt.close(fig)
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="python -m music_engine.analyze")
    ap.add_argument("name", help="name of the render (Song name)")
    ap.add_argument("--lead", help="stem to compare with the rest")
    a = ap.parse_args()
    report(a.name, a.lead)
