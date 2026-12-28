# SPDX-License-Identifier: GPL-3.0-or-later
"""Renders only a part of a song, to check a change without a full render:

    python -m aicompose.preview my_song.py --section drop
    python -m aicompose.preview my_song.py --bars 8-11            first and last bar, counted from 0
    python -m aicompose.preview my_song.py --time 1:23            four bars around a time in the full song
    python -m aicompose.preview my_song.py --time 1:20-1:32

Writes out/previews/<name>_<part>.wav and .mp3 (an earlier preview of the same part is replaced) and prints the level
of every stem with warnings. Full renders, stems and MIDI files are not touched. --json prints the result as JSON.

How it works: the script runs as usual, but on a shortened time axis that contains only the wanted bars and the
sections in which levels are calibrated (Song.set_reference and Song.at). So the levels are nearly those of the full
song. Not identical: random choices (which recording of a note is used) differ, sounds that began before the part are
started again at its first beat, and reverb from before it is missing (in a loop also the tail that comes back at the start). Sounds that the script places itself with
mix.put instead of Song.put are not filtered and can leak in at the start.
"""
import argparse
import ast
import contextlib
import dataclasses
import json
import os
import re
import runpy
import sys
import time

import numpy as np
import soundfile as sf

from . import analyze
from . import song as S
from .engines import SR
from .mp3 import wav_to_mp3
from .paths import CACHE, OUT

PAD = 3.0       # seconds between two parts of the shortened time axis, so that notes can ring out
LEAD_IN = 0.5   # seconds before the first part
TAIL = 0.7      # seconds after the wanted part that are kept (faded out)


class _Stop(BaseException):
    """Leaves the song script; not an Exception, so that the script cannot catch it by accident."""


class _Again(_Stop):
    def __init__(self, sections):
        self.sections = set(sections)


class _Done(_Stop):
    def __init__(self, result):
        self.result = result


class WindowTempo:
    """A tempo map in which only the windows [(first beat, last beat)] keep their real length; everything between
    them shrinks to a short pause. Time still never runs backwards."""

    def __init__(self, tempo, windows, end_beat):
        self.full, self.windows, self.seg = tempo, windows, tempo.seg
        self.bpm_at = tempo.bpm_at
        self.points = [(0.0, 0.0)]      # (seconds in the song, seconds in the preview)
        limit = LEAD_IN
        for a, b in windows:
            ra, rb = tempo.sec(a), tempo.sec(b)
            r, t = self.points[-1]
            start = t + min(ra - r, limit)
            self.points += [(ra, start), (rb, start + rb - ra)]
            limit = PAD
        r, t = self.points[-1]
        end = tempo.sec(end_beat)
        self.points.append((end, t + min(end - r, PAD)))
        self.end = t + PAD

    def sec(self, beat):
        real = self.full.sec(beat)
        r, t = zip(*self.points)
        if real >= r[-1]:
            return t[-1] + real - r[-1]
        i = max(0, int(np.searchsorted(r, real, side="right")) - 1)
        return t[i] + (real - r[i]) * (t[i + 1] - t[i]) / (r[i + 1] - r[i])


def merge(windows):
    out = []
    for a, b in sorted(windows):
        if out and a <= out[-1][1] + 1e-9:
            out[-1] = (out[-1][0], max(b, out[-1][1]))
        else:
            out.append((a, b))
    return out


