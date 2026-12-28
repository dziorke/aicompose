# SPDX-License-Identifier: GPL-3.0-or-later
"""A sampler that corrects its recordings. Before the first use it measures every file of the user's own library:

    tuning   cents away from the nominal pitch         -> played at the right pitch, wrong names are left out
    start    the moment when the note speaks           -> late bows and lips start earlier, so that the note is on time
    level    loudness of the sounding part             -> neighbouring notes are equally loud, dynamics come from velocity
    gaps     holes and early ends in long notes        -> damaged solo recordings are left out, others loop before the hole
    rumble   noise below the note in quiet recordings  -> filtered out before anything else is measured

The results are kept in cache/samples_measured.json. A file that changes (size or date) is measured again."""
import json
import os
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import numpy as np
from scipy.signal import butter, sosfilt

from .engines import SR, Buffer, env_fade, load, lowpass, read_varispeed
from .engines_solo import looped
from .paths import CACHE, log

VERSION = 1             # a new number makes every file be measured again
HOP = 240               # 5 ms
WRONG_NAME = 60         # cents: further away than this, the file probably has the wrong name
HOLE_DB = -11           # a solo recording that falls this far while it should sound is not used
SHORTEST = 0.5          # seconds: a solo recording whose usable part is shorter cannot be looped well
_table = None


# ---------------------------------------------------------------------- measuring
def _hz(midi):
    return 440 * 2 ** ((midi - 69) / 12)


def _low_cut(x, midi):
    return sosfilt(butter(2, .6 * _hz(midi), "high", fs=SR, output="sos"), x).astype(np.float32)


@lru_cache(maxsize=None)
def _clean(path, channel, midi):
    return _low_cut(load(path, channel), midi)


def _cents_long(x, midi):
    """Tuning of a held note: the strongest of the first three harmonics."""
    a = x[int(.2 * SR):int(1.2 * SR)]
    if len(a) < 9000:
        a = x
    size = 1 << 19
    m = np.abs(np.fft.rfft(a * np.hanning(len(a)), size))
    fr = np.fft.rfftfreq(size, 1 / SR)
    f, best = _hz(midi), []
    for h in (1, 2, 3):
        lo, hi = np.searchsorted(fr, [f * h * 2 ** (-.9 / 12), f * h * 2 ** (.9 / 12)])
        k = lo + int(np.argmax(m[lo:hi]))
        best.append((float(m[k]), float(1200 * np.log2(fr[k] / (f * h)))))
    return max(best)[1]


def _cents_short(x, midi, start):
    """Tuning of a plucked or short note: the shift at which the first six harmonics fit together, measured right after
    the attack. Later only the room is left, and its resonances are not in tune with the note."""
    a = x[start + int(.02 * SR):start + int(.5 * SR)]
    if len(a) < 2400:
        a = x
    size = 1 << 19
    m = np.abs(np.fft.rfft(a * np.hanning(len(a)), size))
    shift = np.arange(-140, 141, 1.0)
    fit = sum(np.sqrt(np.interp(_hz(midi) * h * 2 ** (shift / 1200) * size / SR, np.arange(len(m)), m)) for h in range(1, 7))
    return float(shift[np.argmax(fit)])


