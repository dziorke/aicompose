# How it works

Music engine by Filip, GPL-3.0-or-later. Everything runs offline at 48 kHz in 32-bit floating point.

## Modules

| Module | Task |
|---|---|
| `score` | notes, tracks, tempo map, melody and riff notation |
| `engines` | sample reader and the main samplers: guitar, bass, drums, orchestra |
| `engines_solo`, `engines_bigband`, `engines_keys` | violin and classical guitar; trumpet, saxophones, double bass; organs, bells, single samples, vocal chops |
| `synth`, `synth_chip`, `synth_world`, `synth_dark`, `synth_industrial` | synthesizers |
| `nam_amp` | neural guitar amplifiers |
| `mix` | effects, instrument chains, limiter, master |
| `instruments` | samplers with their usual processing |
| `song` | sections, calibration, automation, mixdown, export |
| `midi`, `mp3`, `analyze` | output files and measurements |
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
- **Violin.** Recordings speak about 90 ms after they start, so the engine measures the attack and starts earlier. Three
  dynamic layers are crossfaded, long notes are looped with crossfades, and notes that touch are joined to a legato line.
- **Orchestra.** The libraries name octaves differently. The sampler detects the pitch of a few files and corrects all names.

## Synthesizers

Saws and pulses use polyBLEP to reduce aliasing. Moving filters are crossfades between several fixed filters, which is fast
and never becomes unstable. Choirs are saws through the formants of a vowel. The extratone sound is a series of hardcore kicks
that gets so fast that it becomes a tone.

## Guitar amplifiers

The clean recording goes through an EQ, a Neural Amp Modeler network and a blend of two cabinet impulse responses. The signal is
processed in blocks that keep the full history of the network, so the blocks join without seams. Older model files (version
0.5) are converted while loading. `python -m music_engine.nam_amp <file>` compares the network with a second, independent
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

## Repeatability

All random choices use fixed seeds. Two renders on the same computer are the same. Other processors, graphics cards or package
versions can change the last bits, which is not audible.
