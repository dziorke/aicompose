# SPDX-License-Identifier: GPL-3.0-or-later
"""Writes docs/signatures.md, the table of every function that a song script can call, from the source code:

    python docs/make_signatures.py            write it
    python docs/make_signatures.py --check    only say whether it is up to date (exit code 1 if not)

Names, arguments, defaults and descriptions are read from the source. What a synthesizer returns is found out by calling
it. The units of the arguments are listed below; a new argument without an entry stops this script, so nothing can be
forgotten silently.
"""
import ast
import inspect
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import numpy as np  # noqa: E402

PITCH, S, BEATS, DB, HZ, SEMI, N, P01 = ("MIDI pitch", "seconds", "beats", "dB", "Hz", "semitones", "samples", "0 to 1")
AUDIO, TIMES = "audio", "list of times in seconds"
PLAIN = None        # a count, a factor or a choice that the description or the default explains

# the unit of an argument, wherever this name is used; "module.function.argument" is an exception for one function
UNITS = {
    "m": PITCH, "midi": PITCH, "root": PITCH, "glide_from": PITCH, "notes": "list of MIDI pitches",
    "carrier_midi": "list of MIDI pitches", "pitch": PITCH,
    "dur": S, "rel": S, "t": S, "t0": S, "t1": S, "ramp": S, "rec": S, "hold": S, "release": S, "attack": S, "fade": S,
    "tail": S, "joint": S, "a": S, "d": S, "r": S,
    "beat": BEATS, "start": BEATS, "step": BEATS,
    "bar": "bar, from 0", "section": "section name", "name": "text", "tracks": "track names",
    "times": TIMES, "hit_times": TIMES, "tom_hits": "dict of lists of seconds",
    "predelay_ms": "ms", "jitter_ms": "ms", "window_ms": "ms",
    "cutoff": HZ, "f_tail": HZ, "f0": HZ, "f1": HZ, "f_lo": HZ, "f_hi": HZ, "fc": HZ, "lo": HZ, "hi": HZ, "freq": HZ, "rate": HZ,
    "arp_rate": HZ, "ring_hz": HZ, "f": HZ, "r0": "kicks per second", "r1": "kicks per second", "cuts": "list of Hz",
    "detune": SEMI, "vib": SEMI, "rise": SEMI, "bend": SEMI, "slide": SEMI, "shift": SEMI, "transpose": SEMI,
    "arp": "list of semitones",
    "n": N, "gate": N, "period": "samples per value", "decay": "1/s", "bpm": "BPM", "phase0": "0 to 1",
    "level_db": DB, "duck_db": DB, "depth_db": DB, "in_gain_db": DB, "cymbals_db": DB, "ceiling_db": DB, "target_lufs": "LUFS",
    "depth": P01, "room": P01, "damp": P01, "width": P01, "dry": P01, "mix": P01, "stut": P01, "drop": P01, "crush": P01,
    "s": P01, "firm": P01, "phrases": "beats or section names", "vel": "1 to 127", "pm_vel": "1 to 127", "pan": "-1 left to 1 right", "p": "-1 left to 1 right",
    "x": AUDIO, "y": AUDIO, "v": AUDIO, "di": AUDIO, "st": AUDIO, "key": AUDIO, "buf": "stereo buffer",
    "synth_chip.epiano.vel": P01, "mix.cab.mix": "list of shares", "mix.envelope_gain.points": "list of (seconds, dB)",
    "mix.reverb.width": P01, "song.at.x": AUDIO, "song.Song.__init__.key": 'text such as "Em"',
    "instruments.layered_snare.room": PLAIN,
    "song.Song.env.points": "list of (section or beat, dB)", "synth.noise.n": N, "synth.stab.notes": "list of MIDI pitches",
    "mix.pan.p": "-1 left to 1 right", "score.name.midi": PITCH, "score.n.name": 'note name, "F#4"',
    "score.power.kind": PLAIN, "song.Song.track": PLAIN, "song.Song.section.name": "section name",
    "song.Song.window.name": "section name", "song.Song.start.name": "section name", "song.Song.cut.name": "section name",
    "instruments.rhythm_guitars.width": P01, "song.Song.play.track": "track name", "song.Song.notes.track": "track name",
    "song.Song.put.y": "mono audio", "mix.put.y": "mono audio", "song.Song.dur.note": "a note",
    "synth.adsr.s": "level 0 to 1", "f_bright": HZ, "mix.db.x": DB, "mix.drums_chain.mics": "dict of audio",
}
for _k in ("seed seeds voices rng ratio index vowel vowels versions pos order q bits down peak drive crackle duty kind roll sorda "
           "open_ k bands layer reverb cabs chain model ir_names target pct g gain points ir os_factor tilt text track art pattern "
           "chords pedal line pm_kind chord_kind sections tempo title meters source params stems lead duck pre_master master mp3 "
           "options path song left right mics loop layers ogg vibrato").split():
    UNITS.setdefault(_k, PLAIN)

