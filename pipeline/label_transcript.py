"""
label_transcript.py — readable per-speaker transcript from WhisperX JSON (v2).

- Groups words into SENTENCES (terminal punctuation from the punctuated pass).
- Each sentence gets the speaker holding the most WORD-DURATION in it.
  (Word-level labels jitter around real turn boundaries — sentence-level
  majority smooths that out; sentence boundaries keep true turns crisp.)
- Consecutive same-speaker sentences merge into one line: "[Name] ...".
- --styled emits the designed markdown reading copy: frontmatter, per-line
  timestamps, DM turns as quotes, 15-minute section headings.
- --html also writes a styled HTML sibling of the reading copy (for previews
  outside your notes app).

Word-level data stays available in the JSON for future refinements.

Usage:
  python label_transcript.py --json transcript.json --mapping mapping.json --out labeled.txt [--timestamps]
  python label_transcript.py --json transcript.json --mapping mapping.json --out reading-copy.md --styled --source "drop.mp4"
"""
import json
import re
import sys

# THE CONSOLE MUST SURVIVE THE NAME (2026-12-07). A Windows console is often cp1252, and printing
# a name it cannot encode raises UnicodeEncodeError - a crash in the middle of a finished run, over
# somebody's name. The files this tool writes are UTF-8 and keep the name exactly; only the console
# degrades, to '?'.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass
import argparse
import html as html_mod
from pathlib import Path
from collections import Counter, defaultdict

