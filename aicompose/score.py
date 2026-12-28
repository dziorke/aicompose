# SPDX-License-Identifier: GPL-3.0-or-later
"""Score structures: notes, tracks, the tempo map, and a short notation for riffs and melodies.

Time is written in quarter notes (beats). One 4/4 bar = 4 beats.
"""
import ast
import math
import operator
import re
from dataclasses import dataclass, field

PC = {"C": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3, "E": 4, "F": 5, "F#": 6, "GB": 6,
      "G": 7, "G#": 8, "AB": 8, "A": 9, "A#": 10, "BB": 10, "B": 11}
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def n(name):
    """'F#4' -> 66 (C4 = 60)."""
    m = re.fullmatch(r"([A-Ga-g][#bB]?)(-?\d)", name.strip())
    if not m:
        raise ValueError(f"not a note name: {name!r}; write a letter, # or b, and an octave, like F#4 or Bb3")
    return PC[m.group(1).upper()] + 12 * (int(m.group(2)) + 1)


def name(midi):
    """66 -> 'F#4'."""
    return f"{NAMES[midi % 12]}{midi // 12 - 1}"


@dataclass
class Note:
    t: float            # start (beats)
    dur: float          # length (beats)
    pitch: int
    vel: int = 100
    art: str = "sus"    # sus, pm (palm mute), ho, po, slide, harm, dead, ...
    mods: dict = field(default_factory=dict)  # bend, vib, slide_in, slide_out, pick ('d'/'u'), ...


@dataclass
class Track:
    name: str
    kind: str            # guitar, bass, drums, strings, ...
    notes: list = field(default_factory=list)
    params: dict = field(default_factory=dict)

    def add(self, *a, **k):
        """Adds one note; t and dur in beats."""
        self.notes.append(Note(*a, **k))
        return self.notes[-1]


class TempoMap:
    """Tempo that is constant per segment, or changes linearly (in BPM) within a segment."""

    def __init__(self, segments):
        # segments: list of (beat_start, bpm_start, bpm_end)
        self.seg = sorted(segments)

    def sec(self, beat):
        t = 0.0
        for i, (b0, v0, v1) in enumerate(self.seg):
            b1 = self.seg[i + 1][0] if i + 1 < len(self.seg) else float("inf")
            if beat <= b0:
                break
            span = min(beat, b1) - b0
            if v0 == v1:
                t += span * 60.0 / v0
            else:
                # BPM is linear in beats over the length (b1-b0); integral of 60/bpm(b) db
                L = b1 - b0
                k = (v1 - v0) / L
                t += 60.0 / k * math.log((v0 + k * span) / v0)
            if beat <= b1:
                break
        return t

    def bpm_at(self, beat):
        cur = (self.seg[0], self.seg[1][0] if len(self.seg) > 1 else None)
        for i, s in enumerate(self.seg):
            if s[0] <= beat:
                cur = (s, self.seg[i + 1][0] if i + 1 < len(self.seg) else None)
        (b0, v0, v1), b1 = cur
        if v0 == v1 or b1 is None:
            return v0
        return v0 + (v1 - v0) * (beat - b0) / (b1 - b0)


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def duration(text):
    """Length in beats: a number or simple arithmetic ('1.5', '1/3', '4*2')."""
    def value(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](value(node.left), value(node.right))
        raise ValueError(f"not a duration: {text!r}")
    return float(value(ast.parse(text, mode="eval").body))


# ---------------------------------------------------------------- short notation for melodies
# Tokens separated by spaces:  NOTE:LENGTH[:mod,mod...]   or  r:LENGTH (rest)
# mods: v (vibrato), V (wide vibrato), b1/b2/b3 (bend up by 1-3 semitones, starting from the lower note),
#       rb2 (bent beforehand and released), h (hammer-on), p (pull-off), s (slide from the previous note),
#       si (slide in from below), so (slide out at the end), x (dead note), ph (pinch harmonic),
#       a (accent), q (quieter), t (tremolo picking: split into 16ths), t32 (into 32nds)
def melody(text, start, track, vel=100, art="sus", transpose=0):
    """Adds the melody to the track; returns the beat where it ends."""
    t = start
    for tok in text.split():
        parts = tok.split(":")
        if not 2 <= len(parts) <= 3:
            raise ValueError(f"cannot read {tok!r} in a melody; write NOTE:LENGTH or NOTE:LENGTH:ORNAMENTS, "
                             "like E5:1 or E5:.5:v,a, and r:1 for a rest")
        p, d = parts[0], duration(parts[1])
        mods = parts[2].split(",") if len(parts) > 2 else []
        if p.lower() == "r":
            t += d
            continue
        pitch = n(p) + transpose
        md, a, v = {}, art, vel
        for m in mods:
            if m == "v":
                md["vib"] = 1.0
            elif m == "V":
                md["vib"] = 1.8
            elif re.fullmatch(r"b\d(\.5)?", m):
                md["bend"] = float(m[1:])
            elif re.fullmatch(r"rb\d", m):
                md["rbend"] = float(m[2:])
            elif m in ("h", "p", "s"):
                a = {"h": "ho", "p": "po", "s": "slide"}[m]
            elif m == "si":
                md["slide_in"] = True
            elif m == "so":
                md["slide_out"] = True
            elif m == "x":
                a = "dead"
            elif m == "ph":
                a = "harm"
            elif m == "a":
                v = min(127, vel + 15)
            elif m == "q":
                v = max(30, vel - 20)
            elif m in ("t", "t32"):
                md["trem"] = 0.25 if m == "t" else 0.125
            else:
                raise ValueError(f"unknown ornament {m!r} in {tok!r}; there are v V b1 b2 b3 rb2 h p s so t t32 a q x")
        if "trem" in md:
            step = md.pop("trem")
            k = 0
            while k * step < d - 1e-6:
                track.add(t + k * step, step * 0.95, pitch, v - (6 if k % 2 else 0), a,
                          {"pick": "d" if k % 2 == 0 else "u"})
                k += 1
        else:
            track.add(t, d, pitch, v, a, md)
        t += d
    return t


