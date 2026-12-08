"""full-transcript.py - every segment, in order, named and timestamped.

The reading copy (`label_transcript.py --styled`) merges consecutive segments by the
same speaker, which is what makes it readable and also what makes it lossy: a long
exchange between two people becomes one paragraph each. This writes the other thing -
**the transcript after the guard and the voice-verification pass**, one segment per
line, with the speaker name resolved through the mapping. Nothing merged, nothing
merged away.

The truly untouched engine output is `audio-16k-mono.json` in the run folder; this
file is built from the guarded, verified `v3` copy.

    python full-transcript.py --json audio-16k-mono.guarded.json --mapping mapping.json \
        --out full-transcript.md --source session-12.mp4
"""
import argparse
import json
from pathlib import Path


def hms(t):
    t = float(t or 0)
    h, m, s = int(t // 3600), int((t % 3600) // 60), t % 60
    return "%d:%02d:%05.2f" % (h, m, s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", required=True)
    ap.add_argument("--mapping", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--source", default="")
    ap.add_argument("--section-min", type=int, default=15, help="minutes between ### headers")
    a = ap.parse_args()

    d = json.loads(Path(a.json).read_text(encoding="utf-8-sig"))
    m = json.loads(Path(a.mapping).read_text(encoding="utf-8-sig"))
    segs = [s for s in d.get("segments", []) if (s.get("text") or "").strip()]

    dur = max((float(s.get("end") or 0) for s in segs), default=0)
    names = sorted({m.get(s.get("speaker") or "", s.get("speaker") or "?") for s in segs})

    out = []
    out.append("---")
    out.append('type: transcript')
    out.append('source: "%s"' % a.source)
    out.append('duration: "%d:%02d:%02d"' % (dur // 3600, (dur % 3600) // 60, dur % 60))
    out.append('segments: %d' % len(segs))
    out.append('speakers: "%s"' % " · ".join(names))
    out.append("status: raw")
    out.append("---")
    out.append("")
    out.append("# %s — full transcript" % (a.source or "transcript"))
    out.append("")
    out.append("> Every segment as the engine produced it, named through the voice registry.")
    out.append("> Nothing merged and nothing dropped — `[H:MM:SS.ss]` is the segment's start.")
    out.append("")

    section = None
    for s in segs:
        start = float(s.get("start") or 0)
        sec = int(start // (a.section_min * 60))
        if sec != section:
            section = sec
            out.append("")
            out.append("## %d:%02d" % (int(sec * a.section_min) // 60, int(sec * a.section_min) % 60))
            out.append("")
        who = m.get(s.get("speaker") or "", s.get("speaker") or "(unlabeled)")
        text = (s.get("text") or "").strip().replace("\n", " ")
        out.append("**%s** `[%s]` %s  " % (who, hms(start), text))

    Path(a.out).write_text("\n".join(out), encoding="utf-8")
    print("wrote %s - %d segments, %d speakers, %s" %
          (a.out, len(segs), len(names), "%.1f min" % (dur / 60)))


if __name__ == "__main__":
    main()
