# SPDX-License-Identifier: GPL-3.0-or-later
"""The bow of the solo violin. A phrase starts softly a little before the beat and swells, its notes are joined.
Fast passages keep the firm bow of player.Player, with a clear start on every new stroke."""
import dataclasses

import numpy as np

from .engines import SR, Buffer, load, lowpass, read_varispeed
from .engines_solo import looped
from .paths import log
from .player import Player, _clean

FAST = .25              # seconds: a passage whose middle note length is shorter gets the firm bow
EASE = .55              # share of the attack that lies before the beat
LIFT = .17              # seconds before a new phrase at which the bow leaves the last note
STEADY = .85            # how much of the swelling inside each recording is evened out, 0 to 1
SAME = .03              # seconds: notes closer than this touch


def smooth(x, seconds):
    """A slow curve of x, one point per millisecond inside."""
    k = max(1, int(seconds * SR / 48))
    m = len(x) // 48 + 1
    e = np.pad(x, (0, m * 48 - len(x))).reshape(m, 48).mean(1)
    w = np.hanning(2 * k + 1)
    e = np.convolve(np.pad(e, k, mode="edge"), w / w.sum(), "valid")
    return np.interp(np.arange(len(x)), np.arange(m) * 48 + 24, e)


def touch(firm):
    """0 (very soft) to 1 -> (attack in s, dB below the written loudness at the start, seconds until it is reached)"""
    return .28 - .16 * firm, 7 - 4.5 * firm, 1.5 - firm


