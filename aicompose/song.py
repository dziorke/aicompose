# SPDX-License-Identifier: GPL-3.0-or-later
"""The steps that every song repeats: sections and tempo, placing sounds, level calibration, automation, ducking,
mastering and export.

    song = Song("my_song_v1", sections=[("intro", 0, 4), ("drop", 4, 8)], tempo=[(0, 120), (4, 174)], key="Em")
    lead = song.track("lead", "lead")              write notes (score.melody, score.grid, Track.add)
    x = song.play(engine, "lead")                  or render a sampler / synthesizer into an array
    song.set_reference(drums, "drop")
    stems = {"drums": drums, "lead": song.at(x, -5, "drop")}
    song.finish(stems, lead=["lead"], duck=["pad"])
"""
import json
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import soundfile as sf

from . import loop as L
from . import mix as X
from . import midi
from .engines import SR
from .mp3 import wav_to_mp3
from .paths import CACHE, MIDI, OUT, STEMS, log
from .score import TempoMap, Track


class EmptySectionError(ValueError):
    """An instrument was calibrated in a section where it does not play."""


class Song:
    def __init__(self, name, sections, tempo, title=None, key=None, meters=((0, (4, 4)),), tail=8.0):
        """name: file name of the render. sections: list of (name, first bar, number of bars), bars count from 0.
        tempo: BPM, or a list of (bar, bpm) and (bar, bpm_start, bpm_end), or a TempoMap in beats. A ramp runs until
        the next entry. meters: list of (bar, (numerator, denominator)). tail: seconds after the last bar."""
        self.name, self.title, self.key = name, title or name, key
        self.sections = [tuple(s) for s in sections]
        names = [s[0] for s in self.sections]
        if len(set(names)) != len(names):
            raise ValueError("section names must be unique")
        self.bars = max(b + k for _, b, k in self.sections)
        self.meters = sorted(meters)
        if not self.meters or self.meters[0][0] != 0:
            raise ValueError("the first meter must start at bar 0")
        self.tempo = tempo if isinstance(tempo, TempoMap) else self._tempo_map(tempo)
        self.total = self.sec(self.beat(self.bars)) + tail     # length of the render in seconds
        self.n = int(self.total * SR)                          # ... and in samples
        self.loop_n = round(self.sec(self.beat(self.bars)) * SR)    # the bars without the tail, in samples
        self.tracks = {}
        self.ref = None

    def _tempo_map(self, tempo):
        if isinstance(tempo, (int, float)):
            tempo = [(0, tempo)]
        tempo = sorted(tuple(x) for x in tempo)
        if tempo[0][0] != 0:
            raise ValueError("the first tempo must start at bar 0")
        if tempo[-1][1] != tempo[-1][-1]:
            raise ValueError("a tempo ramp needs a following entry that says where it ends")
        return TempoMap([(self.beat(x[0]), x[1], x[-1]) for x in tempo])

    # ------------------------------------------------------------------ time
    def beat(self, bar):
        """First beat (quarter note) of a bar."""
        out = 0.0
        for i, (b0, (num, den)) in enumerate(self.meters):
            b1 = self.meters[i + 1][0] if i + 1 < len(self.meters) else float("inf")
            if bar <= b0:
                break
            out += (min(bar, b1) - b0) * num * 4.0 / den
        return out

    def sec(self, beat):
        """Beat -> seconds."""
        return self.tempo.sec(beat)

    def dur(self, note):
        """Length of a note in seconds."""
        return self.sec(note.t + note.dur) - self.sec(note.t)

    def section(self, name):
        """(first bar, number of bars); the name must match exactly."""
        for nm, b, k in self.sections:
            if nm == name:
                return b, k
        raise ValueError(f"no section {name!r}; there are {[x[0] for x in self.sections]}")

    def start(self, name):
        """First beat of a section."""
        return self.beat(self.section(name)[0])

    def window(self, name):
        """(start, end) of a section in seconds."""
        b, k = self.section(name)
        return self.sec(self.beat(b)), self.sec(self.beat(b + k))

    def cut(self, x, name):
        """The part of a signal that lies in a section."""
        t0, t1 = self.window(name)
        return x[..., int(t0 * SR): int(t1 * SR)]

    # ------------------------------------------------------------------ writing and rendering
    def track(self, name, kind, **params):
        """Creates a track (kind and params decide how it goes to MIDI, see midi.py)."""
        if name in self.tracks:
            raise ValueError(f"track {name!r} exists already")
        self.tracks[name] = Track(name, kind, params=params)
        return self.tracks[name]

    def notes(self, track):
        """Notes of a track given by name, as a Track or as a list of notes."""
        if isinstance(track, str):
            if track not in self.tracks:
                raise ValueError(f"no track {track!r}; there are {list(self.tracks)}")
            track = self.tracks[track]
        return track.notes if isinstance(track, Track) else list(track)

    def times(self, *tracks):
        """Sorted start times (seconds) of all notes in the tracks, e.g. for mix.pump."""
        return sorted(self.sec(x.t) for t in tracks for x in self.notes(t))

    def zeros(self):
        """An empty stereo buffer for song.put."""
        return np.zeros((2, self.n), np.float32)

    def fit(self, x):
        """Cuts or pads audio to the length of the song."""
        return X.fit(x, self.n)

    def put(self, buf, beat, y, pan=0.0, gain=1.0):
        """Adds a mono sound to a stereo buffer at a beat."""
        X.put(buf, self.sec(beat), y, pan, gain)

    def play(self, source, track, pan=0.0):
        """Renders a track to stereo. source: a sampler (an object with render()) or a function
        f(index, note, seconds) that returns one mono sound; the sound is scaled by velocity / 127."""
        notes = self.notes(track)
        if hasattr(source, "render"):
            x = self.fit(source.render(notes, self.tempo, self.total))
            return x if x.ndim == 2 else X.pan(x, pan)
        buf = self.zeros()
        for i, x in enumerate(notes):
            self.put(buf, x.t, source(i, x, self.dur(x)), pan, x.vel / 127)
        return buf

    # ------------------------------------------------------------------ levels
    def set_reference(self, x, section):
        """All at() levels are relative to this signal in this section (usually the drum bus)."""
        level = X.active_level(self.cut(x, section))
        if level < 1e-6:
            raise EmptySectionError(f"the reference is silent in {section!r}; {self._plays_in(x)}")
        self.ref = level

    def _plays_in(self, x):
        """For error messages: the sections in which a signal is not silent."""
        names = [nm for nm, _, _ in self.sections if X.active_level(self.cut(x, nm)) > 1e-6]
        return f"it plays in {names}, name one of these" if names else "it is silent in the whole song, has it any notes?"

    def at(self, x, level_db, section):
        """Scales a signal so that its level in the section is level_db relative to the reference. Only the moments
        in which the instrument plays are measured. Raises EmptySectionError if it does not play there: the huge
        gain would push the rest of the mix to silence."""
        if self.ref is None:
            raise RuntimeError("call set_reference() first")
        w = X.active_level(self.cut(x, section))
        if w < self.ref * 1e-3:
            raise EmptySectionError(f"calibration in an empty section {section!r}: level {w:.2e}; "
                                    f"{self._plays_in(x)}")
        return x * (self.ref / w) * X.db(level_db)

    def env(self, points, ramp=0.4):
        """Gain curve for automation. points: list of (section name or beat, dB); each value holds until the next.
        Use: stems["pad"] = stems["pad"] * song.env([("intro", 3), ("drop", 0)])"""
        pts = [(self.sec(self.start(p) if isinstance(p, str) else p), g) for p, g in points]
        return X.envelope_gain(self.n, pts, ramp)

    # ------------------------------------------------------------------ mix, master, export
    def _check_layers(self, stems, layers):
        """{stem: its layer}; every stem must be in exactly one layer."""
        home = {}
        for name, members in layers.items():
            if isinstance(members, str):
                raise ValueError(f"layer {name!r}: write a list of stems, [{members!r}]")
            for k in members:
                if k not in stems:
                    raise ValueError(f"layer {name!r}: no stem {k!r}; there are {list(stems)}")
                if k in home:
                    raise ValueError(f"the stem {k!r} is in the layers {home[k]!r} and {name!r}; played together it would sound twice")
                home[k] = name
        lost = [k for k in stems if k not in home]
        if lost:
            raise ValueError(f"these stems are in no layer: {lost}")
        return home

    def mixdown(self, stems, lead=(), duck=(), duck_db=-3.0, target_lufs=-9.5, tilt=None, fade=2.0, pre_master=None,
                loop=False, layers=None):
        """Left/right balance of every stem, the 900-4500 Hz band of the duck stems lowered under the lead stems,
        sum, master, trimming of silence at the end. pre_master: a function applied to the sum before mastering.
        loop: exactly the bars of the song, with the tail folded onto the start, no fade; pre_master gets the loop with
        some seconds of itself before and after. layers: see finish(); here a lead only ducks stems of its own layer.
        Returns (master, stems, statistics)."""
        stems = {k: X.balance_lr(v) for k, v in stems.items()}
        unknown = [k for k in (*lead, *duck) if k not in stems]
        if unknown:
            raise ValueError(f"no such stems: {unknown}; there are {list(stems)}")
        home = self._check_layers(stems, layers) if layers else {}
        if lead and layers:
            dry = dict(stems)
            for k in duck:
                keys = [dry[j] for j in lead if home[j] == home[k]]
                if keys:
                    stems[k] = X.duck_band(stems[k], sum(keys), depth_db=duck_db)
        elif lead:
            key = sum(stems[k] for k in lead)
            for k in duck:
                stems[k] = X.duck_band(stems[k], key, depth_db=duck_db)
        if loop:
            stems = {k: L.fold(v, self.loop_n, repr(k)) for k, v in stems.items()}
        mixbus = sum(stems.values())
        peak = float(np.max(np.abs(mixbus)))
        if peak < 1e-6:
            raise ValueError("the mix is silent: no stem contains any sound; check that the tracks have notes")
        norm = 0.5 / peak
        stems = {k: v * norm for k, v in stems.items()}
        mixbus = mixbus * norm
        if loop:
            master, stats = L.master(mixbus, pre_master, target_lufs=target_lufs, tilt=tilt)
            return master, stems, stats
        if pre_master is not None:
            mixbus = pre_master(mixbus)
        master, stats = X.master(mixbus, target_lufs=target_lufs, tilt=tilt)
        nz = np.where(np.max(np.abs(master), axis=0) > 1e-4)[0]
        end = min(master.shape[1], nz[-1] + int(0.5 * SR))
        master = master[:, :end]
        f = min(end, int(fade * SR))
        if f > 0:
            master[:, -f:] *= np.linspace(1, 0, f)
        return master, {k: v[:, :end] for k, v in stems.items()}, stats

    def export(self, master, stems, mp3=True):
        """Writes out/<name>.wav (24 bit) and .mp3, stems/<name>/*.flac, midi/<name>.mid and the data that
        analyze.py reads (cache/). Files with the same name are overwritten, with a message."""
        sd = os.path.join(STEMS, self.name)
        for d in (OUT, MIDI, CACHE, sd):
            os.makedirs(d, exist_ok=True)
        wav = os.path.join(OUT, self.name + ".wav")
        if os.path.exists(wav):
            log(f"note: this replaces the earlier render of {self.name!r}; a new name keeps both versions")
        sf.write(wav, master.T, SR, subtype="PCM_24")
        if mp3:
            wav_to_mp3(wav)
        with ThreadPoolExecutor(4) as ex:
            list(ex.map(lambda kv: sf.write(os.path.join(sd, kv[0] + ".flac"), np.clip(kv[1], -1, 1).T, SR,
                                            subtype="PCM_24"), stems.items()))
        np.savez(os.path.join(CACHE, self.name + "_stems.npz"), master=master, **stems)
        with open(os.path.join(CACHE, self.name + "_sections.json"), "w", encoding="utf-8") as fh:
            json.dump([(nm, *self.window(nm)) for nm, _, _ in self.sections], fh)
        with open(os.path.join(CACHE, self.name + "_info.json"), "w", encoding="utf-8") as fh:
            json.dump({"bars": [self.sec(self.beat(b)) for b in range(self.bars + 1)],
                       "notes": {k: self._notes_per_section(t) for k, t in self.tracks.items()}}, fh)
        self.export_midi()
        log("saved", wav, f"{master.shape[1] / SR:.1f} s")
        return wav

    def _notes_per_section(self, track):
        out = {}
        for nm, b, k in self.sections:
            count = sum(self.beat(b) <= x.t < self.beat(b + k) for x in track.notes)
            if count:
                out[nm] = count
        return out

    def export_midi(self, path=None):
        """Writes only midi/<name>.mid."""
        os.makedirs(MIDI, exist_ok=True)
        return midi.export(path or os.path.join(MIDI, self.name + ".mid"), list(self.tracks.values()), self.tempo,
                           self.beat(self.bars), self.title, self.key,
                           [(nm, self.beat(b)) for nm, b, _ in self.sections],
                           [(self.beat(b), m) for b, m in self.meters])

    def finish(self, stems, mp3=True, ogg=None, loop=False, layers=None, **options):
        """mixdown() + export(); options as in mixdown(). loop=True: the file repeats without a seam. layers: for example
        {"calm": ["pad", "piano"], "fight": ["drums", "guitars"]}, writes out/<name>_layers/ with one loop per layer;
        includes loop=True. ogg: write OGG files too (default: only for loops)."""
        loop = loop or bool(layers)
        if layers and options.get("pre_master"):
            raise ValueError("pre_master cannot be used with layers: an effect on the sum cannot be split between them")
        log("mix and master...")
        master, stems, stats = self.mixdown(stems, loop=loop, layers=layers, **options)
        log("master:", {k: round(float(v), 2) for k, v in stats.items()})
        path = self.export(master, stems, mp3=mp3)
        if ogg or (ogg is None and loop):
            L.write_ogg(path[:-4] + ".ogg", master)
        if loop:
            L.mark_wav(path)
            self._describe_loop()
        if layers:
            parts, stats = L.master_layers({nm: sum(stems[k] for k in ks) for nm, ks in layers.items()},
                                           options.get("target_lufs", -9.5), options.get("tilt"))
            folder = os.path.join(OUT, self.name + "_layers")
            for nm, x in parts.items():
                L.write(folder, nm, x)
            log(f"layers: {', '.join(parts)} in {folder}; all together {stats['lufs_all_layers']:.1f} LUFS, highest possible "
                f"peak {stats['worst_peak_dbtp']:.2f} dBTP")
        return path

    def _describe_loop(self):
        """Prints what a game engine wants to know and adds it to the data for analyze."""
        beats = self.beat(self.bars)
        bpm = self.tempo.seg[0][1] if all(v0 == v1 == self.tempo.seg[0][1] for _, v0, v1 in self.tempo.seg) else None
        path = os.path.join(CACHE, self.name + "_info.json")
        with open(path, encoding="utf-8") as fh:
            info = json.load(fh)
        info["loop"] = {"samples": self.loop_n, "seconds": self.loop_n / SR, "bars": self.bars, "beats": beats, "bpm": bpm}
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(info, fh)
        log(f"loop: {self.loop_n} samples ({self.loop_n / SR:.3f} s), {self.bars} bars, {beats:g} beats, "
            f"{f'{bpm:g} BPM' if bpm else 'changing tempo'}; use the WAV or OGG, an MP3 has a gap at the seam")