def _measure(path, midi, kind):
    """[cents, start (samples), level (dB), deepest hole (dB), end of the usable part (samples), rumble (0 or 1)]"""
    x = load.__wrapped__(path)                                  # not kept in memory
    rumble = 0
    if kind != "short":
        y = _low_cut(x, midi)
        if np.sum(y ** 2) < .9 * np.sum(x ** 2):                # a tenth of the energy lies below the note
            x, rumble = y, 1
    k = len(x) // HOP
    if k < 40:
        x = np.pad(x, (0, 40 * HOP - len(x)))
        k = 40
    e = np.sqrt(np.mean(x[:k * HOP].reshape(k, HOP) ** 2, 1)) + 1e-9
    if kind == "short":
        peak = int(np.argmax(e[:200]))                          # back from the peak, so that noise before the note is skipped
        quiet = next((q for q in (np.nonzero(e[:peak] <= e[peak] * c)[0] for c in (.1, .3)) if len(q)), [-1])
        start = max(0, (int(quiet[-1]) + 1) * HOP - 96)
        level = np.sqrt(np.max(np.convolve(e ** 2, np.ones(12) / 12, "valid")))
        return [_cents_short(x, midi, start), start, float(20 * np.log10(level + 1e-9)), 0.0, len(x), 0]
    start = int(np.argmax(e > np.median(e[20:300]) * .5)) * HOP
    level = np.sqrt(np.mean(x[start:start + int(1.2 * SR)] ** 2)) + 1e-12
    k0 = start // HOP + 24
    k1 = min(start // HOP + 330, k)
    smooth = np.sqrt(np.convolve(e[k0:k1] ** 2, np.ones(10) / 10, "valid")) if k1 - k0 > 20 else np.ones(1)
    end = len(x)
    if k - k0 > 20:                                             # the first real drop ends the usable part
        run = np.sqrt(np.convolve(e[k0:] ** 2, np.ones(10) / 10, "valid"))
        full = int(np.argmax(run >= level * .7))                # a slow swell at the start is not a drop,
        if kind == "section":
            full = max(full, SR // HOP)                         # nor an unsteady first second of many players
        low = np.nonzero(run[full:] < level * .4)[0]
        end = (k0 + full + int(low[0])) * HOP if len(low) else end
    return [_cents_long(x, midi), start, float(20 * np.log10(level)), float(20 * np.log10(smooth.min() / level + 1e-9)), end, rumble]


def measured(items, kind):
    """The measurements of [(midi, layer, path)], from the cache where the file has not changed. kind: solo, section or short."""
    global _table
    store = os.path.join(CACHE, "samples_measured.json")
    if _table is None:
        try:
            with open(store, encoding="utf-8") as fh:
                data = json.load(fh)
            _table = data["files"] if data.get("version") == VERSION else {}
        except (OSError, ValueError, KeyError, AttributeError):
            _table = {}
    keys = []
    for midi, _, path in items:
        s = os.stat(path)
        keys.append(f"{path}|{s.st_size}|{s.st_mtime_ns}|{midi}|{kind}")
    new = {key: q for key, q in zip(keys, items) if key not in _table}
    if new:
        log(f"measuring {len(new)} recordings in {os.path.dirname(items[0][2])} (only the first time)")
        with ThreadPoolExecutor(4) as ex:
            _table.update(zip(new, ex.map(lambda q: _measure(q[2], q[0], kind), new.values())))
        os.makedirs(CACHE, exist_ok=True)
        part = f"{store}.{os.getpid()}"
        with open(part, "w", encoding="utf-8") as fh:
            json.dump({"version": VERSION, "files": _table}, fh)
        try:
            os.replace(part, store)
        except OSError:                                         # another render reads it right now; measured again next time
            os.remove(part)
    return [_table[key] for key in keys]


# ---------------------------------------------------------------------- playing
class Player:
    """items: [(midi, layer, path)]. Times in seconds.

    cuts        velocities at which the next layer starts
    dyn         dB per velocity step
    bright      (Hz at velocity 40, Hz at velocity 110): a low-pass filter that opens with velocity
    mono        a solo line: notes that touch are slurred (length of the change: slur), a new note ends the old one.
                Chords are played too, but not slurred
    sustain     long notes, looped if necessary; False for plucked, struck and short notes
    level       dB at velocity 100. Long notes: -24 if not given. Short notes: as in the recordings if not given
    tilt        dB per semitone away from C4
    vib         vibrato in cents, vib_rate in Hz; it starts after the attack
    late        constant delay; jitter: random timing; attack_pre: how much of the recorded attack is kept

    Note mods: v2 (velocity at the end of the note), mid (in the middle), swell, dim, vib (times the normal vibrato, 0 = none),
    leg (True or False: slurred or not), detache (the same as leg=False), gliss_from (MIDI pitch), rel (release)."""

    def __init__(self, items, cuts=(), attack=.008, release=.15, mono=False, sustain=True, stereo=False, vib=0.0, vib_rate=5.6,
                 dyn=.2, bright=None, tilt=0.0, jitter=.005, late=0.0, seed=1, slur=.05, attack_pre=.012, level=None, gain=1.0):
        self.cuts, self.attack, self.release, self.mono, self.sustain, self.stereo = cuts, attack, release, mono, sustain, stereo
        self.vib, self.vib_rate, self.dyn, self.bright, self.jitter, self.late = vib, vib_rate, dyn, bright, jitter, late
        self.slur, self.pre, self.gain = slur, attack_pre, gain
        self.rng = random.Random(seed)
        self.last = None
        self.samples = [list(q) for q in items]
        found = measured(items, "short" if not sustain else "solo" if mono else "section")
        rows = [(midi + m[0] / 100, layer, path, *m[1:], midi) for (midi, layer, path), m in zip(items, found)]
        good = [q for q, m in zip(rows, found) if abs(m[0]) < WRONG_NAME and
                (not mono or not sustain or (m[3] > HOLE_DB and m[4] - m[1] >= SHORTEST * SR))]
        if len(good) < len(rows) / 4:
            log(f"warning: most recordings in {os.path.dirname(items[0][2])} look damaged or wrongly named; all of them are used")
            good = rows
        self.good = good                # (true pitch, layer, path, start, level, hole, end, rumble, nominal pitch)
        self.layers = sorted({q[1] for q in good})
        k, b = 0.0, -24.0 if level is None else level
        if not sustain:                                         # keep the natural fall of the level towards the treble
            top = [q for q in good if q[1] == self.layers[-1]]
            pitch, loud = np.array([q[0] for q in top]), np.array([q[4] for q in top])
            k, c = np.polyfit(pitch, loud, 1) if np.ptp(pitch) > 5 else (0.0, float(np.median(loud)))
            b = c if level is None else level - k * float(np.median(pitch))
        self.target = lambda m: k * m + b + tilt * (m - 60)

    def _pick(self, pitch, vel):
        """A recording near the pitch, not the same one twice in a row if there is a choice."""
        want = min(len(self.layers) - 1, sum(vel >= c for c in self.cuts))
        for i in sorted(range(len(self.layers)), key=lambda i: abs(i - want)):      # the next layer if this one has a gap here
            pool = [q for q in self.good if q[1] == self.layers[i]]
            near = min(abs(q[0] - pitch) for q in pool)
            if near <= 3.5:
                break
        else:
            pool, near = self.good, min(abs(q[0] - pitch) for q in self.good)
        close = [q for q in pool if abs(q[0] - pitch) < near + .45]
        if len(close) > 1 and self.last in close:
            close.remove(self.last)
        self.last = self.rng.choice(close)
        return self.last

    def render(self, notes, tempo, total_s, gain=1.0):
        rng, sec = self.rng, tempo.sec
        buf = Buffer(total_s, 2 if self.stereo else 1)
        notes = sorted(notes, key=lambda q: (q.t, q.pitch))
        together = Counter(round(q.t, 4) for q in notes)

        def joined(a, b):
            """Is b slurred to a?"""
            return (self.mono and a is not None and b is not None and abs(sec(a.t + a.dur) - sec(b.t)) < .03 and a.pitch != b.pitch
                    and together[round(a.t, 4)] == together[round(b.t, 4)] == 1
                    and not b.mods.get("detache") and b.mods.get("leg", True))

        for i, nt in enumerate(notes):
            prev = notes[i - 1] if i else None
            nxt = next((q for q in notes[i + 1:] if round(q.t, 4) > round(nt.t, 4)), None)
            t0, t1 = sec(nt.t), sec(nt.t + nt.dur)
            leg, leg_out = joined(prev, nt), joined(nt, nxt)
            rel = self.slur * 1.5 if leg_out else nt.mods.get("rel", self.release)
            if self.mono and nxt is not None and not leg_out:
                rel = min(rel, max(.03, sec(nxt.t) - t1 + .04))
            y, g, at = self._voice(nt, prev, leg, t0, max(.05, t1 - t0), rel)
            for c, one in enumerate(y):
                buf.add(at, env_fade(one, self.slur if leg else self.attack, rel) * g, c, gain * self.gain)
        return buf.x if self.stereo else buf.x[0]

    def _voice(self, nt, prev, leg, t0, dur, rel):
        """One note: (list of channels, gain curve, time)."""
        rng, mods = self.rng, nt.mods
        k = int((dur + rel) * SR)
        tune, _, path, on, level, _, end, rumble, nominal = self._pick(nt.pitch, nt.vel)
        start = on + int(.13 * SR) if leg else max(0, on - int(self.pre * SR))
        tt = np.arange(k) / SR
        cents = np.full(k, (nt.pitch - tune) * 100.0) + rng.uniform(-3, 3)
        amp = np.ones(k, np.float32)
        v = self.vib * mods.get("vib", 1.0)
        if v and dur > .28:
            wait = min(.3, .3 * dur)
            ramp = np.clip((tt - wait) / .35, 0, 1) * (.8 + .2 * np.sin(2 * np.pi * .5 * tt + rng.random() * 6))
            ph = 2 * np.pi * np.cumsum(self.vib_rate * (1 + .05 * np.sin(2 * np.pi * .6 * tt + rng.random() * 6))) / SR
            cents = cents + v * ramp * np.sin(ph)
            amp = (1 + .05 * ramp * np.sin(ph + .8)).astype(np.float32)
        if mods.get("gliss_from") is not None:
            cents = cents + (mods["gliss_from"] - nt.pitch) * 100.0 * (1 - np.clip(tt / min(.35, .5 * dur), 0, 1))
        elif leg and abs(prev.pitch - nt.pitch) <= 12:          # the finger or the lips arrive from the last note
            cents = cents + np.sign(prev.pitch - nt.pitch) * 60 * np.clip(1 - tt / .045, 0, 1) ** 2
        rate = 2 ** (cents / 1200)
        a, b = nt.vel, mods.get("v2", nt.vel)
        points = ([0, .45, 1], [a, mods["mid"], b]) if "mid" in mods else ([0, 1], [a, b])
        curve = np.interp(tt / dur, *points)
        if mods.get("swell"):
            amp = amp * (np.interp(tt / dur, [0, 1], [.35, 1]) ** 1.5).astype(np.float32)
        if mods.get("dim"):
            amp = amp * np.interp(tt / dur, [0, 1], [1, .3]).astype(np.float32)
        g = (10 ** ((self.target(nt.pitch) - level + self.dyn * (curve - 100)) / 20)).astype(np.float32) * amp
        at = t0 + self.late + (0 if leg else rng.gauss(0, self.jitter))
        out = []
        for c in ((0, 1) if self.stereo else (None,)):
            x = _clean(path, c, nominal) if rumble else load(path, c)
            need = start + int(k * rate.max()) + 200
            if self.sustain and need > end:
                x = looped(x[:end], need)                       # loop the stable part, not the natural end of the note
            y = read_varispeed(x, start, k, rate)
            if self.bright:
                lo, hi = self.bright
                y = lowpass(y, lo * (hi / lo) ** ((max(a, b, mods.get("mid", 0)) - 40) / 70))
            out.append(y)
        return out, g, at
