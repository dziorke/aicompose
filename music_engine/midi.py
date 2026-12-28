# SPDX-License-Identifier: GPL-3.0-or-later
"""MIDI export: a type 1 file with one track per instrument, tempo map, time signatures and section markers.

The MIDI file holds the notes, not the sound: no samples, amplifiers, cabinets or effects.

Track.params used here:
    program     General MIDI program number (default: from the track kind, see PROGRAMS)
    midi        False = leave this track out (effects, atmosphere)
    midi_note   write every note of the track as this one (an electronic kick track -> 36)
    keyswitches True = add METAL-GTX keyswitches for sforzando (guitar tracks)
Tracks of the kind "drums" go to channel 10. On guitar tracks, bends and vibrato become pitch bend (+/-2 semitones).
"""
import math

import mido

TPB = 960
KS = {"sus_d": 17, "sus_u": 18, "pm_d": 20, "pm_u": 21, "slide_d": 23, "slide_u": 24, "po": 25, "ho": 26,
      "dead": 14}
CC26 = {1: 8, 2: 20, 3: 40, 4: 56, 5: 72, 6: 88, 7: 110}
PROGRAMS = {"guitar": 30, "clean_guitar": 27, "classical_guitar": 24, "bass": 33, "double_bass": 32, "synth_bass": 38,
            "violin": 40, "strings": 48, "choir": 52, "brass": 61, "trumpet": 56, "sax": 65, "timpani": 47,
            "piano": 0, "epiano": 4, "organ": 19, "bells": 14, "flute": 72, "lead": 81, "pad": 89}


def ticks(beat):
    return int(round(beat * TPB))


def bend_curve(nt, beat_len_s):
    """Pitch curve in cents as a list of (beat_offset, cents), like the guitar engine (simplified)."""
    pts = []
    dur_s = nt.dur * beat_len_s
    steps = max(2, int(dur_s / 0.012))
    bend = nt.mods.get("bend", 0.0)
    vib = nt.mods.get("vib", 0.0)
    for i in range(steps + 1):
        t = i * dur_s / steps
        c = 0.0
        if bend:
            bt = min(0.16, 0.35 * dur_s)
            ph = min(1.0, max(0.0, (t - 0.03) / bt))
            c += bend * 100 * (0.5 - 0.5 * math.cos(math.pi * ph))
        if vib and dur_s > 0.25:
            onset = min(0.35, 0.3 * dur_s)
            ramp = min(1.0, max(0.0, (t - onset) / 0.25))
            c += ramp * 32 * vib * (0.5 - 0.5 * math.cos(2 * math.pi * 5.8 * t))
        pts.append((t / beat_len_s, c))
    return pts