sys.path.insert(0, str(Path(__file__).resolve().parent))
from segmentation import group_turns, majority_speaker  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--json", required=True)
ap.add_argument("--mapping", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--timestamps", action="store_true", help="prefix each line with its start time [H:MM:SS]")
ap.add_argument("--styled", action="store_true", help="emit the designed markdown reading copy (implies timestamps)")
ap.add_argument("--source", default="", help="source recording name/path (for the reading-copy header)")
ap.add_argument("--html", action="store_true", help="also write a styled HTML sibling of the reading copy")
ap.add_argument("--turn-gap", type=float, default=0.75, help="silence (s) that ends a turn even without punctuation")
ap.add_argument("--turn-max", type=float, default=12.0, help="longest span (s) before the duration guard splits it")
ap.add_argument("--turn-min", type=float, default=0.6, help="shortest span (s) a speaker change may split")
ap.add_argument("--processed", default="", help="pin the 'processed' stamp instead of using now - the self-test pins it, so a run does not dirty the tracked example")
args = ap.parse_args()
if args.html:
    args.styled = True
PROCESSED = args.processed or datetime.now().strftime("%Y-%m-%d %H:%M")

data = json.loads(Path(args.json).read_text(encoding="utf-8-sig"))
mapping = json.loads(Path(args.mapping).read_text(encoding="utf-8-sig"))


def name(spk):
    return mapping.get(spk, spk) if spk else "(unlabeled)"


def smart_join(tokens):
    text = ""
    for t in tokens:
        if not text:
            text = t
        elif t[:1].isspace() or text[-1:].isspace() or t[:1] in ".,!?;:)]}%…’'\"”":
            text += t
        else:
            text += " " + t
    return re.sub(r"\s+", " ", text).strip()


# Flatten all words, in order
words = []
for seg in data.get("segments", []):
    seg_spk = seg.get("speaker")
    ws = seg.get("words") or []
    if ws:
        for w in ws:
            words.append((
                w.get("word") or w.get("text") or "",
                float(w.get("start") or 0.0),
                float(w.get("end") or 0.0),
                w.get("speaker") or seg_spk,
            ))
    elif seg.get("text"):
        words.append((seg["text"], float(seg.get("start") or 0.0), float(seg.get("end") or 0.0), seg_spk))

# Group into turns (run-based segmentation, 2026-10-15); speaker = word-duration majority
sentences = []
for i0, i1, t0, t1 in group_turns(words, gap=args.turn_gap, max_dur=args.turn_max, min_turn=args.turn_min):
    spk, _share = majority_speaker(words, i0, i1)
    sentences.append((spk, smart_join([w[0] for w in words[i0:i1]]), t0))

# Merge consecutive same-speaker sentences
lines = []
for spk, text, start in sentences:
    if not text:
        continue
    if lines and lines[-1][0] == spk:
        lines[-1][1].append(text)
    else:
        lines.append([spk, [text], start])


def fmt_time(t):
    t = int(t or 0)
    return "%d:%02d:%02d" % (t // 3600, (t % 3600) // 60, t % 60)


def fmt_hm(t):
    t = int(t or 0)
    return "%d:%02d" % (t // 3600, (t % 3600) // 60)


EM = "\u2014"
DOT = "\u00b7"

if args.styled:
    from datetime import datetime

    src = Path(args.source).name if args.source else "(unknown)"
    title = Path(args.source).stem if args.source else "transcript"
    dur = words[-1][2] if words else 0.0
    tot = defaultdict(float)
    for tok, st, en, spk in words:
        tot[spk] += max(0.0, en - st)
    order = sorted(tot, key=lambda s: -tot[s])
    named = []
    _seen_named = set()
    for s in order:
        if s and mapping.get(s):
            n = name(s)
            if n not in _seen_named:
                _seen_named.add(n)
                named.append(n)
    unmapped = [s for s in order if s and not mapping.get(s)]
    speakers = " \u00b7 ".join(named)
    if unmapped:
        extra = " \u00b7 ".join(u + " (unmapped)" for u in unmapped)
        speakers = (speakers + " \u00b7 " + extra) if speakers else extra

    out_lines = []
    out_lines.append("---")
    out_lines.append("type: transcript")
    out_lines.append('source: "%s"' % src)
    out_lines.append('duration: "%s"' % fmt_time(dur))
    out_lines.append('processed: "%s"' % PROCESSED)
    out_lines.append('speakers: "%s"' % speakers)
    out_lines.append("status: raw")
    out_lines.append("---")
    out_lines.append("")
    out_lines.append("# %s" % title)
    out_lines.append("")
    out_lines.append("> Machine reading copy %s diarized + auto-named. *A working file %s keep it with the session's record.*" % (EM, EM))
    out_lines.append("> `[H:MM:SS]` = line start %s 15-minute sections %s unplaced voices stay `SPEAKER_xx`." % (DOT, DOT))
    out_lines.append("")
    next_mark = 0
    for spk, parts, start in lines:
        while start is not None and start >= next_mark:
            out_lines.append("## %s" % fmt_hm(next_mark))
            out_lines.append("")
            next_mark += 900
        txt = " ".join(parts)
        if spk and str(mapping.get(spk, "")).upper() in ("DM", "GM"):
            out_lines.append("> [%s] **DM** %s %s" % (fmt_time(start), EM, txt))
        elif spk:
            out_lines.append("[%s] **%s** %s %s" % (fmt_time(start), name(spk), EM, txt))
        else:
            out_lines.append("[%s] (unlabeled) %s %s" % (fmt_time(start), EM, txt))
        out_lines.append("")
    Path(args.out).write_text("\n".join(out_lines).rstrip() + "\n", encoding="utf-8")

    if args.html:
        css = (
            "body{background:#15171b;color:#d8d4c9;font:16px/1.65 system-ui,'Segoe UI',sans-serif;"
            "max-width:900px;margin:0 auto;padding:48px 28px 80px;}"
            "h1{font-family:Georgia,'Palatino Linotype',serif;font-variant:small-caps;letter-spacing:.035em;"
            "color:#c9a24b;border-bottom:1px solid #2a2e35;padding-bottom:.15em;}"
            "h2{font-family:Georgia,'Palatino Linotype',serif;color:#b9c2cc;margin-top:2.4em;font-weight:600;}"
            ".meta,.roster,.note{color:#9b968a;font-size:.92em;}"
            ".note{font-style:italic;}"
            ".t{color:#9b968a;font-variant-numeric:tabular-nums;}"
            "p.turn{margin:.85em 0;}"
            "blockquote.turn{border-left:3px solid #8d5cb0;box-shadow:inset 1px 0 0 0 rgba(201,162,75,.55);background:rgba(141,92,176,.06);"
            "margin:.85em 0;padding:.45em .9em;font-style:italic;}"
            "strong{color:#e8e2d4;}"
            "blockquote.turn strong{color:#d9c9f0;}"
        )
        h = []
        h.append("<!DOCTYPE html>")
        h.append('<html lang="en"><head><meta charset="utf-8">')
        h.append('<meta name="viewport" content="width=device-width, initial-scale=1">')
        h.append("<title>%s</title>" % html_mod.escape(title))
        h.append("<style>%s</style></head><body>" % css)
        h.append("<h1>%s</h1>" % html_mod.escape(title))
        h.append('<p class="meta">%s &middot; %s &middot; processed %s</p>'
                 % (html_mod.escape(src), html_mod.escape(fmt_time(dur)),
                    PROCESSED))
        h.append('<p class="roster">%s</p>' % html_mod.escape(speakers))
        h.append('<p class="note">Machine reading copy &mdash; diarized + auto-named. '
                 'A working file &mdash; keep it with the session\'s record.</p>')
        html_mark = 0
        for spk, parts, start in lines:
            while start is not None and start >= html_mark:
                h.append("<h2>%s</h2>" % fmt_hm(html_mark))
                html_mark += 900
            txt = html_mod.escape(" ".join(parts))
            if spk and str(mapping.get(spk, "")).upper() in ("DM", "GM"):
                h.append('<blockquote class="turn"><span class="t">[%s]</span> '
                         '<strong>DM</strong> &mdash; %s</blockquote>' % (fmt_time(start), txt))
            elif spk:
                h.append('<p class="turn"><span class="t">[%s]</span> <strong>%s</strong> '
                         '&mdash; %s</p>' % (fmt_time(start), html_mod.escape(name(spk)), txt))
            else:
                h.append('<p class="turn"><span class="t">[%s]</span> <em>(unlabeled)</em> '
                         '&mdash; %s</p>' % (fmt_time(start), txt))
        h.append("</body></html>")
        html_path = Path(args.out).with_suffix(".html")
        html_path.write_text("\n".join(h), encoding="utf-8")
        print("html written:", html_path)
else:
    out_lines = []
    for spk, parts, start in lines:
        prefix = f"[{fmt_time(start)}] " if args.timestamps else ""
        out_lines.append(f"{prefix}[{name(spk)}] {' '.join(parts)}")
    Path(args.out).write_text("\n".join(out_lines) + "\n", encoding="utf-8")

counts = Counter(spk for spk, parts, start in lines)
print(f"lines written: {len(lines)}")
for spk, n in counts.most_common():
    print(f"  {spk} ({name(spk)}): {n} lines")
