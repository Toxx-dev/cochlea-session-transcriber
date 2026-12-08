"""
caption_guard.py - the hallucination guard for the transcriber chain (v1.1).

The class it closes (a name-with-title caption sitting in the middle of a session):
a decoder loop emits the SAME text three times, seconds apart - a subtitle credit
sitting in the middle of a D&D session. The first spec said to catch it by
"bit-identical avg_logprob". MEASURED against a real three-hour session:

    1473 segments, only 320 distinct avg_logprob values (one value covers 14 segments)

so avg_logprob is a PER-WINDOW value in this pipeline, not a per-segment fingerprint -
two real utterances land on it as easily as a loop does. Dropping on that rule deleted
21 real lines from a real session ("Yeah." "Okay." "Nope." "Mm-hmm." "Alright.").

So the guard works on the asymmetry instead:

  DROP  - the blocklist: caption furniture, shapes a human named one specimen at a
          time ("Name, M.D.:", "Subtitles by ...", "Thanks for watching"). High
          precision, curated, and the only class that edits the output.
  FLAG  - the repeat detector: identical text repeating in a tight cluster. Reported
          with its cluster and span so a human reads it before filing; NOT dropped.
          (--drop-repeats makes the tight variant drop, for a run you have already
          eyeballed.)

The fingerprint is reported, not used: every drop and every flag carries its
avg_logprob, and the report's header states the caveat above - so the next reader
does not re-derive the same false rule.

The input is never edited: the guarded copy goes to --out.
Exits 0 unless it could not read its input - a guard that silently passes on its own
failure is worse than no guard.

Usage:
  python caption_guard.py --json in.json --out guarded.json --report guard-report.txt
  python caption_guard.py --list
  python caption_guard.py --add "<regex>" --note "why this is a specimen" [--case-sensitive]
  python caption_guard.py --selftest
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

DEFAULT_REGISTRY = Path(__file__).with_name("blocklist.json")


def norm(text):
    """Whitespace-collapsed, casefolded, edge-punctuation-stripped. The repeat key."""
    t = re.sub(r"\s+", " ", text or "").strip().lower()
    return t.strip(" \u2014\u2013-:;,.!?\"\u201c\u201d\u2018\u2019")


def seg_text(seg):
    """A segment's text - its own `text`, or its words joined (v3 keeps both)."""
    t = seg.get("text")
    if t:
        return t
    return " ".join((w.get("word") or w.get("text") or "") for w in (seg.get("words") or [])).strip()


def load_registry(path):
    p = Path(path)
    if not p.exists():
        return {"shapes": []}
    return json.loads(p.read_text(encoding="utf-8-sig"))


def save_registry(path, reg):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def match_blocklist(text, shapes):
    """First enabled shape whose pattern searches the text. Returns (id, note) or None."""
    for sh in shapes:
        if sh.get("enabled", True) is False:
            continue
        pat = sh.get("pattern") or ""
        if not pat:
            continue
        flags = 0 if sh.get("case_sensitive") else re.IGNORECASE
        try:
            if re.search(pat, text or "", flags):
                return sh.get("id") or pat, sh.get("note") or ""
        except re.error:
            continue
    return None


