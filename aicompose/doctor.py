# SPDX-License-Identifier: GPL-3.0-or-later
"""Shows what this computer can play now:

    python -m aicompose.doctor            libraries, amplifier models, voices, devices and instruments
    python -m aicompose.doctor --play     also plays one note on every instrument that should work
    python -m aicompose.doctor --json     the same as JSON

Nothing is changed or downloaded. An instrument counts as ready if every file group it needs is found; --play proves
it by rendering a note.
"""
import argparse
import contextlib
import glob
import importlib.metadata
import importlib.util
import json
import os
import platform
import shutil
import socket
import sys
import time

from . import mix as X
from .engines import DrumEngine
from .paths import HOME, LIBS, REPO, SETTINGS, VARIABLES, setting
from .synth_industrial import METAL
from .synth_world import PERC_MAP

UI = "https://unreal-instruments.wixsite.com/unreal-instruments/"
IOWA = "https://theremin.music.uiowa.edu/"
VSCO = "https://github.com/sgossner/VSCO-2-CE"
CABS = sorted({"003b-SM57-V30-4x12.wav", "005b-SM57-V30-4x12.wav", "014b-MD421-V30-4x12.wav", "015b-MD421-V30-4x12.wav",
               "018b-AT4050-V30-4x12.wav", "019b-AT4050-V30-4x12.wav", "013b-MD421-V30-4x12.wav",
               "002b-SM57-V30-4x12.wav", "016b-MD421-G12T75-4x12.wav"})
IR = "kalthallen/KalthallenCabsIR/Kalthallen IRs/"
KIT = "DrumGizmo.MuldjordKit/DrumGizmo/MuldjordKit/Samples/"

# id: (title, file patterns that must each match something, where to get it, terms)
LIBRARIES = {
    "guitar": ("METAL-GTX electric guitar", [f"UI_METAL-GTX/Samples/{d}/*.flac" for d in (
        "Sus_Down", "Sus_Up", "Mute_Down", "Mute_Up")], UI + "metal-gtx", "free to use"),
    "bass": ("Standard Bass V2", [f"Ui_Standard_Bass_V2/Samples/{d}/*.flac" for d in (
        "Sus_Down", "Sus_Up", "Mute_Down", "Mute_Up")], UI + "standard-bass", "free to use"),
    "drums": ("MuldjordKit drum kit", [KIT + d + "/*.flac" for d in sorted(set(DrumEngine.KEYMAP.values()))],
              "https://github.com/sfzinstruments/DrumGizmo.MuldjordKit", "CC BY 4.0, credit required"),
    "strings": ("VSCO 2 CE strings", ["VSCO-2-CE/Strings/Violin Section/susVib/*.wav",
                                      "VSCO-2-CE/Strings/Viola Section/susvib/*.wav",
                                      "VSCO-2-CE/Strings/Cello Section/susvib/*.wav",
                                      "VSCO-2-CE/Strings/Solo Contrabass/SusNV/*.wav"], VSCO, "CC0"),
    "brass": ("VSCO 2 CE brass", [f"VSCO-2-CE/Brass/{d}/{a}/*.wav" for d in ("F Horn", "Tenor Trombone")
                                  for a in ("sus", "stac")], VSCO, "CC0"),
    "piano": ("VSCO 2 CE piano", ["VSCO-2-CE/Keys/Upright Piano/*.wav", "VSCO-2-CE/Keys/Upright Piano/MappingChart.txt"],
              VSCO, "CC0"),
    "organ": ("VSCO 2 CE organ", ["VSCO-2-CE/Keys/Organ/Loud/*.wav", "VSCO-2-CE/Keys/Organ/Quiet/*.wav"], VSCO, "CC0"),
    "timpani": ("VSCO 2 CE timpani", ["VSCO-2-CE/Percussion/Timpani/*.wav"], VSCO, "CC0"),
    "hand_percussion": ("VSCO 2 CE hand percussion", [f"VSCO-2-CE/Percussion/{p}*.wav" for p in PERC_MAP.values()],
                        VSCO, "CC0"),
    "metal_percussion": ("VSCO 2 CE anvil, brake drum, ratchet", [f"VSCO-2-CE/Percussion/{p}*.wav" for p in METAL.values()],
                         VSCO, "CC0"),
    "rhythm_amp": ("Amplifier model, rhythm guitar", ["NAM_models/" + X.RHYTHM_AMP],
                   "https://github.com/pelennor2170/NAM_models", "GPL-3"),
    "lead_amp": ("Amplifier model, lead guitar", ["NAM_models/" + X.LEAD_AMP],
                 "https://github.com/pelennor2170/NAM_models", "GPL-3"),
    "cabinets": ("Kalthallen guitar cabinets", [IR + c for c in CABS], "https://shop.kalthallen.de/?page_id=423",
                 "donationware, do not redistribute"),
    "violin": ("Iowa solo violin, cut into notes", ["iowa_violin/notes/*_arco.wav"], IOWA + "MISviolin2012.html",
               "free to use"),
    "bigband": ("Iowa trumpet, saxophone, double bass, prepared", [f"iowa_bigband/{d}_wav/*.wav" for d in (
        "trumpet", "altosax", "bass_pizz")], IOWA + "MIS.html", "free to use"),
    "classical_guitar": ("Philharmonia classical guitar", ["philharmonia_guitar/guitar_*.mp3"],
                         "https://philharmonia.co.uk/audio-sound-samples/", "do not redistribute the samples"),
    "saxophone": ("Philharmonia saxophone", ["philharmonia_sax/saxophone_*.mp3"],
                  "https://philharmonia.co.uk/audio-sound-samples/", "do not redistribute the samples"),
    "church_organ": ("FreePats church organ", ["freepats_organ/*/*.sfz", "freepats_organ/*/samples/*.wav"],
                     "https://freepats.zenvoid.org/Organ/pipe-organ.html", "CC0"),
    "bells": ("FreePats tubular bells", ["freepats_bells/**/*.flac"],
              "https://freepats.zenvoid.org/ChromaticPercussion/tubular-bells.html", "CC0"),
    "vocal_chops": ("Vocal recording for chops", ["ogavocal/jp_vocal_sfx.wav"],
                    "https://opengameart.org/content/japanese-female-alienrobot-vocal-sfx", "CC0"),
}
# recordings that need a preparation step after the download: library -> (their place, command)
RAW = {"violin": ("iowa_violin/*.aif*", "python -m aicompose.prep_violin"),
       "bigband": ("iowa_bigband/*/*.aif*", "python -m aicompose.prep_bigband")}