# what comes back, where it cannot be found out by calling the function without sound libraries
STEREO = "stereo, as long as the song"
RETURNS = {
    "score.n": "MIDI pitch", "score.name": "note name", "score.duration": "beats", "score.melody": "beat where it ends",
    "score.grid": "beat where it ends", "score.power": "list of MIDI pitches", "score.Track.add": "the note",
    "song.Song.__init__": "the song", "song.Song.beat": BEATS, "song.Song.sec": S, "song.Song.dur": S, "song.Song.section": "(first bar, number of bars)",
    "song.Song.start": BEATS, "song.Song.window": "(start, end) in seconds", "song.Song.cut": "a part of the audio",
    "song.Song.track": "the track", "song.Song.notes": "list of notes", "song.Song.times": TIMES, "song.Song.zeros": STEREO + ", silent",
    "song.Song.fit": "as long as the song", "song.Song.put": "nothing, changes buf", "song.Song.play": STEREO,
    "song.Song.set_reference": "nothing", "song.Song.at": "x, scaled", "song.Song.env": "gain curve; multiply a stem by it",
    "song.Song.mixdown": "(master, stems, statistics)", "song.Song.export": "path of the WAV",
    "song.Song.export_midi": "the MIDI file", "song.Song.finish": "path of the WAV", "synth_world.Perc.hit": "mono",
    "synth_industrial.metal": "mono",
    "mix.lp": "a filter for pb", "mix.pb": "like x", "mix.db": "gain factor", "mix.amp": "mono", "mix.cab": "mono",
    "mix.norm_peak": "like x", "mix.pan": "stereo", "mix.put": "nothing, changes buf", "mix.fit": "n samples",
    "mix.active_level": "level (not in dB)", "mix.balance_lr": "stereo", "mix.envelope_gain": "gain curve", "mix.pump": "gain curve",
    "mix.sweep_lp": "like x", "mix.gate_by_hits": "mono", "mix.rhythm_guitar": "mono", "mix.lead_guitar": "mono",
    "mix.clean_guitar": "stereo", "mix.bass_chain": "mono", "mix.drums_chain": "dict of stereo parts", "mix.parallel_drums": "like x",
    "mix.duck_band": "like x", "mix.strings_bus": "like x", "mix.reverb": "like x, only the reverb", "mix.master_tilt": "list of filters",
    "mix.true_peak_env": "peak per sample", "mix.limiter": "(audio, gain in dB)", "mix.master": "(audio, statistics)",
}
PARTS = [("instruments", "Ready instruments", "They play the notes of a track and return finished stereo audio with their usual effects."),
         ("score", "Notes", ""), ("song", "Song", "`Song(...)` makes the song; the others are its methods."),
         ("synth", "Synthesizers: `synth`", ""), ("synth_chip", "Synthesizers: `synth_chip`", ""),
         ("synth_world", "Synthesizers: `synth_world`", ""), ("synth_dark", "Synthesizers: `synth_dark`", ""),
         ("synth_industrial", "Synthesizers: `synth_industrial`", ""), ("mix", "Mixing: `mix`", "")]
CLASSES = {"score": ["Track"], "song": ["Song"], "synth_world": ["Perc"]}
EXAMPLES = {"m": 57, "dur": .5, "rate": 4, "n": 24000, "notes": [57, 60, 64], "x": np.ones(24000, np.float32) * .1, "fc": 500, "f": 500,
            "q": 2, "freq": 100.0, "versions": [np.zeros(9, np.float32)] * 2, "pos": np.zeros(9), "v": np.ones(24000, np.float32) * .1,
            "y": np.ones(24000, np.float32) * .1, "synth_industrial.kick_train.freq": np.full(24000, 50.0)}


def unit(module, function, argument):
    for key in (f"{module}.{function}.{argument}", argument):
        if key in UNITS:
            return UNITS[key]
    raise SystemExit(f"{module}.{function} has the new argument {argument!r}; add its unit to UNITS in {__file__}")


