# SPDX-License-Identifier: GPL-3.0-or-later
"""Folders and settings shared by all modules.

MUSIC_ENGINE_HOME  working folder: out/, stems/, midi/, voice/ and cache/ are created in it (default: current folder)
MUSIC_ENGINE_LIBS  sound libraries (default: <home>/libs)

Both are read once, when the first engine module is imported, so set them before starting Python.
"""
import os
import time

HOME = os.path.abspath(os.environ.get("MUSIC_ENGINE_HOME", os.getcwd()))
LIBS = os.path.abspath(os.environ.get("MUSIC_ENGINE_LIBS", os.path.join(HOME, "libs")))
OUT = os.path.join(HOME, "out")
STEMS = os.path.join(HOME, "stems")
MIDI = os.path.join(HOME, "midi")
VOICE = os.path.join(HOME, "voice")
CACHE = os.path.join(HOME, "cache")


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)