def _instruments():
    """name: (how to call it, needed libraries, function(song, track) that plays, test pitch)"""
    from . import engines as E
    from . import engines_bigband as B
    from . import engines_keys as K
    from . import engines_solo as Z
    from . import instruments as I
    from . import synth_industrial, synth_world

    def sampler(make):
        return lambda s, t: s.play(make(), t)

    def sound(make):
        return lambda s, t: s.play(lambda i, n, d: make(), t)
    return {
        "drum_kit": ("instruments.drum_kit (also layered_snare, cymbals)", ["drums"], I.drum_kit, 38),
        "rhythm_guitars": ("instruments.rhythm_guitars", ["guitar", "rhythm_amp", "cabinets"],
                           lambda s, t: I.rhythm_guitars(s, t, t), 40),
        "lead_guitar": ("instruments.lead_guitar", ["guitar", "lead_amp", "cabinets"], I.lead_guitar, 64),
        "clean_guitar": ("instruments.clean_guitar", ["guitar", "cabinets"], I.clean_guitar, 57),
        "bass_guitar": ("instruments.bass_guitar", ["bass"], I.bass_guitar, 33),
        "string_section": ("instruments.string_section", ["strings"], I.string_section, 60),
        "brass_section": ("instruments.brass_section", ["brass"], I.brass_section, 55),
        "piano": ("instruments.piano", ["piano"], I.piano, 60),
        "organ": ("engines.organ_sampler, engines_keys.organ_quiet", ["organ"], sampler(E.organ_sampler), 60),
        "timpani": ("engines.Timpani", ["timpani"], sampler(E.Timpani), 45),
        "hand percussion": ("synth_world.Perc", ["hand_percussion"], sound(lambda: synth_world.Perc().hit(62, 100)), 62),
        "metal percussion": ("synth_industrial.metal", ["metal_percussion"], sound(lambda: synth_industrial.metal("anvil")), 60),
        "solo violin": ("engines_solo.ViolinEngine", ["violin"], sampler(Z.ViolinEngine), 69),
        "classical guitar": ("engines_solo.ClassicalGuitarEngine", ["classical_guitar"],
                             sampler(Z.ClassicalGuitarEngine), 52),
        "trumpet": ('engines_bigband.iowa("trumpet")', ["bigband"], sampler(lambda: B.iowa("trumpet")), 67),
        "alto saxophone": ('engines_bigband.iowa("altosax")', ["bigband"], sampler(lambda: B.iowa("altosax")), 62),
        "double bass": ('engines_bigband.iowa("bass_pizz")', ["bigband"], sampler(lambda: B.iowa("bass_pizz")), 36),
        "short saxophone": ("engines_bigband.PhilSax", ["saxophone"], sampler(B.PhilSax), 62),
        "church organ": ("engines_keys.organ_aeolus", ["church_organ"], sampler(K.organ_aeolus), 60),
        "tubular bells": ("engines_keys.tubular_bells", ["bells"], sampler(K.tubular_bells), 67),
        "vocal chops": ("engines_keys.chop_bank", ["vocal_chops"], sound(lambda: K.chop_bank([60, 64, 67])[0]), 60),
    }


