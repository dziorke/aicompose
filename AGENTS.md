# Making music with this engine: instructions for agents

You write a song as a Python script, the engine renders it to WAV, MP3, stems and MIDI, and the person listens and tells
you what to change. The person has the ears and the last word. You have measurements.

If you were asked to change the engine itself, not to make a song, only "Changing the engine" at the end matters.

## Setup, once

1. Python 3.13, a virtual environment and the packages: see [README](README.md#installation). It takes 1 to 2 GB, so ask
   before you install.
2. `python -m aicompose.doctor` shows which instruments work on this computer. Write only for these. Synthesizers and
   electronic drums always work. `--play` tests every instrument with a note, `--json` is for programs.
3. If a sound that the song needs is missing, name the library and its terms, and ask before you download it (all of them
   together are about 4 GB). Some pages need a person and a browser. Libraries belong in `libs/` in this folder or in the folder named by
   `AICOMPOSE_LIBS`.

Your shell may forget settings between commands. Use the full path of the environment's Python, and set variables in the
same command that needs them. Work in a folder for the songs outside this repository: `out/`, `stems/`, `midi/` and
`cache/` are created in the current folder, and every command below must run there.

## The loop

1. **Ask**, in one message and only for what is not clear yet: mood, genres, length, references, what must not be in it.
2. **Plan.** Show the sections with bars, start times, keys, tempos and instruments, and what happens in each. Length of a
   section in seconds = bars x beats per bar x 60 / BPM. **Wait until the person agrees.**
3. **Write** `<song>_v1.py` with `Song("<song>_v1", ...)`. Notation: [README](README.md#writing-a-song-by-hand); every
   function, range and option: [docs/writing-a-song.md](docs/writing-a-song.md). Read
   [docs/mixing-lessons.md](docs/mixing-lessons.md) before your first mix.
4. **Preview** the most important section and repair errors:
   `python -m aicompose.preview <song>_v1.py --section drop` (or `--bars 8-11`, `--time 1:23`)
5. **Render** everything: `python <song>_v1.py`. A long song takes minutes; run it in the background, one at a time.
6. **Analyze**: `python -m aicompose.analyze <song>_v1` (also `--json`, `--lead <stem>`). Read the level table and act on
   every warning, or know why it is meant. Look at the picture it saves if you can see images.
7. **Hand over**: the path of the MP3, the measurements that matter, and two or three places with times where the person
   should listen, with a question for each. Say what you are unsure about.
8. **Fix by time.** For "at 1:23 it is too loud", first look: `python -m aicompose.analyze <song>_v1 --at 1:23` shows
   section, bar and what plays there. Take the remark literally and change only what it is about. Copy the script to
   `<song>_v2.py`, change the name in `Song(...)` too, preview that place, render, analyze, and say what is different.

For an open question of taste, offer two or three variants (`_v2a`, `_v2b`) that differ in one decision each.

## Rules

- **You cannot hear.** Say so when it matters. Never write that something sounds good. Report measurements as
  measurements ("the lead is 5 dB below the drums") and guesses as guesses.
- **Never overwrite a version the person has heard.** New version, new name, in the file and in `Song(...)`.
- **Do not start the next big step on your own**: a new song, downloads, installations. A fix that was asked for needs no
  second question.
- **References are styles, not sources.** Describe tempo, instruments, density and mood. Never copy a melody, a riff or
  lyrics, and never cut audio out of someone's recording. Speech comes from a speech program or from the person.
- **Check the credits before publishing.** The drum kit and VOICEVOX voices require credit; every library has its terms.
  Start from the [credit block](README.md#credits-and-licences), keep only what the song uses, give it to the person.
- **Report honestly.** Do not claim a render or a check that you did not run.

## The shape of a script

```python
from aicompose import instruments as I, mix as X, synth as Y
from aicompose.score import melody
from aicompose.song import Song

song = Song("night_drive_v1", key="Am", tempo=100, sections=[("intro", 0, 4), ("drop", 4, 8)])
kick = song.track("kick", "drums", midi_note=36)            # 1. tracks and notes, time in beats
bass = song.track("bass", "synth_bass")
lead = song.track("lead", "lead")
for bar in range(4, 12):
    for b in range(4):
        kick.add(song.beat(bar) + b, 1, 36, 115)            # beat, length, MIDI pitch, velocity
        bass.add(song.beat(bar) + b + .5, .5, 33, 100)
for section in ("intro", "drop"):
    melody("A4:2 C5:1 B4:1 E5:4", song.start(section), lead)

k = song.play(lambda i, note, seconds: Y.dnb_kick(seed=i), "kick")                  # 2. sound
b = song.play(lambda i, note, seconds: Y.sub_bass(note.pitch, seconds), "bass")
l = song.play(lambda i, note, seconds: Y.soft_lead(note.pitch, seconds), "lead")
l = l + 0.3 * X.reverb(l)                                   # reverb() returns only the reverb

song.set_reference(k, "drop")                               # 3. levels, relative to the drums
song.finish({"kick": k, "bass": song.at(b, -5, "drop"), "lead": song.at(l, -6, "drop")}, lead=["lead"])
```

With libraries, `I.drum_kit(song, "drums")`, `I.rhythm_guitars(song, "gtr_left", "gtr_right")`, `I.piano(song, "piano")` and
others return finished stems. This is only a frame: a song needs an arrangement that develops, transitions and variation.

## Common mistakes

- **Bars and beats mixed up.** `Track.add`, `melody` and `grid` want beats: `song.beat(bar)`, `song.start("drop")`. Bars count
  from 0, and notes after the last bar are not planned for.
- **`at()` names a section in which the instrument does not play.** The error lists where it plays.
- **Two sounds added inside one `play` function.** Their lengths differ. Call `song.play` twice and add the results.
- **The same level everywhere.** Shape stems with `song.env([("intro", 3), ("drop", 0)])`, in dB.
- **Every hit the same.** Pass `seed=i` to synthesized sounds and vary the velocities.
- **A 4/4 melody over a 7/8 riff.** It sounds like two songs. Write the phrase in the meter of the riff.
- **Sections glued together.** Prepare each change: a drum fill, a riser, a bar of quiet, a tempo change over two bars.
- **Notes outside the range of a sampler**, and drum pitches the kit does not have (the log warns). The ranges are in the
  reference.
- **Doubled rhythm guitar as one track.** It needs two tracks with the same riff.
- **`X.put` with your own times.** Use `song.put(buffer, beat, sound)`, otherwise previews contain sounds from other places.
- **A preview taken for the final mix.** The balance between the stems is close to the full song; the overall loudness and
  details can differ. Compare stems within one preview and judge the full render.
- **MIDI taken for the song.** It holds the notes without the sound.

## What you cannot do here

Sing: there is only speech. Judge beauty, groove or whether a sound is annoying: ask. Make real instruments without the
libraries. Copy the sound of a particular recording.

## Changing the engine

The same script must give the same bytes as before, unless a changed sound was asked for: render one script before and
after and compare the files. No songs, samples or models in this repository. See [docs/how-it-works.md](docs/how-it-works.md).
