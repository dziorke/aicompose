# SPDX-License-Identifier: GPL-3.0-or-later
"""Japanese spoken lines with VOICEVOX (a local HTTP engine) -> voice/<name>.wav (48 kHz mono).

    python -m music_engine.voicevox --list                                  characters and style numbers
    python -m music_engine.voicevox <name> <style> "<Japanese text>" [speed]
    python -m music_engine.voicevox <name> <style> @<file.txt> [speed]      text from a UTF-8 file (some consoles
                                                                            damage Japanese characters)

"|" splits a line into parts that are synthesized separately; a number between them is a pause in seconds, for
example "A|0.3|B" (VOICEVOX reads everything in one go otherwise). A part that ends with "^" is shouted (higher,
stronger intonation, slower, louder).

A running engine is used if there is one; otherwise this module starts and stops it. MUSIC_ENGINE_VOICEVOX = path to
the engine (default: <libs>/voicevox/windows-cpu/run.exe).
Publishing requires the credit "VOICEVOX:<character>" and following the terms of that character.
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from .paths import LIBS, VOICE

ENGINE = os.environ.get("MUSIC_ENGINE_VOICEVOX", os.path.join(LIBS, "voicevox", "windows-cpu", "run.exe"))
URL = "http://127.0.0.1:50021"


def call(path, data=None, method="GET"):
    req = urllib.request.Request(URL + path, data=data, method=method, headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=120).read()


def running():
    try:
        call("/version")
        return True
    except OSError:
        return False


@contextlib.contextmanager
def engine():
    """Starts the engine if it is not running and stops it afterwards."""
    if running():
        yield
        return
    if not os.path.isfile(ENGINE):
        raise SystemExit("no VOICEVOX engine: %s (see MUSIC_ENGINE_VOICEVOX in the README)" % ENGINE)
    proc = subprocess.Popen([ENGINE, "--host", "127.0.0.1", "--port", "50021"], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    try:
        for _ in range(120):
            if running():
                break
            time.sleep(1)
        else:
            raise RuntimeError("the VOICEVOX engine did not start")
        yield
    finally:
        proc.kill()


def synth(text, style, speed=1.0):
    """Returns the line as a 48 kHz mono array; needs a running engine."""
    parts = []
    for seg in text.split("|"):
        try:
            parts.append(np.zeros(int(float(seg) * 48000), np.float32))   # pause between parts
            continue
        except ValueError:
            pass
        shout = seg.endswith("^")
        seg = seg.rstrip("^")
        q = json.loads(call("/audio_query?" + urllib.parse.urlencode({"text": seg, "speaker": style}), method="POST"))
        q["speedScale"] = speed * (0.85 if shout else 1.0)
        q["prePhonemeLength"] = q["postPhonemeLength"] = 0.02
        if shout:
            q["pitchScale"], q["intonationScale"] = 0.10, 1.8
        wav = call("/synthesis?speaker=%d" % style, data=json.dumps(q).encode("utf-8"), method="POST")
        s, sr = sf.read(io.BytesIO(wav), dtype="float32")
        s = resample_poly(s if s.ndim == 1 else s.mean(1), 48000, sr).astype(np.float32)
        nz = np.where(np.abs(s) > 0.01 * np.abs(s).max())[0]              # no silence at the edges of a part
        s = s[max(0, nz[0] - 240): nz[-1] + 1200]
        s[-960:] *= np.linspace(1, 0, 960)
        s = s / (np.sqrt(np.mean(s ** 2)) + 1e-9)                         # all parts at one level
        # shout: +3.5 dB, light distortion
        parts.append(np.tanh(1.2 * s / np.abs(s).max()) * np.abs(s).max() * 1.5 if shout else s)
    y = np.concatenate(parts)
    return y / (np.abs(y).max() + 1e-9) * 0.9


def say(name, style, text, speed=1.0):
    with engine():
        y = synth(text, style, speed)
    os.makedirs(VOICE, exist_ok=True)
    path = os.path.join(VOICE, name + ".wav")
    sf.write(path, y, 48000, subtype="PCM_16")
    print("saved", path, "%.2f s" % (len(y) / 48000), flush=True)
    return path


def main(a):
    if a == ["--list"]:
        sys.stdout.reconfigure(encoding="utf-8")  # Japanese names, also when the output goes to a file
        with engine():
            for sp in json.loads(call("/speakers")):
                print(sp["name"], "|", ", ".join("%s=%d" % (s["name"], s["id"]) for s in sp["styles"]))
        return
    if not 3 <= len(a) <= 4:
        raise SystemExit(__doc__)
    text = a[2]
    if text.startswith("@"):
        with open(text[1:], encoding="utf-8") as fh:
            text = fh.read().strip()
    say(a[0], int(a[1]), text, float(a[3]) if len(a) > 3 else 1.0)


if __name__ == "__main__":
    main(sys.argv[1:])
