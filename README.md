# AICompose

*Your AI agent writes, plays and mixes the song. You decide how it sounds.*

Say the name out loud: "AI compose" and "I compose" sound almost the same, and that is how this music tool works.

**Make your coding agent write songs for you.** You say what you want to hear. Your agent (Claude Code, Codex, Cursor or
another one that can edit files and run commands) composes the song as a script, renders it with this engine, measures
the result and changes it until you like it. You get a finished recording (WAV and MP3), stems and MIDI, and every note
stays editable.

It is for people who want their own music and like to give directions, without having to know a music program or Python.
An example of how it goes:

> **You:** A dark synthwave track, about three minutes. Slow start, big ending.
>
> **Agent:** Plan: A minor, 92 BPM, 64 bars, 2:47. Intro 0:00, verse 0:21, build-up 1:03, drop 1:23, outro 2:26. Only
> synthesizers and drums in the intro, the lead melody enters in the drop. Shall I start?
>
> **You:** Yes. ... Nice, but at 1:23 the lead is too loud.
>
> **Agent:** That is the start of the drop; the lead was 3 dB above the drums there. I lowered it by 4 dB. The new version is
> `out/night_drive_v2.mp3`, version 1 is still there.

The agent cannot hear. It works with measurements and your ears decide, so expect a few rounds. An album was made this way:
Claude wrote the code, Filip listened and directed ([how it was made](#how-it-was-made)).

- [Start with an agent](#start-with-an-agent)
- [Compared with prompt-to-audio generators](#compared-with-prompt-to-audio-generators)
- [What it needs](#what-it-needs) and [installation](#installation)
- [Sound libraries](#sound-libraries)
- [Writing a song by hand](#writing-a-song-by-hand)
- [Commands and settings](#commands-and-settings)
- [How it works](#how-it-works)
- [Common problems](#common-problems)
- [Credits and licences](#credits-and-licences)
- [How it was made](#how-it-was-made)

More: [instructions for agents](AGENTS.md), [full reference for songs](docs/writing-a-song.md),
[how it works](docs/how-it-works.md), [mixing lessons](docs/mixing-lessons.md).

## Start with an agent

1. Get this repository: `git clone https://github.com/dziorke/aicompose.git`
2. Open the folder `aicompose` in your agent and write:

   > Read AGENTS.md, set yourself up and tell me which sounds work here. Then I want a song: ...

That is all. The agent installs the Python packages (1 to 2 GB, it should ask you first) and runs
`python -m aicompose.doctor`, which lists the instruments that work on your computer. Synthesizers and electronic drums work
at once. For real guitars, drums, strings and others you add free [sound libraries](#sound-libraries) when you want them; a few
of the pages need a click by a person.

Agents that read `AGENTS.md` or `CLAUDE.md` by themselves find the instructions without being told; for others the sentence
above is enough.

**From any folder in Claude Code:** after the installation run

```
python -m aicompose.install_skill
```

This puts the skill `make-music` into `~/.claude/skills`, with the place of this repository written into it. From then on a
request such as "make me a lo-fi beat for studying" is enough. `--to my-project/.claude/skills` installs it for one project only.

Good requests name the mood, the genres, the length and what you do not want. Good corrections name a time: "from 2:10 the strings
cover the piano".

## Compared with prompt-to-audio generators

| | This engine with an agent | A generator that turns a prompt into audio |
|---|---|---|
| Changes | one note, one instrument or one bar; the rest stays as it is | often a new generation, or an edit of the finished audio |
| What you get | WAV, MP3, stems, MIDI and the script | usually audio; some also offer stems or MIDI |
| Time | minutes for a render, several rounds until it is good | often a result within a minute or so |
| Singing | none, only speech from separate speech programs | many can sing |
| Real instruments | need sound libraries that you download | included |
| Sound sources | known, each with its terms | depends on the service |
| Where it runs | on your computer; the agent itself is usually an online service | usually online |
| Quality | depends on your agent and on your ears | depends on the model |

If you want a sung pop song in a minute, use a generator. This is for music that you want to shape, keep and take apart.

## What it needs

- 64-bit Python 3.13 or newer. Developed and tested on Windows; other systems should work but are untested.
- An agent that can edit files and run commands, or some knowledge of Python.
- Disk space: 1 to 2 GB for the Python packages (most of it is PyTorch) and up to about 4 GB for all sound libraries.
  The synthesizers work without any library.
- Memory: the whole song is kept in memory. A 10-minute song with many stems can use 15 GB or more, a one-minute song
  far less.
- Time: a synthesizer song of 3 minutes rendered in 20 seconds on a desktop computer (Ryzen 7 9800X3D), a dense
  12-minute song with guitars in about 4 minutes. An older laptop needed about 11 minutes for 10 minutes of music.
- A graphics card is optional. With a CUDA version of PyTorch the guitar amplifiers ran about 24 times faster than on
  the processor; everything else runs on the processor.

## Installation

Your agent can do this for you.

```
git clone https://github.com/dziorke/aicompose.git
cd aicompose
py -3.13 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m pip install -e .
```

On Linux or macOS use `python3.13 -m venv .venv` and `source .venv/bin/activate`. The last command makes
`import aicompose` work from any folder.

On Linux, pip installs the large CUDA version of PyTorch. For the small processor version, run this before the
requirements: `python -m pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cpu`.

## Sound libraries

Put the libraries into one folder and tell the engine where it is:

```
set AICOMPOSE_LIBS=D:\sounds            (Windows, cmd)
$env:AICOMPOSE_LIBS = "D:\sounds"       (Windows, PowerShell)
export AICOMPOSE_LIBS=~/sounds          (Linux, macOS)
```

Without this variable the engine looks into `libs/` in the current folder, then into `libs/` in this repository, so that is
the simplest place. You only need the libraries of the instruments that you use. The folder names must match exactly.
`python -m aicompose.doctor` shows what is found and where the missing files belong.

| Sound | Where to get it | Place in the library folder | Terms |
|---|---|---|---|
| Electric guitar | [METAL-GTX](https://unreal-instruments.wixsite.com/unreal-instruments/metal-gtx) by Unreal Instruments | `UI_METAL-GTX/Samples/Sus_Down/` and the folders next to it | free to use, credit not required |
| Bass guitar | [Standard Bass V2](https://unreal-instruments.wixsite.com/unreal-instruments/standard-bass) by Unreal Instruments | `Ui_Standard_Bass_V2/Samples/Sus_Down/` and the folders next to it | as above |
| Drum kit | [MuldjordKit, SFZ edition](https://github.com/sfzinstruments/DrumGizmo.MuldjordKit) | `DrumGizmo.MuldjordKit/DrumGizmo/MuldjordKit/Samples/` | CC BY 4.0, **credit required** |
| Orchestra, piano, organ, percussion | [VSCO 2 Community Edition](https://github.com/sgossner/VSCO-2-CE) | `VSCO-2-CE/Strings/`, `Brass/`, `Keys/`, `Percussion/` | CC0 |
| Guitar amplifiers | [NAM_models](https://github.com/pelennor2170/NAM_models) | `NAM_models/`: `Helga B 6505+ Red ch - MXR Drive.nam` (rhythm) and `Helga B 5150 BlockLetter - Boosted.nam` (lead) | GPL-3 |
| Guitar cabinets | [Kalthallen Cabs](https://shop.kalthallen.de/?page_id=423) impulse responses | `kalthallen/KalthallenCabsIR/Kalthallen IRs/*.wav` | donationware, do not redistribute |
| Solo violin | [University of Iowa MIS, Violin 2012](https://theremin.music.uiowa.edu/MISviolin2012.html) | `iowa_violin/Violin.arco.ff.sulA...aif`, then run `python -m aicompose.prep_violin` | free to use |
| Trumpet, alto saxophone, pizzicato double bass | [University of Iowa MIS](https://theremin.music.uiowa.edu/MIS.html), Pitches 2012, dynamics ff | `iowa_bigband/trumpet/Trumpet.vib.ff...aif`, `altosax/AltoSax.NoVib.ff...aif`, `bass_pizz/Bass.pizz.ff.sulE...aif`, then run `python -m aicompose.prep_bigband` | free to use |
| Classical guitar, short saxophone notes | [Philharmonia sound samples](https://philharmonia.co.uk/audio-sound-samples/) ([mirror](https://github.com/skratchdot/philharmonia-samples)) | `philharmonia_guitar/guitar_*.mp3`, `philharmonia_sax/saxophone_*.mp3` | free in your music, do not redistribute the samples |
| Church organ | [FreePats Church Organ Emulation](https://freepats.zenvoid.org/Organ/pipe-organ.html), SFZ edition | `freepats_organ/<unpacked folder>/` with the `.sfz` file and `samples/` | CC0 |
| Tubular bells | [FreePats Tubular Bells](https://freepats.zenvoid.org/ChromaticPercussion/tubular-bells.html), FLAC edition | `freepats_bells/` | CC0 |
| Vocal chops | ["Japanese female alien/robot vocal SFX"](https://opengameart.org/content/japanese-female-alienrobot-vocal-sfx) on OpenGameArt, joined into one file, or any vocal recording | `ogavocal/jp_vocal_sfx.wav` | CC0 |

Read the terms on the author's page before you publish anything; they can change. Never put these files into a public
repository.

Speech is optional and made by separate programs:

- **eSpeak NG** (robotic): install it from its [project page](https://github.com/espeak-ng/espeak-ng). GPL-3.
- **VOICEVOX** (Japanese characters): unpack the engine from the [project page](https://voicevox.hiroshiba.jp/) so that
  `voicevox/windows-cpu/run.exe` exists in the library folder. A published song needs the credit
  `VOICEVOX:<character>`, and every character has its own terms.
- **[Kokoro](https://huggingface.co/hexgrad/Kokoro-82M)** (natural English): `pip install kokoro soundfile scipy` in a
  separate Python 3.12 environment. Activate that environment and run `python -m aicompose.voice` in the folder of
  this repository. Apache 2.0.

## Writing a song by hand

A song is a normal Python file, kept anywhere outside this repository. This is what your agent does, and you can do it yourself or change what it wrote.
It goes through five steps. The snippets show the
notation of each step; the [full reference](docs/writing-a-song.md) lists everything.

### 1. Sections and tempo

```python
from aicompose.song import Song

song = Song("my_song_v1", key="Em", sections=[("intro", 0, 4), ("drop", 4, 8)],
            tempo=[(0, 100), (3, 100, 140), (4, 140)])
```

A section is `(name, first bar, number of bars)`. Bars count from 0. A tempo entry is `(bar, bpm)`, or
`(bar, from, to)` for a change that lasts until the next entry. Time inside a song is measured in beats (quarter notes);
`song.start("drop")` is the first beat of a section.

### 2. Notes

Every instrument has a track: `song.track(name, kind)`. The kind decides the MIDI sound: `drums`, `guitar`,
`clean_guitar`, `bass`, `synth_bass`, `violin`, `strings`, `choir`, `brass`, `piano`, `lead`, `pad` and others.

**Melodies** are a line of `NOTE:LENGTH` or `NOTE:LENGTH:ORNAMENTS`; `r` is a rest:

```python
from aicompose.score import melody
melody("E5:1 G5:.5 F#5:.5 B5:2:v r:1 A5:1:b2", song.start("drop"), song.track("lead", "guitar"))
```

Ornaments: `v` vibrato, `V` wide vibrato, `b1` `b2` `b3` bend up by that many semitones, `rb2` release of a bend,
`h` hammer-on, `p` pull-off, `s` slide, `so` slide out, `t` tremolo picking, `a` accent, `q` quieter. Join them with
commas: `v,so`.

**Riffs** are a grid; every token is one sixteenth:

```python
from aicompose.score import grid
grid("X - x x X - . x x x X - - - x x", song.start("drop"), track, chords=["E2", "G2"], pedal="E2")
```

`X` next chord of the list, `x` palm mute on the pedal note, `-` hold, `.` silence, `o` and `m` open and muted single
notes from `line=[...]`, `d` dead note. Rhythm guitar needs two tracks with the same riff, one for each side.

**Single notes**: `track.add(beat, length, pitch, velocity)`, with pitches as MIDI numbers (C4 = 60). Drum pitches:
36 and 35 kick, 38 snare, 42 closed and 46 open hi-hat, 48 47 45 41 toms from high to low, 51 and 59 ride, 49 and 57
crash, 52 china. The usual Python loops make beats:

```python
for b in range(32):
    drums.add(song.start("drop") + b, 1, 36 if b % 2 == 0 else 38, 115)
```

### 3. Sound

Ready instruments turn a track into stereo audio with the usual processing:

```python
from aicompose import instruments as I
kit = I.drum_kit(song, "drums")
guitars = I.rhythm_guitars(song, "gtr_left", "gtr_right")
```

Available: `drum_kit`, `layered_snare`, `cymbals`, `rhythm_guitars`, `lead_guitar`, `clean_guitar`, `bass_guitar`,
`string_section`, `brass_section`, `piano`.

`song.play` renders everything else: a sampler object, or a synthesizer function called for every note with its index,
the note and its length in seconds:

```python
from aicompose import synth as Y
from aicompose.engines_solo import ViolinEngine
violin = song.play(ViolinEngine(), "violin")
bass = song.play(lambda i, note, seconds: Y.sub_bass(note.pitch, seconds), "sub")
```

### 4. Mix and export

Effects are functions on arrays. `X.reverb` returns only the reverb, so you add it:

```python
from aicompose import mix as X
violin = X.pb([X.HighpassFilter(200)], violin)
violin = violin + 0.3 * X.reverb(violin, room=0.9)
bass = bass * X.pump(song.times("kick"), song.n)         # the bass makes room for every kick
```

Then set the levels. Choose a reference (usually the drums in the loudest section) and place every other stem relative
to it, in decibels, in a section **where that instrument plays**:

```python
song.set_reference(kit, "drop")
stems = {"drums": kit,
         "guitars": song.at(guitars, -3, "drop"),
         "violin": song.at(violin, -5, "drop") * song.env([("intro", 3), ("drop", 0)])}
song.finish(stems, lead=["violin"], duck=["guitars"], target_lufs=-9.5)
```

`env` is volume automation per section in decibels. `finish` balances left and right, lowers the `duck` stems a little
in the middle band while a `lead` stem plays, masters the sum and writes the files.

Good starting levels: bass -4 to -5, rhythm guitars -3, a lead -4 to -7, strings and pads -9 to -12, effects -12 to -18.

### 5. Render and check

```
python -m aicompose.preview my_song.py --section drop
python my_song.py
python -m aicompose.analyze my_song_v1 --lead violin
```

The first command renders only one part (`--section`, `--bars 8-11` or `--time 1:23`) into `out/previews/`, so you can check a
change quickly. The balance between the stems is close to the full song; the overall loudness and details can differ.

The second command renders everything and writes these files into the current folder. Files of the same name are overwritten, so change the name
of the song for every version that you want to keep.

| File | Content |
|---|---|
| `out/my_song_v1.wav`, `.mp3` | the finished song, 48 kHz 24 bit and 320 kbps |
| `stems/my_song_v1/*.flac` | every stem before mastering |
| `midi/my_song_v1.mid` | the notes, tempo map and section markers (no sound) |
| `cache/my_song_v1_*` | data for `analyze`; safe to delete, large for long songs |

The third command measures loudness, true peak, the level of every stem in every section and silent gaps, and saves a
spectrogram. It warns about stems that are inaudible or far too loud where they play, about gaps and about clipping.
`--at 1:23` shows what plays at that time.

## Commands and settings

| Command | What it does |
|---|---|
| `python -m aicompose.doctor [--play] [--json]` | shows which libraries, amplifier models, voices and instruments work here; `--play` tests each with a note |
| `python my_song.py` | renders your song |
| `python -m aicompose.preview <script> --section <name>` | renders one part; also `--bars 8-11`, `--time 1:23`, `--time 1:20-1:32`, `--json`, `--no-mp3` |
| `python -m aicompose.analyze <name> [--lead <stem>] [--json]` | measures a finished render and prints warnings |
| `python -m aicompose.analyze <name> --at 1:23` | shows section, bar and stems at a time |
| `python -m aicompose.install_skill [--to <folder>]` | installs the Claude skill |
| `python -m aicompose.mp3 [name ...]` | makes MP3 files from `out/*.wav`; without names only missing or outdated ones |
| `python -m aicompose.prep_violin` | cuts the Iowa violin recordings into notes |
| `python -m aicompose.prep_bigband` | trims the Iowa trumpet, saxophone and bass recordings |
| `python -m aicompose.nam_amp <file.nam>` | checks that an amplifier model is read correctly |
| `python -m aicompose.espeak <name> "<text>" [voice] [words per minute] [pitch 0-99]` | speech with eSpeak NG |
| `python -m aicompose.voicevox --list` | VOICEVOX characters and style numbers |
| `python -m aicompose.voicevox <name> <style> "<text>" [speed]` | speech with VOICEVOX; `@file.txt` reads the text from a file |
| `python -m aicompose.voice <name> "<text>" [voice] [speed]` | speech with Kokoro |

Speech is saved as `voice/<name>.wav`.

Settings are environment variables. Set them before you start Python.

| Variable | Default | Meaning |
|---|---|---|
| `AICOMPOSE_LIBS` | `libs/` in the working folder, else in this repository | sound libraries |
| `AICOMPOSE_HOME` | current folder | working folder for `out/`, `stems/`, `midi/`, `voice/`, `cache/` |
| `AICOMPOSE_NAM_DEVICE` | `auto` | `cpu`, `cuda` or `auto` (CUDA if available) for the guitar amplifiers |
| `AICOMPOSE_MIX_VARIANT` | `3` | `0` plain, `1` brighter, `2` more dynamic and 3 dB quieter, `3` brighter and more dynamic |
| `AICOMPOSE_VOICEVOX` | `<libs>/voicevox/windows-cpu/run.exe` | the VOICEVOX engine |
| `AICOMPOSE_ESPEAK` | found automatically | the eSpeak NG program |

## How it works

```
notes (score) -> samplers and synthesizers -> amplifiers, EQ, reverb -> levels, automation, ducking -> master -> files
```

1. The score is plain data: tracks with notes in beats, and a tempo map that turns beats into seconds.
2. Samplers pick a recording by pitch, velocity and playing technique, never the same one twice in a row, and read it at
   a variable speed. Bends, slides and vibrato are a pitch curve. Synthesizers calculate each note with numpy.
3. Guitars and bass are recorded without an amplifier. Neural models of real amplifiers and impulse responses of real
   cabinets give them their sound.
4. Stems are calibrated by measurement, not by faders: "3 dB below the drums in the drop".
5. The master compresses lightly, sets the loudness and limits the true peak to -1 dBTP.

Details: [how it works](docs/how-it-works.md).

## Common problems

- **`no samples: <folder>`**: the library is missing or in a differently named folder. The message shows the place the
  engine looks at. Run `python -m aicompose.doctor`, check `AICOMPOSE_LIBS` and the table above.
- **`calibration in an empty section`**: `song.at` measures an instrument in a section where it does not play. The
  message lists the sections in which it plays.
- **The song is quieter than `target_lufs`**: the default mix variant 3 aims 3 dB lower on purpose, so -9.5 asks
  for -12.5 LUFS. The limiter takes a little more when the drums are much louder than the rest (a short test song with
  the levels above came out at -13.3). Ask for a higher value or set `AICOMPOSE_MIX_VARIANT=1`.
- **One instrument is too loud in one section**: look at the table that `analyze` prints and correct it with `song.env`.
- **Out of memory**: render one song at a time and close other programs.
- **Rendering is slow**: on the processor the guitar amplifiers take most of the time. While you write, use
  `python -m aicompose.preview`.
- **A note sounds wrong at the edge of the range**: samplers stretch the nearest recording. Stay inside the ranges in the
  [reference](docs/writing-a-song.md#samplers).
- **`No module named aicompose`**: activate the environment and run `python -m pip install -e .` in this repository.
- **Japanese text arrives damaged at VOICEVOX**: save it as a UTF-8 file and pass `@file.txt`.

## Credits and licences

Copyright (C) 2026 Filip.

This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
version. It comes without any warranty. The full text is in [LICENSE](LICENSE).

The licence covers the program, not the music you make with it. The sound libraries, amplifier models and voices keep
their own terms, listed in the table [above](#sound-libraries). If your song uses the drum kit or a VOICEVOX voice, you
must credit them. A credit block that fits most songs:

```
Drums: MuldjordKit by Lars Muldjord, CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)
Voice: VOICEVOX:<character>
Guitar and bass: METAL-GTX, Standard Bass (Unreal Instruments)
Amplifier models: Neural Amp Modeler, models by Helga B; cabinets: Kalthallen Cabs
Orchestra: VSCO 2 Community Edition (Versilian Studios, CC0)
Violin, trumpet, saxophone, double bass: University of Iowa Electronic Music Studios
Classical guitar, saxophone: Philharmonia Orchestra sound samples
Organ, bells: FreePats (CC0)
```

Built on [NumPy](https://numpy.org), [SciPy](https://scipy.org), [soundfile](https://github.com/bastibe/python-soundfile),
[Pedalboard](https://github.com/spotify/pedalboard) (GPL-3),
[Neural Amp Modeler](https://github.com/sdatkinson/neural-amp-modeler) (MIT), [PyTorch](https://pytorch.org),
[pyloudnorm](https://github.com/csteinmetz1/pyloudnorm), [mido](https://github.com/mido/mido),
[lameenc](https://github.com/chrisstaite/lameenc) and [Matplotlib](https://matplotlib.org).

## How it was made

The engine grew out of the work on an album of coded music. The songs and the code were written with Claude, an AI model by
Anthropic, under the direction of Filip. The commands `doctor` and `preview` came after the album. Filip chose the music, listened to every version and judged it by ear; the AI cannot hear,
so it worked with measurements and with these notes. What the listening taught us is collected in the
[mixing lessons](docs/mixing-lessons.md).
