# The Cochlea

*One recording in. Three jobs out: the words, a repaired file, and a picture of the sound.*

[![selftest](https://github.com/Toxx-dev/cochlea-session-transcriber/actions/workflows/selftest.yml/badge.svg)](https://github.com/Toxx-dev/cochlea-session-transcriber/actions/workflows/selftest.yml) **v0.1.0** · MIT · Windows and Linux

The Cochlea takes one recording — a tabletop game, a call, a song — and does one of three things with it, or all three in a row. Everything runs on your machine and nothing is uploaded.

## What it can do

**1 · Transcribe.** WhisperX large-v3 with diarization, a caption guard, a voice-verification pass, and an optional registry that names people it has heard before. Four files out: a transcript with the speakers named, a readable reading copy, the full unedited transcript, and a summary sheet to write the recap from. → `run.ps1` / `./run.sh`

**2 · Fix the audio.** A chain over the whole file — highpass, denoise, gate, compressor, limiter, then loudness to a target you name. Two profiles, `speech` and `natural`, and every number in the chain is a setting. Measure it, listen to ninety seconds, then commit. → `clean-audio.ps1` / `./clean-audio.sh`

**3 · See it.** The whole file as a frequency-over-time picture, with the three numbers that describe a mix — loudness, range, true peak — printed beside it. This is the eye pass: it is how a mix gets graded before anything is touched. → `spectrogram.ps1` / `./spectrogram.sh`

**The three share two things — your recording, and ffmpeg.** The fixer and the eye need **ffmpeg and nothing else**: no Python, no models, no account. They work on a machine that cannot run the transcriber.

**Every setting, and when to move it:** [`docs/SETTINGS.md`](docs/SETTINGS.md). **How to read the picture:** [`docs/READING.md`](docs/READING.md).

## What you need

**For the fixer and the eye:** `ffmpeg` and `ffprobe` on your PATH — [ffmpeg.org/download.html](https://ffmpeg.org/download.html). That is the whole list.

**For the transcriber, in addition:**

- **Python 3.12** on your PATH.
- **A free Hugging Face token**, with the terms accepted for the two pyannote models — [`docs/WALKTHROUGH.md`](docs/WALKTHROUGH.md) step 3 walks it.
- **About 5 GB of disk** once torch and the models are in.
- **A GPU for speed.** It runs without one; it is several times slower and the batch size wants lowering.

## Install

**Recommended — clone, then run the installer.** The installer reads your machine: if it finds an NVIDIA card it installs the CUDA build of torch, and if it does not it stops and tells you to pass `-Cpu` rather than failing twenty minutes into a download. It checks ffmpeg and the token, and names anything missing before you run a session.

```
git clone https://github.com/Toxx-dev/cochlea-session-transcriber
cd cochlea-session-transcriber
.\setup.ps1              # Windows.  Linux: ./setup.sh
```

**No git — the release archive.** Download `cochlea-0.1.0.zip` from the repository's Releases page, unzip it, and run the same `setup` inside.

Then prove the plumbing before your first real session. It needs no models and no GPU:

```
.\selftest.ps1                            # Linux: ./selftest.sh
```

```
== imports ==
whisperx 3.8.6 | torch 2.8.0+cpu | pyannote-audio 4.0.7
== the caption guard ==
selftest - segments in: 13  kept: 8  dropped: 5  flagged: 3  repeat clusters: 1
  [the five drops and three flags, one line each]
selftest: PASS
== the segmenter ==
selftest - tokens: 33
  under the old rule: 1 sentence spanning 33.3s
  [three segments, each with its span and its share]
selftest: PASS
== the example ==
html written: example/out/reading.html
lines written: 9
  SPEAKER_00 (DM): 4 lines
  SPEAKER_01 (Alex): 3 lines
  SPEAKER_02 (Sam): 2 lines
wrote example/out/full-transcript.md — 9 segments, 3 speakers, 0.5 min
wrote example/out/summary-sheet.md  (0:00:30, 3 voices)

selftest: PASS - the tool works. The example is in example/out/.
```

*`torch` reads `+cpu` or `+cu128` depending on what your machine got; the two bracketed lines are the only elisions in that block — everything else is a real run.*

## How it works

1. **ffmpeg** takes the audio out of the recording and makes it a 16 kHz mono wav.
2. **WhisperX large-v3** transcribes it with word timestamps and guesses the speaker turns.
3. **The caption guard** removes subtitle furniture the model sometimes invents — "Subtitles by…", a name with a title — and flags tight repeats for you to read. It never edits the raw transcript.
4. **The voice-verification pass** re-checks each turn against this session's own voices and corrects flips the diarizer made.
5. **The registry** — optional — names anyone it has heard before, and only when it is confident.
6. **The reading copy** is the readable transcript: names, timestamps, the game master's turns quoted, fifteen-minute sections. The **full transcript** is every segment that survived, one per line, nothing merged.
7. **The summary sheet** lays the session out for the recap.

## Use

```
.\run.ps1 -File "D:\sessions\session-12.mp4"
./run.sh /path/to/session-12.mp4
```

You get a run folder under `out/`: the reading copy (`transcript.md` and `transcript.html`), the full transcript, the mapping of voice labels to names, the engine's own JSON, and a log per step.

**Naming the voices.** Diarization guesses who spoke when; it does not know their names. `name-voices` plays each voice back, takes a name for it, rebuilds the transcript, and optionally adds the voice to a registry so the next session is named for you before you start.

**The summary sheet.** `summary` gives you at a glance, the fifteen-minute beats, the longest turns, and four headings to fill. The writing stays yours.

The whole loop, in order and with the flags: [`docs/WALKTHROUGH.md`](docs/WALKTHROUGH.md).

### Exit codes

| code | meaning |
|---|---|
| `0` | a report was produced — and for help and version, because asking a question is not an error |
| `1` | the self-test failed |
| `2` | a usage or environment error, said as a sentence rather than a stack trace |

## What it does not do

- **It is not a zero-dependency tool.** torch, whisperx, ffmpeg and two pyannote models *are* the tool. The install is the heavy part, and the installer is how it is made survivable.
- **It is not a service.** One recording at a time, on your machine — no queue, no daemon, no account.
- **It does not invent names.** It proposes one when a voice matches a registry entry confidently, and a confident match can still be wrong. That is what the naming step is for.
- **The caption guard is English-shaped.** What it removes is English subtitle furniture ("Subtitles by…", a name with a title in a credit line). Transcription handles whatever WhisperX handles; the cleanup of that furniture may miss other languages'.
- **It will not rescue a bad recording.** Clipping, a fan in the room, and two people talking over each other are limits of the models, not of the flags.
- **There is no pip install at 0.1.0.** The plain name belongs to an unrelated package on PyPI, and a wheel cannot choose the CUDA build on Windows — which is exactly how a GPU install ends up running on the CPU with nothing to explain it. A qualified package and a container image are the next release's work, not this one's.
- **macOS is untested.** It may well work; nobody has run it here.

## Credits

**Carrious** — his read of a real session found the case where the diarizer leaves a word with no speaker, which used to crash the naming pass. `voice_registry.py` handles it now.

The transcription is [WhisperX](https://github.com/m-bain/whisperX); diarization and the voice embedding are [pyannote](https://github.com/pyannote/pyannote-audio). Both are used under their own licences, and nothing third-party is redistributed in this repository.

## The name

The cochlea is the ear's own spectrum analyser: it sorts sound by frequency along its length, which is what a spectrogram draws, and timbre is what it sorts by when it tells one voice from six. Transcribe, separate, hear through damage — one structure, three jobs.

The repository carries a qualifier because `cochlea` on PyPI belongs to an unrelated 2019 package. No PyPI package is published from here, so the namespace is never contested.

## 中文 · 日本語 · 한국어

These paragraphs describe the tool in each language. The instructions themselves are in English.

**中文** — 耳蜗（The Cochlea）把一个视频或录音变成四样东西：带名字的转录稿、便于阅读的朗读版、未经合并的完整原文，以及一张用于写回顾的摘要表。全部在你自己的机器上运行，不上传任何内容。需要 Python 3.12、ffmpeg、一个免费的 Hugging Face 令牌，以及约 5 GB 磁盘空间；有显卡会快很多，没有也能跑。安装：克隆仓库后运行 `setup.ps1`（Windows）或 `setup.sh`（Linux）。

**日本語** — コクレア（The Cochlea）は、1本の録画や録音から4つの成果物を作ります。話者名つきの文字起こし、読みやすい版、統合していない全文、そして振り返りを書くための要約シートです。処理はすべて手元のマシンで行われ、何もアップロードしません。必要なものは Python 3.12、ffmpeg、無料の Hugging Face トークン、約5GBの空き容量です。GPU があると速くなり、なくても動作します。インストールはリポジトリを clone して `setup.ps1`（Windows）または `setup.sh`（Linux）を実行します。

**한국어** — 코클리아(The Cochlea)는 영상이나 녹음 하나에서 네 가지를 만듭니다. 화자 이름이 붙은 대본, 읽기용 사본, 합치지 않은 전체 원문, 그리고 회고를 쓰기 위한 요약 시트입니다. 모든 처리는 내 컴퓨터에서 실행되며 아무것도 업로드하지 않습니다. Python 3.12, ffmpeg, 무료 Hugging Face 토큰, 약 5GB의 여유 공간이 필요합니다. GPU가 있으면 빠르고 없어도 동작합니다. 설치는 저장소를 clone 한 뒤 `setup.ps1`(Windows) 또는 `setup.sh`(Linux)을 실행합니다.
