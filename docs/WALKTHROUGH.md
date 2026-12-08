# The walkthrough

*Every step, in the order you'll do it, with the output it should produce. If a step doesn't look like this, the failure table in [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md) names the likely cause.*

The whole thing ends with a transcript on your screen, the voices named, and a summary sheet waiting for the recap. That is the done line; everything below is the path to it.

## Before you start

You need, in front of you:

- This folder, unzipped.
- **Python 3.12** — `python -V` in a terminal should print `Python 3.12.x`.
- **ffmpeg** — `ffmpeg -version` should print a version line.
- A free **Hugging Face** account (step 4).
- A **short test recording** — five to ten minutes of a real session. Do not test on the three-hour file.

And about 10 GB of free disk: the environment is ~8 GB and the models ~3.5 GB.

## 1. Unzip, and open a terminal here

Unzip to a path that can live with you — `D:\transcriber` is fine. **Not inside OneDrive** — long paths and sync make Python unhappy.

Open PowerShell **in the folder that holds this README** (the one with `setup.ps1` in it). If you opened it elsewhere, `cd` to the folder first.

Check you are in the right place:

```powershell
Get-ChildItem
```

You should see `setup.ps1`, `run.ps1`, `README.md`, `pipeline\`, and the rest.

## 2. Check the two prerequisites

```powershell
python -V
ffmpeg -version
```

Expected: `Python 3.12.x` and a line starting `ffmpeg version …`. If ffmpeg is missing:

```powershell
winget install Gyan.FFmpeg
```

…then **open a new terminal** — the PATH change only reaches new windows.

## 3. Build the environment

```powershell
.\setup.ps1
```

Expected, in order:

```
== python ==
  python (3.12)
== venv ==
== torch ==
  CUDA 12.8 wheels
== the transcriber ==
== checks ==
  whisperx 3.8.6 | torch 2.8.0+cu128 | pyannote-audio 4.0.7
  ffmpeg: C:\...\ffmpeg.exe
  HF_TOKEN: not set - see README step 3 (Hugging Face token).

Setup done. Next:
  1. ffmpeg on PATH, if the check above said it is missing.
  2. set HF_TOKEN once (README step 3).
  3. .\run.ps1 -File "D:\sessions\session-12.mp4"
```

The torch line is the long one: it downloads about 3.4 GB. If it sits on `Looking in indexes…` for a while, that is the download being slow, not a hang — the wheel is large. If it fails, the log is the terminal; the failure table has the retry.

**No NVIDIA GPU?** Use `.\setup.ps1 -Cpu`. Same steps, CPU wheels, slower transcription.

## 4. The Hugging Face token

The diarizer downloads a gated model and needs to be signed in. Once:

1. Create a free account at <https://huggingface.co>.
2. Open <https://huggingface.co/pyannote/speaker-diarization-community-1> and click through the access request.
3. Open <https://huggingface.co/settings/tokens> → **New token** → type **Read** → copy it.
4. In the terminal:

   ```powershell
   setx HF_TOKEN "hf_your_token_here"
   ```

5. **Open a new terminal** (the variable is only in new windows), then:

   ```powershell
   echo $env:HF_TOKEN
   ```

   It should print the token. If it prints nothing, `setx` didn't take — run it again in the same terminal and open a new one.

## 5. Prove the plumbing

```powershell
.\selftest.ps1
```

Expected: the version line, two internal selftests, the example render, and:

```
selftest: PASS - the tool works. The example is in example\out\.
```

This runs **without models and without the GPU** — it proves the Python side: the guard, the segmenter, the labeler, the full transcript, and the summary sheet, all rendering a synthetic example. If this passes, the plumbing and the rendering are sound. The first real run can still fail on the GPU, the model download, or the token — those are the next sections, and the troubleshooting page names them.

The example is worth opening once:

```powershell
notepad example\out\reading.md
```

You should see a short invented conversation with three named voices, timestamps, and a section heading. That is exactly the shape your real transcript will take.

## 6. Transcribe the short clip

```powershell
.\run.ps1 -File "D:\sessions\test-clip.mp4" -MinSpeakers 2 -MaxSpeakers 4
```

Expected console, with your paths and times:

```
[22:16:06] run folder: D:\transcriber\out\test-clip
[22:16:06] HF_TOKEN is set
[22:16:06] extracting audio ...
[22:16:06] transcribing and diarizing (this is the long step) ...
[22:20:42] guarding against caption furniture ...
[22:20:42] verifying speaker labels ...
[22:21:07] building the reading copy ...
[22:21:07] writing the full transcript ...
[22:21:07] done. run folder: D:\transcriber\out\test-clip
[22:21:07]   transcript.md        the reading copy
[22:21:07]   transcript.html      the same, styled
[22:21:07]   full-transcript.md   every segment after the guard and verify pass
[22:21:07]   mapping.json         who is who (0 named)
[22:21:07]
[22:21:07] next: name the voices that are still SPEAKER_xx -
[22:21:07]   python pipeline/name-voices.py --run "D:\transcriber\out\test-clip"
```

The first run downloads the models (about 3.5 GB) and is the slow one. The transcribe step is long because the model is large; the console stamps each step so you can see it moving.

**If you run the same recording twice**, the second run gets a timestamped folder (`out\test-clip-20261203-2248…`) instead of overwriting the first. The console prints the exact path — use that path in the naming and summary commands.

The run folder holds:

| file | what it is |
|---|---|
| `transcript.md` | the reading copy — names, timestamps, DM turns quoted |
| `transcript.html` | the same, styled; double-click it |
| `full-transcript.md` | every segment that survived the guard and the verify pass, nothing merged |
| `mapping.json` | `SPEAKER_00 → name` — the naming step edits it |
| `stats.txt` | per-speaker time and word counts |
| `guard-report.txt` | what the guard dropped or flagged |
| `whisperx.log`, `verify.log`, `label.log` … | one log per step |

Open `transcript.html`. **Good looks like:** the voices appear in order, the DM's turns are quoted, the timestamps line up with what you hear, and the lines read as speech. **Not good, and normal on a first run:** everyone is called `SPEAKER_00`, `SPEAKER_01` — that is the next step, not a failure.

## 7. Name the voices

```powershell
.\name-voices.ps1 -Run "out\test-clip"
```

Expected:

```
Voices in test-clip  (17 segments)

  SPEAKER_00   (unnamed)        10 segments
               e.g. "You fashioned some sort of hooked oar..."
  SPEAKER_01   (unnamed)         7 segments
               e.g. "to make a little stabby thing."