class PreviewSong(S.Song):
    """Song on a shortened time axis; takes the place of Song while the script runs."""
    request = None          # function(song) -> (first bar, bar after the last one, label)
    extra = set()           # sections that are rendered for calibration only
    quiet = False
    mp3 = True

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        b0, b1, self.label = self.request(self)
        self.wanted = (self.beat(b0), self.beat(b1))
        self.bar_range = (b0, b1 - 1)
        self.extra_used = {nm for nm, b, n in self.sections if nm in self.extra and not (b0 <= b and b + n <= b1)}
        spans = [(self.beat(b), self.beat(b + n)) for nm, b, n in self.sections if nm in self.extra_used]
        self.windows = merge([self.wanted] + spans)
        self.full_tempo = self.tempo
        self.tempo = WindowTempo(self.tempo, self.windows, self.beat(self.bars))
        self.total = self.tempo.end
        self.n = int(self.total * SR)
        self.needed = set()

    # ---------------------------------------------------------------- only what sounds in the windows
    def notes(self, track):
        t = self.tracks.get(track) if isinstance(track, str) else track
        hits_only = isinstance(t, S.Track) and t.kind == "drums"
        out = []
        for x in super().notes(track):
            for a, b in self.windows:
                s, e = max(x.t, a), min(x.t + x.dur, b)
                if x.t < b - 1e-6 and (x.t >= a - 1e-6 or (not hits_only and e - s > 1e-6)):
                    out.append(dataclasses.replace(x, t=s, dur=max(e - s, 1e-3), mods=dict(x.mods)))
        return out

    def put(self, buf, beat, y, pan=0.0, gain=1.0):
        r = self.full_tempo.sec(beat)
        for a, b in self.windows:
            ra, rb = self.full_tempo.sec(a), self.full_tempo.sec(b)
            skip = int(max(0.0, ra - r) * SR)
            if r < rb - 1e-6 and skip < len(y):
                S.X.put(buf, self.sec(max(beat, a)), y[skip: int((rb + PAD - r) * SR)], pan, gain)

    # ---------------------------------------------------------------- calibration
    def _covered(self, section):
        b, n = self.section(section)
        return any(a <= self.beat(b) + 1e-6 and self.beat(b + n) <= e + 1e-6 for a, e in self.windows)

    def set_reference(self, x, section):
        if not self._covered(section):
            raise _Again(self.needed | {section})
        super().set_reference(x, section)

    def at(self, x, level_db, section):
        if self._covered(section):
            return super().at(x, level_db, section)
        a, b = (int(self.sec(t) * SR) for t in self.wanted)
        if S.X.active_level(x[..., a:b]) < 1e-7:
            return x * 0                    # it does not play in the wanted part, so its level does not matter
        self.needed.add(section)            # render again, together with this section
        return x

    def _plays_in(self, x):
        return "it must play there (this preview renders only a part of the song, so other sections are not listed)"

    # ---------------------------------------------------------------- output
    def mixdown(self, stems, **options):
        if self.needed:
            raise _Again(self.needed)
        return super().mixdown(stems, **{**options, "fade": 0.0, "loop": False})

    def export(self, master, stems, mp3=True):
        t0, t1 = (self.sec(t) for t in self.wanted)
        a, b, e = int(t0 * SR), int(t1 * SR), min(int((t1 + TAIL) * SR), self.n)
        master = S.X.fit(master, self.n)[:, a:e].copy()
        if e > b:
            master[:, b - a:] *= np.linspace(1, 0, e - b, dtype=np.float32)
        folder = os.path.join(OUT, "previews")
        os.makedirs(folder, exist_ok=True)
        wav = os.path.join(folder, re.sub(r"[^\w.-]+", "_", f"{self.name}_{self.label}") + ".wav")
        sf.write(wav, master.T, SR, subtype="PCM_24")
        files = {"wav": wav, **({"mp3": wav_to_mp3(wav)} if mp3 and self.mp3 else {})}
        part = {k: S.X.fit(v, self.n)[:, a:b] for k, v in stems.items()}
        real = [self.full_tempo.sec(t) for t in self.wanted]
        result = analyze.measure(self.name, master[:, : b - a], part, [(self.label, 0.0, t1 - t0)],
                                 peak_from=master, offset=real[0])
        raise _Done({"song": self.name, "part": self.label, "first_bar": self.bar_range[0], "last_bar": self.bar_range[1],
                     "start_s": round(real[0], 2), "end_s": round(real[1], 2), "files": files,
                     "also_rendered_for_calibration": sorted(self.extra_used), "stem_lufs": result["sections"][0]["stems"],
                     "master_lufs": result["sections"][0]["master_lufs"], "true_peak_dbtp": result["true_peak_dbtp"],
                     "warnings": result["warnings"]})


def make_request(section=None, bars=None, at=None):
    """The wanted part as a function of the song, because bars and times are known only once the script runs."""
    def find(song):
        try:
            return search(song)
        except ValueError as e:
            raise SystemExit(str(e)) from None

    def search(song):
        if section is not None:
            b, n = song.section(section)
            return b, b + n, section
        if bars is not None:
            m = re.fullmatch(r"(\d+)(?:-(\d+))?", bars)
            if not m:
                raise ValueError(f"cannot read the bars {bars!r}; write for example 8-11")
            b0, b1 = int(m.group(1)), int(m.group(2) or m.group(1)) + 1
        else:
            t0, t1 = analyze.parse_time(at)
            starts = [song.sec(song.beat(b)) for b in range(song.bars + 1)]
            if t0 >= starts[-1]:
                raise ValueError(f"{at} is after the last bar; the song ends at {analyze.mmss(starts[-1])}")
            b0 = int(np.searchsorted(starts, t0, side="right")) - 1
            b1 = int(np.searchsorted(starts, t1, side="left")) if t1 > t0 else b0 + 3
            b0 = b0 if t1 > t0 else max(0, b0 - 1)
            b1 = min(b1, song.bars)
        if not 0 <= b0 < b1 <= song.bars:
            raise ValueError(f"the song has the bars 0-{song.bars - 1}, asked for {b0}-{b1 - 1}; sections "
                             f"(name, first bar, number of bars): {song.sections}")
        return b0, b1, f"bars_{b0}-{b1 - 1}"
    return find


