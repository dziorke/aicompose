# SPDX-License-Identifier: GPL-3.0-or-later
"""Installs the Claude skill "make-music", so that Claude Code can make songs from any folder:

    python -m aicompose.install_skill                     for you, in every project (~/.claude/skills)
    python -m aicompose.install_skill --to <folder>       into another skills folder, e.g. my-project/.claude/skills

It copies skills/make-music/SKILL.md and writes into the copy where this engine and its Python are. Run it again if you
move the repository. To remove the skill, delete the folder make-music.
"""
import argparse
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(REPO, "skills", "make-music", "SKILL.md")


def install(folder):
    if not os.path.isfile(SOURCE):
        raise SystemExit(f"{SOURCE} is missing; install the engine from the cloned repository with "
                         "python -m pip install -e .")
    with open(SOURCE, encoding="utf-8") as fh:
        text = fh.read()
    for key, value in (("Engine folder", REPO), ("Python", sys.executable)):
        line = f"- {key}: not recorded"
        if text.count(line) != 1:
            raise SystemExit(f"{SOURCE} has no line {line!r}")
        text = text.replace(line, f"- {key}: `{value}`")
    path = os.path.join(os.path.abspath(os.path.expanduser(folder)), "make-music", "SKILL.md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="python -m aicompose.install_skill", description="Installs the Claude skill.")
    ap.add_argument("--to", default="~/.claude/skills", help="skills folder (default: ~/.claude/skills)")
    print("installed", install(ap.parse_args().to))
