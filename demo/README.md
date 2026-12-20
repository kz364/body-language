# Body Language by The Long Shots

[Watch the one-minute demo on YouTube](https://youtu.be/bDhxI6GEQqQ) · [Download MP4](Body-Language.mp4) · [Captions](Body-Language.srt) · [Voiceover WAV](Body-Language.wav) · [Script](narration.txt)

[![Side and wrist camera views with the finished logo](preview.jpg)](https://youtu.be/bDhxI6GEQqQ)

The arm draws the OpenAI logo while sending a question through pauses.
The offline decoder uses phone motion and RUA job start times. It recovered all
84 symbols including STOP on this recording. Camera-only tracking missed pauses.
See [the trial results](../FINDINGS.md) and [decoder](../rua-sim/assisted_replay.py).
The AI-generated narration uses OpenAI's gpt-4o-mini-tts-2025-12-15 with Cedar,
speed 1.0, WAV output and [these directions](direction.txt). The final track was
normalized and aligned to the reveal.

## Edit another version

The silent, synchronized decoder overlays are available in [30 seconds](replay-30.mp4),
[3×](replay-3x.mp4) and [real time](replay-real-time.mp4).
They retain the message pauses and cut idle gaps. Use [edit.json](edit.json) to
recreate the cuts. Each segment gives edited start, source name, source in and
source out in seconds. For example, clean02 is take-02.

Each folder below contains separate, uncut side and wrist videos with no overlay.
Place both at the same start time. The MP4s hold the nearest captured frame at 30 fps.
There are gaps between recordings. Take 04 is a clearance check only.

| Take | Action | Individual frames and timestamps |
| --- | --- | --- |
| [take-01](sources/take-01) | Stroke 1 | [ZIP](https://github.com/kz364/body-language/releases/download/long-shots-demo/take-01.zip) |
| [take-02](sources/take-02) | Strokes 2–8 | [ZIP](https://github.com/kz364/body-language/releases/download/long-shots-demo/take-02.zip) |
| [take-03](sources/take-03) | Strokes 9–10 | [ZIP](https://github.com/kz364/body-language/releases/download/long-shots-demo/take-03.zip) |
| [take-04](sources/take-04) | Clearance check | [ZIP](https://github.com/kz364/body-language/releases/download/long-shots-demo/take-04.zip) |
| [take-05](sources/take-05) | Stroke 11 | [ZIP](https://github.com/kz364/body-language/releases/download/long-shots-demo/take-05.zip) |
| [take-06](sources/take-06) | Stroke 12 and STOP | [ZIP](https://github.com/kz364/body-language/releases/download/long-shots-demo/take-06.zip) |

The [source archives](https://github.com/kz364/body-language/releases/tag/long-shots-demo)
contain the original wrist JPEGs and upright, re-encoded phone JPEGs with background
bystanders obscured. Both cameras retain their capture timestamps. Columns are
frame index, request start and request finish in seconds relative to the take.
Use the midpoint to align the cameras. No audio was captured.
