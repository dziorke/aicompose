# SPDX-License-Identifier: GPL-3.0-or-later
"""MP3 files (320 kbps) from out/*.wav:

    python -m music_engine.mp3 [name ...]      without names: every WAV that has no current MP3
"""
import glob
import os
import sys

import lameenc
import numpy as np
import soundfile as sf

from .paths import OUT, log


def wav_to_mp3(wav, bitrate=320):
    x, sr = sf.read(wav, dtype="float32", always_2d=True)
    enc = lameenc.Encoder()
    enc.set_bit_rate(bitrate)
    enc.set_in_sample_rate(sr)
    enc.set_channels(x.shape[1])
    enc.set_quality(2)
    pcm = (np.clip(x, -1.0, 1.0) * 32767.0).astype(np.int16)
    mp3 = os.path.splitext(wav)[0] + ".mp3"
    with open(mp3, "wb") as f:
        f.write(enc.encode(pcm.tobytes()))
        f.write(enc.flush())
    return mp3


if __name__ == "__main__":
    names = sys.argv[1:]
    wavs = [os.path.join(OUT, a + ".wav") for a in names] or sorted(glob.glob(os.path.join(OUT, "*.wav")))
    for w in wavs:
        m = w[:-4] + ".mp3"
        if names or not os.path.exists(m) or os.path.getmtime(m) < os.path.getmtime(w):
            log("mp3:", os.path.basename(wav_to_mp3(w)))
