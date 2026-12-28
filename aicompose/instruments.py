# SPDX-License-Identifier: GPL-3.0-or-later
"""Ready instruments: a sampler plus its usual processing. Each function takes a Song and a track (name, Track or list
of notes) and returns stereo audio of the length of the song."""
import numpy as np

from . import engines as E
from . import engines_bigband as BB
from . import mix as X
from . import synth as Y
from .engines import SR
from .engines_solo import ViolinEngine

# cabinet responses for the left and right rhythm guitar: (SM57 or MD421, second microphone)
CABS_WARM = (["003b-SM57-V30-4x12.wav", "014b-MD421-V30-4x12.wav"], ["005b-SM57-V30-4x12.wav", "015b-MD421-V30-4x12.wav"])
CABS_OPEN = (["014b-MD421-V30-4x12.wav", "018b-AT4050-V30-4x12.wav"],
             ["015b-MD421-V30-4x12.wav", "019b-AT4050-V30-4x12.wav"])
TOMS = {48: 1, 47: 2, 45: 3, 41: 4}


def drum_kit(song, track, seed=5, cymbals_db=-3.0):
    """The acoustic kit with all microphones. cymbals_db: high shelf from 7 kHz on hi-hat, ride and overheads."""
    notes = song.notes(track)
    mics = {k: song.fit(v) for k, v in E.DrumEngine(seed=seed).render(notes, song.tempo, song.total).items()}
    hits = {}
    for x in notes:
        if x.pitch in TOMS:
            hits.setdefault(TOMS[x.pitch], []).append(song.sec(x.t))
    parts = X.drums_chain(mics, hits)
    if cymbals_db:
        for k in ("oh", "ride", "hihat"):
            parts[k] = X.pb([X.HighShelfFilter(7000, cymbals_db)], parts[k])
    return song.fit(sum(parts.values()))


def layered_snare(song, track, seed=71, layer=0.35, drive=1.5, room=0.25):
    """Electronic music snare, plays ONLY pitch 38: MuldjordKit + a synthetic layer, compressed and saturated."""
    notes = [x for x in song.notes(track) if x.pitch == 38]
    mk = {k: song.fit(v) for k, v in E.DrumEngine(seed=seed).render(notes, song.tempo, song.total).items()}
    snare = mk["Snare_top"] + 0.4 * mk["Snare_bottom"] + 0.25 * (mk["AmbL"] + mk["AmbR"])
    snare = snare / (np.abs(snare).max() + 1e-9)
    under = np.zeros(song.n, np.float32)
    for x in notes:
        y = Y.snare_layer(seed=int(x.t * 7) % 50) * (x.vel / 127) ** 1.5
        s = int(song.sec(x.t) * SR)
        e = min(song.n, s + len(y))
        under[s:e] += y[: e - s]
    snare = X.pb([X.HighpassFilter(120), X.PeakFilter(200, 3.0, 1.0), X.PeakFilter(4500, -2.0, 1.0),
                  X.Compressor(threshold_db=-18, ratio=5, attack_ms=2, release_ms=60)], snare + layer * under)
    snare = np.tanh(drive * snare / (np.abs(snare).max() + 1e-9))
    st = np.stack([snare, snare])
    return st + room * X.reverb(st, room=0.8, damp=0.5, predelay_ms=10)


def cymbals(song, track, seed=72):
    """Hi-hats and cymbals for electronic beats, plays every pitch EXCEPT 38 (through the hi-hat and overhead
    microphones, so give it no kicks or toms)."""
    notes = [x for x in song.notes(track) if x.pitch != 38]
    mc = {k: song.fit(v) for k, v in E.DrumEngine(seed=seed).render(notes, song.tempo, song.total).items()}
    return (X.pan(X.pb([X.HighpassFilter(500), X.HighShelfFilter(8000, -3.0)], mc["Hihat"]), 0.3) +
            0.7 * X.pb([X.HighpassFilter(350), X.HighShelfFilter(8000, -3.0)], np.stack([mc["OHL"], mc["OHR"]])))


def rhythm_guitars(song, left, right, seeds=(17, 18), cabs=CABS_OPEN, jitter_ms=2.5, width=0.9):
    """Two distorted guitars, left and right. Give both the same riff: each uses another recording of the library
    (a real double). Equal levels, light bus compression."""
    out = []
    for ch, (track, seed) in enumerate(zip((left, right), seeds)):
        eng = E.GuitarEngine(channel=ch, seed=seed, jitter_ms=jitter_ms, release_noise=0.08)
        di = song.fit(eng.render(song.notes(track), song.tempo, song.total))
        out.append(X.rhythm_guitar(di, cabs[ch]))
    gl, gr = out
    rl, rr = np.sqrt(np.mean(gl ** 2)) + 1e-12, np.sqrt(np.mean(gr ** 2)) + 1e-12
    gm = np.sqrt(rl * rr)
    both = song.fit(X.pan(gl * gm / rl, -width) + X.pan(gr * gm / rr, width))
    return X.pb([X.Compressor(threshold_db=-18, ratio=2.5, attack_ms=10, release_ms=120)], both)


def lead_guitar(song, track, seed=37, pan=0.05, reverb=0.3):
    """Distorted lead guitar with reverb, for one melody line; plays bends, slides, hammer-ons and vibrato."""
    eng = E.GuitarEngine(channel=0, seed=seed, jitter_ms=2.0, strum_ms=0)
    di = song.fit(eng.render(E.prepare_legato(song.notes(track)), song.tempo, song.total))
    x = X.pan(X.lead_guitar(di), pan)
    return x + reverb * X.reverb(x, room=0.9, damp=0.45, predelay_ms=30)