NO_LIBRARY = {
    "leads and pads": "synth: supersaw fm_bell soft_lead saw_lead stab whistle theremin voice_pad; synth_chip: pulse "
                      "triangle epiano fb_saw; synth_world: zurna ney; synth_dark: choir",
    "basses": "synth: sub_bass reese growl psy_bass acid riddim rev_bass screech; synth_dark: dark_bass; "
              "synth_industrial: neuro_fm",
    "drums": "synth: kick808 dnb_kick hc_kick psy_kick raw_kick fc_kick snare_layer; synth_chip: chip_kick chip_snare "
             "chip_hat clap e_kick; synth_world: darbuka cajon castanet palma taiko_layer; synth_dark: techno_kick",
    "effects": "synth: riser impact zap wind vinyl; synth_dark: sea; synth_industrial: siren blip extratone drone",
}


def check_library(key):
    title, patterns, url, terms = LIBRARIES[key]
    lost = [p for p in patterns if not (os.path.isfile(os.path.join(LIBS, p)) if "*" not in p else
                                        next(glob.iglob(os.path.join(LIBS, p), recursive=True), None))]
    r = {"title": title, "found": not lost, "missing": lost, "get": url, "terms": terms, "raw_files": None, "prepare": None,
         "ready_to_prepare": False}
    if key in RAW:
        r["raw_files"], r["prepare"] = RAW[key]
        r["ready_to_prepare"] = bool(lost and glob.glob(os.path.join(LIBS, RAW[key][0])))
    return r


def check_voices():
    from . import espeak, voicevox
    try:
        socket.create_connection(("127.0.0.1", 50021), 0.3).close()
        running = True
    except OSError:
        running = False
    return {
        "espeak": {"title": "eSpeak NG (robotic, many languages)", "found": bool(shutil.which(espeak.EXE)),
                   "command": 'python -m aicompose.espeak <name> "<text>"', "get": "https://github.com/espeak-ng/espeak-ng"},
        "voicevox": {"title": "VOICEVOX (Japanese characters, credit required)",
                     "found": running or os.path.isfile(voicevox.ENGINE),
                     "command": "python -m aicompose.voicevox --list", "get": "https://voicevox.hiroshiba.jp/"},
        "kokoro": {"title": "Kokoro (natural English; may be in another environment, which is not checked)",
                   "found": importlib.util.find_spec("kokoro") is not None,
                   "command": 'python -m aicompose.voice <name> "<text>"', "get": "https://huggingface.co/hexgrad/Kokoro-82M"},
    }


def check_system():
    r = {"python": platform.python_version(), "system": platform.system(), "processors": os.cpu_count(),
         "packages": {}, "amplifier_device": None, "graphics_card": None}
    for p in ("numpy", "scipy", "soundfile", "pedalboard", "pyloudnorm", "mido", "lameenc", "matplotlib", "torch",
              "neural-amp-modeler"):
        try:
            r["packages"][p] = importlib.metadata.version(p)
        except importlib.metadata.PackageNotFoundError:
            r["packages"][p] = None
    if r["packages"]["torch"]:
        import torch

        from .nam_amp import device
        r["amplifier_device"] = device()
        if torch.cuda.is_available():
            r["graphics_card"] = torch.cuda.get_device_name(0)
    return r


def play_test(make, pitch):
    """Renders one note; returns an error text or None."""
    from .song import Song
    try:
        song = Song("doctor", sections=[("a", 0, 1)], tempo=120, tail=0.5)
        song.track("t", "test").add(0, 2, pitch, 100)
        peak = float(abs(make(song, "t")).max())
        return None if peak > 1e-5 else "the note is silent"
    except Exception as e:
        return f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}"


