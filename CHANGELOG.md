# Changelog

## 0.1.0 — 2026-12-07

The first release.

- **One recording in, four things out:** a named transcript, a readable reading copy (`.md` and `.html`), the full transcript, and a summary sheet to write the recap from.
- **The pipeline:** ffmpeg → WhisperX large-v3 (diarized) → the caption guard → the voice-verification pass → optional registry naming → the reading copy and the full transcript.
- **The naming loop:** `name-voices` lists each voice with a sample, takes names, rebuilds the transcript, and adds the session to the registry so the next run names it.
- **The summary sheet:** the at-a-glance beats, the longest turns, and four headings to fill.
- **The registry is optional and ships blank.** Name a session once; the next one is recognised by voice.
- **Setup reads the machine:** a card gets the CUDA wheels, `-Cpu` / `--cpu` the CPU wheels, and no card at all is a sentence rather than a failed download twenty minutes later.
- **`-NoCache` / `--no-cache`:** for the one pip-cache state that hangs a download with no error.
- **Exit codes mean something:** `0` for a report and for help, `2` for a usage or environment error as a sentence, `1` only when the self-test fails.
- **The docs:** the walkthrough, the troubleshooting table, the decision log, and the rehearsal record.

*With thanks to Carrious, whose read of a real session found the diarizer-gap case `voice_registry.py` now handles.*
