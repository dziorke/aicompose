# Signatures

Every function that a song script can call, with its defaults. This page is made from the source code by
`python docs/make_signatures.py`; do not edit it by hand. What the functions are for is explained in
[Writing a song](writing-a-song.md).

Beats are quarter notes from the start of the song; use them for notes. Seconds are used for sounds and effects;
`song.sec(beat)` turns beats into seconds. Audio is a numpy array at 48 kHz, `(n,)` for mono and `(2, n)` for stereo.
"Pitch" says whether you pass a MIDI pitch (C4 = 60). A sound without one, such as a kick, is called as
`song.play(lambda i, note, seconds: Y.dnb_kick(seed=i), "kick")`; its notes only give the times and velocities.

## Ready instruments

They play the notes of a track and return finished stereo audio with their usual effects.

| Call | Units | Pitch | Returns | What it is |
|---|---|---|---|---|
| `drum_kit(song, track, seed=5, cymbals_db=-3.0)` | cymbals_db: dB | from the track | stereo, as long as the song | The acoustic kit with all microphones |
| `layered_snare(song, track, seed=71, layer=0.35, drive=1.5, room=0.25)` |  | from the track | stereo, as long as the song | Electronic music snare, plays ONLY pitch 38: MuldjordKit + a synthetic layer, compressed and saturated |
| `cymbals(song, track, seed=72)` |  | from the track | stereo, as long as the song | Hi-hats and cymbals for electronic beats, plays every pitch EXCEPT 38 (through the hi-hat and overhead microphones, so give it no kicks or toms) |
| `rhythm_guitars(song, left, right, seeds=(17, 18), cabs=CABS_OPEN, jitter_ms=2.5, width=0.9)` | jitter_ms: ms; width: 0 to 1 | from the track | stereo, as long as the song | Two distorted guitars, left and right |
| `lead_guitar(song, track, seed=37, pan=0.05, reverb=0.3)` | pan: -1 left to 1 right | from the track | stereo, as long as the song | Distorted lead guitar with reverb, for one melody line; plays bends, slides, hammer-ons and vibrato |
| `clean_guitar(song, track, seed=35, reverb=0.45)` |  | from the track | stereo, as long as the song | Clean electric guitar with chorus and reverb |
| `bass_guitar(song, track, seed=19)` |  | from the track | stereo, as long as the song | Bass guitar with compression and some distortion, in the middle |
| `string_section(song, track, reverb=0.35)` |  | from the track | stereo, as long as the song | Violins from G3 upwards, violas from C3, cellos below |
| `brass_section(song, track, reverb=0.3)` |  | from the track | stereo, as long as the song | Horns from F3 upwards, trombones below; art='stac' plays short notes |
| `piano(song, track, reverb=0.35)` |  | from the track | stereo, as long as the song | Upright piano with light compression and reverb |
| `solo_violin(song, track, seed=5, pan=0.0, reverb=0.35, firm=None, phrases=None, joint=0.11)` | pan: -1 left to 1 right; firm: 0 to 1; phrases: beats or section names; joint: seconds | from the track | stereo, as long as the song | Solo violin with a light vibrato; soft phrases with joined notes in slow lines, a firm bow in fast passages, art='pizz' plucks |
| `trumpet(song, track, vibrato=True, seed=6, pan=0.0, reverb=0.3)` | pan: -1 left to 1 right | from the track | stereo, as long as the song | Trumpet for a melody line; vibrato=False uses the recordings without vibrato |
| `saxophone(song, track, vibrato=True, seed=6, pan=0.0, reverb=0.3)` | pan: -1 left to 1 right | from the track | stereo, as long as the song | Alto saxophone for a melody line; vibrato=False uses the recordings without vibrato |
| `upright_bass(song, track, seed=7, reverb=0.08)` |  | from the track | stereo, as long as the song | Plucked double bass with light compression, in the middle |

## Notes

