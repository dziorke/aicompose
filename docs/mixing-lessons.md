# Mixing lessons

What listening and measuring taught me while I made an album with this engine. These are habits, not
laws.

## Levels

- **Calibrate where the instrument plays.** Calibrating in a section where it is silent gives a gigantic gain; after
  normalisation the rest of the mix disappears. One early render was more than five minutes of nothing but kick drum.
  `Song.at` stops with an error instead.
- **An average over a section lies.** An instrument that plays half of a section measures 3 dB too low and becomes 3 dB too loud.
  Measure only while it plays, and still check the table from `analyze`.
- **Calibrate long notes and short notes separately.** If one stem has a sustained organ and a staccato organ, two calls of
  `at` and a sum are better than one call.
- **Set rare hits by their peak, not by RMS.** Claps or single electronic hits have hardly any average level. `analyze` lists
  them separately, compared with everything else at their loudest moment. Judge them by that line, not by the section table.
- **One level does not fit all sections.** Use `env` to raise a quiet intro instrument or to lower a lead in the finale.

## Tone

- **Treble gets tiring first.** Cymbals, claps and hissing noise had to be lowered in several songs. A high shelf of -3 dB from
  7 kHz on the live cymbals is now the default in `drum_kit`.
- **Filter after distortion, not before.** Saturation creates new treble.
- **White noise in a clap sounds like hiss.** Give it body at 1 to 3 kHz and cut the top.
- **High-pass everything that is not bass**, reverbs too. `reverb` already does it at 200 Hz.
- **Tune the tail of a hard kick** to the chord (`kick_tail`). Otherwise kick and bass fight each other.

## Space

- **Make room instead of making it louder.** Lowering the middle band of guitars and pads by 3 dB under a lead is hardly noticed,
  and the lead becomes clear.
- **Under speech, lower only the speech band** (250 to 4500 Hz, about -6 dB, attack 0.15 s, release 0.7 s) and the whole mix by
  1.5 dB at most. Lowering everything by 7 dB sounds like a mistake.
- **Fast notes need short reverb.** Sixteenths in a cathedral turn into a cloud; completely dry they sound like an accordion.
  Shorten the release of the sampler and use half of the reverb.
- **Sidechain with taste.** Full `pump` on bass and pads, half on melody instruments: `1 - 0.5 * (1 - pump)`.
- **Two real takes beat one panned take.** Double rhythm guitars left and right from different recordings.

## Writing

- **Do not put a 4/4 melody on a 7/8 riff.** It always sounds like two songs at once. Write the phrase in the meter of the riff
  or change the meter.
- **Give each section time.** In a long song, sections that are too short feel like a list of ideas.
- **Prepare every transition.** A tempo change over a bar or two, a snare roll, a riser and a hit on the first beat work better
  than a cut. One bar of quiet before a loud section also helps.
- **Do not repeat a favourite trick in every song.** An effect that comes back too often stops being one.

## Solo violin

- **A hard start on every note makes a violin sound artificial.** I had corrected pitch, level and timing of every recording, and
  the line still sounded like a keyboard. A player starts the bow once per phrase, not once per note.
- **Let phrases swell.** I start a phrase 4 to 7 dB below its loudness and reach it after 1 to 1.5 s; in a climax 3 dB and 0.6 s.
- **Join the notes inside a phrase.** An overlap of 0.11 s around the beat, with equal power, took the typical dip between two notes
  from 2.6 to 0.5 dB.
- **Start the swell a little before the beat.** A slow attack that begins on the beat sounds late. About half of it belongs before.
- **Fast passages are the exception.** They need a clear start on every bow. `solo_violin` therefore softens only slow lines by itself.

## Mastering

- **Leave dynamics.** Compared by ear, a brighter master, 3 dB quieter and with lighter compression, was the better one. That
  is mix variant 3, the default.
- **Check the true peak, not the sample peak.** MP3 encoding can push peaks between the samples over full scale.
  `analyze` measures the MP3 too; `python -m aicompose.mp3 <name> --gain -0.4` makes a quieter MP3 from the same WAV.
- **Look for holes.** `analyze` lists silent gaps longer than two seconds; it once found 18 seconds of forgotten silence.
- **Measurements find mistakes, ears judge music.** A render with perfect numbers can still be boring.
