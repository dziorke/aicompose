# Writing a song: full reference

The [README](../README.md#writing-a-song-by-hand) explains the steps. This page lists everything you can use.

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
| `at(x, db, section)` | the signal, scaled to a level relative to the reference |
| `env([(section or beat, db), ...])` | gain curve; multiply a stem by it |
| `finish(stems, ...)` | mix, master and export |
| `mixdown(stems, ...)`, `export(master, stems)`, `export_midi()` | the same in separate steps |

Options of `finish`: `lead` and `duck` (lists of stem names), `duck_db=-3`, `target_lufs=-9.5`, `tilt` (a list of filters
for the master), `fade=2.0` (seconds at the end), `pre_master` (a function applied to the sum before mastering, for
example a tape effect), `mp3=True`.

All audio is a numpy array at 48 kHz: `(2, n)` for stereo, `(n,)` for mono.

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
| Violin | `sus`, `pizz` | `detache`, `vib`, `swell`, `dim`, `gliss_from` (MIDI pitch), `rel` |
| Classical guitar | `sus`, `harm` | `rel` (longer = let it ring), `offset_s` (delay for strummed chords) |
| Brass section | `sus`, `stac` | |
| Timpani | hit, `roll` | |

The ornaments `si` (slide in) and `ph` (pinch harmonic) are accepted and stored in the note, but no sampler plays them yet;
they sound like a normal note.

A bend is written with the pitch it reaches: `A5:1:b2` starts at G5 and goes up to A5.

## Samplers

Use them with `song.play(sampler, track)`. `drum_kit` and the other functions in `instruments` already contain theirs.

| Sampler | Sound | Range |
|---|---|---|
| `engines.GuitarEngine(channel, seed)` | METAL-GTX without amplifier | F#1 to E6 |
| `engines.BassEngine(seed)` | Standard Bass without amplifier | bass guitar |
| `engines.DrumEngine(seed)` | all microphones as a dict; use `instruments.drum_kit` | |
| `engines.strings_sampler(section)` | `violins`, `violas`, `celli`, `contrabass` | as the instrument |
| `engines.brass_sampler(which, art)` | `horns`, `trombones`; `sus`, `stac` | as the instrument |
| `engines.piano_sampler()`, `engines.organ_sampler()`, `engines.Timpani()` | upright piano, loud organ, timpani | |
| `engines_solo.ViolinEngine(seed)` | solo violin, three dynamics | G3 upwards |
| `engines_solo.ClassicalGuitarEngine(seed)` | classical guitar | E2 to G#5 |
| `engines_bigband.iowa(name, layer)` | `trumpet`, `altosax`, `bass_pizz`; layer 1 without, 2 with vibrato | E3 to Eb6, Db3 to Ab5, C1 to G4 |
| `engines_bigband.PhilSax()` | short, sharp saxophone notes | saxophone |
| `engines_keys.organ_quiet()`, `organ_aeolus()` | quiet organ stop, church organ | C2 to C7 (Aeolus) |
| `engines_keys.tubular_bells()` | tubular bells | |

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
