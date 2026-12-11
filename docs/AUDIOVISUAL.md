# Videos (MOFLEX): subtitling the cutscenes

Status: **documented** here; the method was used in the Brazilian Portuguese build (18 videos subtitled, approved in
an emulator; console test pending). The tools are **not** part of this kit, because they depend on third-party
programs. **This repository publishes no audio, video, image or transcription from the game.**

## The files

`romfs/movie/mm4-sNN.moflex`: 20 videos (s01–s21 with gaps). They use Mobiclip video at 400×224 and 29.91 fps
(2991/100), with a separate audio stream. Two of them (s18 and s21) have no speech and need no change.
Japanese speech is **audio only**. The game shows no subtitles, and no dialogue text for the cutscenes exists in the
game files. Some lines match dialogue texts (`.msg`) word for word, and existing translations can be reused there.

## Pipeline that worked

| Step | What | Tools that worked (licenses: check yourself) |
|---|---|---|
| 1. Inspect / verify | stream info, frame count, hashes | MoflexTool (open source, LGPL-2.1+) |
| 2. Export | video to raw frames, audio to WAV | MoflexTool `export-video` / `export-audio` |
| 3. Transcribe | Japanese speech → timed text, with a glossary of names from the game | Whisper large-v3 via faster-whisper (MIT), run locally |
| 4. Review | fix recognition errors **against the audio**, align with game texts | by hand |
| 5. Translate and time | `.ass` subtitles (positions per line, safe area, box opacity) | any editor; Aegisub |
| 6. Burn in | render subtitles onto the frames | FFmpeg + libass; a font with an open license (e.g. SIL OFL) |
| 7. Re-encode | Mobiclip, **same size, same frame rate, same frame count** | MoflexTool `encode` |
| 8. Mux | new video + the **original** audio and descriptors | a muxer that rebuilds the original container byte for byte when nothing changed (test it on all 20) |
| 9. Validate | frame count, duration, audio identical, packet sizes, contact sheets | FFmpeg (`-fps_mode passthrough`, or frames are duplicated/dropped) |
| 10. Insert | LayeredFS `romfs/movie/` or rebuilt RomFS | `mm4kit` RomFS rebuild |

## Limits and traps

- Keep resolution, frame rate, frame count and the audio stream **identical**. The game syncs by the container.
- Keep each packet within the **size envelope** of the original (the largest keyframe and packet sizes per video).
  Bigger packets played fine in an emulator but are a risk on real hardware. Encode by segments and re-check.
- Small fonts blur on a 400×224 grid. Measure: our tests chose a size that lands on whole pixels (19.5 px for a
  semi-condensed sans), with a semi-opaque box.
- Credits and burned-in Japanese text (opening, lyrics) occupy parts of the frame. Move subtitles per line.
- Speech recognition misses names. Give it a glossary taken from the game texts, and review every line against the
  audio.
- Do not publish the transcriptions or the videos. Share only your own subtitle files, and only if your license allows it.
