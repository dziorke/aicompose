# SPDX-License-Identifier: GPL-3.0-or-later
"""Measures a finished render (it reads the files that Song.export writes into cache/):

    python -m aicompose.analyze <name> [--lead <stem>] [--json]
    python -m aicompose.analyze <name> --at 1:23            what plays at this time (also 1:20-1:32)

Prints length, loudness, true peak, left/right balance, the loudness of every stem in every section, silent gaps and
warnings: a stem that is inaudible or far too loud where it plays, a stem that is silent although it has notes, gaps,
clipping. --lead compares one stem with the sum of the others per section and lists the third-octave bands in which it
is louder. Saves a spectrogram with stem levels as cache/<name>_overview.png. --json prints the same as JSON.

The warnings are estimates from levels and spectra. They find mistakes; whether the music is good, only ears can tell.
"""
import argparse
import glob
import json
import os
import re

import numpy as np
import pyloudnorm as pyln
from scipy.signal import butter, sosfilt

from .engines import SR
from .mix import true_peak_env
from .paths import CACHE

_meter = pyln.Meter(SR)
HOP = SR // 10                                              # frames of 100 ms for the warnings
BANDS = 1000 * 2 ** (np.arange(-13, 13) / 3)                # third-octave bands, 50 Hz to 16 kHz
# how loud a band sounds (the K weighting of the LUFS measurement, as power)
WEIGHT = (BANDS ** 2 / (BANDS ** 2 + 38.1 ** 2)) ** 2 * 10 ** (0.4 * (BANDS / 1500) ** 2 / (1 + (BANDS / 1500) ** 2))

# limits of the warnings in dB, against the sum of all other stems
QUIET, QUIET_BAND = -18.0, -10.0    # below both (overall, and in its best third-octave band): inaudible
LOUD = 12.0                         # above: far too loud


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