def find_repeats(segs, texts, min_repeat=3, min_chars=12, window=120.0):
    """Tight-cluster repeats: same text >= min_repeat times, all inside `window` seconds.

    Returns {index: (count, span_seconds, [(i, start), ...])} for every member of a cluster.
    """
    groups = defaultdict(list)
    for i, t in enumerate(texts):
        key = norm(t)
        if len(key) < min_chars:
            continue
        groups[key].append(i)

    hits = {}
    for key, idxs in groups.items():
        if len(idxs) < min_repeat:
            continue
        starts = [segs[i].get("start") or 0.0 for i in idxs]
        # a cluster = members close enough in time to be one decoder stretch
        cluster = [idxs[0]]
        for a, b in zip(idxs, idxs[1:]):
            sa, sb = segs[a].get("start") or 0.0, segs[b].get("start") or 0.0
            if sb - sa <= window:
                cluster.append(b)
            else:
                if len(cluster) >= min_repeat:
                    span = (segs[cluster[-1]].get("start") or 0.0) - (segs[cluster[0]].get("start") or 0.0)
                    for i in cluster:
                        hits[i] = (len(cluster), span, [(j, segs[j].get("start") or 0.0) for j in cluster])
                cluster = [b]
        if len(cluster) >= min_repeat:
            span = (segs[cluster[-1]].get("start") or 0.0) - (segs[cluster[0]].get("start") or 0.0)
            for i in cluster:
                hits[i] = (len(cluster), span, [(j, segs[j].get("start") or 0.0) for j in cluster])
    return hits


def guard(data, shapes, min_repeat=3, min_chars=12, window=120.0, drop_repeats=False):
    """Return (kept_data, dropped, flagged).

    dropped - blocklist matches, and (only with drop_repeats) tight-cluster repeats.
    flagged - the repeat clusters, always, so the report carries them either way.
    """
    segs = data.get("segments", []) or []
    texts = [seg_text(s) for s in segs]

    repeats = find_repeats(segs, texts, min_repeat=min_repeat, min_chars=min_chars, window=window)

    dropped, flagged, kept = [], [], []
    seen_clusters = set()
    for i, seg in enumerate(segs):
        hit = match_blocklist(texts[i], shapes)
        if hit:
            kept_ = False
            dropped.append({
                "index": i, "rule": "blocklist", "why": "%s - %s" % (hit[0], hit[1]),
                "start": seg.get("start"), "avg_logprob": seg.get("avg_logprob"), "text": texts[i],
            })
        elif i in repeats:
            n, span, members = repeats[i]
            key = tuple(j for j, _ in members)
            flagged.append({
                "index": i, "rule": "repeat", "why": "text x%d inside %.0fs" % (n, span),
                "start": seg.get("start"), "avg_logprob": seg.get("avg_logprob"), "text": texts[i],
            })
            if drop_repeats:
                dropped.append(flagged[-1])
            else:
                kept.append(seg)
            if key not in seen_clusters:
                seen_clusters.add(key)
        else:
            kept.append(seg)

    out = dict(data)
    out["segments"] = kept
    return out, dropped, flagged, len(seen_clusters)


