# SPDX-License-Identifier: GPL-3.0-or-later
"""Samplers written in numpy: METAL-GTX guitar, Standard Bass V2, MuldjordKit drums (15 microphones) and the
VSCO 2 CE orchestra. They render dry signals (DI / microphones) at 48 kHz."""
import glob
import os
import random
import re
from functools import lru_cache

import numpy as np
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfilt

from .paths import LIBS, log, missing

SR = 48000
PC = {"c": 0, "c#": 1, "d": 2, "d#": 3, "e": 4, "f": 5, "f#": 6, "g": 7, "g#": 8, "a": 9, "a#": 10, "b": 11}


def note_from_name(s, c4=60):
    m = re.fullmatch(r"([a-gA-G]#?)(-?\d)", s)
    return PC[m.group(1).lower()] + 12 * (int(m.group(2)) + 1) + (c4 - 60)


@lru_cache(maxsize=None)
def load(path, channel=None):
    """Reads a file, picks a channel (or the mean of all), resamples to 48 kHz. Cached in memory (float32).
    The returned array is shared: copy it before changing it in place."""
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    if channel is None:
        x = x.mean(axis=1)
    else:
        x = x[:, min(channel, x.shape[1] - 1)]
    if sr != SR:
        g = np.gcd(SR, sr)
        x = resample_poly(x, SR // g, sr // g).astype(np.float32)
    return x


def read_varispeed(x, start, n_out, rate):
    """Reads a sample at a variable speed (rate: a scalar or an array of length n_out), Hermite interpolation."""
    if np.isscalar(rate):
        pos = start + rate * np.arange(n_out, dtype=np.float64)
    else:
        pos = start + np.concatenate([[0.0], np.cumsum(rate[:-1], dtype=np.float64)])
    valid = pos < len(x) - 3
    pos = pos[valid]
    i = pos.astype(np.int64)
    f = (pos - i).astype(np.float32)
    xm1 = x[np.maximum(i - 1, 0)]
    x0, x1, x2 = x[i], x[i + 1], x[i + 2]
    c1 = 0.5 * (x1 - xm1)
    c2 = xm1 - 2.5 * x0 + 2 * x1 - 0.5 * x2
    c3 = 0.5 * (x2 - xm1) + 1.5 * (x0 - x1)
    y = ((c3 * f + c2) * f + c1) * f + x0
    out = np.zeros(n_out, np.float32)
    out[:len(y)] = y
    return out


def env_fade(y, fade_in=0.0, fade_out=0.0):
    n = len(y)
    if fade_in > 0:
        k = min(n, int(fade_in * SR))
        if k > 0:
            y[:k] *= np.linspace(0, 1, k, dtype=np.float32)
    if fade_out > 0:
        k = min(n, int(fade_out * SR))
        if k > 0:
            y[n - k:] *= np.linspace(1, 0, k, dtype=np.float32) ** 2
    return y


def lowpass(y, fc, order=2):
    if fc >= SR * 0.45:
        return y
    sos = butter(order, fc, btype="low", fs=SR, output="sos")
    return sosfilt(sos, y).astype(np.float32)


class Buffer:
    def __init__(self, seconds, channels=1):
        self.x = np.zeros((channels, int(seconds * SR) + SR), np.float32)

    def add(self, start_s, y, ch=0, gain=1.0):
        s = int(round(start_s * SR))
        if s < 0:
            y, s = y[-s:], 0
        e = min(self.x.shape[1], s + len(y))
        if e > s:
            self.x[ch, s:e] += gain * y[:e - s]


# ======================================================================= GUITAR
class GuitarEngine:
    """METAL-GTX: Sus_Down/Up, Mute_Down/Up (3 round robins each), Sus_EX (long), Mute_Fret, release noises.
    channel: 0/1 - each stereo channel is a separate recording (a double), so two rhythm guitars use different
    channels, different round robins and their own humanisation.
    Range F#1-E6. Notes whose start lies inside a ringing note cut it off (one hand, one pick)."""

    ROOT = os.path.join(LIBS, "UI_METAL-GTX", "Samples")

    def __init__(self, channel=0, seed=1, jitter_ms=4.0, vel_jitter=5, strum_ms=4.0, release_noise=0.0,
                 legato_mono=True):
        self.ch = channel
        self.rng = random.Random(seed)
        self.np_rng = np.random.default_rng(seed)
        self.jitter = jitter_ms / 1000
        self.vel_jitter = vel_jitter
        self.strum = strum_ms / 1000
        self.release_noise = release_noise
        self.mono = legato_mono
        self.last_rr = {}
        self.index = self._scan()

    def _scan(self):
        idx = {}
        for folder in ("Sus_Down", "Sus_Up", "Mute_Down", "Mute_Up", "Sus_EX", "Mute_Fret_Down", "Mute_Fret_Up",
                       "Release1", "Release2", "Picking_Harmonics"):
            d = {}
            for f in glob.glob(os.path.join(self.ROOT, folder, "*.flac")):
                b = os.path.basename(f)
                m = re.match(r"([a-g]#?\d)_", b)
                if not m:
                    continue
                d.setdefault(note_from_name(m.group(1)), []).append(f)
            for k in d:
                d[k].sort()
            idx[folder] = d
        if not idx["Sus_Down"]:
            raise missing(self.ROOT)
        return idx

    def pick_sample(self, folder, pitch):
        d = self.index[folder]
        root = min(d, key=lambda k: (abs(k - pitch), k > pitch))  # nearest (from below if equal)
        files = d[root]
        key = (folder, root)
        choices = list(range(len(files)))
        last = self.last_rr.get(key)
        if last is not None and len(choices) > 1:
            choices.remove(last)
        i = self.rng.choice(choices)
        self.last_rr[key] = i
        return files[i], root

    def render(self, notes, tempo, total_s, gain=1.0):
        buf = Buffer(total_s)
        notes = sorted(notes, key=lambda x: (x.t, x.pitch))
        # times of the following events (a new stroke mutes the previous notes)
        onsets = sorted({round(x.t, 4) for x in notes})
        legato_at = {round(x.t, 4) for x in notes if x.art in ("ho", "po", "slide")}
        next_onset = {}
        for a, b in zip(onsets, onsets[1:]):
            next_onset[a] = b
        for nt in notes:
            nx = next_onset.get(round(nt.t, 4))
            nt.mods["_next_legato"] = nx is not None and nx in legato_at and nx < nt.t + nt.dur + 1e-6
            self._voice(nt, tempo, buf, nx, gain)
        return buf.x[0]

    def _voice(self, nt, tempo, buf, nxt, gain):
        rng = self.rng
        t0 = tempo.sec(nt.t)
        t_end_nom = tempo.sec(nt.t + nt.dur)
        if nxt is not None and nxt < nt.t + nt.dur + 1e-6:
            t_end_nom = min(t_end_nom, tempo.sec(nxt))
        jit = self.np_rng.normal(0, self.jitter) if self.jitter > 0 else 0.0
        chord_k = nt.mods.get("chord")
        pick = nt.mods.get("pick", "d")
        if chord_k is not None:  # strum: downwards from the low strings, upwards from the high ones
            jit += (chord_k if pick == "d" else (2 - chord_k)) * self.strum * (0.7 + 0.6 * rng.random())
        vel = max(1, min(127, nt.vel + rng.randint(-self.vel_jitter, self.vel_jitter)))
        art = nt.art
        legato = art in ("ho", "po", "slide")
        bend = nt.mods.get("bend", 0.0)
        src_pitch = nt.pitch - int(round(bend))

        if nt.mods.get("long"):
            folder = "Sus_EX"
        elif art == "pm" and src_pitch <= 76:
            folder = "Mute_Down" if pick == "d" else "Mute_Up"
        elif art == "dead":
            folder = "Mute_Fret_Down" if pick == "d" else "Mute_Fret_Up"
        else:
            folder = "Sus_Down" if pick == "d" else "Sus_Up"
        path, root = self.pick_sample(folder, src_pitch)
        x = load(path, self.ch)

        rel = {"pm": 0.03, "dead": 0.02}.get(art, 0.05)
        if nt.mods.get("_next_legato"):
            rel = 0.012
        rel = nt.mods.get("rel", rel)
        dur_s = max(0.03, t_end_nom - t0)
        n_out = int((dur_s + rel) * SR)

        # pitch curve (cents) relative to the sample
        tt = np.arange(n_out) / SR
        cents = np.full(n_out, (src_pitch - root) * 100.0)
        if bend:
            bt = min(0.16, 0.35 * dur_s)
            st = 0.03 if not legato else 0.0
            ph = np.clip((tt - st) / bt, 0, 1)
            cents += bend * 100.0 * (0.5 - 0.5 * np.cos(np.pi * ph)) * (1 + 0.04 * np.sin(np.pi * ph))
        if nt.mods.get("rbend"):  # starts bent, released in the second half
            rb = nt.mods["rbend"] * 100
            ph = np.clip((tt - 0.5 * dur_s) / max(0.08, 0.3 * dur_s), 0, 1)
            cents += rb * (1 - (0.5 - 0.5 * np.cos(np.pi * ph)))
        if art == "slide":
            prev = nt.mods.get("_prev_pitch", nt.pitch - 2)
            gt = min(0.07, 0.4 * dur_s)
            ph = np.clip(tt / gt, 0, 1)
            cents += (prev - nt.pitch) * 100.0 * (1 - ph ** 1.5)
        vib = nt.mods.get("vib", 0.0)
        if vib and dur_s > 0.25:
            onset = min(0.35, 0.3 * dur_s)
            depth = 32.0 * vib
            rate_hz = 5.6 + 0.6 * rng.random() - (0.4 if vib > 1.5 else 0)
            ramp = np.clip((tt - onset) / 0.25, 0, 1)
            drift = 1 + 0.03 * np.sin(2 * np.pi * 0.7 * tt + rng.random() * 6)
            phase = 2 * np.pi * rate_hz * np.cumsum(drift) / SR
            cents += ramp * depth * (0.5 - 0.5 * np.cos(phase))  # guitar vibrato goes only upwards
        if nt.mods.get("slide_out"):
            ph = np.clip((tt - (dur_s - 0.15)) / 0.15, 0, 1)
            cents -= 700 * ph ** 2

        rate = np.power(2.0, cents / 1200.0)
        start = 0
        if legato:
            start = int(0.09 * SR)  # no pick attack: enter in the sustain phase of the sample
        if np.allclose(rate, rate[0]):
            y = read_varispeed(x, start, n_out, float(rate[0]))
        else:
            y = read_varispeed(x, start, n_out, rate)

        # dynamics: loudness and tone (like fil_veltrack in the original SFZ patch)
        g = (vel / 127.0) ** 1.4
        fc = 1400 * 10 ** ((vel - 40) / 70.0)
        y = lowpass(y, fc)
        if legato:
            g *= {"ho": 0.78, "po": 0.72, "slide": 0.85}[art]
        fade_in = 0.006 if legato else 0.0015
        y = env_fade(y, fade_in, rel)
        buf.add(t0 + jit, y, 0, g * gain)

        if self.release_noise and art == "sus" and chord_k in (None, 0) and dur_s > 0.2 and self.index["Release1"]:
            rp, _ = self.pick_sample("Release1", nt.pitch)
            rn = load(rp, self.ch)
            buf.add(t0 + jit + dur_s, rn[: int(0.4 * SR)], 0, self.release_noise * g * gain)


def prepare_legato(notes):
    """For a melody line: stores the previous pitch in slide notes, so that the slide starts from it."""
    prev = None
    for nt in sorted(notes, key=lambda x: x.t):
        if nt.art == "slide" and prev is not None:
            nt.mods["_prev_pitch"] = prev.pitch
        prev = nt
    return notes


# ======================================================================= BASS
class BassEngine:
    """Standard Bass V2 (picked): Sus_Down/Up, Mute_Down/Up, Hammer-On/Pull-Off. The file names are one octave
    above the sound (checked with pitch detection), hence the -12 correction."""

    ROOT = os.path.join(LIBS, "Ui_Standard_Bass_V2", "Samples")

    def __init__(self, seed=3, jitter_ms=3.0):
        self.rng = random.Random(seed)
        self.np_rng = np.random.default_rng(seed)
        self.jitter = jitter_ms / 1000
        self.idx = {}
        for folder in ("Sus_Down", "Sus_Up", "Mute_Down", "Mute_Up", "Hammer-On", "Pull-Off", "Sus_Long"):
            d = {}
            for f in glob.glob(os.path.join(self.ROOT, folder, "*.flac")):
                m = re.match(r"([a-g]#?\d)_", os.path.basename(f))
                if m:
                    d.setdefault(note_from_name(m.group(1)) - 12, []).append(f)
            self.idx[folder] = d
        if not self.idx["Sus_Down"]:
            raise missing(self.ROOT)
        self.last = {}
        self.alt = 0

    def render(self, notes, tempo, total_s, gain=1.0):
        buf = Buffer(total_s)
        notes = sorted(notes, key=lambda x: x.t)
        for i, nt in enumerate(notes):
            nxt = notes[i + 1].t if i + 1 < len(notes) else None
            t0 = tempo.sec(nt.t) + self.np_rng.normal(0, self.jitter)
            t_end = tempo.sec(nt.t + nt.dur)
            if nxt is not None:
                t_end = min(t_end, tempo.sec(nxt))
            self.alt ^= 1
            if nt.art == "pm":
                folder = "Mute_Down" if self.alt else "Mute_Up"
            else:
                folder = "Sus_Down" if self.alt else "Sus_Up"
            d = self.idx[folder]
            root = min(d, key=lambda k: abs(k - nt.pitch))
            files = sorted(d[root])
            ch = list(range(len(files)))
            if self.last.get((folder, root)) in ch and len(ch) > 1:
                ch.remove(self.last[(folder, root)])
            k = self.rng.choice(ch)
            self.last[(folder, root)] = k
            x = load(files[k])
            dur = max(0.04, t_end - t0)
            rel = nt.mods.get("rel", 0.04 if nt.art == "pm" else 0.06)
            n_out = int((dur + rel) * SR)
            tt = np.arange(n_out) / SR
            cents = np.full(n_out, (nt.pitch - root) * 100.0)
            prevn = notes[i - 1] if i > 0 else None
            if nt.art == "slide" and prevn is not None:  # slide (e.g. fretless bass) from the previous note
                gl = min(0.12, 0.5 * dur)
                ph = np.clip(tt / gl, 0, 1)
                cents += (prevn.pitch - nt.pitch) * 100.0 * (1 - ph) ** 1.3
            if nt.mods.get("vib") and dur > 0.3:
                ramp = np.clip((tt - 0.2) / 0.3, 0, 1)
                cents += ramp * 20 * nt.mods["vib"] * np.sin(2 * np.pi * 5.2 * tt)
            rate = np.power(2.0, cents / 1200.0)
            start = int(0.06 * SR) if nt.art == "slide" else 0
            y = read_varispeed(x, start, n_out, rate if not np.allclose(rate, rate[0]) else float(rate[0]))
            vel = max(1, min(127, nt.vel + self.rng.randint(-4, 4)))
            y = lowpass(y, 900 * 10 ** ((vel - 40) / 75.0))
            y = env_fade(y, 0.008 if nt.art == "slide" else 0.001, rel)
            buf.add(t0, y, 0, gain * (vel / 127) ** 1.3 * (0.85 if nt.art == "slide" else 1.0))
        return buf.x[0]


# ======================================================================= DRUMS
class DrumEngine:
    """MuldjordKit: every hit was recorded by all microphones at once (with natural bleed).
    Dynamic layers are ordered by loudness in the close microphone; velocity picks the layer."""

    ROOT = os.path.join(LIBS, "DrumGizmo.MuldjordKit", "DrumGizmo", "MuldjordKit", "Samples")
    MICS = ["KdrumL", "KdrumR", "Snare_top", "Snare_bottom", "Tom1", "Tom2", "Tom3", "Tom4", "Hihat",
            "RideL", "RideR", "OHL", "OHR", "AmbL", "AmbR"]
    KEYMAP = {35: "KdrumL", 36: "KdrumR", 38: "Snare", 37: "SnareRest", 48: "Tom1", 47: "Tom2", 45: "Tom3",
              41: "Tom4", 42: "HihatClosed", 46: "HihatOpen", 51: "RideR", 53: "RideRBell", 59: "RideL",
              55: "RideLBell", 49: "CrashL", 57: "CrashR", 52: "China"}
    CLOSE = {"KdrumL": "KdrumL", "KdrumR": "KdrumR", "Snare": "Snare_top", "SnareRest": "Snare_top",
             "Tom1": "Tom1", "Tom2": "Tom2", "Tom3": "Tom3", "Tom4": "Tom4", "HihatClosed": "Hihat",
             "HihatOpen": "Hihat", "RideR": "RideR", "RideRBell": "RideR", "RideL": "RideL", "RideLBell": "RideL",
             "CrashL": "OHL", "CrashR": "OHR", "China": "OHL"}

    def __init__(self, seed=5):
        if not os.path.isdir(self.ROOT):
            raise missing(self.ROOT)
        self.rng = random.Random(seed)
        self.pools = {}
        self.last = {}

    def pool(self, inst):
        if inst in self.pools:
            return self.pools[inst]
        files = glob.glob(os.path.join(self.ROOT, inst, f"*-{inst}-{self.CLOSE[inst]}.flac"))
        hits = []
        for f in files:
            k = int(os.path.basename(f).split("-")[0])
            x, sr = sf.read(f, dtype="float32")
            seg = x[: int(0.08 * sr)]
            hits.append((float(np.sqrt(np.mean(seg ** 2)) + 1e-9), k))
        hits.sort()
        self.pools[inst] = hits
        return hits

    def hit_files(self, inst, k):
        return {m: os.path.join(self.ROOT, inst, f"{k}-{inst}-{m}.flac") for m in self.MICS}

    def render(self, notes, tempo, total_s):
        """Returns a dict: microphone name -> mono signal."""
        out = {m: Buffer(total_s) for m in self.MICS}
        notes = sorted(notes, key=lambda x: x.t)
        hat_times = [tempo.sec(x.t) for x in notes if x.pitch in (42, 46)]
        unknown = sorted({x.pitch for x in notes} - set(self.KEYMAP))
        if unknown:
            log(f"warning: the drum kit has no sound for the pitches {unknown}, these notes stay silent; "
                f"it has {sorted(self.KEYMAP)}")
        for nt in notes:
            inst = self.KEYMAP.get(nt.pitch)
            if inst is None:
                continue
            P = self.pool(inst)
            if not P:
                continue
            loud = np.array([p[0] for p in P])
            # velocity -> target level (log scale between the quietest and the loudest layer)
            lo, hi = np.log(loud[0]), np.log(loud[-1])
            target = lo + (hi - lo) * (nt.vel / 127.0) ** 1.15
            i0 = int(np.argmin(np.abs(np.log(loud) - target)))
            cand = [i for i in range(max(0, i0 - 2), min(len(P), i0 + 3))]
            if self.last.get(inst) in cand and len(cand) > 1:
                cand.remove(self.last[inst])
            i = self.rng.choice(cand)
            self.last[inst] = i
            k = P[i][1]
            corr = np.exp(target - np.log(loud[i]))  # match the level to the target dynamics
            g = float(np.clip(corr, 0.7, 1.4))
            t0 = tempo.sec(nt.t)
            choke_at = None
            if inst == "HihatOpen":
                later = [h for h in hat_times if h > t0 + 0.01]
                if later:
                    choke_at = later[0] - t0
            for m, f in self.hit_files(inst, k).items():
                if not os.path.exists(f):
                    continue
                y = load(f).copy()
                if choke_at is not None:
                    c = int(choke_at * SR)
                    if c < len(y):
                        y = y[: c + int(0.05 * SR)]
                        y = env_fade(y, 0, 0.05)
                out[m].add(t0, y, 0, g)
        return {m: b.x[0] for m, b in out.items()}


# ======================================================================= ORCHESTRA (VSCO 2 CE)
def detect_f0(x):
    seg = x[int(0.2 * SR): int(1.0 * SR)]
    if len(seg) < 2048:
        seg = x[: min(len(x), SR)]
    seg = seg - seg.mean()
    N = 8 * len(seg)
    m = np.abs(np.fft.rfft(seg * np.hanning(len(seg)), N))
    h = m.copy()
    for k in (2, 3, 4):
        h[: len(m) // k] *= m[::k][: len(m) // k]
    fr = np.fft.rfftfreq(N, 1 / SR)
    lo = np.searchsorted(fr, 25)
    hi = len(m) // 4
    return fr[lo + int(np.argmax(h[lo:hi]))]


class MultiSampler:
    """General sampler: files with a note name and a dynamic layer. The octave convention of the names is detected
    from the pitch of a few samples (VSCO libraries use different conventions)."""

    def __init__(self, folder, pattern, attack=0.08, release=0.35, seed=11, gain=1.0, max_shift=4,
                 note_fn=None):
        self.attack, self.release, self.gain, self.max_shift = attack, release, gain, max_shift
        self.rng = random.Random(seed)
        self.samples = []  # [midi, layer, path]
        rx = re.compile(pattern)
        for f in sorted(glob.glob(os.path.join(LIBS, folder, "*.wav"))):
            b = os.path.basename(f)
            m = rx.search(b)
            if not m:
                continue
            if note_fn:
                midi, layer = note_fn(m)
            else:
                midi, layer = note_from_name(m.group("note")), int(m.group("layer"))
            self.samples.append([midi, layer, f])
        if not self.samples:
            raise missing(os.path.join(LIBS, folder))
        # detect the octave offset from a few samples
        offs = []
        for midi, layer, f in self.samples[:: max(1, len(self.samples) // 6)][:6]:
            f0 = detect_f0(load(f))
            det = 69 + 12 * np.log2(f0 / 440)
            offs.append(round((det - midi) / 12) * 12)
        off = max(set(offs), key=offs.count)
        for s in self.samples:
            s[0] += off
        self.layers = sorted({s[1] for s in self.samples})
        self.offset = off

    def render(self, notes, tempo, total_s, gain=1.0, stereo_ch=None):
        buf = Buffer(total_s, 2)
        for nt in notes:
            li = min(len(self.layers) - 1, int(nt.vel / 128 * len(self.layers)))
            layer = self.layers[li]
            cands = [s for s in self.samples if s[1] == layer] or self.samples
            best = min(cands, key=lambda s: (abs(s[0] - nt.pitch), self.rng.random()))
            if abs(best[0] - nt.pitch) > self.max_shift:
                best = min(self.samples, key=lambda s: abs(s[0] - nt.pitch))
            t0 = tempo.sec(nt.t) + self.rng.gauss(0, 0.006)
            dur = max(0.05, tempo.sec(nt.t + nt.dur) - tempo.sec(nt.t))
            n_out = int((dur + self.release) * SR)
            ratio = 2 ** ((nt.pitch - best[0]) / 12)
            for c in range(2):
                xc = load(best[2], c)
                y = read_varispeed(xc, 0, n_out, ratio)
                y = env_fade(y, self.attack, self.release)
                buf.add(t0, y, c, gain * self.gain * (0.35 + 0.65 * nt.vel / 127))
        return buf.x


def corrected(sampler, defaults, options):
    """A Player (see player.py) with the recordings of a MultiSampler."""
    from .player import Player
    return Player([tuple(s) for s in sampler.samples], **{**defaults, **options})


def piano_sampler(**options):
    """Upright piano. options: those of player.Player, for example release, dyn, seed."""
    folder = os.path.join("VSCO-2-CE", "Keys", "Upright Piano")
    chart = {}
    if not os.path.isfile(os.path.join(LIBS, folder, "MappingChart.txt")):
        raise missing(os.path.join(LIBS, folder))
    with open(os.path.join(LIBS, folder, "MappingChart.txt")) as fh:
        for line in fh:
            m = re.match(r"(\d{3})=(\d+)", line.strip())
            if m:
                chart[int(m.group(1))] = int(m.group(2))
    return corrected(MultiSampler(folder, r"dyn(?P<layer>\d)_rr1_(?P<idx>\d{3})",
                                  note_fn=lambda m: (chart[int(m.group("idx"))], int(m.group("layer")))),
                     dict(cuts=(58, 92), attack=.001, release=.3, sustain=False, stereo=True, dyn=.22, seed=3, attack_pre=0), options)


def organ_sampler():
    return MultiSampler(os.path.join("VSCO-2-CE", "Keys", "Organ", "Loud"), r"Man3Open_(?P<idx>\d+)",
                        attack=0.03, release=0.6, note_fn=lambda m: (35 + int(m.group("idx")), 1))


def strings_sampler(section, **options):
    """section: violins, violas, celli, contrabass. options: those of player.Player; for fast notes for example
    attack=.02, attack_pre=.01, release=.12."""
    spec = {
        "violins": ("Strings/Violin Section/susVib", r"susVib_(?P<note>[A-G]#?\d)_v(?P<layer>\d)"),
        "violas": ("Strings/Viola Section/susvib", r"susvib_(?P<note>[A-G]#?\d)_v(?P<layer>\d)"),
        "celli": ("Strings/Cello Section/susvib", r"susvib_(?P<note>[A-G]#?\d)_v(?P<layer>\d)"),
        "contrabass": ("Strings/Solo Contrabass/SusNV", r"SusNV_(?P<note>[A-G]#?\d)_v(?P<layer>\d)"),
    }[section]
    return corrected(MultiSampler(os.path.join("VSCO-2-CE", *spec[0].split("/")), spec[1]),
                     dict(cuts=(62,), attack=.09, release=.32, stereo=True, dyn=.24, jitter=.010, seed=4, attack_pre=.06), options)


def brass_sampler(which, art, **options):
    """which: horns, trombones; art: sus, stac. options: those of player.Player."""
    folder = {"horns": "Brass/F Horn", "trombones": "Brass/Tenor Trombone"}[which]
    own = {("horns", "sus"): dict(cuts=(55, 80, 118), attack=.02, release=.2), ("horns", "stac"): dict(cuts=(60, 90)),
           ("trombones", "sus"): dict(cuts=(55, 85), attack=.012, release=.18), ("trombones", "stac"): dict(cuts=(50, 75, 95))}[which, art]
    defaults = dict(stereo=True, dyn=.18, seed=8 if which == "horns" else 9)
    if art == "stac":
        defaults.update(attack=.002, release=.1, sustain=False, level=-20)
    if which == "horns":
        defaults["bright"] = (1500, 6000)
    return corrected(MultiSampler(os.path.join("VSCO-2-CE", *folder.split("/"), art), r"_(?P<note>[A-G]#?\d)_v(?P<layer>\d)"),
                     {**defaults, **own}, options)


class Timpani:
    def __init__(self):
        root = os.path.join(LIBS, "VSCO-2-CE", "Percussion", "Timpani")
        self.hits, self.rolls = [], []
        for f in glob.glob(os.path.join(root, "*.wav")):
            self.hits.append((detect_f0(load(f)), f))
        for f in glob.glob(os.path.join(root, "Rolls", "*.wav")):
            self.rolls.append((detect_f0(load(f)), f))
        if not self.hits:
            raise missing(root)
        self.rng = random.Random(9)

    def render(self, notes, tempo, total_s, gain=1.0):
        buf = Buffer(total_s, 2)
        for nt in notes:
            pool = self.rolls if nt.art == "roll" else self.hits
            f0t = 440 * 2 ** ((nt.pitch - 69) / 12)
            # nearest drum; transposition limited to a few semitones
            best = min(pool, key=lambda p: abs(np.log2(p[0] / f0t)) + 0.01 * self.rng.random())
            ratio = f0t / best[0]
            ratio = float(np.clip(ratio, 2 ** (-5 / 12), 2 ** (5 / 12)))
            t0 = tempo.sec(nt.t)
            dur = tempo.sec(nt.t + nt.dur) - t0
            n_out = int(((dur + 0.8) if nt.art == "roll" else 3.0) * SR)
            for c in range(2):
                y = read_varispeed(load(best[1], c), 0, n_out, ratio)
                if nt.art == "roll":
                    # crescendo of the roll: the envelope rises until the end of the note
                    e = np.clip(np.arange(n_out) / max(1, int(dur * SR)), 0, 1) ** 1.5
                    y = env_fade(y * (0.15 + 0.85 * e).astype(np.float32), 0.05, 0.8)
                buf.add(t0, y, c, gain * (0.3 + 0.7 * nt.vel / 127))
        return buf.x