def found_by_calling(module, name, args):
    """What a synthesizer returns, from the shape of its result."""
    f = getattr(__import__("aicompose." + module, fromlist=[name]), name)
    need = [p.name for p in inspect.signature(f).parameters.values() if p.default is p.empty]
    try:
        y = f(**{a: EXAMPLES.get(f"{module}.{name}.{a}", EXAMPLES.get(a)) for a in need})
    except Exception as e:
        raise SystemExit(f"cannot call {module}.{name}: {e!r}; add it to RETURNS or its arguments to EXAMPLES") from None
    return "number" if np.ndim(y) == 0 else {1: "mono", 2: "stereo"}[np.ndim(y)]


def row(module, node, owner=""):
    full = f"{owner}.{node.name}" if owner else node.name
    a = node.args
    names = [x.arg for x in (*a.posonlyargs, *a.args)]
    defaults = [None] * (len(names) - len(a.defaults)) + a.defaults
    pairs = list(zip(names, defaults))[1 if owner else 0:]
    args = [n if d is None else f"{n}={ast.unparse(d)}" for n, d in pairs]
    args += ([f"*{a.vararg.arg}"] if a.vararg else []) + ([f"**{a.kwarg.arg}"] if a.kwarg else [])
    names = [n for n, _ in pairs] + ([a.vararg.arg] if a.vararg else [])
    if full == "Track.add":                                     # passes everything on to Note
        args, names = ["t", "dur", "pitch", "vel=100", "art='sus'", "mods={}"], []
        units = {BEATS: ["t", "dur"], PITCH: ["pitch"], "1 to 127": ["vel"]}
    else:
        units = {}
        for n in names:
            u = unit(module, full, n)
            if u:
                units.setdefault(u, []).append(n)
    if module == "instruments":
        pitch = "from the track"
    else:
        pitch = "yes" if any("MIDI pitch" in u for u in units) else "no"
    if module == "instruments":
        back = STEREO
    elif f"{module}.{full}" in RETURNS:
        back = RETURNS[f"{module}.{full}"]
    elif module.startswith("synth") and not owner:
        back = found_by_calling(module, node.name, names)
    else:
        raise SystemExit(f"{module}.{full} is new; add what it returns to RETURNS in {__file__}")
    doc = " ".join((ast.get_docstring(node) or "").split())
    if not doc:
        raise SystemExit(f"{module}.{full} has no description; write a docstring")
    doc = doc.replace("e.g. ", "e.g.~").split(". ")[0].replace("e.g.~", "e.g. ")
    call = f"`{owner if node.name == '__init__' else node.name}({', '.join(args)})`"
    cells = [call, "; ".join(f"{', '.join(v)}: {k}" for k, v in units.items()), pitch, back, doc.rstrip(".")]
    return "| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |"


def build():
    out = ["# Signatures", "",
           "Every function that a song script can call, with its defaults. This page is made from the source code by",
           "`python docs/make_signatures.py`; do not edit it by hand. What the functions are for is explained in",
           "[Writing a song](writing-a-song.md).", "",
           "Beats are quarter notes from the start of the song; use them for notes. Seconds are used for sounds and effects;",
           "`song.sec(beat)` turns beats into seconds. Audio is a numpy array at 48 kHz, `(n,)` for mono and `(2, n)` for stereo.",
           "\"Pitch\" says whether you pass a MIDI pitch (C4 = 60). A sound without one, such as a kick, is called as",
           "`song.play(lambda i, note, seconds: Y.dnb_kick(seed=i), \"kick\")`; its notes only give the times and velocities.", ""]
    count = 0
    for module, title, text in PARTS:
        with open(os.path.join(HERE, "..", "aicompose", module + ".py"), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        rows = [row(module, x) for x in tree.body if isinstance(x, ast.FunctionDef) and not x.name.startswith("_")]
        for c in tree.body:
            if isinstance(c, ast.ClassDef) and c.name in CLASSES.get(module, ()):
                rows += [row(module, x, c.name) for x in c.body if isinstance(x, ast.FunctionDef) and
                         (not x.name.startswith("_") or (c.name, x.name) == ("Song", "__init__"))]
        count += len(rows)
        out += [f"## {title}", ""] + ([text, ""] if text else [])
        out += ["| Call | Units | Pitch | Returns | What it is |", "|---|---|---|---|---|", *rows, ""]
    return "\n".join(out), count


if __name__ == "__main__":
    text, count = build()
    path = os.path.join(HERE, "signatures.md")
    if "--check" in sys.argv:
        old = open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
        print(f"{count} functions;", "up to date" if old == text else "signatures.md is OUT OF DATE, run python docs/make_signatures.py")
        sys.exit(old != text)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(f"wrote {count} functions to {path}")
