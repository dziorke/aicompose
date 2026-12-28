# SPDX-License-Identifier: GPL-3.0-or-later
"""Folders and settings shared by all modules.

AICOMPOSE_HOME  working folder: out/, stems/, midi/, voice/ and cache/ are created in it (default: current folder)
AICOMPOSE_LIBS  sound libraries (default: <home>/libs, or libs/ in the engine's repository if only that exists)

Both are read once, when the first engine module is imported, so set them before starting Python.
"""
import os
import time

HOME = os.path.abspath(os.environ.get("AICOMPOSE_HOME", os.getcwd()))
_REPO_LIBS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "libs")
_DEFAULT = _REPO_LIBS if os.path.isdir(_REPO_LIBS) and not os.path.isdir(os.path.join(HOME, "libs")) else \
    os.path.join(HOME, "libs")
LIBS = os.path.abspath(os.environ.get("AICOMPOSE_LIBS", _DEFAULT))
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
        "  work now. If the libraries are in another folder, set AICOMPOSE_LIBS before starting Python.")


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)
