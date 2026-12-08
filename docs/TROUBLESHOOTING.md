# When something goes wrong

*The failures we have actually seen, what they print, and what each one means. Start with the log for the step that failed — the console names it, and the run folder holds it.*

## The quick table

| what you see | what it usually is | what to do |
|---|---|---|
| `python: command not found`, or a version other than 3.12 | Python is missing or not on PATH | Install Python 3.12 from python.org (tick *Add to PATH*), open a new terminal, re-run `.\setup.ps1`. |
| `ffmpeg: command not found` | ffmpeg missing or the terminal predates the install | `winget install Gyan.FFmpeg`, **open a new terminal**, check `ffmpeg -version`. |
| `setup.ps1` says a version is not 3.12 | Another Python is first on PATH | `.\setup.ps1 -Python "C:\Path\To\Python312\python.exe"`. |
| Setup sits on `Looking in indexes` while the torch wheel loads | That one is genuinely large — about 3.4 GB | Wait and watch the percentage. If it fails, re-run `.\setup.ps1`. Last resort: `.\setup.ps1 -Cpu`. |
| Setup hangs with **no output and no progress** — even on a tiny package | A pip HTTP cache in a bad state. Known, measured, and not your network | `.\setup.ps1 -NoCache` (`./setup.sh --no-cache` on Linux). To fix the cache itself: `pip cache purge`. |
| `401` / `403`, or `gated repo` in `whisperx.log` | The Hugging Face token is missing, or the model's terms were not accepted | Run `echo $env:HF_TOKEN`; if empty, `setx HF_TOKEN "hf_…"` and open a new terminal. Accept the terms on the model page the log names. |
| `CUDA out of memory` | The batch is too big for the card | `.\run.ps1 … -BatchSize 2`, or `-Model medium`, or `-Device cpu` (and `-Device cpu` on the naming step if its registry build is the one that runs out). |
| `whisperx produced no json` | The model download failed, the token failed, or the file is not audio | Read `whisperx.log` — the last 20 lines name the cause. |
| `ffmpeg produced no wav` | The recording is not a format ffmpeg can read, or the file is still copying | Try `ffmpeg -i "<file>"` on its own; wait for the copy to finish. |
| A run finishes but the transcript is empty | No speech was detected | Check the recording has audible speech; try `-Model medium`; read `whisperx.log` for the VAD line. |
| Everyone is `SPEAKER_xx` | The registry is empty, or the match was below its confidence floor | `.\name-voices.ps1 -Run "out\<name>"`, then build the registry. |
| One voice is split into two labels | The floor is above the real number of voices, or one person used two mics | Lower `-MinSpeakers`; a second device is a second voice cluster (the auto-map report flags it). |
| Two people are merged into one label | The ceiling is below the table, or the voices are similar | Raise `-MaxSpeakers`; name the session and build — the next run separates them better. |
| A long line repeats three times | The guard flags repeats of 12+ characters; short lines are deliberately not flagged | Read `guard-report.txt`. If it is a real phantom, add a shape: `.\.venv\Scripts\python.exe pipeline\caption_guard.py --add "<regex>" --note "why"`. |
| A name is wrong after the registry matched it | The match was confident and wrong | Fix the name in `name-voices`, rebuild the registry for that session, and check `auto-map.txt` next time. |
| `.venv` seems broken, imports fail | A half-finished install | Delete `.venv\` and run `.\setup.ps1` again — it is a rebuild, not a repair. |

## The install that hangs with nothing to show

**The shape.** A fresh venv, `setup` running, and pip prints nothing for minutes. Not slow — stalled. It can happen on the first tiny package as easily as on the torch wheel, and there is no error at all, which is what makes it hard to believe.

**What it is.** pip's HTTP cache — `%LOCALAPPDATA%\pip\Cache` on Windows, `~/.cache/pip` on Linux — in a state where every lookup hangs. Nothing wrong with the network, the venv, or the pins.

**Measured 2026-12-07, on the machine this kit was built on.** An 11 kB package stalled past four minutes against a 4,969 MB cache. The same command with `--no-cache-dir` took 1.2 s; with an empty `--cache-dir`, 1.2 s; after moving the bad cache aside, 1.3 s on the default path. Throughout, Python's own fetch of the same index took 0.11 s and curl pulled a 3.46 GB wheel at 52 MB/s — the network was never the problem.

**What to do.** `-NoCache` (`--no-cache` on Linux) to get moving now. `pip cache purge` to fix it properly. If you would rather keep the evidence, move the cache folder aside instead of deleting it — that is what we did.

## The three logs that answer most of it

- **`whisperx.log`** — the transcribe and diarize step. The model load, the token warning, the VAD, the diarization model name.
- **`verify.log`** — the voice-verification pass: the device, the centroids, the flips.
- **`label.log`** — the reading copy: the line count and the speakers it resolved.

The run folder also has `guard-report.txt` (what the guard dropped or flagged) and `stats.txt` (per-speaker time and words).

## The three messages worth reading closely

**`No --hf_token provided, needs to be saved in environment variable, otherwise will throw error loading diarization model`** — a warning, not a failure, when `HF_TOKEN` is in the environment. If the next lines show the diarization model loading, it worked.

**`Using model: pyannote/speaker-diarization-community-1`** — the diarizer is the community model; that is the one this tool expects.

**`401 Client Error: Unauthorized`** — almost always the token, not the model. Check `echo $env:HF_TOKEN` first; then the model page's terms; then the token's read permission.

## If it is none of these

Send the run folder's log for the step that failed, plus the console output of the run. If it happened during setup, send the setup output. Do not delete the run folder before sending — the logs are the report.

And say what you tried at the top, in one line. A workaround that worked once is the failure the next session inherits.
