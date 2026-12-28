# SPDX-License-Identifier: GPL-3.0-or-later
"""Spoken lines with Kokoro (Apache 2.0) -> voice/<name>.wav (48 kHz mono).

Kokoro has many dependencies of its own, so install it in a separate environment (see the README) and run there:
    python -m aicompose.voice <name> "<text>" [voice] [speed]
Songs only read the finished WAV files, so rendering does not need the speech synthesizer.
"""
import os
import sys

import numpy as np
import soundfile as sf

from .paths import VOICE

SR_OUT = 48000


def synth(pipe, voice, text, speed):
    from scipy.signal import resample_poly
    parts = [np.asarray(a, np.float32) for _, _, a in pipe(text, voice=voice, speed=speed)]
    y = np.concatenate(parts)
    y = resample_poly(y, SR_OUT, 24000).astype(np.float32)  # Kokoro generates 24 kHz
    return y / (np.abs(y).max() + 1e-9) * 0.9


def say(name, text, voice="am_adam", speed=1.0, lang="a"):
    try:
        from kokoro import KPipeline
    except ImportError:
        raise SystemExit("Kokoro is not installed in this Python environment (%s).\nInstall it in a separate one, see "
                         "'Sound libraries' in the README, or use python -m aicompose.espeak" % sys.executable) from None
    y = synth(KPipeline(lang_code=lang), voice, text, speed)
    os.makedirs(VOICE, exist_ok=True)
    path = os.path.join(VOICE, name + ".wav")
    sf.write(path, y, SR_OUT, subtype="PCM_16")
    print("saved", path, "%.2f s" % (len(y) / SR_OUT), flush=True)
    return path


if __name__ == "__main__":
    a = sys.argv[1:]
    if not 2 <= len(a) <= 4:
        raise SystemExit(__doc__)
    say(a[0], a[1], *a[2:3], **({"speed": float(a[3])} if len(a) > 3 else {}))
