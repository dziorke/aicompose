# How it works

AICompose is free software (GPL-3.0-or-later). Everything runs offline at 48 kHz in 32-bit floating point.

## Modules

| Module | Task |
|---|---|
| `score` | notes, tracks, tempo map, melody and riff notation |
| `engines` | sample reader and the main samplers: guitar, bass, drums, orchestra |
| `player` | measures recordings and plays them corrected: tuning, start, level, holes, noise |
| `bow` | soft phrases and joined notes of the solo violin |
| `engines_solo`, `engines_bigband`, `engines_keys` | violin and classical guitar; trumpet, saxophones, double bass; organs, bells, single samples, vocal chops |
| `synth`, `synth_chip`, `synth_world`, `synth_dark`, `synth_industrial` | synthesizers |
| `nam_amp` | neural guitar amplifiers |
| `mix` | effects, instrument chains, limiter, master |
| `instruments` | samplers with their usual processing |
| `song` | sections, calibration, automation, mixdown, export |
| `loop` | seamless loops, layers for games, OGG files and loop points |
| `midi`, `mp3`, `analyze` | output files, measurements and warnings |
| `preview` | renders a part of a song |
| `doctor`, `install_skill` | what works on this computer; the Claude skill |
| `prep_violin`, `prep_bigband` | preparation of the Iowa recordings |
| `voice`, `voicevox`, `espeak` | speech |
| `paths` | folders and settings |

## Time

Notes are in beats. `TempoMap` turns beats into seconds. In a tempo change the BPM value moves linearly from beat to beat,
and the time is the exact integral, so long changes do not drift against the grid.

## Samplers

- **Variable speed.** One function reads every sample with cubic Hermite interpolation at a speed that can change for every
  output sample. Transposition, bends, slides and vibrato are all one pitch curve in cents.
- **Guitar.** Down and up strokes, palm mutes and dead notes are separate recordings. Chords are strummed: the strings start
  a few milliseconds apart, in the direction of the pick. Hammer-ons and slides enter the sample after the pick attack. A new
  stroke stops the old notes. The left and right channels of the library are two performances, which gives a real double.
- **Drums.** Every hit was recorded by all microphones at once, so the natural bleed stays intact. The layers are sorted by
  measured loudness; velocity picks one of the nearest five and corrects the rest with gain. A closed hi-hat stops an open one.
  Tom microphones open only around written tom hits.
- **Corrected recordings** (violin, strings, brass, trumpet, saxophone, plucked bass, piano). `player` measures every file of your
  library once: tuning, the moment when the note speaks, the level of its sounding part, holes, and noise below the note. In the
  libraries I used, single bass notes were more than half a semitone off, horn notes of one layer differed by more than 14 dB, and
  string notes spoke up to 0.5 s late. While playing, pitch and level are corrected and late notes start earlier. Recordings that
  are 60 cents or more off are left out, solo recordings with a hole too. The tuning of plucked and short notes is measured right
  after the attack from six harmonics together; later mostly the room is left, and its resonances are not in tune with the note.
- **Solo lines.** Notes that touch are slurred: the new note enters after its attack with a short slide. Long notes are looped with
  crossfades before their first hole. The violin gets a vibrato that starts after the attack.
- **Soft bow.** In slow violin lines a phrase starts before the beat, quieter and darker, and swells. Inside it the notes overlap
  with equal power, enter later in their recording, and the swelling of each recording is evened out. Fast passages do not use this.
- **Orchestra.** The libraries name octaves differently. The sampler detects the pitch of a few files and corrects all names.

## Synthesizers

Saws and pulses use polyBLEP to reduce aliasing. Moving filters are crossfades between several fixed filters, which is fast
and never becomes unstable. Choirs are saws through the formants of a vowel. The extratone sound is a series of hardcore kicks
that gets so fast that it becomes a tone.

## Guitar amplifiers

The clean recording goes through an EQ, a Neural Amp Modeler network and a blend of two cabinet impulse responses. The signal is
processed in blocks that keep the full history of the network, so the blocks join without seams. Older model files (version
0.5) are converted while loading. `python -m aicompose.nam_amp <file>` compares the network with a second, independent
implementation in numpy.

## Levels

`Song.at` measures only the 100 ms frames in which an instrument plays (within 26 dB of its loudest frame). A plain average over
a section would make an instrument too loud if it plays only half of that section. If the instrument is practically silent
there, `at` raises an error.

`Song.mixdown` then:

1. gives every stem equal energy left and right,
2. lowers 900 to 4500 Hz of the `duck` stems while a `lead` stem plays,
3. adds the stems and sets the peak to 0.5, so the master compressor always works at the same level,
4. masters the sum: high-pass filter, light compression, tilt EQ, loudness, limiter,
5. cuts the silence at the end and fades out.

The limiter works with 4 times oversampling and looks ahead. Its gain is the moving average of the lowest gain needed nearby, so
it follows smoothly and stays under the ceiling. A final check lowers the whole song if a peak still exceeds -1 dBTP.

## Loops

For a loop, the part of every stem after the last bar is added to its start, before the stems are mixed. The master runs over the
loop with five seconds of its own end before it and of its own start after it, and only the middle is kept. So compressor and
limiter are in the same state on both sides of the seam. The length is rounded to a whole sample, at most 0.01 ms.

Layers get the filters of the master and one common gain. At every moment (with 4 times oversampling) the positive values of all
layers are added, and so are the negative ones. The gain keeps the larger of these two sums below -1 dBTP. Fading a layer down can
only make them smaller, so no mixture can clip. The OGG files can be a little higher, because they are compressed.

## Preview

`preview` runs the song script with a changed `Song`. Its time axis keeps the real length only in the wanted bars and in the
sections that `set_reference` and `at` measure; everything between shrinks to at most three seconds. Notes outside are left out.
If a level is calibrated in a section that is not on the axis yet, the script starts again with that section, and the next
preview of the same part remembers it. So the levels fit the full song, while random choices and reverb from earlier bars
differ.

## Warnings

`analyze` splits every stem into 100 ms frames and third-octave bands, weighted like the LUFS measurement. It compares a stem
with the sum of the others. "Inaudible" means more than 18 dB below the rest while the stem plays, and also more than 10 dB
below it in its best band. "Far too loud" means more than 12 dB above the others, each side measured while it plays. These
limits are estimates.

A stem that sounds during less than a third of a section counts as single hits. It is judged only by the frames within 10 dB of
its loudest one, because its average mostly measures the silence and the tail between the hits.

## Repeatability

All random choices use fixed seeds. Two renders on the same computer are the same. Other processors, graphics cards or package
versions can change the last bits, which is not audible.
