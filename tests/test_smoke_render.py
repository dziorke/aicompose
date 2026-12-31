# SPDX-License-Identifier: GPL-3.0-or-later
"""smoke_render.py: its checks reject bad files, and its render passes them. Needs no sound library.

    python tests/test_smoke_render.py
"""
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
import soundfile as sf

import smoke_render

RATE = 48000


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        tone = 0.2 * np.sin(2 * np.pi * 220 * np.arange(5 * RATE) / RATE)
        broken = tone.copy()
        broken[100] = np.nan
        for name, audio, expected in (("good", tone, []), ("short", tone[:RATE], ["too short"]),
                                      ("silent", 0 * tone, ["silent"]), ("clipped", np.clip(10 * tone, -1, 1), ["clipped"]),
                                      ("nan", broken, ["NaN or infinity"])):
            path = tmp / f"{name}.wav"
            sf.write(path, audio, RATE, subtype="FLOAT")
            assert smoke_render.check(str(path)) == expected, (name, smoke_render.check(str(path)))
        assert smoke_render.check(str(tmp / "none.wav")) == ["missing"]

        script = Path(smoke_render.__file__)
        r = subprocess.run([sys.executable, str(script), str(tmp / "song")], cwd=tmp, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        assert (tmp / "song" / "out" / "smoke_render.wav").is_file(), r.stdout
    print("ok")


if __name__ == "__main__":
    main()
