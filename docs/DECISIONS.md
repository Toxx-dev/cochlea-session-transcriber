# Decisions

*The log of the non-obvious choices. It exists because of a rule from your own plan: **if it isn't written where the next person looks, they can't know it.** Add a line when you change something; the next person — including you in six months — gets the why without the archaeology.*

**Format:** date · decision · why · what it affects.

---

- **2026-12-03 · WhisperX large-v3 is the default model.** Why: it is the model that produced the transcripts this tool was built from, and the larger model is markedly better on names and punctuation. **Affects:** quality versus time; `-Model medium` is the speed trade, `small` is a rough draft only.

- **2026-12-03 · The caption guard drops only a curated blocklist, and flags repeats rather than dropping them.** Why: measured on a real three-hour session — the decoder's confidence value is **per-window, not per-segment** (1473 segments carried only 320 distinct values), so a drop rule built on it deleted 21 real lines ("Yeah." "Okay." "Nope."). The guard drops what a human has named as furniture, and reports the rest. **Affects:** what leaves the transcript; `guard-report.txt` is the readable half.

- **2026-12-03 · The voice-verification pass re-checks every turn.** Why: diarization flips speakers at turn boundaries, and a flip is invisible in the text. Re-embedding each turn and flipping only on a clear advantage fixes most of them without guessing. **Affects:** speaker labels; `audio-16k-mono.v3.overrides.txt` lists every flip.

- **2026-12-03 · The registry never guesses a name.** Why: a wrong name is worse than `SPEAKER_xx` — it is confidently wrong in the record. A match needs a confidence floor and an advantage over the runner-up; anything uncertain stays a label. **Affects:** naming; `auto-map.txt` names every gate that failed.

- **2026-12-03 · The summary is a sheet, not a generated recap.** Why: a generated recap is a guess wearing the DM's voice. The sheet carries the facts — who spoke, the beats, the longest turns — and four headings; the writing stays yours. **Affects:** the summary step. A model may draft from the transcript, but check its names and events against the transcript before posting.

- **2026-12-03 · The kit ships no virtual environment and no model cache.** Why: a venv is not portable across machines, and the cache is about 3.4 GB. `setup.ps1` builds both on your machine. **Affects:** the first run downloads the models; budget about 10 GB of disk.

- **2026-12-03 · Our registry is optional, and off by default.** Why: it is the group's voice fingerprints, and a tool should learn the table it is run at. **Affects:** the first session is unnamed until you name it; copy `optional\registry.json` beside the README if you want the head start.

- **2026-12-03 · No house paths, no private pages, no keys in the kit.** Why: what leaves here is the tool, not our private material. Every path in the kit is relative or built at runtime; the Hugging Face token is yours and lives in your user environment. **Affects:** the kit is portable; the sweep that proves it is in [`REHEARSAL.md`](REHEARSAL.md).

- **2026-12-03 · Everything runs locally.** Why: the recordings are the group's. The only network use is the model download (and the token check that goes with it). **Affects:** the first run needs internet; later runs can be forced offline with `HF_HUB_OFFLINE=1`.

- **2026-12-03 · The wrappers are PowerShell; the pipeline is Python.** Why: Windows is the target, and the wrappers are the shortest path there; the pipeline itself is portable, so `setup.sh` / `run.sh` exist for Linux and macOS. **Affects:** two sets of wrappers, one pipeline.

- **2026-12-08 · Two copies exist on purpose, and this is the line that says which is which.** Why: the pipeline here is the author's own transcription script with their material shaken off, so the copy that actually runs their sessions is **not in this repository**, and it is not supposed to match these files line for line — the difference is exactly the private material. Two copies that drift into two implementations is version fog, so the rule is written down: **a fix lands in the live copy first, is de-fleshed into `pipeline/` here, and ships with a number.** **Affects:** anyone reading this repo and finding it a little behind the release notes — this is the release; a change here with no matching change in the live copy is the thing worth asking about.

---

*If a new decision contradicts one of these, say so at the top of the change — don't choose silently.*