def check_settings():
    """The value of every setting and where it comes from."""
    values = {"home": HOME, "libs": LIBS, "device": None, "mix_variant": None}
    out = {}
    for key, default in (("home", HOME), ("libs", LIBS), ("device", "auto"), ("mix_variant", "3")):
        value, source = setting(key, default)
        out[key] = {"value": values[key] or value, "from": source}
    return out


def examine(play=False):
    libs = {k: check_library(k) for k in LIBRARIES}
    instruments = {}
    for name, (call, needs, make, pitch) in _instruments().items():
        lost = [k for k in needs if not libs[k]["found"]]
        r = {"use": call, "ready": not lost, "needs": needs, "missing": lost, "played": None, "error": None}
        if play and not lost:
            t = time.time()
            r["error"] = play_test(make, pitch)
            r["played"] = r["error"] is None
            r["ready"] = r["played"]
            r["seconds"] = round(time.time() - t, 1)
        instruments[name] = r
    guide = os.path.join(REPO, "AGENTS.md")
    return {"engine": REPO, "guide": guide if os.path.isfile(guide) else None, "python": sys.executable,
            "settings": check_settings(), "library_folder": LIBS, "library_folder_exists": os.path.isdir(LIBS), "working_folder": HOME,
            "system": check_system(), "libraries": libs, "voices": check_voices(), "instruments": instruments,
            "without_libraries": NO_LIBRARY}


def show(r):
    s = r["system"]
    print("engine          ", r["engine"])
    if r["guide"]:
        print("guide for agents", r["guide"])
    print("python          ", s["python"], "-", r["python"])
    print("working folder  ", r["working_folder"], "(songs are written here)")
    print("library folder  ", r["library_folder"], "" if r["library_folder_exists"] else
          f"- DOES NOT EXIST; write libs = \"your folder\" into {SETTINGS} or set AICOMPOSE_LIBS")
    print("settings         " + "\n                 ".join(
        f"{k} = {v['value']}  (from: {v['from']}{'' if v['from'] != 'default' else '; change it with ' + VARIABLES[k]})"
        for k, v in r["settings"].items()))
    print("amplifiers on   ", s["amplifier_device"] or "nothing: torch is not installed", f"({s['graphics_card']})" if s["graphics_card"] else "")
    lost = [p for p, v in s["packages"].items() if v is None]
    print("packages        ", "all installed" if not lost else "MISSING: " + ", ".join(lost) +
          "; run python -m pip install -r requirements.txt")
    ready = [k for k, v in r["instruments"].items() if v["ready"]]
    print(f"\ninstruments that work now ({len(ready)} of {len(r['instruments'])})")
    for k in ready:
        v = r["instruments"][k]
        print("  %-18s %s%s" % (k, v["use"], "" if v["played"] is None else "   played in %.1f s" % v["seconds"]))
    print("\nalways work, without any library")
    for k, v in r["without_libraries"].items():
        print("  %-18s %s" % (k, v))
    rest = {k: v for k, v in r["instruments"].items() if not v["ready"]}
    if rest:
        print("\ninstruments that do not work yet")
        for k, v in rest.items():
            print("  %-18s %s" % (k, v["error"] or "needs " + ", ".join(v["missing"])))
    lost = {k: v for k, v in r["libraries"].items() if not v["found"]}
    if lost:
        print("\nmissing libraries")
        for k, v in lost.items():
            if v["ready_to_prepare"]:
                print(f"  {k}: the recordings are there; run {v['prepare']}")
                continue
            print(f"  {k}: {v['title']} ({v['terms']})\n      get it: {v['get']}")
            more = len(v["missing"]) - 1
            place = os.path.join(r["library_folder"], v["raw_files"] or v["missing"][0]).replace("\\", "/")
            print("      put it: " + place + (f", then run {v['prepare']}" if v["prepare"] else
                                             f" (and {more} more groups of files)" if more else ""))
    print("\nspeech")
    for v in r["voices"].values():
        print("  %-9s %s" % ("found" if v["found"] else "not found", v["title"]), "" if v["found"] else "- " + v["get"])


def main():
    ap = argparse.ArgumentParser(prog="python -m aicompose.doctor", description="Shows what this computer can play now.")
    ap.add_argument("--json", action="store_true", help="print JSON")
    ap.add_argument("--play", action="store_true", help="play one note on every instrument that should work")
    a = ap.parse_args()
    with contextlib.redirect_stdout(sys.stderr):
        r = examine(a.play)
    if a.json:
        print(json.dumps(r, indent=1))
    else:
        show(r)


if __name__ == "__main__":
    main()