| Call | Units | Pitch | Returns | What it is |
|---|---|---|---|---|
| `n(name)` | name: note name, "F#4" | no | MIDI pitch | 'F#4' -> 66 (C4 = 60) |
| `name(midi)` | midi: MIDI pitch | yes | note name | 66 -> 'F#4' |
| `duration(text)` |  | no | beats | Length in beats: a number or simple arithmetic ('1.5', '1/3', '4*2') |
| `melody(text, start, track, vel=100, art='sus', transpose=0)` | start: beats; vel: 1 to 127; transpose: semitones | no | beat where it ends | Adds the melody to the track; returns the beat where it ends |
| `power(root, kind='5')` | root: MIDI pitch | yes | list of MIDI pitches | The pitches of a guitar chord on a root; kinds: 5, 5l, 1, m, M, add9 |
| `grid(pattern, start, track, chords=(), pedal=None, line=(), step=0.25, vel=108, pm_vel=100, pm_kind='5l', chord_kind='5')` | start, step: beats; vel, pm_vel: 1 to 127 | no | beat where it ends | Adds a riff to the track; returns the beat where it ends |
| `add(t, dur, pitch, vel=100, art='sus', mods={})` | t, dur: beats; pitch: MIDI pitch; vel: 1 to 127 | yes | the note | Adds one note; t and dur in beats |

## Song

`Song(...)` makes the song; the others are its methods.

