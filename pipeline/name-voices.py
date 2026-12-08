#!/usr/bin/env python3
"""name-voices.py — put names on the voices in a finished run.

A run comes out with SPEAKER_00, SPEAKER_01 ... unless the voice registry
already knows them. This lists each voice with a sample of what it said, asks
for a name, writes mapping.json, and re-builds the reading copy and full
transcript. With --build it also adds the session to the voice registry, so the
next session is named without being asked.

Usage:
    python name-voices.py --run "out/session-12"
    python name-voices.py --run "out/session-12" --build registry.json
    python name-voices.py --run "out/session-12" --set SPEAKER_00=DM --set SPEAKER_01=Alex

Enter keeps the current name; a single "-" clears it. `--set` skips the
questions (useful for scripts and for a first test).
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

# THE CONSOLE MUST SURVIVE THE NAME (2026-12-07). A Windows console is often cp1252, and printing a
# name it cannot encode raises UnicodeEncodeError - a crash in the middle of the naming loop, over
# somebody's name. The files this tool writes are UTF-8 and keep the name exactly; only the console
# degrades, to '?'.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass

HERE = Path(__file__).resolve().parent


def load_json(path, default):
    p = Path(path)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8-sig"))
    return default


def speakers_in(v3_path):
    """{label: {"segments": n, "sample": "..."}} in label order."""
    data = load_json(v3_path, {"segments": []})
    seen = {}
    for seg in data.get("segments", []):
        spk = seg.get("speaker")
        if not spk:
            continue
        text = (seg.get("text") or "").strip()
        row = seen.setdefault(spk, {"segments": 0, "sample": ""})
        row["segments"] += 1
        if not row["sample"] and text:
            row["sample"] = text[:110]
    return dict(sorted(seen.items()))


def main():
    ap = argparse.ArgumentParser(description="Name the speakers in a finished run.")
    ap.add_argument("--run", required=True, help="the run folder transcribe.py made")
    ap.add_argument("--set", action="append", default=[], metavar="LABEL=NAME",
                    help="set a name without prompting (repeatable)")
    ap.add_argument("--build", default="", help="add this session to a voice registry (path)")
    ap.add_argument("--session", default="", help="session label for the registry (default: run folder name)")
    ap.add_argument("--device", default="", help="cuda or cpu for the registry build (default: auto)")
    a = ap.parse_args()

    run = Path(a.run).expanduser().resolve()
    if not run.is_dir():
        raise SystemExit("no such run folder: %s" % run)

    record = load_json(run / "run.json", {})
    v3 = run / "audio-16k-mono.v3.json"
    if not v3.exists() and record.get("json"):
        p = Path(record["json"])
        v3 = p if p.is_absolute() else run / p
    wav = run / "audio-16k-mono.wav"
    if not wav.exists() and record.get("wav"):
        p = Path(record["wav"])
        wav = p if p.is_absolute() else run / p
    source = record.get("source") or "(unknown)"
    if not v3.exists():
        raise SystemExit("no v3 json in %s - run transcribe.py first" % run)

    mapping_path = run / "mapping.json"
    mapping = load_json(mapping_path, {})

    voices = speakers_in(v3)
    if not voices:
        raise SystemExit("no segments in %s" % v3)

    print("")
    print("Voices in %s  (%d segments)" % (run.name, sum(v["segments"] for v in voices.values())))
    print("")
    for label, v in voices.items():
        current = mapping.get(label, "")
        shown = current if current else "(unnamed)"
        print("  %-12s %-14s %4d segments" % (label, shown, v["segments"]))
        if v["sample"]:
            print("               e.g. \"%s\"" % v["sample"])
    print("")

    for item in a.set:
        if "=" not in item:
            raise SystemExit("--set needs LABEL=NAME, got %r" % item)
        label, name = item.split("=", 1)
        label, name = label.strip(), name.strip()
        if name and name != "-":
            mapping[label] = name
        else:
            mapping.pop(label, None)

    if not a.set:
        print("Type a name for each voice (Enter keeps the current name, \"-\" clears it).")
        for label, v in voices.items():
            current = mapping.get(label, "")
            try:
                answer = input("  %s [%s] -> " % (label, current or "unnamed")).strip()
            except EOFError:
                answer = ""
            if answer == "-":
                mapping.pop(label, None)
            elif answer:
                mapping[label] = answer

    mapping_path.write_text(json.dumps(mapping, indent=2, ensure_ascii=False), encoding="utf-8")
    named = len([k for k in voices if mapping.get(k)])
    print("\nmapping written: %s  (%d of %d named)" % (mapping_path, named, len(voices)))

    # rebuild the two readable copies with the new names
    reading = run / "transcript.md"
    cmd = [sys.executable, HERE / "label_transcript.py", "--json", v3, "--mapping", mapping_path,
           "--out", reading, "--styled", "--source", source]
    if (run / "transcript.html").exists():
        cmd.append("--html")
    if subprocess.run([str(c) for c in cmd]).returncode != 0:
        raise SystemExit("the reading copy failed to rebuild")
    subprocess.run([str(c) for c in [sys.executable, HERE / "full-transcript.py", "--json", v3,
                       "--mapping", mapping_path, "--out", run / "full-transcript.md",
                       "--source", source]])
    print("rebuilt: %s" % reading)

    if a.build:
        session = a.session or run.name
        reg = Path(a.build).expanduser().resolve()
        print("\nadding this session to the registry: %s (session label: %s)" % (reg, session))
        p = subprocess.run([str(c) for c in [sys.executable, HERE / "voice_registry.py", "--build",
                           "--session", session, "--json", v3, "--wav", wav,
                           "--mapping", mapping_path, "--out", reg,
                           "--report", run / "build-report.txt"]
                           + (["--device", a.device] if a.device else [])])
        if p.returncode != 0:
            raise SystemExit("the registry build failed - see %s" % (run / "build-report.txt"))
        print("registry updated: %s" % reg)
    else:
        print("\nnext: add this session to the registry so the next one is named for you:")
        print('  python pipeline/name-voices.py --run "%s" --build registry.json' % run)


if __name__ == "__main__":
    main()