Type a name for each voice (Enter keeps the current name, "-" clears it).
  SPEAKER_00 [unnamed] -> 
```

Type each name and press Enter. **Name the DM's voice `DM`** (or `GM`) — that is the name the reading copy sets as quotes. Any other name works; only the styling is lost. It writes `mapping.json` and rebuilds the reading copy, the HTML and the full transcript with the names.

Then teach the registry:

```powershell
.\name-voices.ps1 -Run "out\test-clip" -Build registry.json
```

Expected: a build report with each speaker's name, the runs used, and the session label; then `registry updated: …\registry.json`.

Check the rebuild by opening `transcript.html` again — the voices should now carry the names you gave.

**One caution, and it is the only one in this loop:** if a voice was matched to the wrong person, fix it before you build. The registry learns what you confirm.

## 8. Build the summary sheet

```powershell
.\summary.ps1 -Run "out\test-clip"
```

Expected:

```
wrote D:\transcriber\out\test-clip\summary-sheet.md  (0:01:26, 2 voices)
```

Open it. It has the session at a glance, the 15-minute beats, the longest turns, and the four headings at the bottom. Fill the headings for the recap — or hand the sheet and `transcript.md` to a model with those headings as the brief, and check its names and events against the transcript before posting.

## 9. The real session

When the test clip is right, the full session is the same command with the long file:

```powershell
.\run.ps1 -File "D:\sessions\session-12.mp4" -MinSpeakers 5 -MaxSpeakers 8
```

Before you start it:

- **Disk** — the wav and the JSON are large; keep the drive free.
- **Power** — a laptop on battery may sleep mid-run; plug in.
- **The speaker range** — count the table. Five to eight covers a six-person table with a guest. A floor set above the real number of voices makes the diarizer split one voice; a ceiling set below it merges two people.
- **Time** — start it when the machine can be left alone; the console stamps the steps so you know it is moving.

Then name the voices, build the registry, and write the summary — steps 7 and 8 with the session's folder.

## The done line

You have the tool in your hands when all five are true:

1. `.\selftest.ps1` ends in **PASS**.
2. A real clip produces `transcript.html` you can read, with the voices in order.
3. The voices carry names — yours, typed in `name-voices`, not `SPEAKER_xx`.
4. `registry.json` holds the session, and the next run names those voices without asking.
5. `summary-sheet.md` exists, and the four headings have been filled at least once.

That is the whole loop. Everything after it is the same loop on a longer file.
