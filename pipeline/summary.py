#!/usr/bin/env python3
"""summary.py — a scaffold for the session summary.

The transcript is the record; the summary is the story, and the story is best
written by the person who was there. This builds the sheet that makes writing it
fast: the session at a glance, who spoke and how much, the 15-minute beats with
their opening and closing lines, the longest turns, and four headings to fill in.

Usage:
    python summary.py --run "out/session-12"
    python summary.py --run "out/session-12" --beats 20

Writes <run>/summary-sheet.md. It deliberately does not write the summary itself:
a generated "recap" would be a guess wearing the DM's voice.
"""
import argparse
import json
from pathlib import Path

HEADINGS = [
    ("What happened", "the beats a player who missed the session would need"),
    ("What changed", "the world, the party, a relationship, a debt"),
    ("Open threads", "what the table is waiting to find out"),
    ("Lines worth keeping", "the quotes the group will repeat"),
]


def load(path, default):
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8-sig")) if p.exists() else default


def fmt(t):
    t = int(t or 0)
    return "%d:%02d:%02d" % (t // 3600, (t % 3600) // 60, t % 60)


def fmt_hm(t):
    t = int(t or 0)
    return "%d:%02d" % (t // 3600, (t % 3600) // 60)


def main():
    ap = argparse.ArgumentParser(description="Build a summary scaffold from a finished run.")
    ap.add_argument("--run", required=True, help="the run folder transcribe.py made")
    ap.add_argument("--beats", type=int, default=15, help="minutes between beats (default: 15)")
    ap.add_argument("--longest", type=int, default=6, help="how many long turns to list (default: 6)")
    a = ap.parse_args()

    run = Path(a.run).expanduser().resolve()
    record = load(run / "run.json", {})
    v3_path = Path(record.get("json") or (run / "audio-16k-mono.v3.json"))
    if not v3_path.is_absolute():
        v3_path = run / v3_path
    v3 = load(v3_path, {"segments": []})
    mapping = load(run / "mapping.json", {})
    source = record.get("source") or run.name
    source_name = Path(source).name

    segs = []
    for s in v3.get("segments", []):
        text = (s.get("text") or "").strip()
        if not text:
            continue
        segs.append({
            "start": float(s.get("start") or 0),
            "end": float(s.get("end") or 0),
            "spk": s.get("speaker") or "",
            "text": text,
        })
    if not segs:
        raise SystemExit("no segments in %s" % v3_path)

    def name(spk):
        return mapping.get(spk, spk or "(unlabeled)")

    dur = max(s["end"] for s in segs)

    # roster: talk time + words + segments per voice
    roster = {}
    for s in segs:
        row = roster.setdefault(s["spk"], {"talk": 0.0, "words": 0, "segments": 0})
        row["talk"] += max(0.0, s["end"] - s["start"])
        row["words"] += len(s["text"].split())
        row["segments"] += 1

    # beats: opening and closing lines of each window
    beat = a.beats * 60
    beats = {}
    for s in segs:
        beats.setdefault(int(s["start"] // beat), []).append(s)

    # longest runs of one speaker, back to back
    runs = []
    cur = None
    for s in segs:
        if cur and cur["spk"] == s["spk"]:
            cur["end"] = s["end"]
            cur["text"] += " " + s["text"]
        else:
            if cur:
                runs.append(cur)
            cur = {"start": s["start"], "end": s["end"], "spk": s["spk"], "text": s["text"]}
    if cur:
        runs.append(cur)
    runs.sort(key=lambda r: -(r["end"] - r["start"]))

    out = []
    out.append("---")
    out.append("type: summary-sheet")
    out.append('source: "%s"' % source_name)
    out.append('duration: "%s"' % fmt(dur))
    out.append('speakers: "%s"' % " \u00b7 ".join(name(k) for k in roster))
    out.append("status: scaffold")
    out.append("---")
    out.append("")
    out.append("# %s — summary sheet" % run.name)
    out.append("")
    out.append("> A scaffold, not a summary. The story is yours to write — fill the four")
    out.append("> headings at the bottom of this page. The timestamps are for finding the")
    out.append("> moment in the recording.")
    out.append("")
    out.append("## At a glance")
    out.append("")
    out.append("| voice | talk time | words | segments |")
    out.append("|---|---|---|---|")
    for spk, row in sorted(roster.items(), key=lambda kv: -kv[1]["talk"]):
        out.append("| %s | %s | %d | %d |" % (name(spk), fmt(row["talk"]), row["words"], row["segments"]))
    out.append("")
    out.append("## The session in %d-minute beats" % a.beats)
    for idx in sorted(beats):
        rows = beats[idx]
        out.append("")
        out.append("### %s" % fmt_hm(idx * beat))
        if len(rows) <= 4:
            shown = rows
            ellipsis = False
        else:
            shown = rows[:2] + rows[-2:]
            ellipsis = True
        for n, s in enumerate(shown):
            if ellipsis and n == 2:
                out.append("- …")
            out.append("- `[%s]` **%s** — %s" % (fmt(s["start"]), name(s["spk"]), s["text"][:220]))
    out.append("")
    out.append("## Longest turns")
    for r in runs[: a.longest]:
        out.append("- `[%s]` **%s** (%s) — %s" % (fmt(r["start"]), name(r["spk"]),
                                                   fmt(r["end"] - r["start"]), r["text"][:260]))
    out.append("")
    out.append("## Summary")
    for title, hint in HEADINGS:
        out.append("")
        out.append("### %s" % title)
        out.append("")
        out.append("*%s*" % hint)
        out.append("")
        out.append("- ")

    path = run / "summary-sheet.md"
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("wrote %s  (%s, %d voices)" % (path, fmt(dur), len(roster)))


if __name__ == "__main__":
    main()