def clean_guitar(song, track, seed=35, reverb=0.45):
    """Clean electric guitar with chorus and reverb."""
    eng = E.GuitarEngine(channel=1, seed=seed, jitter_ms=3.0, strum_ms=6.0)
    di = song.fit(eng.render(song.notes(track), song.tempo, song.total))
    x = song.fit(X.clean_guitar(di))
    return x + reverb * X.reverb(x, room=0.93, damp=0.4, predelay_ms=30)


def bass_guitar(song, track, seed=19):
    """Bass guitar with compression and some distortion, in the middle."""
    di = song.fit(E.BassEngine(seed=seed).render(song.notes(track), song.tempo, song.total))
    return X.pan(X.bass_chain(di), 0.0)


def string_section(song, track, reverb=0.35):
    """Violins from G3 upwards, violas from C3, cellos below."""
    notes = song.notes(track)
    parts = (("violins", 1.0, [x for x in notes if x.pitch >= 55]),
             ("violas", 1.1, [x for x in notes if 48 <= x.pitch < 55]),
             ("celli", 1.1, [x for x in notes if x.pitch < 48]))
    out = song.zeros()
    for section, gain, ns in parts:
        if ns:
            out += gain * song.fit(E.strings_sampler(section).render(ns, song.tempo, song.total))
    out = X.strings_bus(out)
    return out + reverb * X.reverb(out, room=0.9, damp=0.5, predelay_ms=25)


def brass_section(song, track, reverb=0.3):
    """Horns from F3 upwards, trombones below; art='stac' plays short notes."""
    out = song.zeros()
    for art in ("sus", "stac"):
        for which, low in (("trombones", True), ("horns", False)):
            ns = [x for x in song.notes(track) if (x.pitch < 53) == low and (x.art == "stac") == (art == "stac")]
            if ns:
                out += song.fit(E.brass_sampler(which, art).render(ns, song.tempo, song.total))
    return out + reverb * X.reverb(out, room=0.9, damp=0.5, predelay_ms=30)


def piano(song, track, reverb=0.35):
    """Upright piano with light compression and reverb."""
    x = song.fit(E.piano_sampler().render(song.notes(track), song.tempo, song.total))
    x = X.pb([X.HighpassFilter(90), X.HighShelfFilter(5000, -2.5),
              X.Compressor(threshold_db=-20, ratio=3, attack_ms=5, release_ms=120)], x)
    return x + reverb * X.reverb(x, room=0.88, damp=0.45, predelay_ms=20)


def _solo(song, track, player, pan, reverb, chain, room=0.88):
    x = X.pb(chain, song.play(player, track, pan))
    return x + reverb * X.reverb(x, room=room, damp=0.5, predelay_ms=20)


def solo_violin(song, track, seed=5, pan=0.0, reverb=0.35, firm=None, phrases=None, joint=0.11):
    """Solo violin with a light vibrato; soft phrases with joined notes in slow lines, a firm bow in fast passages, art='pizz'
    plucks. firm: how hard the bow starts, 0 to 1, None = from the notes, or [(section or beat, firm)]. phrases: where a new
    phrase starts although the notes touch, [section or beat] or {section or beat: firm or (attack in s, dB, swell in s)}.
    joint: length of the change between two notes."""
    def beat(p):
        return song.start(p) if isinstance(p, str) else p

    if isinstance(firm, (list, tuple)):
        firm = [(beat(p), v) for p, v in firm]
    phrases = {beat(p): v for p, v in (phrases.items() if isinstance(phrases, dict) else ((p, None) for p in phrases or ()))}
    return _solo(song, track, ViolinEngine(seed, firm=firm, phrases=phrases, joint=joint), pan, reverb,
                 [X.HighpassFilter(180), X.PeakFilter(2800, -2.5, 0.9), X.HighShelfFilter(7000, -3)])


def trumpet(song, track, vibrato=True, seed=6, pan=0.0, reverb=0.3):
    """Trumpet for a melody line; vibrato=False uses the recordings without vibrato."""
    return _solo(song, track, BB.iowa("trumpet", 2 if vibrato else 1, seed=seed), pan, reverb,
                 [X.HighpassFilter(150), X.PeakFilter(3200, -2.5, 1.0)])


def saxophone(song, track, vibrato=True, seed=6, pan=0.0, reverb=0.3):
    """Alto saxophone for a melody line; vibrato=False uses the recordings without vibrato."""
    return _solo(song, track, BB.iowa("altosax", 2 if vibrato else 1, seed=seed), pan, reverb,
                 [X.HighpassFilter(130), X.PeakFilter(500, 1.5, 0.8), X.PeakFilter(2800, -2.0, 1.0)])


def upright_bass(song, track, seed=7, reverb=0.08):
    """Plucked double bass with light compression, in the middle."""
    return _solo(song, track, BB.iowa("bass_pizz", seed=seed), 0.0, reverb,
                 [X.HighpassFilter(38), X.PeakFilter(95, 2.0, 0.8), X.PeakFilter(900, 2.5, 0.9), X.LowpassFilter(5000),
                  X.Compressor(threshold_db=-24, ratio=3, attack_ms=12, release_ms=140)], room=0.6)
