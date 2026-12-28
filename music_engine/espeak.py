# SPDX-License-Identifier: GPL-3.0-or-later
"""Robotic spoken lines with eSpeak NG (GPL-3, a separate program) -> voice/<name>.wav (48 kHz mono).

    python -m music_engine.espeak <name> "<text>" [voice] [words per minute] [pitch 0-99]

The program is looked up on PATH, then in the default Windows folder; MUSIC_ENGINE_ESPEAK = another path.
"""
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from .paths import VOICE

EXE = (os.environ.get("MUSIC_ENGINE_ESPEAK") or shutil.which("espeak-ng") or
       os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "eSpeak NG", "espeak-ng.exe"))


def say(name, text, voice="en-us", speed=135, pitch=30):
    if not shutil.which(EXE):
        raise SystemExit("no eSpeak NG: %s (see MUSIC_ENGINE_ESPEAK in the README)" % EXE)
    with tempfile.TemporaryDirectory() as d:
        tmp = os.path.join(d, "line.wav")
        subprocess.run([EXE, "-v", voice, "-s", str(speed), "-p", str(pitch), "-w", tmp, text], check=True)
        y, sr = sf.read(tmp, dtype="float32")
    y = resample_poly(y if y.ndim == 1 else y.mean(1), 48000, sr).astype(np.float32)
    y = y / (np.abs(y).max() + 1e-9) * 0.9
    os.makedirs(VOICE, exist_ok=True)
    path = os.path.join(VOICE, name + ".wav")
    sf.write(path, y, 48000, subtype="PCM_16")
    print("saved", path, "%.2f s" % (len(y) / 48000), flush=True)
    return path


if __name__ == "__main__":
    a = sys.argv[1:]
    if not 2 <= len(a) <= 5:
        raise SystemExit(__doc__)
    say(a[0], a[1], *(a[2:3] or ["en-us"]), *[int(v) for v in a[3:5]])
