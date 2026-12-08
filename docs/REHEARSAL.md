# The rehearsal

*What was run, on what, on 2026-12-03 — and what it showed. The point is the same as the paper's: a claim that can't be pointed to doesn't ship.*

## The environment

- Windows 11 machine, Python 3.12.10, and the versions this kit pins: **WhisperX 3.8.6 · torch 2.8.0+cu128 · pyannote-audio 4.0.7**.
- The walkthrough was run against a **copy of this kit**, with its `.venv` wired to the working environment that produced our own sessions' transcripts. Every wrapper was exercised as written, **except `setup.ps1`'s install itself** — the one step below.
- The test recording was a **90-second clip of a real session** — two voices, ordinary table audio.

## What was run, and what came back

| step | command | result |
|---|---|---|
| the plumbing | `.\selftest.ps1` | **PASS** — `whisperx 3.8.6 · torch 2.8.0+cu128 · pyannote-audio 4.0.7`; the guard kept 8, dropped 5, flagged 3; the segmenter's 33-token cascade split 3 ways; the example rendered 9 lines, 3 voices. |
| transcribe | `.\run.ps1 -File "<clip>.wav" -MinSpeakers 2 -MaxSpeakers 4` | 17 segments, 2 voices, **3m 04s** wall (22:46:49 → 22:49:53), with every step stamped. `transcript.md`, `transcript.html`, `full-transcript.md`, `mapping.json` all written. |
| name the voices | `.\name-voices.ps1 -Run "<run>"` | listed both voices with a sample; the prompt read names from the console and rebuilt the transcript. |
| build the registry | `.\name-voices.ps1 -Run "<run>" -Build registry.json` | both speakers built; cross-speaker similarity **0.12** (a clean separation); the session added as `transcriber-test-clip`. |
| the summary | `.\summary.ps1 -Run "<run>"` | `summary-sheet.md`, `(0:01:26, 2 voices)` — at a glance, the 15-minute beat, the longest turns, the four headings. |

The rebuilt reading copy's roster reads `DM · Alex` — the names took, and the full transcript carries every segment.

## The one thing that did not work here

**The clean-venv install.** On this machine, a fresh virtual environment's `pip` stalls on every download — the PyTorch index first, then even a tiny PyPI package — while `curl` pulls the same **3.46 GB** torch wheel in **63 seconds** at about **52 MB/s**. It is the one step this rehearsal could not prove end to end: the install itself. What it did prove is the tool on the environment those versions built — every script, every wrapper, the whole loop above.

**The cause, found 2026-12-07 — it was pip's HTTP cache, not the network.** Measured on the same machine: an **11 kB** package stalled past **four minutes** against the **4,969 MB** cache; the same command with `--no-cache-dir` took **1.2 s**; with an empty `--cache-dir`, **1.2 s**; and with the bad cache moved aside, **1.3 s** on the default path. Right through it, Python's own fetch of the same index took **0.11 s**, and curl answered over both IPv4 and IPv6. A cache in a state where every lookup hangs produces exactly this — no error, no progress — and one flag gets past it.

**The full install, run on 2026-12-07 — both paths, each from a clean venv against a clean cache.**

- **Windows, CUDA path.** `setup.ps1` found `nvidia-smi`, chose the CUDA 12.8 index, and installed **torch 2.8.0+cu128 · whisperx 3.8.6 · pyannote-audio 4.0.7**. `pip check` read *No broken requirements found*, ffmpeg and the token were both found, and `selftest.ps1` passed all three parts.
- **Linux, CPU path.** Ubuntu 24.04 (WSL 2.7.12 · Python 3.12.3 · ffmpeg from apt), the tree copied out of the mount into the Linux filesystem: `./setup.sh --cpu --no-cache` installed **torch 2.8.0+cpu** and the same two packages with a clean `pip check`, and `./selftest.sh` passed the same three parts.

The install is proved on both platforms this repository claims. What neither run proves is a transcription, end to end, on this release — that is the next rehearsal, and it is not a claim the README makes.

**One noise, not a fault:** the registry build prints `libtorchcodec_core5.dll` / `core4` warnings while it loads. The build completes and the report is correct; the warning is FFmpeg's shared libraries not being on that process's DLL path, and it does not affect the naming.

## The sweep

Every shipped file was read for what should stay home: house paths (`T:\Cadence`, `T:\Vaults`), user paths, keys and tokens, the seat's private pages, the house's internal vocabulary, and session content. The scan was a grep over the whole kit for those shapes; the only group data in the kit is `optional\registry.json`, which is opt-in and documented. The kits' own scripts carry no absolute paths — every path is relative to the script or built at runtime.

## The adversarial review

*A fresh reviewer — not the session that wrote the kit — read it at 22:52 against the cold-reader test: could Carrious follow this start to finish without asking? It ran the selftest, the help paths and the failure paths, read the scripts against the pages, and checked the rehearsal's own numbers against the run it came from. Its findings, and what changed:*

- **The first screen claimed more than the receipt.** The README said the steps were rehearsed "on a clean install"; this page said the install was the one thing not proven. The README now says what was proven — the wrappers on a real clip — and names the unproven step.
- **The DM styling was a trap.** The reading copy quotes the DM's turns only when the voice is named `DM`; nothing said so. The match now takes `DM` or `GM`, and the naming step says it.
- **The short-clip command could not reproduce its own page.** It inherited the table defaults (5–8), which force a floor of five on a two-voice clip — the kit's own split-voice failure. The default range is now 2–8, and the clip command passes 2–4.
- **A re-run moved the run folder silently.** The pages said `out\test-clip`; the driver adds a timestamp on a second run. Both pages now say so and point at the path the console prints.
- **"The tool never guesses a name" was too strong.** A second device or mic can be proposed for a name already taken. The README now says what the tool does, names the sidecar (`mapping.cluster2.json`), and says the registry learns whatever is in the mapping.
- **The merged/split remedies were backwards.** The troubleshooting rows now lower the floor for a split and raise the ceiling for a merge.
- **`-Device cpu` reached only whisperx.** The verify pass and the registry now take the device too, and the naming wrapper accepts it.
- **A three-line beat printed its middle line twice.** The summary's beat logic now prints short beats whole.
- **The "full transcript" was described as untouched.** It is built from the guarded, verified copy; the pages now say so, and point at `audio-16k-mono.json` as the truly untouched engine output.
- **House vocabulary in three places** — a "working file — not lore; deleted once filed" stamp, "previews outside Obsidian", "what leaves the house" — all rewritten for a reader who never met the house.
- **The selftest promise was too broad** ("a failure later is a model or a file") — the walkthrough now says what the selftest actually proves and what the first real run can still fail on.
- **A missing-run error printed data instead of the path** — fixed.

**Verdict:** the reviewer's line was "Fix those three and the empty section, and it is a handover I would hand over." All of it is fixed, and the selftest and the example render were re-run after the changes.
