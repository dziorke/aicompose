# Writing a song: full reference

The [README](../README.md#writing-a-song-by-hand) explains the steps. This page lists everything you can use.
Every function with its arguments, defaults and units (beats or seconds): [signatures](signatures.md).

## Song

`Song(name, sections, tempo, title=None, key=None, meters=((0, (4, 4)),), tail=8.0)`

| Argument | Meaning |
|---|---|
| `name` | file name of the render |
| `sections` | list of `(name, first bar, number of bars)`; names must be unique |
| `tempo` | one BPM value, or a list of `(bar, bpm)` and `(bar, from, to)`; the first entry is at bar 0, and a change must be followed by another entry |
| `key` | key for the MIDI file, for example `"Em"` or `"F#m"` |
| `meters` | list of `(bar, (numerator, denominator))`, for example `[(0, (4, 4)), (16, (7, 8))]` |
| `tail` | seconds after the last bar, for reverb and ringing notes |

Length of the file = bars x beats per bar x 60 / BPM, summed over the sections, **plus up to `tail`**. Silence at the end is
cut half a second after the last sound, so `tail=8` is a limit and not a fixed addition.

| Method | Result |
|---|---|
| `beat(bar)`, `start(section)` | first beat of a bar or section |
| `sec(beat)`, `dur(note)`, `window(section)` | times in seconds |
| `track(name, kind, **params)` | a new track; `song.tracks[name]` finds it again |
| `times(*tracks)` | start times of all notes, for `mix.pump` |
| `play(source, track, pan=0)` | stereo audio of a track, from a sampler or a function `f(index, note, seconds)` |
| `zeros()`, `put(buf, beat, y, pan, gain)` | an empty stereo buffer, and placing one mono sound in it |
| `fit(x)`, `cut(x, section)` | audio in the length of the song, or only one section of it |
| `set_reference(x, section)` | sets the level that `at` refers to |
| `at(x, db, section)` | the signal, scaled to a level relative to the reference (see [Levels](#levels)) |
| `env([(section or beat, db), ...])` | gain curve; multiply a stem by it |
| `finish(stems, ...)` | mix, master and export |
| `mixdown(stems, ...)`, `export(master, stems)`, `export_midi()` | the same in separate steps |

Options of `finish`: `lead` and `duck` (lists of stem names), `duck_db=-3`, `target_lufs=-9.5`, `tilt` (a list of filters
for the master), `fade=2.0` (seconds at the end), `pre_master` (a function applied to the sum before mastering, for
example a tape effect), `mp3=True`, `loop=False`, `layers` and `ogg` (see [Loops and layers](#loops-and-layers-for-games)).

All audio is a numpy array at 48 kHz: `(2, n)` for stereo, `(n,)` for mono.

## Levels

`song.set_reference(kit, "drop")` measures the drums **in the drop** and remembers that one level. `song.at(x, -6, "build")` then
does two things: it measures `x` in the build, and scales it so that this measurement is 6 dB below **the drums of the drop**.
The section in `at` says where the instrument is measured, not what it is compared with.

Example: a snare roll that plays only in the build.

```python
song.set_reference(kit, "drop")
roll = song.at(roll, -6, "build")       # 6 dB below the drums of the drop, whatever else plays in the build
```

If the build is quieter than the drop, -6 can be the loudest thing in it. Compare it there with the table of `analyze`, and
choose a lower number if it should sit inside the build.

`at` measures the average while the sound rings, tail included. A single hit (impact, crash, clap) is therefore louder at its
start than the number says. `analyze` lists such hits separately, at their loudest moment.

How loud a lead has to be against the drums depends on the song. -4 to -7 is a starting point and not a rule that I tested; my
[mixing lessons](mixing-lessons.md) only support making room for it (`lead=`, `duck=`) and checking it in every section.

## Endings

A song that stops at the last bar line sounds cut off. Let the last chord ring into `tail`: write a note in the last bar that is
longer than the bar, and let it fade.

```python
song = Song("my_song_v1", ..., tail=8)                      # room for the ringing
last = song.beat(song.bars - 1)                             # first beat of the last bar
for p in (40, 52, 55, 59):
    pad.add(last, 12, p, 100)                               # three bars long: one in the song, two in the tail
...
pad = pad * song.env([("intro", 0), (last + 4, 0), (last + 6, -6), (last + 8, -14), (last + 10, -24)], ramp=1)
song.finish(stems, fade=3)                                  # the last 3 seconds of the file fade to silence
```

The note plus its release must fit into `tail`: here 8 beats at 120 BPM are 4 seconds. Notes may ring past the last bar, but
should not start after it. Guitars and piano die away by themselves and need no `env`.

## Notes and ornaments

`track.add(beat, length, pitch, velocity=100, art="sus", mods={})`. `score.n("F#4")` turns a name into a MIDI number.

`melody(text, start, track, vel=100, art="sus", transpose=0)` and `grid(pattern, start, track, chords, pedal, line,
step=0.25, vel=108, pm_vel=100, pm_kind="5l", chord_kind="5")` return the beat where they end, so parts can follow each
other. Lengths can be fractions: `E4:1/3`.

A chord in `grid` is a root (`"E2"`) or `("E2", kind)`. Kinds: `5` root, fifth, octave; `5l` root and fifth; `1` root;
`m` minor; `M` major; `add9`.

`art` and `mods` tell a sampler how to play:

| Sampler | `art` | `mods` |
|---|---|---|
| Electric guitar | `sus`, `pm` palm mute, `ho` hammer-on, `po` pull-off, `slide`, `dead` | `bend` and `rbend` (semitones), `vib` (1 = normal), `slide_out`, `long` (long recordings), `pick` (`d` or `u`), `rel` (release in s) |
| Bass | `sus`, `pm`, `slide` | `vib`, `rel` |
| Violin | `sus`, `pizz` | `detache` (new bow), `vib` (0 none, 1 normal, 1.8 wide), `gliss_from` (MIDI pitch), and those of the next row |
| Violin, strings, brass, trumpet, saxophone, double bass, piano | `sus` | `v2` (velocity at the end of the note), `mid` (velocity in the middle), `swell`, `dim`, `rel` (release in s); solo instruments also `leg` (True or False: slurred or not) |
| Classical guitar | `sus`, `harm` | `rel` (longer = let it ring), `offset_s` (delay for strummed chords) |
| Brass section | `sus`, `stac` | see above |
| Timpani | hit, `roll` | |

The ornaments `si` (slide in) and `ph` (pinch harmonic) are accepted and stored in the note, but no sampler plays them yet;
they sound like a normal note.

A bend is written with the pitch it reaches: `A5:1:b2` starts at G5 and goes up to A5.

## Loops and layers for games

```python
song.finish(stems, loop=True)
```

The file then has exactly the length of the bars, to the nearest sample, and repeats without a click or a hole: everything that
sounds after the last bar (reverb, ringing notes) is added to the start. There is no fade at the end. You get `out/<name>.wav`
with loop points, `out/<name>.ogg`, and stems of the same length. Use the WAV or the OGG in the game: MP3 adds silence at the
seam, so that file is only for listening. `analyze` measures the seam and compares it with the other bar lines.

- Write the last bar so that it leads back to the first one, for example with a dominant chord or a fill.
- Start and end with a similar density and the same tempo. A quiet intro belongs into a file of its own, otherwise it comes back
  in every round.
- Write no fade-out and no final chord. Keep `tail` long enough for the reverb; the program says so if it is not.
- A sidechain (`pump`) only follows the kicks that exist, so the tail that comes back at the start is not pumped. In my test this
  changed the loop by -29 dB, which is little; without a sidechain the loop was the same as written-out repeats.

**Layers** are parts of one loop that the game fades in and out while it runs:

```python
song.finish(stems, lead=["melody"], duck=["pad"],
            layers={"calm": ["pad", "bell"], "tension": ["pulse", "hats"], "fight": ["drums", "bass", "melody"]})
```

This writes the complete loop as above, and `out/<name>_layers/calm.wav`, `calm.ogg` and so on: same length, same loop points, all
starting together. Every stem belongs to exactly one layer. No combination clips, whatever volumes from 0 to 1 the game uses. For
that the layers get one common gain and no compressor or limiter, so together they are quieter than the finished loop (3.6 dB in
my test); set the volume in the game. A lead only makes room (`duck`) in its own layer, because the others may be playing without it.

- Write the calm layer first; it must work alone. Then each further layer on top, in the same harmony.
- Do not use `pump` on a calm layer with kicks of a fight layer. It would breathe to drums that nobody hears.

## Samplers

Use them with `song.play(sampler, track)`. `drum_kit` and the other functions in `instruments` already contain theirs.

The ranges are the lowest and highest recorded notes, as names and MIDI numbers (C4 = 60). Outside them the nearest recording is
stretched and sounds wrong the further you go.

| Ready instrument | Range |
|---|---|
| `rhythm_guitars`, `lead_guitar`, `clean_guitar` | F#1 to E6 (30 to 88); palm mutes up to E5 (76) |
| `bass_guitar` | B0 to E4 (23 to 64); the lowest string of a usual bass is E1 (28) |
| `string_section` | C2 to D6 (36 to 86) |
| `brass_section` | A#1 to F5 (34 to 77) |
| `piano` | A0 to C8 (21 to 108) |
| `solo_violin` | G3 to E7 (55 to 100) |
| `trumpet` | E3 to D#6 (52 to 87) |
| `saxophone` (alto) | C#3 to G#5 (49 to 80) |
| `upright_bass`, plucked | C1 to D4 (24 to 62) |
| `drum_kit` | pitches 35 36 37 38 41 42 45 46 47 48 49 51 52 53 55 57 59 |
| `layered_snare` | **only pitch 38**; every other note of the track is ignored |
| `cymbals` | **every pitch except 38**; meant for hi-hats and cymbals: 42 46 49 51 52 57 59 |

So one track with hi-hats and snares can feed both: `I.layered_snare(song, "beat") + I.cymbals(song, "beat")`.

| Sampler | Sound | Range |
|---|---|---|
| `engines.GuitarEngine(channel, seed)` | METAL-GTX without amplifier | F#1 to E6 (30 to 88) |
| `engines.BassEngine(seed)` | Standard Bass without amplifier | B0 to E4 (23 to 64) |
| `engines.DrumEngine(seed)` | all microphones as a dict; use `instruments.drum_kit` | as `drum_kit` |
| `engines.strings_sampler(section)` | `violins` | G3 to D6 (55 to 86) |
| | `violas` | C3 to D6 (48 to 86) |
| | `celli` | C2 to F5 (36 to 77) |
| | `contrabass` | E1 to B3 (28 to 59) |
| `engines.brass_sampler(which, art)` | `horns`; `sus` or `stac` | A1 to F5 (33 to 77) |
| | `trombones`; `sus` or `stac` | A#1 to F4 (34 to 65) |
| `engines.piano_sampler()` | upright piano | A0 to C8 (21 to 108) |
| `engines.organ_sampler()` | loud organ | C2 to C7 (36 to 96) |
| `engines.Timpani()` | timpani, tuned to the nearest drum | roughly A1 to B2 (33 to 47) |
| `engines_solo.ViolinEngine(seed, firm, phrases, joint)` | solo violin, three dynamics | G3 to E7 (55 to 100) |
| `engines_solo.ClassicalGuitarEngine(seed)` | classical guitar | E2 to G#5 (40 to 80) |
| `engines_bigband.iowa(name, layer)` | `trumpet`; layer 1 without, 2 with vibrato | E3 to D#6 (52 to 87) |
| | `altosax`; layers as above | C#3 to G#5 (49 to 80) |
| | `bass_pizz`, plucked double bass | C1 to D4 (24 to 62) |
| `engines_bigband.PhilSax()` | short, sharp saxophone notes | D3 to G6 (50 to 91) |
| `engines_keys.organ_quiet()`, `organ_aeolus()` | quiet organ stop, church organ | C2 to C7 (36 to 96) |
| `engines_keys.tubular_bells()` | tubular bells | C4 to A#5 (60 to 82) |

**Corrected recordings.** Violin, strings, brass, trumpet, saxophone, plucked bass and piano correct the faults of their recordings:
tuning, late starts, uneven levels, holes in long notes, noise below the note. The first time, the engine measures your files (some
seconds) and keeps the numbers in `cache/samples_measured.json`. Files with a wrong name or a hole are left out. So a velocity means
the same loudness on every note, about 0.2 dB per step. Solo violin, trumpet and saxophone slur notes that touch; leave a small gap,
or set `mods={"leg": False}`, for a new bow or tongue stroke.

**The bow of the solo violin.** Slow lines are played softly without any option: a phrase starts a little before the beat and swells,
its notes are joined. A passage of fast notes (the middle one shorter than 0.25 s) keeps a firm bow. A phrase ends at a gap, so a long
line without gaps needs `phrases`:

```python
violin = I.solo_violin(song, "violin",
                       phrases=["theme", song.beat(8)],         # a new phrase starts here although the notes touch
                       firm=[("theme", .1), ("climax", .9)])    # each value is valid until the next one
```

| Option | Meaning |
|---|---|
| `firm` | how hard the bow starts: 0 very soft, 1 firm (a clear start on every new bow). One number, or a list of (section or beat, number). `None`, the default: from the notes, quiet lines softest |
| `phrases` | a list of beats or section names. Or a dict with the touch of each phrase: a number as in `firm`, or `(.26, 7, 1.5)`: attack in seconds, dB below the written loudness at the start, seconds until it is reached |
| `joint` | seconds in which one note changes into the next, normally 0.11; short notes use less |

`firm=1` plays everything as before these options existed. `ViolinEngine(seed, firm=..., phrases=..., joint=...)` takes the same, with
beats only.

These samplers take the options of `player.Player`, for example `strings_sampler("violins", attack=.02, attack_pre=.01, release=.12)`
for fast notes, or `iowa("trumpet", 2, dyn=.24, late=.014)`. The list is in the description of the class in `aicompose/player.py`.

Three functions return sounds instead of samplers; place them with `song.put`: `synth_world.Perc().hit(pitch, velocity)`
(VSCO congas, tambourine, log drums, claves, bass drum), `synth_industrial.metal(kind, velocity)` (`anvil`, `brake`,
`ratchet`) and `engines_keys.vsco_perc(file)`, which is stereo: add it to a buffer directly. `engines_keys.chop_bank(pitches)`
cuts a vocal recording into tuned pieces.

## Synthesizers

Every function takes a MIDI pitch and a length in seconds, unless its description says otherwise, and returns a mono
sound.

- `synth`, leads and pads: `supersaw`, `fm_bell`, `soft_lead`, `saw_lead`, `stab` (a list of pitches), `whistle`,
  `theremin`, `voice_pad`
- `synth`, basses: `sub_bass`, `reese`, `growl`, `psy_bass`, `acid`, `riddim`, `rev_bass`, `screech`
- `synth`, drums: `kick808`, `dnb_kick`, `hc_kick` hardcore, `psy_kick`, `raw_kick` rawstyle, `fc_kick` frenchcore,
  `snare_layer`. `kick_tail(pitch)` gives the tail frequency that fits a chord.
- `synth`, effects: `riser`, `impact`, `zap` (length in seconds), `wind`, `vinyl` (length in samples), `bitcrush`
- `synth_chip`: `pulse`, `triangle`, `chip_noise`, `chip_kick`, `chip_snare`, `chip_hat`, `epiano`, `fb_saw` future bass,
  `clap`, `e_kick`
- `synth_world`: `darbuka`, `cajon`, `castanet`, `palma`, `taiko_layer`, `zurna`, `ney`
- `synth_dark`: `choir`, `sea`, `techno_kick`, `dark_bass`
- `synth_industrial`: `siren`, `blip`, `extratone`, `kick_train`, `kick_tone`, `neuro_fm`, `drone`; and for existing audio
  `glitchify`, `tape_stop`, `robot`, `vocoder`

Pass a different `seed` to repeated sounds (the note index is handy), otherwise every hit is identical.

One `play` call takes one sound per note. To layer two synthesizers, call `song.play` twice and add the results; inside one
function their lengths differ and numpy stops with `operands could not be broadcast`.

## Mixing functions

In `mix`: `pb(chain, x)` runs a list of [Pedalboard](https://spotify.github.io/pedalboard/) effects. `HighpassFilter`,
`LowpassFilter`, `PeakFilter`, `LowShelfFilter`, `HighShelfFilter`, `Compressor`, `Delay`, `Chorus`, `Distortion` and others
can be taken from `mix` directly.

`reverb`, `pump` (sidechain), `duck_band` (lowers one band under a lead), `sweep_lp` (opening filter), `parallel_drums`,
`envelope_gain`, `balance_lr`, `pan`, `db`, and the instrument chains `rhythm_guitar`, `lead_guitar`, `clean_guitar`,
`bass_chain`, `drums_chain`, `strings_bus`.

## MIDI options

Pass them to `song.track(...)`: `program=81` another General MIDI sound, `midi=False` leave the track out (effects),
`midi_note=36` write all notes as one drum note (electronic kicks), `keyswitches=True` add METAL-GTX keyswitches so that
the file can control that instrument in sforzando.

## Speech

Make the WAV first, for example `python -m aicompose.espeak hello "Hello Moon"`. Then load and place it:

```python
import os
from aicompose.engines import load
from aicompose.paths import VOICE
song.put(buf, song.start("drop"), load(os.path.join(VOICE, "hello.wav")))
```

A spoken line that should end exactly on a drop starts earlier: `X.put(buf, song.sec(beat) - len(y) / 48000, y)`. In a preview of
another part, sounds placed with `X.put` can leak in at the start; `song.put` avoids that.