def track_events(tr, ch, tempo):
    """List of (tick, order, message) for one track."""
    ev = []
    drums = tr.kind == "drums"
    if not drums:
        program = tr.params.get("program", PROGRAMS.get(tr.kind, 0))
        ev.append((0, 0, mido.Message("program_change", channel=ch, program=program)))
    is_gtr = tr.kind == "guitar"
    keyswitches = tr.params.get("keyswitches", False)
    if is_gtr:
        # pitch bend range +/-2 semitones (RPN 0)
        for c, v in ((101, 0), (100, 0), (6, 2), (38, 0)):
            ev.append((0, 0, mido.Message("control_change", channel=ch, control=c, value=v)))
    last_ks = None
    prev = None
    for nt in sorted(tr.notes, key=lambda x: (x.t, x.pitch)):
        t0 = ticks(nt.t)
        if nt.mods.get("offset_s"):
            t0 += int(nt.mods["offset_s"] / (60.0 / tempo.bpm_at(nt.t)) * TPB)
        t1 = max(t0 + 1, ticks(nt.t + nt.dur))
        pitch = tr.params.get("midi_note", nt.pitch)
        if is_gtr:
            if keyswitches:
                pick = nt.mods.get("pick", "d")
                if nt.art == "pm":
                    ks = "pm_d" if pick == "d" else "pm_u"
                elif nt.art in ("ho", "po"):
                    ks = nt.art
                elif nt.art == "slide" and prev is not None:
                    ks = "slide_u" if nt.pitch > prev.pitch else "slide_d"
                    iv = min(7, max(1, abs(nt.pitch - prev.pitch)))
                    ev.append((max(0, t0 - 3), 1, mido.Message("control_change", channel=ch, control=26,
                                                               value=CC26[iv])))
                elif nt.art == "dead":
                    ks = "dead"
                else:
                    ks = "sus_d" if pick == "d" else "sus_u"
                if ks != last_ks and nt.mods.get("chord", 0) == 0:
                    kt = max(0, t0 - 4)
                    ev.append((kt, 1, mido.Message("note_on", channel=ch, note=KS[ks], velocity=100)))
                    ev.append((kt + 2, 1, mido.Message("note_off", channel=ch, note=KS[ks], velocity=0)))
                    last_ks = ks
                if nt.mods.get("long"):
                    ev.append((max(0, t0 - 2), 1, mido.Message("control_change", channel=ch, control=23, value=127)))
            bend = nt.mods.get("bend", 0.0)
            pitch = nt.pitch - int(round(bend))  # play the lower note and bend it up
            if (bend or nt.mods.get("vib")) and nt.mods.get("chord") is None:
                for b_off, cents in bend_curve(nt, 60.0 / tempo.bpm_at(nt.t)):
                    v = int(max(-8192, min(8191, cents / 200.0 * 8191)))
                    ev.append((t0 + ticks(b_off), 2, mido.Message("pitchwheel", channel=ch, pitch=v)))
                ev.append((t1, 0, mido.Message("pitchwheel", channel=ch, pitch=0)))
            prev = nt
        vel = int(max(1, min(127, nt.vel)))
        ev.append((t0, 3, mido.Message("note_on", channel=ch, note=int(pitch), velocity=vel)))
        ev.append((t1, 0, mido.Message("note_off", channel=ch, note=int(pitch), velocity=0)))
    return ev


def to_track(title, events):
    mt = mido.MidiTrack()
    mt.append(mido.MetaMessage("track_name", name=title, time=0))
    events.sort(key=lambda e: (e[0], e[1]))
    last = 0
    for t, _, msg in events:
        mt.append(msg.copy(time=t - last))
        last = t
    mt.append(mido.MetaMessage("end_of_track", time=TPB))
    return mt


def export(path, tracks, tempo, end_beat, title="", key=None, sections=(), meters=((0.0, (4, 4)),)):
    """tracks: list of Track; sections: (name, beat) pairs; meters: (beat, (numerator, denominator)) pairs;
    key: e.g. "Em" or "F#m". Returns the mido.MidiFile."""
    mf = mido.MidiFile(type=1, ticks_per_beat=TPB)
    meta = []
    if key:
        meta.append((0, 0, mido.MetaMessage("key_signature", key=key)))
    b, last = 0.0, None
    while b < end_beat:  # the tempo is sampled every half beat, so ramps become small steps
        us = mido.bpm2tempo(60 * 0.5 / (tempo.sec(b + 0.5) - tempo.sec(b)))
        if last is None or abs(us - last) >= 200:
            meta.append((ticks(b), 0, mido.MetaMessage("set_tempo", tempo=us)))
            last = us
        b += 0.5
    for beat, (num, den) in meters:
        meta.append((ticks(beat), 0, mido.MetaMessage("time_signature", numerator=num, denominator=den)))
    for name, beat in sections:
        meta.append((ticks(beat), 1, mido.MetaMessage("marker", text=name)))
    mf.tracks.append(to_track(title, meta))
    ch = 0
    for tr in tracks:
        if not tr.notes or tr.params.get("midi", True) is False:
            continue
        if tr.kind == "drums":
            mf.tracks.append(to_track(tr.name, track_events(tr, 9, tempo)))
            continue
        mf.tracks.append(to_track(tr.name, track_events(tr, ch, tempo)))
        ch = 10 if ch == 8 else min(15, ch + 1)  # more than 15 instruments share the last channel
    mf.save(path)
    return mf
