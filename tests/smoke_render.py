# SPDX-License-Identifier: GPL-3.0-or-later
"""Renders a few seconds of music with synthesizers only (no sound library, no voice model) and checks the file.

    python tests/smoke_render.py [folder]

The files go into the given folder (out/, stems/, midi/ and cache/ in it), without one into the usual working folder.
It exits with code 1 if the render is missing, too short, silent, clipped or contains NaN.
"""
import os
import sys

import numpy as np
import soundfile as sf

NAME = "smoke_render"
MIN_SECONDS = 4.0              # two bars at 120 BPM
MIN_RMS = 0.01                 # -40 dBFS
CLIP = 0.999


def problems(audio):
    """What is wrong with a signal, as a list of words."""
    if not np.isfinite(audio).all():
        return ["NaN or infinity"]
    found = []
    if audio.size == 0 or np.sqrt(np.mean(np.square(audio))) < MIN_RMS:
        found.append("silent")
    if audio.size and np.abs(audio).max() >= CLIP:
        found.append("clipped")
    return found


def check(path):
    """What is wrong with a rendered file; an empty list if nothing is."""
    if not os.path.isfile(path):
        return ["missing"]
    audio, rate = sf.read(path)
    short = ["too short"] if len(audio) < MIN_SECONDS * rate else []
    return short + problems(audio)


def render():
    """Renders the test song and returns the path of the WAV."""
    from aicompose import synth as Y
    from aicompose.song import Song

    song = Song(NAME, sections=[("a", 0, 2)], tempo=120, tail=1.0)
    kick, bass = song.track("kick", "drums"), song.track("bass", "synth_bass")
    for beat in range(8):
        kick.add(beat, 0.5, 36, 115)
        bass.add(beat + 0.5, 0.5, 40 if beat < 4 else 43, 100)
    drums = song.play(lambda i, note, seconds: Y.kick808(), "kick")
    low = song.play(lambda i, note, seconds: Y.sub_bass(note.pitch, seconds), "bass")
    song.set_reference(drums, "a")
    master, stems, _ = song.mixdown({"kick": drums, "bass": song.at(low, -4, "a")}, target_lufs=-14)
    # checked before writing: a 24 bit file cannot hold NaN
    for name, audio in [("master", master), *stems.items()]:
        if not np.isfinite(audio).all():
            raise SystemExit(f"FAILED: NaN or infinity in {name}")
    return song.export(master, stems)


def main():
    if len(sys.argv) > 1:
        os.environ["AICOMPOSE_HOME"] = os.path.abspath(sys.argv[1])   # before aicompose is imported
    path = render()
    found = check(path)
    mp3 = path[:-4] + ".mp3"
    if not os.path.isfile(mp3) or os.path.getsize(mp3) == 0:
        found.append("no MP3")
    if found:
        raise SystemExit(f"FAILED: {path}: {', '.join(found)}")
    print(f"ok: {path}")


if __name__ == "__main__":
    main()