# ------------------------------------------------------------------ times
def mmss(t):
    """83.4 -> '1:23.4'"""
    tenths = int(round(t * 10))
    return "%d:%04.1f" % (tenths // 600, tenths % 600 / 10)


def parse_time(text):
    """'1:23' -> (83.0, 83.0), '1:20-1:32' -> (80.0, 92.0); plain seconds work too."""
    def one(s):
        m = re.fullmatch(r"(?:(\d+):)?(\d+(?:\.\d+)?)", s.strip())
        if not m:
            raise ValueError(f"cannot read the time {text!r}; write for example 1:23 or 1:20-1:32")
        return 60 * int(m.group(1) or 0) + float(m.group(2))
    parts = [one(s) for s in text.split("-")]
    if len(parts) > 2 or parts[-1] < parts[0]:
        raise ValueError(f"cannot read the time {text!r}; write for example 1:23 or 1:20-1:32")
    return parts[0], parts[-1]


# ------------------------------------------------------------------ data
def load_render(name):
    """(master, {stem: audio}, [(section, start_s, end_s)])."""
    path = os.path.join(CACHE, name + "_stems.npz")
    if not os.path.isfile(path):
        found = sorted(os.path.basename(f)[: -len("_stems.npz")] for f in glob.glob(os.path.join(CACHE, "*_stems.npz")))
        raise SystemExit(f"no render {name!r} in {CACHE}.\n" + (
            f"There are: {', '.join(found)}." if found else
            "Render the song first (python my_song.py) and run this in the same folder, or set AICOMPOSE_HOME to it."))
    with np.load(path) as z:
        d = {k: z[k] for k in z.files}
    with open(os.path.join(CACHE, name + "_sections.json"), encoding="utf-8") as fh:
        sections = [tuple(s) for s in json.load(fh)]
    return d.pop("master"), d, sections


def load_info(name):
    """{"bars": start times, "notes": {track: {section: number of notes}}}; empty for older renders."""
    try:
        with open(os.path.join(CACHE, name + "_info.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except OSError:
        return {"bars": [], "notes": {}}


def band_power(x):
    """Weighted power (frames of 100 ms, third-octave bands)."""
    x = np.atleast_2d(x)
    m = x.shape[1] // HOP
    edges = np.append(BANDS / 2 ** (1 / 6), BANDS[-1] * 2 ** (1 / 6)) * HOP / SR
    idx = np.round(edges).astype(int)
    idx[0] = 3                                              # the lowest band starts at 30 Hz
    out = np.zeros((m, len(BANDS)))
    win = np.hanning(HOP).astype(np.float32)
    for c in x:
        for s in range(0, m, 600):
            seg = c[s * HOP: min(m, s + 600) * HOP].reshape(-1, HOP) * win
            p = np.abs(np.fft.rfft(seg, axis=1)) ** 2
            out[s: s + len(seg)] += np.add.reduceat(p[:, : idx[-1]], idx[:-1], axis=1)
    return out * WEIGHT / (HOP * HOP)


# ------------------------------------------------------------------ warnings
def warnings_for(m, stems, sections, notes=None, peak_db=None, offset=0.0):
    """List of {"kind", "stem", "section", "time", "text"}. offset: start of this audio in the full song (s)."""
    out = []

    def warn(kind, text, stem=None, section=None, time=None):
        out.append({"kind": kind, "stem": stem, "section": section,
                    "time": None if time is None else mmss(time + offset), "text": text})

    if not np.isfinite(m).all():
        warn("broken", "the master contains invalid numbers; look for a division by zero or a silent signal that is scaled up")
        return out
    peak_db = true_peak(m) if peak_db is None else peak_db
    if peak_db > -0.5:
        warn("clipping", f"true peak {peak_db:.1f} dBTP, the limit is -1; export the master that finish() makes, unchanged")
    for k, v in stems.items():
        top = float(np.abs(v).max())
        if top > 1.0:
            t = float(np.argmax(np.abs(v).max(axis=0)) / SR)
            warn("clipping", f"the file of the stem {k!r} is clipped (peak {20 * np.log10(top):+.1f} dB at "
                             f"{mmss(t + offset)}); it hides behind other stems or has a wrong at() level", k, None, t)
    for t, length in gaps(m):
        warn("gap", f"silence of {length:.1f} s from {mmss(t + offset)}; is it meant?", None, None, t)

    power = {k: band_power(v) for k, v in stems.items()}
    level = {k: p.sum(axis=1) for k, p in power.items()}
    total = sum(power.values())
    loudest = max((float(v.max()) for v in level.values() if len(v)), default=0.0)
    for k, p in power.items():
        lv = level[k]
        if not len(lv) or lv.max() <= 1e-6 * loudest:                   # nothing, or only the noise of an amplifier
            if len(sections) > 1 or (notes or {}).get(k):
                warn("silent", f"the stem {k!r} is silent in the whole song", k)
            continue
        plays = lv > lv.max() * 1e-4                                    # within 40 dB of its loudest moment
        for name, t0, t1 in sections:
            a, b = int(round(t0 * 10)), min(len(lv), int(round(t1 * 10)))
            count = (notes or {}).get(k, {}).get(name, 0)
            if count and not plays[a:b].any():
                warn("silent", f"{k!r} has {count} notes in {name!r}, but the stem is silent there", k, name, t0)
                continue
            if a > 0 and plays[a - 1] and b - a > 40:
                a += 20                                                 # the end of a note from the section before
            on = np.arange(a, b)[plays[a:b]]
            if len(on) < 5:
                continue
            own, rest = p[on].sum(axis=0), (total - p)[on].sum(axis=0)
            diff = 10 * np.log10(own.sum() / (rest.sum() + 1e-30))
            main = own > own.max() * 10 ** -2.5
            best = float(np.max(10 * np.log10(own[main] / (rest[main] + 1e-30))))
            if diff < QUIET and best < QUIET_BAND:
                warn("inaudible", f"{k!r} is probably inaudible in {name!r}: {-diff:.0f} dB below the rest and covered in "
                                  "every frequency range; raise it, lower what covers it, or let it play alone", k, name, t0)
                continue
            # for "too loud" the others count while they play: a kick and an off-beat bass never sound together
            others = (total - p)[a:b].sum(axis=1)
            others = others[others > max(others.max() * 1e-4, 1e-5 * loudest)]
            above = 10 * np.log10(own.sum() / len(on) / others.mean()) if len(others) >= 5 else 0.0
            if above > LOUD:
                warn("too loud", f"{k!r} is far too loud in {name!r}: {above:.0f} dB above all other stems together; "
                                 "lower it there with song.env or check its at() level", k, name, t0)
    return out


def _round(v):
    return None if v <= -99 else round(v, 1)


def measure(name, m, stems, sections, lead=None, notes=None, peak_from=None, offset=0.0):
    """All measurements as a dict that can be written as JSON; None stands for silence."""
    peak = true_peak(m if peak_from is None else peak_from)
    rms = [np.sqrt(np.mean(c ** 2)) + 1e-12 for c in m]
    corr = float(np.corrcoef(m[0], m[1])[0, 1]) if min(rms) > 1e-9 else 0.0
    r = {"name": name, "length_s": round(m.shape[1] / SR, 1), "lufs": _round(lufs(m)), "true_peak_dbtp": round(peak, 2),
         "left_right_db": round(float(20 * np.log10(rms[0] / rms[1])), 2), "correlation": round(corr, 2), "sections": []}
    rest = sum(v for k, v in stems.items() if k != lead) if lead else None
    for nm, t0, t1 in sections:
        s, e = int(t0 * SR), int(t1 * SR)
        sec = {"name": nm, "start": mmss(t0 + offset), "start_s": round(t0 + offset, 2), "end_s": round(t1 + offset, 2),
               "master_lufs": _round(lufs(m[:, s:e])), "stems": {k: _round(lufs(v[:, s:e])) for k, v in stems.items()}}
        if lead:
            a, b = lufs(stems[lead][:, s:e]), lufs(rest[:, s:e])
            if a > -60:
                sec["lead"] = {"against_rest_db": round(a - b, 1) if b > -99 else None,
                               "louder_at_hz": louder_bands(stems[lead][:, s:e], rest[:, s:e])}
        r["sections"].append(sec)
    r["gaps"] = [{"start": mmss(t + offset), "length_s": n} for t, n in gaps(m)]
    r["warnings"] = warnings_for(m, stems, sections, notes, peak, offset)
    return r


# ------------------------------------------------------------------ output
def print_warnings(warnings):
    print("\nwarnings:" if warnings else "\nwarnings: none")
    for w in warnings:
        print(f"- {w['kind']}: {w['text']}")


def report(name, lead=None, as_json=False):
    m, stems, sections = load_render(name)
    if lead and lead not in stems:
        raise SystemExit(f"no stem {lead!r}; there are: {', '.join(stems)}")
    r = measure(name, m, stems, sections, lead, load_info(name)["notes"])
    r["picture"] = picture(name, m, stems, sections)
    if as_json:
        print(json.dumps(r, indent=1))
        return

    def show(v):
        return "silent" if v is None else "%.1f" % v
    print("length %s (%.1f s) | %s LUFS | true peak %.2f dBTP" % (mmss(r["length_s"]), r["length_s"], show(r["lufs"]),
                                                                  r["true_peak_dbtp"]))
    print("left/right balance %+.2f dB | correlation %.2f" % (r["left_right_db"], r["correlation"]))
    print("\nloudness per section (LUFS; stems before mastering)")
    print("%-24s %7s %7s " % ("section", "start", "MASTER") + " ".join("%9s" % k[:9] for k in stems))
    for s in r["sections"]:
        print("%-24s %7s %7s " % (s["name"][:24], s["start"], show(s["master_lufs"])) +
              " ".join("%9s" % show(v) for v in s["stems"].values()))
    if lead:
        print(f"\n{lead} against the rest")
        for s in r["sections"]:
            if "lead" in s:
                d = s["lead"]["against_rest_db"]
                print("%-24s %s | louder at %s Hz" % (s["name"][:24], "alone" if d is None else "%+5.1f dB" % d,
                                                      s["lead"]["louder_at_hz"]))
    print("\ngaps longer than 2 s:", ", ".join("%s (%.1f s)" % (g["start"], g["length_s"]) for g in r["gaps"]) or "none")
    print_warnings(r["warnings"])
    print("\npicture:", r["picture"])


def moment(name, at, as_json=False):
    """What plays around a time: section, bar, and the stems from loud to quiet."""
    m, stems, sections = load_render(name)
    t0, t1 = parse_time(at)
    length = m.shape[1] / SR
    if t0 >= length:
        raise SystemExit(f"{mmss(t0)} is after the end; the render is {mmss(length)} long")
    a, b = (max(0.0, t0 - 1), t0 + 2) if t1 - t0 < 0.5 else (t0, t1)
    b = min(b, length)
    bars = load_info(name)["bars"]
    cut = {k: v[:, int(a * SR): int(b * SR)] for k, v in stems.items()}
    levels = {k: 10 * np.log10(np.mean(band_power(v).sum(axis=1)) + 1e-30) if v.shape[1] >= HOP else -300.0
              for k, v in cut.items()}
    top = max(levels.values())
    order = sorted((k for k in levels if levels[k] > top - 60 and levels[k] > -120), key=lambda k: -levels[k])
    r = {"name": name, "from": mmss(a), "to": mmss(b),
         "sections": [nm for nm, s, e in sections if s < b and e > a],
         "bar": int(np.searchsorted(bars, t0 + 1e-6, side="right")) - 1 if bars and t0 < bars[-1] else None,
         "stems": [{"stem": k, "below_loudest_db": round(top - levels[k], 1)} for k in order],
         "silent": [k for k in stems if k not in order]}
    if as_json:
        print(json.dumps(r, indent=1))
        return
    print(f"{r['from']}-{r['to']} | section {', '.join(r['sections']) or 'after the last bar'} | "
          f"bar {'-' if r['bar'] is None else r['bar']} (counted from 0)")
    for s in r["stems"]:
        print("%-16s %s" % (s["stem"], "loudest" if s["below_loudest_db"] == 0 else "%.1f dB below" % s["below_loudest_db"]))
    print("silent:", ", ".join(r["silent"]) or "none")


def picture(name, m, stems, sections):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(2, 1, figsize=(16, 9), sharex=True)
    with np.errstate(divide="ignore"):                      # complete silence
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


def main():
    ap = argparse.ArgumentParser(prog="python -m aicompose.analyze", description="Measures a finished render.")
    ap.add_argument("name", help="name of the render (Song name)")
    ap.add_argument("--lead", help="stem to compare with the rest")
    ap.add_argument("--at", help="show what plays at a time: 1:23 or 1:20-1:32")
    ap.add_argument("--json", action="store_true", help="print JSON")
    a = ap.parse_args()
    if a.at:
        try:
            moment(a.name, a.at, a.json)
        except ValueError as e:
            raise SystemExit(str(e)) from None
    else:
        report(a.name, a.lead, a.json)


if __name__ == "__main__":
    main()
