# SPDX-License-Identifier: GPL-3.0-or-later
"""MP3 files (320 kbps) from out/*.wav:

    python -m aicompose.mp3 [name ...]                 without names: every WAV that has no current MP3
    python -m aicompose.mp3 <name> --gain -0.4         makes the MP3 0.4 dB quieter; the WAV stays as it is

MP3 encoding moves the peaks a little. If analyze reports an MP3 above -1 dBTP, --gain repairs it.
"""
import argparse
import glob
import os

import lameenc
import numpy as np
import soundfile as sf

from .paths import OUT, log


def wav_to_mp3(wav, bitrate=320, gain_db=0.0):
    x, sr = sf.read(wav, dtype="float32", always_2d=True)
    if gain_db:
        x = x * 10 ** (gain_db / 20)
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
    ap = argparse.ArgumentParser(prog="python -m aicompose.mp3", description="Makes MP3 files from out/*.wav.")
    ap.add_argument("names", nargs="*", metavar="name", help="name of the render; without names: all without a current MP3")
    ap.add_argument("--gain", type=float, default=0.0, metavar="DB", help="change the level of the MP3, for example -0.4")
    a = ap.parse_args()
    names = a.names
    if a.gain and not names:
        ap.error("--gain needs the name of a render")
    wavs = [os.path.join(OUT, k + ".wav") for k in names] or sorted(glob.glob(os.path.join(OUT, "*.wav")))
    for w in wavs:
        m = w[:-4] + ".mp3"
        if names or not os.path.exists(m) or os.path.getmtime(m) < os.path.getmtime(w):
            log("mp3:", os.path.basename(wav_to_mp3(w, gain_db=a.gain)))