def reference_sections(script):
    """Section names written directly in set_reference(...); saves a second run."""
    with open(script, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), script)
    return {c.value for node in ast.walk(tree) if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute) and node.func.attr == "set_reference"
            for arg in [*node.args, *[k.value for k in node.keywords]]
            for c in ast.walk(arg) if isinstance(c, ast.Constant) and isinstance(c.value, str)}


def run(script, request, mp3=True):
    """Runs the script until the preview is finished; returns the result as a dict."""
    script = os.path.abspath(script)
    folder = os.path.dirname(script)
    memory = os.path.join(CACHE, os.path.splitext(os.path.basename(script))[0] + "_preview.json")
    known = {}                          # the calibration sections that earlier previews of each part needed
    with contextlib.suppress(OSError, ValueError), open(memory, encoding="utf-8") as fh:
        known = json.load(fh)
    key = request.key
    extra = reference_sections(script) | set(known.get(key, []))
    original, argv, path = S.Song, sys.argv, list(sys.path)
    before = set(sys.modules)
    try:
        for _ in range(12):
            S.Song = type("Song", (PreviewSong,), {"request": staticmethod(request), "extra": frozenset(extra), "mp3": mp3})
            sys.argv, sys.path[:] = [script], [folder] + path
            for name in set(sys.modules) - before:      # helper files of the song start fresh in every run
                if (getattr(sys.modules[name], "__file__", None) or "").startswith(folder + os.sep):
                    del sys.modules[name]
            try:
                runpy.run_path(script, run_name="__main__")
            except _Again as again:
                print("levels are calibrated in", sorted(again.sections), "- starting again with these sections added",
                      file=sys.stderr)
                extra |= again.sections
                continue
            except _Done as done:
                known[key] = done.result["also_rendered_for_calibration"]
                os.makedirs(CACHE, exist_ok=True)
                with open(memory, "w", encoding="utf-8") as fh:
                    json.dump(known, fh)
                return done.result
            raise SystemExit(f"{script} ended without calling song.finish(...), so there is nothing to preview")
        raise SystemExit("the preview needed too many attempts; please use a full render")
    finally:
        S.Song, sys.argv, sys.path[:] = original, argv, path


def main():
    ap = argparse.ArgumentParser(prog="python -m aicompose.preview", description="Renders only a part of a song.")
    ap.add_argument("script", help="the Python file of the song")
    part = ap.add_mutually_exclusive_group(required=True)
    part.add_argument("--section", help="name of a section")
    part.add_argument("--bars", help="first and last bar, from 0, for example 8-11")
    part.add_argument("--time", help="time in the full song: 1:23 or 1:20-1:32")
    ap.add_argument("--json", action="store_true", help="print only JSON to the standard output")
    ap.add_argument("--no-mp3", action="store_true", help="write only the WAV file")
    a = ap.parse_args()
    if not os.path.isfile(a.script):
        raise SystemExit(f"no such file: {os.path.abspath(a.script)}")
    request = make_request(a.section, a.bars, a.time)
    request.key = f"section {a.section}" if a.section else f"bars {a.bars}" if a.bars else f"time {a.time}"
    t = time.time()
    with contextlib.redirect_stdout(sys.stderr) if a.json else contextlib.nullcontext():
        r = run(a.script, request, not a.no_mp3)
    r["seconds"] = round(time.time() - t, 1)
    if a.json:
        print(json.dumps(r, indent=1))
        return
    print("\n%s: bars %d-%d, %s-%s of the full song (made in %.0f s)" % (
        r["part"], r["first_bar"], r["last_bar"], analyze.mmss(r["start_s"]), analyze.mmss(r["end_s"]), r["seconds"]))
    if r["also_rendered_for_calibration"]:
        print("rendered too, only to set the levels:", ", ".join(r["also_rendered_for_calibration"]))
    print("loudness of the stems (LUFS; compare them with each other, not with the full render):",", ".join("%s %s" % (k, "silent" if v is None else v)
                                                    for k, v in r["stem_lufs"].items()))
    analyze.print_warnings(r["warnings"])
    for f in r["files"].values():
        print("saved", f)


if __name__ == "__main__":
    main()
