# SPDX-License-Identifier: GPL-3.0-or-later
"""Music that repeats without a seam, and layers that a game fades in and out. Song.finish(loop=True, layers=...) uses
this module; a song script does not need it directly."""
import os
import struct

import numpy as np
import soundfile as sf

from . import mix as X
from .engines import SR
from .paths import log

AROUND = 5.0        # seconds of the loop that are put before and after it while it is mastered


def fold(x, n, what="the mix"):
    """The first n samples, with everything after them (reverb, ringing notes) added to the start again."""
    x = np.array(x, np.float32)
    rest = x.shape[-1] - n
    if rest > 0:
        k = min(rest, SR // 4)
        if X.active_level(x[..., -k:]) > 1e-3 * np.abs(x).max():
            log(f"note: {what} still sounds at the end of the tail and is faded out there; a larger tail= in Song(...) "
                "lets it ring")
        x[..., -k:] *= np.linspace(1, 0, k, dtype=np.float32)
    out = x[..., :n].copy()
    for s in range(n, x.shape[-1], n):                          # more than once if the tail is longer than the loop
        part = x[..., s:s + n]
        out[..., :part.shape[-1]] += part
    return out


def around(x, seconds=AROUND):
    """The loop with its own end before it and its own start after it, and the number of samples added on each side."""
    k = int(seconds * SR)
    return np.take(x, np.arange(-k, x.shape[-1] + k), axis=-1, mode="wrap"), k


def master(mix, pre_master=None, **options):
    """mix.master for a loop: compressor and limiter are in the same state at the end and at the start."""
    x, k = around(mix)
    if pre_master is not None:
        x = pre_master(x)
    y, stats = X.master(x, **options)
    return y[:, k:k + mix.shape[-1]], stats


def master_layers(layers, target_lufs, tilt=None, ceiling_db=-1.0):
    """The EQ of the master and one gain for all layers, without compressor and limiter, so they add up exactly. The
    gain is so low that no mixture stays above the ceiling: at every moment the positive parts of all layers together
    and the negative parts of all layers together are below it, and fading layers down can only make these sums smaller.
    Returns (layers, statistics)."""
    from pyloudnorm import Meter
    from scipy.signal import resample_poly
    out, high, low = {}, 0.0, 0.0
    chain = [X.HighpassFilter(28), *X.master_tilt(tilt)]
    for name, x in layers.items():
        y, k = around(x, 1.0)
        y = X.pb(chain, y)
        up = resample_poly(y, 4, 1, axis=1)
        high, low = high + np.maximum(up, 0), low + np.minimum(up, 0)
        out[name] = y[:, k:k + x.shape[1]]
    peak = float(max(high.max(), -low.min()))
    everything, _ = around(sum(out.values()), 1.0)
    loudness = float(Meter(SR).integrated_loudness(everything.T))
    wanted = target_lufs - (3.0 if X.DYNAMIC else 0.0) - loudness
    allowed = ceiling_db - 20 * np.log10(peak + 1e-12)
    gain = min(wanted, allowed)
    return {k: v * np.float32(X.db(gain)) for k, v in out.items()}, {
        "lufs_all_layers": loudness + gain, "worst_peak_dbtp": 20 * np.log10(peak + 1e-12) + gain}


# ------------------------------------------------------------------ files
def write_ogg(path, x, quality=0.8):
    """Ogg Vorbis with exactly as many samples as x (2, n). quality: 0 to 1."""
    with sf.SoundFile(path, "w", SR, x.shape[0], subtype="VORBIS", format="OGG", compression_level=1 - quality) as f:
        for s in range(0, x.shape[1], SR):                      # in pieces: libsndfile can crash on one long block
            f.write(x[:, s:s + SR].T)
    return path


def mark_wav(path):
    """Writes the loop points (the whole file) into a WAV file, as a 'smpl' chunk that samplers and game engines read."""
    n, before = sf.info(path).frames, os.stat(path)
    body = struct.pack("<9I", 0, 0, round(1e9 / SR), 60, 0, 0, 0, 1, 0) + struct.pack("<6I", 0, 0, 0, n - 1, 0, 0)
    with open(path, "r+b") as f:
        f.seek(0, os.SEEK_END)
        if f.tell() % 2:
            f.write(b"\0")
        f.write(b"smpl" + struct.pack("<I", len(body)) + body)
        size = f.tell()
        f.seek(4)
        f.write(struct.pack("<I", size - 8))
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))     # the sound is the same, so its MP3 is still current
    return path


def write(folder, name, x):
    """<name>.wav with loop points and <name>.ogg."""
    os.makedirs(folder, exist_ok=True)
    wav = os.path.join(folder, name + ".wav")
    sf.write(wav, x.T, SR, subtype="PCM_24")
    mark_wav(wav)
    write_ogg(os.path.join(folder, name + ".ogg"), x)
    return wav


# ------------------------------------------------------------------ measurement
def seam(x, bars=()):
    """How the end of a loop fits its start. bars: start times of the bars in seconds, for comparison.
    step: the jump from the last sample to the first; step_near: the largest jump between two samples within 20 ms.
    level_db: how much louder the 100 ms after the seam are than the 100 ms before it; level_bars_db: the smallest and
    largest value of the same at the bar lines inside the loop."""
    y, k = around(x, 0.1)

    def change(i):
        a, b = (np.sqrt(np.mean(s ** 2)) + 1e-9 for s in (y[:, i - k:i], y[:, i:i + k]))
        return float(20 * np.log10(b / a))
    d = np.abs(np.diff(y[:, k - 960:k + 960], axis=1)).max(axis=0)
    step = float(d[959])                                        # from the last sample to the first one
    d[959] = 0
    inside = [change(k + round(t * SR)) for t in bars if 0.1 < t < x.shape[1] / SR - 0.1]
    r = {"step": round(step, 5), "step_near": round(float(d.max()), 5), "level_db": round(change(k), 1),
         "level_bars_db": [round(min(inside), 1), round(max(inside), 1)] if inside else None}
    r["click"] = step > 1.5 * r["step_near"] and step > 0.003
    r["hole"] = bool(inside) and not min(inside) - 6 <= r["level_db"] <= max(inside) + 6
    return r
