#!/usr/bin/env python3
"""transcribe.py — one recording in, one run folder out.

The session transcriber's single command:

    ffmpeg -> WhisperX (diarized) -> caption guard -> voice verify ->
    optional registry match -> reading copy (.md + .html) -> full transcript

Usage:
    python transcribe.py --file "D:/sessions/session-12.mp4"
    python transcribe.py --file session-12.mp4 --out "D:/sessions/out" \
        --min-speakers 4 --max-speakers 7 --registry registry.json

Everything the run produced stays in <out>/<name>/ — including the logs, which
are the first place to look when a step fails. The two files you normally want:

    transcript.md    the reading copy (speaker names, timestamps, DM turns quoted)
    transcript.html  the same, styled for a browser

Speakers are named only when a voice registry knows them; otherwise they stay
SPEAKER_00, SPEAKER_01 ... and `name-voices.py` is the next step.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAMP = lambda: time.strftime("%H:%M:%S")


def log(msg):
    print("[%s] %s" % (STAMP(), msg), flush=True)


def whisperx_exe():
    """The console script that lives beside this interpreter, or one on PATH."""
    exe = Path(sys.executable)
    for cand in (exe.with_name("whisperx.exe"), exe.with_name("whisperx")):
        if cand.exists():
            return str(cand)
    found = shutil.which("whisperx")
    if found:
        return found
    raise SystemExit(
        "whisperx not found in this environment. Run setup.ps1 (or setup.sh) first, "
        "or call this script with the .venv python."
    )


def run_step(cmd, logfile, what):
    """Run one subprocess with its own log. Returns its exit code."""
    log("%s ..." % what)
    with open(logfile, "w", encoding="utf-8", errors="replace") as f:
        p = subprocess.run([str(c) for c in cmd], stdout=f, stderr=subprocess.STDOUT)
    if p.returncode != 0:
        tail = []
        try:
            tail = Path(logfile).read_text(encoding="utf-8", errors="replace").strip().splitlines()[-15:]
        except Exception:
            pass
        log("%s FAILED (exit %d). Last lines of %s:" % (what, p.returncode, logfile))
        for line in tail:
            log("    " + line)
        return p.returncode
    return 0


def main():
    ap = argparse.ArgumentParser(description="Transcribe one recorded session.")
    ap.add_argument("--file", required=True, help="the recording (mp4, mkv, mov, webm, mp3, wav, m4a, ...)")
    ap.add_argument("--out", default="out", help="folder for run folders (default: ./out)")
    ap.add_argument("--name", default="", help="run name (default: the recording's file name)")
    ap.add_argument("--model", default="large-v3", help="WhisperX model (default: large-v3)")
    ap.add_argument("--language", default="en", help="language code (default: en)")
    ap.add_argument("--batch-size", type=int, default=4, help="lower it if the GPU runs out of memory")
    ap.add_argument("--min-speakers", type=int, default=2, help="fewest voices in the session (default: 2)")
    ap.add_argument("--max-speakers", type=int, default=8, help="most voices in the session (default: 8)")
    ap.add_argument("--ffmpeg", default="ffmpeg", help="ffmpeg executable (default: on PATH)")
    ap.add_argument("--registry", default="", help="voice registry to name speakers from (optional)")
    ap.add_argument("--hf-token", default="", help="Hugging Face token (default: HF_TOKEN in the environment)")
    ap.add_argument("--device", default="", help="cuda or cpu (default: WhisperX decides)")
    ap.add_argument("--no-html", action="store_true", help="skip the styled .html copy")
    a = ap.parse_args()

    src = Path(a.file).expanduser().resolve()
    if not src.exists():
        raise SystemExit("no such file: %s" % src)
    name = a.name or src.stem
    out_root = Path(a.out).expanduser().resolve()
    run_dir = out_root / name
    if run_dir.exists() and any(run_dir.iterdir()):
        run_dir = out_root / ("%s-%s" % (name, time.strftime("%Y%m%d-%H%M%S")))
    run_dir.mkdir(parents=True, exist_ok=True)
    log("run folder: %s" % run_dir)

    # --- env: the token the diarizer needs, and a predictable model cache ---
    env_note = ""
    if a.hf_token:
        os.environ["HF_TOKEN"] = a.hf_token
    if os.environ.get("HF_TOKEN"):
        env_note = "HF_TOKEN is set"
    else:
        env_note = "HF_TOKEN is NOT set - diarization may fail (see README, 'Hugging Face token')"
    log(env_note)

    ffmpeg = a.ffmpeg
    if not (Path(ffmpeg).exists() or shutil.which(ffmpeg)):
        raise SystemExit("ffmpeg not found. Install it (see README) or pass --ffmpeg <path>.")

    # --- 1. audio: 16 kHz mono wav ---
    wav = run_dir / "audio-16k-mono.wav"
    code = run_step([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
                     "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)],
                    run_dir / "ffmpeg.log", "extracting audio")
    if code or not wav.exists():
        raise SystemExit("ffmpeg produced no wav - see %s" % (run_dir / "ffmpeg.log"))

    # --- 2. WhisperX: transcribe + diarize ---
    wx = whisperx_exe()
    cmd = [wx, str(wav), "--model", a.model, "--language", a.language,
           "--batch_size", str(a.batch_size), "--diarize",
           "--min_speakers", str(a.min_speakers), "--max_speakers", str(a.max_speakers),
           "--output_dir", str(run_dir), "--output_format", "json"]
    if a.device:
        cmd += ["--device", a.device]
    code = run_step(cmd, run_dir / "whisperx.log", "transcribing and diarizing (this is the long step)")
    raw_json = run_dir / "audio-16k-mono.json"
    if code or not raw_json.exists():
        raise SystemExit("whisperx produced no json - see %s" % (run_dir / "whisperx.log"))

    # --- 3. the hallucination guard (never edits the input) ---
    guarded = run_dir / "audio-16k-mono.guarded.json"
    code = run_step([sys.executable, HERE / "caption_guard.py", "--json", raw_json,
                     "--out", guarded, "--report", run_dir / "guard-report.txt",
                     "--registry", HERE / "blocklist.json"],
                    run_dir / "guard.log", "guarding against caption furniture")
    json_for_verify = guarded if guarded.exists() else raw_json

    # --- 4. voice verification: fix speaker flips the diarizer made ---
    v3 = run_dir / "audio-16k-mono.v3.json"
    verify_cmd = [sys.executable, HERE / "speaker_verify.py", "--json", json_for_verify,
                  "--wav", wav, "--out", v3]
    if a.device:
        verify_cmd += ["--device", a.device]
    code = run_step(verify_cmd, run_dir / "verify.log", "verifying speaker labels")
    if code or not v3.exists():
        raise SystemExit("the verify pass failed - see %s" % (run_dir / "verify.log"))

    # --- 5. the registry: name what we already know ---
    mapping = run_dir / "mapping.json"
    registry = Path(a.registry).expanduser() if a.registry else (HERE.parent / "registry.json")
    if registry.exists():
        match_cmd = [sys.executable, HERE / "voice_registry.py", "--match", "--json", v3,
                     "--wav", wav, "--registry", registry, "--out", mapping,
                     "--report", run_dir / "auto-map.txt"]
        if a.device:
            match_cmd += ["--device", a.device]
        run_step(match_cmd, run_dir / "auto-map.log", "matching voices against the registry")
    if not mapping.exists():
        mapping.write_text("{}", encoding="utf-8")

    # --- 6. the reading copy (+ html) and the full transcript ---
    reading = run_dir / "transcript.md"
    cmd = [sys.executable, HERE / "label_transcript.py", "--json", v3, "--mapping", mapping,
           "--out", reading, "--styled", "--source", str(src)]
    if not a.no_html:
        cmd.append("--html")
    code = run_step(cmd, run_dir / "label.log", "building the reading copy")
    if code or not reading.exists():
        raise SystemExit("the reading copy failed - see %s" % (run_dir / "label.log"))

    run_step([sys.executable, HERE / "full-transcript.py", "--json", v3, "--mapping", mapping,
              "--out", run_dir / "full-transcript.md", "--source", str(src)],
             run_dir / "full.log", "writing the full transcript")

    # --- 7. a small forensics sheet, and the run's own record ---
    stats = run_dir / "stats.txt"
    with open(stats, "w", encoding="utf-8", errors="replace") as f:
        subprocess.run([sys.executable, HERE / "transcript_stats.py", "--json", v3],
                       stdout=f, stderr=subprocess.STDOUT)

    record = {
        "source": str(src),
        "run": str(run_dir),
        "model": a.model,
        "language": a.language,
        "speakers": [a.min_speakers, a.max_speakers],
        "wav": str(wav),
        "json": str(v3),
        "mapping": str(mapping),
        "registry": str(registry) if registry.exists() else "",
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (run_dir / "run.json").write_text(json.dumps(record, indent=2), encoding="utf-8")

    names = json.loads(mapping.read_text(encoding="utf-8-sig"))
    log("")
    log("done. run folder: %s" % run_dir)
    log("  transcript.md        the reading copy")
    if not a.no_html:
        log("  transcript.html      the same, styled")
    log("  full-transcript.md   every segment after the guard and verify pass")
    log("  mapping.json         who is who (%d named)" % len(names))
    log("")
    log("next: name the voices that are still SPEAKER_xx -")
    log('  python pipeline/name-voices.py --run "%s"' % run_dir)
    log("(or run.ps1 / run.sh does the same with the venv python)")


if __name__ == "__main__":
    main()
