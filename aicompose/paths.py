# SPDX-License-Identifier: GPL-3.0-or-later
"""Folders and settings shared by all modules.

Every setting is looked up in this order: environment variable, aicompose.toml in the song's folder (the current folder,
then the folder of the script that is started), aicompose.toml in the engine's repository, default.

    aicompose.toml   variable                default
    home             AICOMPOSE_HOME          current folder; out/, stems/, midi/, voice/ and cache/ are created in it
    libs             AICOMPOSE_LIBS          <home>/libs, or libs/ in the engine's repository if only that exists
    device           AICOMPOSE_NAM_DEVICE    auto (guitar amplifiers: auto, cpu, cuda)
    mix_variant      AICOMPOSE_MIX_VARIANT   3

Folders in the file are relative to the file. Everything is read once, when the first engine module is imported.
"""
import os
import sys
import time
import tomllib

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS = "aicompose.toml"
VARIABLES = {"home": "AICOMPOSE_HOME", "libs": "AICOMPOSE_LIBS", "device": "AICOMPOSE_NAM_DEVICE",
             "mix_variant": "AICOMPOSE_MIX_VARIANT"}
ALLOWED = {"device": ("auto", "cpu", "cuda"), "mix_variant": ("0", "1", "2", "3")}


def _read_settings(path):
    """{name: value} from one aicompose.toml; a mistake in it stops the program with an explanation."""
    try:
        with open(path, encoding="utf-8-sig") as fh:            # Windows editors may add a byte order mark
            data = tomllib.loads(fh.read())
    except tomllib.TOMLDecodeError as e:
        raise SystemExit(f"cannot read {path}: {e}\n  Write Windows folders with / or in single quotes: "
                         "libs = 'D:\\sounds'") from None
    out = {}
    for key, value in data.items():
        if key not in VARIABLES:
            raise SystemExit(f"{path}: unknown setting {key!r}; there are {', '.join(VARIABLES)}")
        value = str(value)
        if key in ALLOWED:
            if value.lower() not in ALLOWED[key]:
                raise SystemExit(f"{path}: {key} = {value!r} is not possible; choose {', '.join(ALLOWED[key])}")
            out[key] = value.lower()
        else:
            out[key] = os.path.abspath(os.path.join(os.path.dirname(path), os.path.expanduser(value)))
    return out


def _settings_files():
    folders = [os.getcwd()]
    for a in sys.argv[:2]:                                      # python song.py, python -m aicompose.preview song.py
        folder = os.path.dirname(os.path.abspath(a))
        if a.endswith(".py") and os.path.isfile(a) and folder != os.path.dirname(os.path.abspath(__file__)):
            folders.append(folder)
    files = [os.path.join(f, SETTINGS) for f in (*folders, REPO)]
    return [(f, _read_settings(f)) for f in dict.fromkeys(files) if os.path.isfile(f)]


_FILES = _settings_files()


def setting(key, default):
    """(value, where it comes from)"""
    if VARIABLES[key] in os.environ:
        return os.environ[VARIABLES[key]], VARIABLES[key]
    for path, values in _FILES:
        if key in values:
            return values[key], path
    return default, "default"


HOME = os.path.abspath(setting("home", os.getcwd())[0])
_REPO_LIBS = os.path.join(REPO, "libs")
_DEFAULT = _REPO_LIBS if os.path.isdir(_REPO_LIBS) and not os.path.isdir(os.path.join(HOME, "libs")) else \
    os.path.join(HOME, "libs")
LIBS = os.path.abspath(setting("libs", _DEFAULT)[0])
OUT = os.path.join(HOME, "out")
STEMS = os.path.join(HOME, "stems")
MIDI = os.path.join(HOME, "midi")
VOICE = os.path.join(HOME, "voice")
CACHE = os.path.join(HOME, "cache")


class MissingLibrary(RuntimeError):
    """A sound library, amplifier model or cabinet is not where the engine looks for it."""


def missing(path, hint=""):
    """The error for a missing library, with the next step."""
    return MissingLibrary(
        f"no samples: {path}\n"
        f"  The library folder is {LIBS}" + ("" if os.path.isdir(LIBS) else " (this folder does not exist)") + ".\n"
        + (f"  {hint}\n" if hint else "") +
        "  Next: run `python -m aicompose.doctor`. It lists what is missing, where to get it and which instruments\n"
        "  work now. If the libraries are in another folder, write the folder as libs = '...' into\n"
        "  aicompose.toml next to your song, or set AICOMPOSE_LIBS before starting Python.")


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)
