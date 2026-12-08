# Changelog

## 0.1.0 — 2026-12-08

The first release.

- **One recording in, three jobs out.** Transcribe it, repair it, or see it. The three share the
  recording and ffmpeg — and the second two need **no Python, no models and no account**, so they
  work on a machine that cannot run the transcriber.
- **Transcribe:** ffmpeg → WhisperX large-v3 (diarized) → the caption guard → the voice-verification
  pass → optional registry naming → four files out: a named transcript, a readable reading copy
  (`.md` and `.html`), the full unedited transcript, and a summary sheet to write the recap from.
- **Fix the audio — `clean-audio`:** two profiles (`speech`, `natural`), the whole file or a
  90-second sample first, and every number a setting — `-Target`, `-Ceiling`, `-Lra`, `-Highpass`,
  `-Deess`, `-Thump`, `-Linear`. What each one does and when to move it: `docs/SETTINGS.md`.
- **See it — `spectrogram`:** the whole file as a frequency-over-time picture, with loudness, range
  and true peak printed beside it. `docs/READING.md` is how to read the picture and grade a mix
  from it.
- **The settings are proved, not asserted.** The self-test builds a tone at about -33 LUFS, runs it
  through the chain at a named target, and measures the result independently. A knob that does
  nothing fails the test.
- **The naming loop:** `name-voices` lists each voice with a sample, takes names, rebuilds the
  transcript, and adds the session to the registry so the next run names it.
- **The registry is optional and ships blank.** Name a session once; the next one is recognised by
  voice.
- **Setup reads the machine:** a card gets the CUDA wheels, `-Cpu` / `--cpu` the CPU wheels, and no
  card at all is a sentence rather than a failed download twenty minutes later.
- **`-NoCache` / `--no-cache`:** for the one pip-cache state that hangs a download with no error.
- **Exit codes mean something:** `0` for a report and for help, `2` for a usage or environment error
  said as a sentence, `1` only when the self-test fails. The pipeline modules now agree with that
  table — an unreadable input used to exit `1`, which the table calls a failed self-test.
- **The docs:** the walkthrough, the settings page, how to read the picture, the troubleshooting
  table, the decision log, and the rehearsal record.

*With thanks to Carrious, whose read of a real session found the diarizer-gap case
`voice_registry.py` now handles — the crash, the diagnosis, and the shape of the fix were all his.*
