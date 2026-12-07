#!/usr/bin/env python3
"""Astral Age Sprint entrypoint: hand the still sheet to the grader.

The video itself (video.mp4) was rendered beforehand by make_video.py in
this repository; keyframes.jpg is the sheet of its 8 stills, made with the
competition's exact ffmpeg commands. This program only copies that sheet
to the output directory as entry.png and prints the path.
"""
import os
import shutil


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "entry.png")
    shutil.copyfile(os.path.join(here, "keyframes.jpg"), out)
    print(out)


if __name__ == "__main__":
    main()