class BowPlayer(Player):
    """firm     None: from the notes. Slow lines are soft (quiet ones softest), fast passages firm. Or a number from 0 (very soft)
             to 1 (firm: a clear start on every new bow), or [(beat, number or None)], each valid until the next
    phrases  beats at which a new phrase starts although the notes touch: [beat] or {beat: how}. how: None, a number as in
             firm, or (attack in s, dB below the written loudness at the start, seconds until it is reached)
    joint    seconds in which one note of a soft phrase changes into the next
    The other options are those of Player; attack, attack_pre, slur, release and jitter belong to the firm bow."""

    def __init__(self, items, firm=None, phrases=None, joint=.11, **k):
        super().__init__(items, **k)
        self.firm = sorted(firm, key=lambda q: q[0]) if isinstance(firm, (list, tuple)) else [(-1e9, firm)]
        self.phrases = {round(b, 3): v for b, v in (phrases.items() if isinstance(phrases, dict) else ((b, None) for b in phrases or ()))}
        self.joint = joint
        for v in [v for _, v in self.firm] + list(self.phrases.values()):
            if not (v is None or (isinstance(v, (tuple, list)) and len(v) == 3 and v[0] > 0 and v[2] > 0) or
                    (isinstance(v, (int, float)) and 0 <= v <= 1)):
                raise ValueError(f"how firm the bow is must be None, a number from 0 to 1 or (attack, dB, seconds), not {v!r}")

    def _plan(self, notes, sec):
        """For every note: None inside a phrase, "firm" for the firm bow, or (attack, depth, swell) where a soft bow starts."""
        n = len(notes)
        t0 = [sec(q.t) for q in notes]
        t1 = [sec(q.t + q.dur) for q in notes]
        for b in self.phrases:
            if any(q.t + .002 < b < q.t + q.dur - .002 for q in notes) and not any(abs(q.t - b) < .002 for q in notes):
                log(f"warning: no violin note starts at beat {b:g}, so no phrase starts there")

        def firm_at(q):
            return next((v for b, v in reversed(self.firm) if b <= q.t + 1e-6), None)

        marked = [self.phrases.get(round(q.t, 3)) for q in notes]
        chord = [any(j != i and 0 <= j < n and abs(t0[j] - t0[i]) < 1e-3 for j in (i - 1, i + 1)) for i in range(n)]
        head, bow = [], []                                      # a new phrase; a new bow
        for i, q in enumerate(notes):
            p = notes[i - 1] if i else None
            same = i > 0 and t0[i] - t0[i - 1] < 1e-3           # another note of a chord
            head.append(not same and (i == 0 or abs(t1[i - 1] - t0[i]) >= SAME or round(q.t, 3) in self.phrases
                                      or firm_at(p) != firm_at(q)))
            bow.append(head[i] or chord[i] or chord[i - 1] or p.pitch == q.pitch or bool(q.mods.get("detache"))
                       or not q.mods.get("leg", True))
        out = [None] * n
        i = 0
        while i < n:
            j = next((k for k in range(i + 1, n) if head[k]), n)
            how = marked[i] if marked[i] is not None else firm_at(notes[i])
            if how is None:
                quick = np.median([t1[k] - t0[k] for k in range(i, j)]) < FAST
                how = 1 if quick else float(np.clip((notes[i].vel - 60) / 58, 0, .9))
            for k in range(i, j):
                if not isinstance(how, (tuple, list)) and how >= 1:
                    out[k] = "firm"
                elif k == i and isinstance(how, (tuple, list)):
                    out[k] = tuple(how)
                elif bow[k]:                                    # inside a phrase a new bow is only a light accent
                    f = how if k == i else .9 if isinstance(how, (tuple, list)) else max(.9, how)
                    attack, depth, swell = touch(f)
                    end = next((t1[m - 1] for m in range(k + 1, j) if bow[m]), t1[j - 1])
                    attack = min(attack, .4 * max(.05, t1[k] - t0[k]))
                    out[k] = attack, depth, max(attack, min(swell, .6 * (end - t0[k])))
            i = j
        return out, head, t0, t1

    def render(self, notes, tempo, total_s, gain=1.0):
        notes = sorted(notes, key=lambda q: (q.t, q.pitch))
        plan, head, t0, t1 = self._plan(notes, tempo.sec)
        firm = []
        for i, q in enumerate(notes):
            if plan[i] == "firm":
                mods = dict(q.mods)
                if head[i]:
                    mods["leg"] = False
                if i + 1 < len(notes) and plan[i + 1] != "firm" and t0[i + 1] - t1[i] < .3:
                    mods["rel"] = min(mods.get("rel", self.release), max(.06, t0[i + 1] - t1[i]))
                firm.append(dataclasses.replace(q, mods=mods))
        out = super().render(firm, tempo, total_s, gain) if firm else Buffer(total_s).x[0]
        if len(firm) == len(notes):
            return out
        buf = Buffer(total_s)
        for i, q in enumerate(notes):
            if plan[i] == "firm":
                continue
            if plan[i]:
                began, how = t0[i], plan[i]
            after = plan[i + 1] if i + 1 < len(notes) else "end"
            gap = t0[i + 1] - t1[i] if i + 1 < len(notes) else 9.0
            dur = max(.05, t1[i] - t0[i])
            into = min(self.joint, .45 * min(dur, t1[i - 1] - t0[i - 1])) if not plan[i] else 0
            if after is None:                                   # both bows sound during the joint
                rel = min(self.joint, .45 * min(dur, t1[i + 1] - t0[i + 1]))
                stop = t1[i] - rel / 2
            elif abs(gap) < SAME:                               # the bow is lifted just before the next one starts
                lift = min(LIFT, .65 * dur) * min(1, (self.attack if after == "firm" else after[0]) / .14)
                rel, stop = lift + .05, t1[i] - lift
            else:
                rel, stop = q.mods.get("rel", .3), t1[i]
                if "rel" not in q.mods and gap > 0:
                    rel = min(rel, gap + .05)
            lead = how[0] * EASE if plan[i] else into / 2
            y = self._soft(q, notes[i + 1] if after is None else None, bool(plan[i]), how, t0[i] - began, dur, lead,
                           stop - t0[i], rel, into)
            at = t0[i] + self.late - lead
            if at < 0:                                          # the first beat of the song: nothing can start before it
                y, at = y[int(-at * SR):].copy(), 0.0
                m = min(len(y), int(.03 * SR))
                y[:m] *= np.linspace(0, 1, m, dtype=np.float32)
            buf.add(at, y, 0, gain * self.gain)
        return out + buf.x[0]

    def _soft(self, nt, nxt, first, how, since, dur, lead, stop, rel, into):
        """One note. first: a bow starts here; since: seconds from the start of the phrase to this note."""
        rng, mods = self.rng, nt.mods
        attack, depth, swell = how
        k = int((stop + rel + lead) * SR)
        tt = np.arange(k) / SR - lead                           # 0 = the beat
        tune, _, path, on, level, _, end, rumble, nominal = self._pick(nt.pitch, nt.vel)
        cents = np.full(k, (nt.pitch - tune) * 100.0) + rng.uniform(-3, 3)
        v, amp = self.vib * mods.get("vib", 1.0), np.ones(k)
        if v and dur > .28:
            ramp = np.clip((tt - min(.3, .3 * dur)) / .35, 0, 1) * (.8 + .2 * np.sin(np.pi * tt + rng.random() * 6))
            ph = 2 * np.pi * np.cumsum(self.vib_rate * (1 + .05 * np.sin(1.2 * np.pi * tt + rng.random() * 6))) / SR
            cents, amp = cents + v * ramp * np.sin(ph), 1 + .05 * ramp * np.sin(ph + .8)
        if mods.get("gliss_from") is not None:
            cents = cents + (mods["gliss_from"] - nt.pitch) * 100.0 * (1 - np.clip(tt / min(.35, .5 * dur), 0, 1))
        if mods.get("swell"):
            amp = amp * np.interp(tt / dur, [0, 1], [.35, 1]) ** 1.5
        if mods.get("dim"):
            amp = amp * np.interp(tt / dur, [0, 1], [1, .3])
        rate = 2 ** (cents / 1200)
        start = on + min(int((.1 if first else .4) * SR), int(.3 * (end - on)))     # past the recorded attack
        x = _clean(path, None, nominal) if rumble else load(path, None)
        need = start + int(k * rate.max()) + 200
        y = read_varispeed(looped(x[:end], need) if need > end else x, start, k, rate)
        e = np.sqrt(smooth(y ** 2, .06)) + 1e-6
        y = y * np.clip((np.median(e) / e) ** STEADY, .5, 2)
        # loudness: one line through the phrase; a note leads to the next one instead of being a step
        a = nt.vel
        b = mods.get("v2", nxt.vel if nxt is not None else a)
        points = ([0, .45, 1], [a, mods["mid"], b]) if "mid" in mods else ([0, 1], [a, b])
        curve = np.interp(tt / dur, *points)
        rise = np.clip((since + tt + attack * EASE) / swell, 0, 1)
        low = depth * (.5 + .5 * np.cos(np.pi * rise))
        if self.bright:
            lo, hi = self.bright
            y = lowpass(y.astype(np.float32), lo * (hi / lo) ** ((max(a, b, mods.get("mid", 0)) - 40) / 70))
        w = np.clip(low / 9, 0, .8)                             # a bow that is set down gently has fewer overtones
        y = y * (1 - w) + lowpass(y.astype(np.float32), 2600) * w
        g = 10 ** ((self.target(nt.pitch) - level + self.dyn * (curve - 100) - low) / 20) * amp
        ramp = np.sin(np.linspace(0, np.pi / 2, max(1, min(k, int((attack if first else into) * SR)))))
        g[:len(ramp)] *= ramp ** 2 if first else ramp           # joints: equal power, so there is no dip
        r = min(k, int(rel * SR))
        c = np.cos(np.linspace(0, np.pi / 2, r))
        g[k - r:] *= c if nxt is not None else c ** 1.5
        return (y * g).astype(np.float32)