# ---------------------------------------------------------------- riff grid
# Each token = one sixteenth (or another step):
#   X  chord (open, power chord) from the chord list,  x  palm mute on the pedal note
#   o  single open note from the 'line' list,          m  palm-muted note from 'line'
#   -  extends the previous token,  .  silence (muted)
#   d  dead note (scratch)
def power(root, kind="5"):
    """The pitches of a guitar chord on a root; kinds: 5, 5l, 1, m, M, add9."""
    if kind == "5":
        return [root, root + 7, root + 12]
    if kind == "5l":            # root and fifth only (tight chug)
        return [root, root + 7]
    if kind == "1":
        return [root]
    if kind == "m":             # full minor (rare, for cleaner places)
        return [root, root + 7, root + 12, root + 15]
    if kind == "M":
        return [root, root + 7, root + 12, root + 16]
    if kind == "add9":
        return [root, root + 7, root + 14]
    raise ValueError(f"unknown chord kind {kind!r}; there are 5 5l 1 m M add9")


def grid(pattern, start, track, chords=(), pedal=None, line=(), step=0.25, vel=108, pm_vel=100,
         pm_kind="5l", chord_kind="5"):
    """Adds a riff to the track; returns the beat where it ends."""
    toks = pattern.split()
    for need, given, name_ in (("X", chords, "chords=[...]"), ("om", line, "line=[...]"),
                               ("xd", pedal is not None, "pedal=")):
        if not given and any(t in need for t in toks):
            raise ValueError(f"a riff with {' or '.join(need)} needs {name_}")
    ci, li = 0, 0
    events = []  # (t, steps, type, payload)
    for i, tok in enumerate(toks):
        if tok == "-":
            if events:
                events[-1][1] += 1
            continue
        if tok == ".":
            events.append([start + i * step, 1, "rest", None])
            continue
        if tok == "X":
            c = chords[ci % len(chords)]
            ci += 1
            events.append([start + i * step, 1, "X", c])
        elif tok == "x":
            events.append([start + i * step, 1, "x", pedal])
        elif tok in ("o", "m"):
            events.append([start + i * step, 1, tok, line[li % len(line)]])
            li += 1
        elif tok == "d":
            events.append([start + i * step, 1, "d", pedal])
        else:
            raise ValueError(f"unknown riff token {tok!r}; there are X x o m d - . separated by spaces")
    for t, steps, typ, pay in events:
        if typ == "rest":
            continue
        d = steps * step
        grid_pos = round((t - start) / step)
        pick = "d" if grid_pos % 2 == 0 else "u"
        if typ == "X":
            root, kind = (pay if isinstance(pay, tuple) else (pay, chord_kind))
            root = n(root) if isinstance(root, str) else root
            for k, p in enumerate(power(root, kind)):
                track.add(t, d, p, vel, "sus", {"pick": pick, "chord": k})
        elif typ == "x":
            root = n(pay) if isinstance(pay, str) else pay
            for k, p in enumerate(power(root, pm_kind)):
                track.add(t, d, p, pm_vel, "pm", {"pick": pick, "chord": k})
        elif typ in ("o", "m"):
            p = n(pay) if isinstance(pay, str) else pay
            track.add(t, d, p, vel if typ == "o" else pm_vel, "sus" if typ == "o" else "pm", {"pick": pick})
        elif typ == "d":
            root = n(pay) if isinstance(pay, str) else pay
            track.add(t, d, root, 90, "dead", {"pick": pick})
    return start + len(toks) * step
