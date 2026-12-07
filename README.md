# Astral Age Sprint — One Minute of Star Magic

A 64-second vertical pilot for an 80s New Age space-magic fantasy series,
rendered entirely from code: nebula skies, chrome geometry, glowing sigils,
synth pads, and one hooded traveller who opens the film before a great chrome
ring and returns beneath it, radiant, at the close.

Entry for the make.fun bounty
[Astral Age Sprint: One Minute of Star Magic](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c).

[![Astral Age Sprint on make.fun](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![Rank](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/haidildariell/astral-age-v1/rank.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![Reward](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/haidildariell/astral-age-v1/reward.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)

## What's in here

- `video.mp4` — the film: 720x1280, 24 fps, 64 s, H.264 + AAC. Eight shots
  of eight seconds: the ring portal, chrome tetrahedra adrift, a sky sigil,
  the chrome garden, an aurora crossing, the cosmic lotus, the pillar circle,
  and the radiant return.
- `make_video.py` — the program that made the video. Every frame is drawn
  with numpy + Pillow and piped to ffmpeg; the score (detuned synth pads in
  D, pentatonic sparkle, sub swells) is synthesised with numpy and muxed in.
  No stock, no clips, no borrowed art or music — all original, all seeded
  and deterministic. Run it with `python3 make_video.py video.mp4`.
- `keyframes.jpg` — the sheet of 8 stills, made from `video.mp4` with the
  competition's exact ffmpeg commands; it is what the judge sees.
- `main.py` — the entrypoint make.fun runs: copies `keyframes.jpg` to the
  output directory as `entry.png` and prints the path. Standard library only.

## License

MIT — see `LICENSE`.
