# SPDX-License-Identifier: GPL-3.0-or-later
"""Organs (VSCO quiet stop, looped Aeolus), tubular bells, single percussion samples and vocal chops."""
import glob
import os
import random
import re

import numpy as np
import soundfile as sf

from .engines import LIBS, SR, Buffer, detect_f0, env_fade, load, read_varispeed
from .paths import missing

NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}


class OneShot:
    """Sampler built from a list of (midi, file): nearest sample + varispeed; optional loops
    {file: (start, end)} in 48 kHz samples."""

    def __init__(self, items, attack=0.01, release=0.6, gain=1.0, loops=None, seed=81):
        if not items:
            raise missing(LIBS, "The samples of this organ, bell or other single-sample instrument are missing.")
        self.items = sorted(items)
        self.attack, self.release, self.gain = attack, release, gain
        self.loops = loops or {}
        self.rng = random.Random(seed)

    def _src(self, path, need):
        x = load(path)
        loop = self.loops.get(path)
        if loop and need > len(x):
            a, b = loop
            body = x[a:b]
            reps = int(np.ceil((need - a) / max(1, len(body)))) + 1
            x = np.concatenate([x[:a]] + [body] * reps)
        return x

    def render(self, notes, tempo, total_s, gain=1.0, pan=0.0):
        buf = Buffer(total_s, 2)
        for nt in notes:
            midi, path = min(self.items, key=lambda it: (abs(it[0] - nt.pitch), self.rng.random()))
            t0 = tempo.sec(nt.t)
            dur = max(0.05, tempo.sec(nt.t + nt.dur) - t0)
            n_out = int((dur + self.release) * SR)
            ratio = 2 ** ((nt.pitch - midi) / 12)
            x = self._src(path, int(n_out * ratio) + SR)
            y = env_fade(read_varispeed(x, 0, n_out, ratio), self.attack, self.release)
            g = gain * self.gain * (0.35 + 0.65 * nt.vel / 127)
            a = (pan + 1) * np.pi / 4
            buf.add(t0, y, 0, g * np.cos(a))
            buf.add(t0, y, 1, g * np.sin(a))
        return buf.x


def organ_quiet():
    """VSCO 2 CE organ, quiet stop (manual). File number - 86 = MIDI (checked with pitch detection)."""
    items = []
    for f in glob.glob(os.path.join(LIBS, "VSCO-2-CE", "Keys", "Organ", "Quiet", "NT5_Man3Quiet_*_rr1.wav")):
        items.append((int(re.search(r"Man3Quiet_(\d+)_", f).group(1)) - 86, f))
    return OneShot(items, attack=0.04, release=1.2)


def organ_aeolus():
    """FreePats Church Organ Emulation (Aeolus): one sample per tritone, C2-C7, loop points from the SFZ file."""
    found = glob.glob(os.path.join(LIBS, "freepats_organ", "*", "*.sfz"))
    if not found:
        raise missing(os.path.join(LIBS, "freepats_organ", "<folder>", "*.sfz"))
    root = os.path.dirname(found[0])
    with open(found[0], encoding="utf-8", errors="ignore") as fh:
        sfz = fh.read()
    items, loops = [], {}
    for blk in re.split(r"<region>", sfz)[1:]:
        m = re.search(r"sample=samples/([A-G]#?)(\d)\.wav", blk)
        if not m:
            continue
        path = os.path.join(root, "samples", f"{m.group(1)}{m.group(2)}.wav")
        items.append((NOTE[m.group(1)] + 12 * (int(m.group(2)) + 1), path))
        ls, le = re.search(r"loop_start=(\d+)", blk), re.search(r"loop_end=(\d+)", blk)
        if ls and le:
            sr = sf.info(path).samplerate
            loops[path] = (int(int(ls.group(1)) * SR / sr), int(int(le.group(1)) * SR / sr))
    return OneShot(items, attack=0.03, release=1.0, loops=loops)


def tubular_bells():
    """FreePats Tubular Bells, FLAC."""
    items = []
    for f in glob.glob(os.path.join(LIBS, "freepats_bells", "**", "*.flac"), recursive=True):
        m = re.match(r"([A-G]#?)(\d)", os.path.basename(f))
        if m:
            items.append((NOTE[m.group(1)] + 12 * (int(m.group(2)) + 1), f))
    return OneShot(items, attack=0.001, release=3.0)


def vsco_perc(name):
    """One VSCO percussion sample (gong, cymbal...) as a 48 kHz stereo array, e.g. 'gongHit_fff.wav'."""
    p = os.path.join(LIBS, "VSCO-2-CE", "Percussion", name)
    if not os.path.isfile(p):
        raise missing(p)
    return np.stack([load(p, 0), load(p, 1)])


def chop_bank(targets, path=None):
    """Cuts a vocal recording into pieces at the silences and tunes each piece to the nearest pitch in targets
    (MIDI numbers). Returns a list of mono arrays. Default recording: ogavocal/jp_vocal_sfx.wav."""
    path = path or os.path.join(LIBS, "ogavocal", "jp_vocal_sfx.wav")
    if not os.path.isfile(path):
        raise missing(path)
    x = load(path)
    h = 480
    m = len(x) // h
    env = 20 * np.log10(np.sqrt(np.mean(x[: m * h].reshape(m, h) ** 2, 1)) + 1e-9)
    act = env > env.max() - 35
    segs, i = [], 0
    while i < m:
        if act[i]:
            j = i
            while j < m and (act[j] or act[j:j + 8].any()):
                j += 1
            if 0.15 * SR / h < j - i < 3.0 * SR / h:
                segs.append(x[max(0, i * h - 480): j * h + 2400].copy())
            i = j
        else:
            i += 1
    out = []
    for sg in segs:
        f0 = detect_f0(np.pad(sg, (0, max(0, SR - len(sg)))))
        det = 69 + 12 * np.log2(max(f0, 50) / 440)
        tgt = min(targets, key=lambda t_: abs(t_ - det) if abs(t_ - det) < 9 else 99 + abs(t_ - det))
        r = float(np.clip(2 ** ((tgt - det) / 12), 0.6, 1.8))
        y = read_varispeed(np.concatenate([sg, np.zeros(SR, np.float32)]), 0, int(len(sg) / r), r)
        out.append(y / (np.abs(y).max() + 1e-9))
    return out
