---
name: make-music
description: Compose and render original music with AICompose - songs, instrumentals, beats, game music, soundtracks, seamless loops, layers for adaptive music, sets of related themes, jingles - as WAV, OGG, MP3, stems and MIDI, and revise them from the person's feedback. Use when someone asks to make, write, compose or produce a song, track, beat, loop, theme, soundtrack or background music for a game, video or podcast, or to change a song made this way ("at 1:23 the guitar is too loud").
---

# Make music

Songs are Python scripts that AICompose renders. The full instructions are in one file, `AGENTS.md` in the
engine's folder. Read it before you do anything else and follow it.

- Engine folder: not recorded
- Python: not recorded

If the two lines above say "not recorded", or the folder does not exist:

1. Look for the engine: `python -c "import aicompose; print(aicompose.__file__)"`. `AGENTS.md` is one folder
   above the printed package folder. If you are inside the repository, it is in the root.
2. If it is not installed, tell the person that it needs 1 to 2 GB of disk space (mostly PyTorch) and Python 3.13, and
   ask before you install it. The steps are in the README of https://github.com/dziorke/aicompose.
3. Then run `python -m aicompose.install_skill` with the engine's Python. It records both places here.

Use the recorded Python for every command, and write songs into the person's folder, not into the engine's.