| Call | Units | Pitch | Returns | What it is |
|---|---|---|---|---|
| `Song(name, sections, tempo, title=None, key=None, meters=((0, (4, 4)),), tail=8.0)` | name: text; key: text such as "Em"; tail: seconds | no | the song | name: file name of the render |
| `beat(bar)` | bar: bar, from 0 | no | beats | First beat (quarter note) of a bar |
| `sec(beat)` | beat: beats | no | seconds | Beat -> seconds |
| `dur(note)` | note: a note | no | seconds | Length of a note in seconds |
| `section(name)` | name: section name | no | (first bar, number of bars) | (first bar, number of bars); the name must match exactly |
| `start(name)` | name: section name | no | beats | First beat of a section |
| `window(name)` | name: section name | no | (start, end) in seconds | (start, end) of a section in seconds |
| `cut(x, name)` | x: audio; name: section name | no | a part of the audio | The part of a signal that lies in a section |
| `track(name, kind, **params)` | name: text | no | the track | Creates a track (kind and params decide how it goes to MIDI, see midi.py) |
| `notes(track)` | track: track name | no | list of notes | Notes of a track given by name, as a Track or as a list of notes |
| `times(*tracks)` | tracks: track names | no | list of times in seconds | Sorted start times (seconds) of all notes in the tracks, e.g. for mix.pump |
| `zeros()` |  | no | stereo, as long as the song, silent | An empty stereo buffer for song.put |
| `fit(x)` | x: audio | no | as long as the song | Cuts or pads audio to the length of the song |
| `put(buf, beat, y, pan=0.0, gain=1.0)` | buf: stereo buffer; beat: beats; y: mono audio; pan: -1 left to 1 right | no | nothing, changes buf | Adds a mono sound to a stereo buffer at a beat |
| `play(source, track, pan=0.0)` | track: track name; pan: -1 left to 1 right | no | stereo, as long as the song | Renders a track to stereo |
| `set_reference(x, section)` | x: audio; section: section name | no | nothing | All at() levels are relative to this signal in this section (usually the drum bus) |
| `at(x, level_db, section)` | x: audio; level_db: dB; section: section name | no | x, scaled | Scales a signal so that its level in the section is level_db relative to the reference |
| `env(points, ramp=0.4)` | points: list of (section or beat, dB); ramp: seconds | no | gain curve; multiply a stem by it | Gain curve for automation |
| `mixdown(stems, lead=(), duck=(), duck_db=-3.0, target_lufs=-9.5, tilt=None, fade=2.0, pre_master=None, loop=False, layers=None)` | duck_db: dB; target_lufs: LUFS; fade: seconds | no | (master, stems, statistics) | Left/right balance of every stem, the 900-4500 Hz band of the duck stems lowered under the lead stems, sum, master, trimming of silence at the end |
| `export(master, stems, mp3=True)` |  | no | path of the WAV | Writes out/<name>.wav (24 bit) and .mp3, stems/<name>/*.flac, midi/<name>.mid and the data that analyze.py reads (cache/) |
| `export_midi(path=None)` |  | no | the MIDI file | Writes only midi/<name>.mid |
| `finish(stems, mp3=True, ogg=None, loop=False, layers=None, **options)` |  | no | path of the WAV | mixdown() + export(); options as in mixdown() |

## Synthesizers: `synth`

| Call | Units | Pitch | Returns | What it is |
|---|---|---|---|---|
| `midi_hz(m)` | m: MIDI pitch | yes | number | Frequency of a MIDI pitch |
| `saw(freq, n, phase0=0.0)` | freq: Hz; n: samples; phase0: 0 to 1 | no | mono | polyBLEP saw; freq is a scalar or an array (n,) |
| `sine(freq, n, phase0=0.0)` | freq: Hz; n: samples; phase0: 0 to 1 | no | mono | Sine wave; freq is a scalar or an array (n,) |
| `adsr(n, a=0.01, d=0.1, s=0.8, r=0.2, gate=None)` | n, gate: samples; a, d, r: seconds; s: level 0 to 1 | no | mono | Envelope: attack, decay, sustain level and release; the release starts at gate |
| `lp(x, fc, order=2)` | x: audio; fc: Hz | no | mono | Low-pass filter |
| `hp(x, fc, order=2)` | x: audio; fc: Hz | no | mono | High-pass filter |
| `bp(x, f, q)` | x: audio; f: Hz | no | mono | Band-pass filter around f; a higher q is narrower |
| `noise(n, seed=0)` | n: samples | no | mono | White noise |
| `blend(versions, pos)` |  | no | mono | Crossfades between versions of one signal; pos (n,) is a position on their list (e.g. 1.5 = halfway between the second and the third) |
| `bitcrush(x, bits=10, down=2)` | x: audio | no | mono | Fewer bits and a lower sample rate (digital dirt) |
| `supersaw(m, dur, rel=1.2, voices=7, detune=0.18, cutoff=2600, rng=None)` | m: MIDI pitch; dur, rel: seconds; detune: semitones; cutoff: Hz | yes | mono | Wide pad of detuned saws with a slow attack (0.35 s) |
| `fm_bell(m, dur, rel=1.6, ratio=3.5, index=2.2)` | m: MIDI pitch; dur, rel: seconds | yes | mono | Bell or glass sound (FM), dies away by itself |
| `soft_lead(m, dur, rel=0.4, glide_from=None, vib=0.12)` | m, glide_from: MIDI pitch; dur, rel: seconds; vib: semitones | yes | mono | Soft singing lead (two saws + sine) with optional portamento and vibrato |
| `sub_bass(m, dur, rel=0.08)` | m: MIDI pitch; dur, rel: seconds | yes | mono | Round sub bass: a sine with light saturation |
| `reese(m, dur, rel=0.1, cutoff=700)` | m: MIDI pitch; dur, rel: seconds; cutoff: Hz | yes | mono | Reese bass: two detuned saws with a slowly moving filter |
| `voice_pad(m, dur, vowel='o', rel=1.5, rng=None)` | m: MIDI pitch; dur, rel: seconds | yes | mono | Ethereal 'choir': 3 detuned saws -> vowel formant filters, slow vibrato and attack |
| `growl(m, dur, rate, vowels=('u', 'o', 'a', 'e'), rise=0.0, rel=0.02, seed=0)` | m: MIDI pitch; dur, rel: seconds; rate: Hz; rise: semitones | yes | mono | Dubstep growl/wobble: saws -> formant filters switched by an LFO (rate in Hz), distortion, sub |
| `whistle(m, dur, rel=0.08, seed=0)` | m: MIDI pitch; dur, rel: seconds | yes | mono | Tin whistle: sine + weak harmonics + breath, vibrato after a moment |
| `theremin(m, dur, rel=0.25, glide_from=None)` | m, glide_from: MIDI pitch; dur, rel: seconds | yes | mono | Ghostly lead: sine with wide vibrato and portamento |
| `saw_lead(m, dur, rel=0.12, detune=0.22, cutoff=6500, voices=7, seed=0)` | m: MIDI pitch; dur, rel: seconds; detune: semitones; cutoff: Hz | yes | mono | Bright supersaw lead (hardcore/J-core) with a layer one octave below |
| `stab(notes, dur, cutoff=5000, seed=0)` | notes: list of MIDI pitches; dur: seconds; cutoff: Hz | yes | mono | Short supersaw chord (offbeat stab); notes = list of MIDI pitches |
| `psy_bass(m, dur, seed=0)` | m: MIDI pitch; dur: seconds | yes | mono | Rolling psytrance bass: a saw with a quickly closing filter |
| `acid(m, dur, peak=1.0, glide_from=None, seed=0)` | m, glide_from: MIDI pitch; dur: seconds | yes | mono | Acid line (303 style): saw -> resonant filter (a band at the cutoff frequency), distortion |
| `riddim(m, dur, rate, seed=0)` | m: MIDI pitch; dur: seconds; rate: Hz | yes | mono | Riddim: a pulse (two saws) through a filter cut by a square LFO, strong distortion, sub |
| `rev_bass(m, dur, seed=0)` | m: MIDI pitch; dur: seconds | yes | mono | Hardstyle reverse bass: a distorted tone that swells until the end of the note, then stops |
| `screech(m, dur, bend=-5.0, seed=0)` | m: MIDI pitch; dur: seconds; bend: semitones | yes | mono | Rawstyle screech: a sharp, distorted lead with 'e/i' formants and a pitch drop at the end |
| `kick_tail(m, lo=45.0, hi=72.0)` | m: MIDI pitch; lo, hi: Hz | yes | number | Frequency of the pitch m moved by octaves into [lo, hi] Hz: the tail of a kick tuned to the chord |
| `kick808(dur=0.5, f0=48.0, drive=2.5)` | dur: seconds; f0: Hz | no | mono | Long, soft 808 kick |
| `dnb_kick(dur=0.32, seed=0)` | dur: seconds | no | mono | Short, hard DnB kick: fast drop from 230 to 52 Hz + click |
| `hc_kick(f_tail=60.0, dur=0.25, drive=7.0, seed=0)` | f_tail: Hz; dur: seconds | no | mono | Distorted hardcore/gabber kick with a tail tuned to f_tail (Hz) |
| `psy_kick(dur=0.2, seed=0)` | dur: seconds | no | mono | Short, dry psytrance kick (leaves room for the rolling bass) |
| `raw_kick(f_tail=55.0, dur=0.3, seed=0)` | f_tail: Hz; dur: seconds | no | mono | Rawstyle kick: a hard 'tok' + a strongly distorted, gated tail with a slight pitch drop |
| `fc_kick(f_tail=55.0, dur=0.29, seed=0)` | f_tail: Hz; dur: seconds | no | mono | Frenchcore kick: very distorted, long tuned tail, pushed mids |
| `snare_layer(dur=0.3, seed=0)` | dur: seconds | no | mono | Synthetic snare layer (noise + a 190 Hz tone) to put under a sample |
| `riser(dur, seed=0)` | dur: seconds | no | mono | Noise with an opening filter and rising loudness (build-up before a drop) |
| `impact(dur=2.5, seed=0)` | dur: seconds | no | mono | Hit at the start of a drop: a low pitch drop + noise |
| `zap(dur=0.25, f0=3500, f1=90)` | dur: seconds; f0, f1: Hz | no | mono | Psychedelic zap: a sine falling quickly |
| `wind(n, seed=0)` | n: samples | no | mono | Wind: band noise with slow modulation |
| `vinyl(n, rng=None, crackle=0.004)` | n: samples | no | mono | Vinyl noise: hiss and pops |

## Synthesizers: `synth_chip`

| Call | Units | Pitch | Returns | What it is |
|---|---|---|---|---|
| `pulse(m, dur, duty=0.25, rel=0.02, vib=0.0, decay=0.0, slide=0.0, arp=None, arp_rate=50.0)` | m: MIDI pitch; dur, rel: seconds; vib, slide: semitones; decay: 1/s; arp: list of semitones; arp_rate: Hz | yes | mono | Pulse wave (difference of two polyBLEP saws) |
| `triangle(m, dur, rel=0.01, slide=0.0)` | m: MIDI pitch; dur, rel: seconds; slide: semitones | yes | mono | Stepped triangle (16 levels), the bass channel; no volume control, like the original chips |
| `chip_noise(dur, period=4, decay=30.0, seed=0)` | dur: seconds; period: samples per value; decay: 1/s | no | mono | Sample-and-hold noise: period = samples per value (larger -> lower, crunchier noise) |
| `chip_kick(seed=0)` |  | no | mono | 8-bit kick |
| `chip_snare(seed=0)` |  | no | mono | 8-bit snare |
| `chip_hat(open_=False, seed=0)` |  | no | mono | 8-bit hi-hat, closed or open |
| `epiano(m, dur, rel=0.35, vel=1.0)` | m: MIDI pitch; dur, rel: seconds; vel: 0 to 1 | yes | mono | FM electric piano (tine type): carrier + 1:1 modulator with a falling index, a short chime on the attack |
| `fb_saw(m, dur, rel=0.16, seed=0)` | m: MIDI pitch; dur, rel: seconds | yes | mono | Future bass chord note: a wide supersaw with a filter that opens on the attack ('wah') |
| `clap(seed=0)` |  | no | mono | Electronic clap |
| `e_kick(f_tail=46.0, dur=0.34, seed=0)` | f_tail: Hz; dur: seconds | no | mono | Round kick (disco / future bass / glitch hop): drop from 180 Hz to f_tail, light click |

## Synthesizers: `synth_world`

| Call | Units | Pitch | Returns | What it is |
|---|---|---|---|---|
| `darbuka(kind='D', seed=0, f0=98.0)` | f0: Hz | no | mono | D = doum (centre of the skin, low, long), T = tek (edge, bright, short), K = ka (quieter tek, other hand) |
| `cajon(kind='B', seed=0)` |  | no | mono | B = bass (centre of the plate), S = slap (upper edge, with snares), G = ghost (quiet slap) |
| `castanet(roll=False, seed=0)` |  | no | mono | Castanets: a click (band noise + wood resonance); roll = 4 clicks every 28 ms, getting louder |
| `palma(sorda=False, seed=0)` |  | no | mono | Palmas: 'fuertes' (bright, sharp) or 'sordas' (muffled, cupped hands) |
| `taiko_layer(seed=0, f_tail=52.0)` | f_tail: Hz | no | mono | Low taiko layer to put under a bass drum sample: a tone falling from 95 Hz to f_tail, long decay |
| `zurna(m, dur, rel=0.06, glide_from=None, seed=0)` | m, glide_from: MIDI pitch; dur, rel: seconds | yes | mono | Zurna / mizmar (folk oboe): a nasal sound, saw + pulse through formants at about 1.1 and 2.6 kHz, fast vibrato, portamento from the previous note, some breath and light saturation |
| `ney(m, dur, rel=0.12, seed=0)` | m: MIDI pitch; dur, rel: seconds | yes | mono | Ney (reed flute): a lot of breath, soft attack with a pitch scoop, slow and wide vibrato |
| `hit(pitch, vel, shift=0.0)` | pitch: MIDI pitch; vel: 1 to 127; shift: semitones | yes | mono | One hit as a mono array; shift in semitones |

## Synthesizers: `synth_dark`

| Call | Units | Pitch | Returns | What it is |
|---|---|---|---|---|
| `choir(m, dur, vowel='a', voices=6, rel=1.2, seed=0)` | m: MIDI pitch; dur, rel: seconds | yes | mono | Choir (ensemble): several voices with random detune, vibrato and entry time, a saw filtered by the five formants of the vowel, plus breath |
| `sea(n, seed=0)` | n: samples | no | mono | Sea: low-pass noise with slow waves + hissing foam on the crests |
| `techno_kick(f_tail=50.0, dur=0.38, seed=0)` | f_tail: Hz; dur: seconds | no | mono | Hard techno kick: a hard click + distorted body (make the rumble in the mix from the reverb of the kick) |
| `dark_bass(m, dur, seed=0)` | m: MIDI pitch; dur: seconds | yes | mono | Darksynth bass: two saws with a quickly closing filter, strong distortion |

## Synthesizers: `synth_industrial`

| Call | Units | Pitch | Returns | What it is |
|---|---|---|---|---|
| `metal(kind, vel=100, k=0, shift=0.0)` | vel: 1 to 127; shift: semitones | no | mono | Metal percussion sample (anvil, brake, ratchet); velocity picks the layer (_v1.._v3), k = index of the hit (varies the layer), shift in semitones (varispeed) |
| `siren(dur, f_lo=520.0, f_hi=880.0, rate=0.45, seed=0)` | dur: seconds; f_lo, f_hi, rate: Hz | no | mono | Alarm siren: filtered sine and square waves moved by a slow LFO |
| `glitchify(y, seed=0, stut=0.5, drop=0.25, crush=0.5)` | y: audio; stut, drop, crush: 0 to 1 | no | mono | Digital stutters: 30-120 ms pieces repeated 2-6 times, dropouts (silence), pieces through a bitcrusher |
| `blip(seed=0)` |  | no | mono | Short digital beep: random pitch, a square wave through a bitcrusher |
| `extratone(dur, r0=20.0, r1=110.0, f_tail=55.0, seed=0)` | dur: seconds; r0, r1: kicks per second; f_tail: Hz | no | mono | Extratone: a train of hard kicks whose rate grows exponentially from r0 to r1 Hz |
| `kick_train(freq, f_tail=41.2, seed=0)` | freq, f_tail: Hz | no | mono | The same generator as extratone, but the kick rate is given sample by sample (freq in Hz, 0 = silence) |
| `kick_tone(m, dur, glide_from=None, vib=0.0, rel=0.03, seed=0)` | m, glide_from: MIDI pitch; dur, rel: seconds; vib: semitones | yes | mono | A tone built from squeezed kicks: one period = the start of a kick (click + pitch drop) as long as one period of the note |
| `neuro_fm(m, dur, kind='M', bpm=174, rel=0.02, seed=0)` | m: MIDI pitch; dur, rel: seconds; bpm: BPM | yes | mono | Neurofunk bass: FM synthesis with an inharmonic modulator, comb filter and distortion |
| `drone(m, dur, seed=0)` | m: MIDI pitch; dur: seconds | yes | mono | Dark drone: detuned saws through a slowly opening filter, with a sub-octave |
| `tape_stop(y, dur)` | y: audio; dur: seconds | no | mono | Tape stop: the playback speed falls to zero within dur seconds (pitch and tempo) |
| `robot(y, ring_hz=60.0, mix=0.35)` | y: audio; ring_hz: Hz; mix: 0 to 1 | no | mono | Robot voice: ring modulation + a light bitcrusher |
| `vocoder(v, carrier_midi=(40, 47, 52, 55, 59), bands=22, dry=0.35, seed=0)` | v: audio; carrier_midi: list of MIDI pitches; dry: 0 to 1 | yes | mono | Channel vocoder: the band envelopes of the voice v on a chord of saws (carrier_midi) |

## Mixing: `mix`

| Call | Units | Pitch | Returns | What it is |
|---|---|---|---|---|
| `lp(f, f_bright)` | f, f_bright: Hz | no | a filter for pb | Low-pass filter whose frequency depends on the mix variant: f, or f_bright in the bright ones |
| `pb(chain, x)` | x: audio | no | like x | Runs a pedalboard chain on a mono (n,) or stereo (2, n) signal |
| `db(x)` | x: dB | no | gain factor | Decibels -> linear gain |
| `amp(x, model, in_gain_db=0.0)` | x: audio; in_gain_db: dB | no | mono | Neural amplifier; model = file name in NAM_models/ |
| `cab(x, ir_names, mix=None)` | x: audio; mix: list of shares | no | mono | Convolution with a cabinet impulse response; several responses (e.g. SM57 + MD421) can be blended |
| `norm_peak(x, target=0.35, pct=99.95)` | x: audio | no | like x | Scales a signal so that its peak (without the rarest ones) is target |
| `pan(x, p)` | x: audio; p: -1 left to 1 right | no | stereo | Constant-power pan of a mono signal, p in [-1, 1] |
| `put(buf, t, y, pan=0.0, g=1.0)` | buf: stereo buffer; t: seconds; y: mono audio; pan: -1 left to 1 right | no | nothing, changes buf | Adds the mono sound y to the stereo buffer at time t (seconds) |
| `fit(x, n)` | x: audio; n: samples | no | n samples | Cuts or zero-pads the last axis to n samples |
| `active_level(x)` | x: audio | no | level (not in dB) | RMS of only those 100 ms frames in which the instrument plays (> -26 dB below its loudest frame), so an instrument that plays through part of a section does not get too much gain |
| `balance_lr(x)` | x: audio | no | stereo | Equal RMS in both channels |
| `envelope_gain(n, points, ramp=0.4)` | n: samples; points: list of (seconds, dB); ramp: seconds | no | gain curve | points: list of (time_s, gain_db); linear transitions of length ramp |
| `pump(times, n, depth=0.6, rec=0.18)` | times: list of times in seconds; n: samples; depth: 0 to 1; rec: seconds | no | gain curve | Sidechain gain curve: drops by depth at each time (seconds) and recovers within rec seconds |
| `sweep_lp(x, t0, t1, cuts=(200, 500, 1200, 3500, 20000))` | x: audio; t0, t1: seconds; cuts: list of Hz | no | like x | A low-pass filter that opens between t0 and t1 (seconds) |
| `gate_by_hits(x, hit_times, hold=0.35, release=0.12)` | x: audio; hit_times: list of times in seconds; hold, release: seconds | no | mono | Gate driven by the score: opens a tom microphone only around the actual hits (reduces bleed) |
| `rhythm_guitar(di, ir)` | di: audio | no | mono | DI guitar -> NAM amplifier -> a blend of two cabinet responses (60/40) |
| `lead_guitar(di, model=LEAD_AMP)` | di: audio | no | mono | DI guitar -> NAM lead amplifier -> cabinet -> EQ and compression |
| `clean_guitar(di)` | di: audio | no | stereo | Clean channel without NAM; returns stereo |
| `bass_chain(di)` | di: audio | no | mono | DI bass -> clean low part and distorted upper part -> EQ and compression |
| `drums_chain(mics, tom_hits)` | mics: dict of audio; tom_hits: dict of lists of seconds | no | dict of stereo parts | mics: dict name -> mono (from DrumEngine); tom_hits: {1..4: hit times in s} |
| `parallel_drums(x, level_db=-9.0)` | x: audio; level_db: dB | no | like x | Adds a heavily compressed copy of the drum bus |
| `duck_band(x, key, lo=900, hi=4500, depth_db=-4.5, attack=0.03, release=0.25)` | x, key: audio; lo, hi: Hz; depth_db: dB; attack, release: seconds | no | like x | Dynamic EQ: the band [lo, hi] of x (stereo) is lowered by depth_db while the key signal (lead) plays |
| `strings_bus(st)` | st: audio | no | like x | EQ for a string section |
| `reverb(x, room=0.82, damp=0.45, predelay_ms=25, width=1.0)` | x: audio; room, damp, width: 0 to 1; predelay_ms: ms | no | like x, only the reverb | Returns only the wet signal; add it to the dry one yourself: x + 0.3 * reverb(x) |
| `true_peak_env(x, os_factor=4)` | x: audio | no | peak per sample | The highest value around every sample, with oversampling |
| `limiter(x, ceiling_db=-1.0, window_ms=50.0)` | x: audio; ceiling_db: dB; window_ms: ms | no | (audio, gain in dB) | True-peak limiter (4x oversampling) with lookahead |
| `master_tilt(tilt=None)` |  | no | list of filters | The filters at the end of the master for the chosen mix variant |
| `master(x, target_lufs=-10.5, tilt=None)` | x: audio; target_lufs: LUFS | no | (audio, statistics) | Bus compression, tilt EQ (a list of pedalboard filters), loudness, limiter |
