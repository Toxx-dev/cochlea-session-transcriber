"""
transcript_stats.py - quick forensics for a transcript JSON (v3).

Prints per-speaker totals and longest runs, and finds words/phrases with
timestamps + speaker labels (for locating spots in the audio).

Usage:
  python transcript_stats.py --json transcript.v3.json
  python transcript_stats.py --json transcript.v3.json --find humid
"""
import json
import argparse
import re
from pathlib import Path
from collections import defaultdict

ap = argparse.ArgumentParser()
ap.add_argument("--json", required=True)
ap.add_argument("--find", default="")
ap.add_argument("--t0", type=float)
ap.add_argument("--t1", type=float)
args = ap.parse_args()

d = json.loads(Path(args.json).read_text(encoding="utf-8-sig"))
words = []
for seg in d.get("segments", []):
    seg_spk = seg.get("speaker")
    for w in (seg.get("words") or []):
        words.append([w.get("word", ""), float(w.get("start") or 0.0), float(w.get("end") or 0.0), w.get("speaker") or seg_spk])


def fmt(t):
    t = int(t)
    return "%d:%02d:%02d" % (t // 3600, (t % 3600) // 60, t % 60)


tot = defaultdict(float)
cnt = defaultdict(int)
for tok, st, en, spk in words:
    tot[spk] += max(0.0, en - st)
    cnt[spk] += 1
print("words total:", len(words))
print("speaker totals (time / words):")
for spk in sorted(tot, key=lambda s: str(s)):
    print("  %-12s %8.1fs (%5.1f min)  %5d words" % (spk, tot[spk], tot[spk] / 60.0, cnt[spk]))

runs = []
cur = None
for tok, st, en, spk in words:
    if cur and cur[3] == spk:
        cur[2] = en
    else:
        if cur:
            runs.append(cur)
        cur = [tok, st, en, spk]
if cur:
    runs.append(cur)

print("longest runs per speaker:")
for spk in sorted(tot, key=lambda s: str(s)):
    rs = sorted([r for r in runs if r[3] == spk], key=lambda r: -(r[2] - r[1]))[:5]
    print(" ", spk)
    for r in rs:
        print("    %s - %s   %6.1fs" % (fmt(r[1]), fmt(r[2]), r[2] - r[1]))

if args.t0 is not None or args.t1 is not None:
    lo = args.t0 if args.t0 is not None else 0.0
    hi = args.t1 if args.t1 is not None else 1e9
    print("runs between %s and %s:" % (fmt(lo), fmt(hi)))
    group = []

    def flush_group():
        if not group:
            return
        st = group[0][0]
        en = group[-1][1]
        spk = group[0][2]
        if en >= lo and st <= hi:
            text = re.sub(r"\s+", " ", " ".join(g[3] for g in group)).strip()
            print("  %s - %s  %-12s  %s" % (fmt(st), fmt(en), spk, text))
        group.clear()

    for tok, st, en, spk in words:
        if group and group[-1][2] != spk:
            flush_group()
        group.append((st, en, spk, tok))
    flush_group()

if args.find:
    needle = args.find.lower()
    print("matches for '%s':" % args.find)
    for i, (tok, st, en, spk) in enumerate(words):
        if needle in tok.lower():
            ctx = " ".join(t[0] for t in words[max(0, i - 6):i + 5])
            print("  %s  %s  [%s]" % (fmt(st), spk, ctx))