def fmt_time(t):
    try:
        t = int(float(t or 0))
    except (TypeError, ValueError):
        t = 0
    return "%d:%02d:%02d" % (t // 3600, (t % 3600) // 60, t % 60)


SEED_SHAPES = [
    {
        "id": "person-title-subtitle",
        "pattern": r"^\s*[A-Z][\w.'-]*(?:\s+[A-Z][\w.'-]*){0,3},\s*(?:M\.?D|D\.?O|D\.?D\.?S|Ph\.?D|Esq)\.?\b",
        "note": "A name-with-title in subtitle furniture (`Name, M.D.:`). Case-sensitive on purpose - `do` after a comma is speech, `D.O.` is a title.",
        "case_sensitive": True,
        "added": "2026-10-15",
        "enabled": True,
    },
    {
        "id": "subtitles-credit",
        "pattern": r"\b(?:subtitles?|captions?|transcri(?:pt|bed|ption))\s+(?:by|provided\s+by)\b|\bamara\.org\b",
        "note": "Caption-crew credits; pure furniture, never speech.",
        "added": "2026-10-15",
        "enabled": True,
    },
    {
        "id": "thanks-for-watching",
        "pattern": r"\bthanks?\s+for\s+watching\b|\blike\s+and\s+subscribe\b|\bsubscribe\s+to\s+(?:my|the|our)\s+channel\b",
        "note": "YouTube outro furniture.",
        "added": "2026-10-15",
        "enabled": True,
    },
    {
        "id": "bare-url",
        "pattern": r"^(?:www\.|https?://)\S+$",
        "note": "A segment that is ONLY a url. A url inside speech is left alone.",
        "added": "2026-10-15",
        "enabled": True,
    },
    {
        "id": "music-marker",
        "pattern": r"^[\s\u266a\u266b]*(?:\[|\()?\s*(?:music|applause|laughter|silence)\s*(?:\]|\))?[\s\u266a\u266b]*$",
        "note": "Disabled on purpose: a music marker can be real (a session plays a theme). Turn on per run if a stretch is bare.",
        "added": "2026-10-15",
        "enabled": False,
    },
]


def do_selftest():
    """A synthetic run with one of each class, plus controls that MUST survive."""
    def seg(text, lp, st=0.0):
        return {"text": text, "avg_logprob": lp, "start": st, "end": st + 2.0,
                "speaker": "SPEAKER_00", "words": [{"word": text, "start": st, "end": st + 2.0}]}

    data = {"segments": [
        seg("Sample Name, M.D.:", -0.20, 10.0),        # blocklist -> DROP (x3, same shape)
        seg("Sample Name, M.D.:", -0.20, 12.0),
        seg("Sample Name, M.D.:", -0.20, 14.0),
        seg("Subtitles by the Amara community.", -0.21, 16.0),   # blocklist -> DROP
        seg("www.example.com", -0.33, 24.0),               # bare url -> DROP
        seg("Yeah.", -0.51, 30.0),                         # real repeat, shorter than min-chars -> untouched
        seg("Yeah.", -0.51, 32.0),
        seg("And she says, do you prefer a particular name", -0.44, 40.0),  # must survive (the `do` trap)
        seg("I put it on example.com yesterday.", -0.44, 42.0),            # url inside speech -> kept
        seg("[Music]", -0.28, 44.0),                       # disabled shape -> kept
        seg("The sword is broken and the blade is cold.", -0.31, 60.0),     # long repeat x3 -> FLAG, kept
        seg("The sword is broken and the blade is cold.", -0.31, 70.0),
        seg("The sword is broken and the blade is cold.", -0.31, 80.0),
    ]}
    reg = {"shapes": SEED_SHAPES}
    out, dropped, flagged, clusters = guard(data, reg["shapes"])
    print("selftest - segments in: %d  kept: %d  dropped: %d  flagged: %d  repeat clusters: %d"
          % (len(data["segments"]), len(out["segments"]), len(dropped), len(flagged), clusters))
    for d in dropped:
        print("  drop [%2d] %-10s %s  :: %s" % (d["index"], d["rule"], d["why"], d["text"]))
    for f in flagged:
        print("  flag [%2d] %-10s %s  :: %s" % (f["index"], f["rule"], f["why"], f["text"]))

    kept_texts = [seg_text(s) for s in out["segments"]]
    ok = (len(dropped) == 5
          and kept_texts.count("Yeah.") == 2                       # short real repeat: never touched
          and kept_texts.count("The sword is broken and the blade is cold.") == 3
          and "And she says, do you prefer a particular name" in kept_texts   # the `do` trap
          and "I put it on example.com yesterday." in kept_texts
          and "[Music]" in kept_texts
          and len(flagged) == 3)                                   # the long line x3, flagged and kept
    print("selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="input json (whisperx, or the v3 pass)")
    ap.add_argument("--out", help="guarded json (a copy; the input is never edited)")
    ap.add_argument("--report", help="report path; a .guard.json sidecar is written beside it")
    ap.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    ap.add_argument("--min-chars", type=int, default=12, help="shortest normalized text the repeat detector will consider (default 12)")
    ap.add_argument("--min-repeat", type=int, default=3, help="occurrences that make a repeat cluster (default 3)")
    ap.add_argument("--window", type=float, default=120.0, help="seconds a repeat cluster may span (default 120)")
    ap.add_argument("--drop-repeats", action="store_true", help="also DROP repeat clusters (default: flag only)")
    ap.add_argument("--list", action="store_true", help="print the blocklist registry and exit")
    ap.add_argument("--add", help="append a pattern to the registry and exit")
    ap.add_argument("--note", default="", help="why it is a specimen (with --add)")
    ap.add_argument("--case-sensitive", action="store_true", help="with --add: match case-sensitively")
    ap.add_argument("--selftest", action="store_true", help="run the built-in selftest and exit")
    args = ap.parse_args()

    if args.selftest:
        sys.exit(do_selftest())

    if args.add:
        reg = load_registry(args.registry)
        shapes = reg.setdefault("shapes", [])
        sid = re.sub(r"[^a-z0-9]+", "-", args.add.lower()).strip("-")[:48] or "shape"
        entry = {"id": sid, "pattern": args.add, "note": args.note,
                 "added": datetime.now().strftime("%Y-%m-%d"), "enabled": True}
        if args.case_sensitive:
            entry["case_sensitive"] = True
        shapes.append(entry)
        save_registry(args.registry, reg)
        print("added shape '%s' to %s  (%d shapes)" % (sid, args.registry, len(shapes)))
        sys.exit(0)

    if args.list:
        reg = load_registry(args.registry)
        for sh in reg.get("shapes", []):
            print("[%s] %-22s %s" % ("on " if sh.get("enabled", True) else "off", sh.get("id"), sh.get("pattern")))
            if sh.get("note"):
                print("      %s" % sh["note"])
        sys.exit(0)

    if not args.json or not args.out:
        print("caption_guard: need --json and --out (or --list / --add / --selftest)", file=sys.stderr)
        sys.exit(2)

    src = Path(args.json)
    try:
        data = json.loads(src.read_text(encoding="utf-8-sig"))
    except Exception as e:
        print("caption_guard: cannot read %s: %s" % (src, e), file=sys.stderr)
        sys.exit(2)

    reg = load_registry(args.registry)
    out, dropped, flagged, clusters = guard(
        data, reg.get("shapes", []), min_repeat=args.min_repeat, min_chars=args.min_chars,
        window=args.window, drop_repeats=args.drop_repeats)

    Path(args.out).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")

    lines = [
        "caption guard - %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "input:   %s" % src,
        "output:  %s" % args.out,
        "segments in: %d   kept: %d   dropped: %d   flagged: %d" % (
            len(data.get("segments") or []), len(out["segments"]), len(dropped), len(flagged)),
        "",
        "note on avg_logprob: it reads as a PER-WINDOW value here, not a per-segment",
        "fingerprint (measured on a real three-hour session: 1473 segments carry only",
        "320 distinct values). It is reported below and never used as a drop test.",
    ]
    if dropped:
        lines.append("")
        lines.append("-- DROPPED (blocklist%s) --" % (", repeats ON" if args.drop_repeats else ""))
        for d in dropped:
            lines.append("[%4d] %-10s %-8s %s" % (d["index"], d["rule"], fmt_time(d["start"]), d["text"][:160]))
            lines.append("       why: %s" % d["why"])
    if flagged:
        lines.append("")
        lines.append("-- FLAGGED (repeat clusters - READ THESE; %d cluster(s)) --" % clusters)
        for f in flagged:
            lines.append("[%4d] %-8s lp=%-20s %s" % (f["index"], fmt_time(f["start"]), f["avg_logprob"], f["text"][:160]))
            lines.append("       why: %s" % f["why"])
    if not dropped and not flagged:
        lines.append("")
        lines.append("clean - nothing matched the blocklist and no repeat cluster was found.")
    report = "\n".join(lines) + "\n"

    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(report, encoding="utf-8")
        side = rp.with_suffix(".guard.json")
        side.write_text(json.dumps({"dropped": dropped, "flagged": flagged}, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    sys.stdout.write(report)


if __name__ == "__main__":
    main()
