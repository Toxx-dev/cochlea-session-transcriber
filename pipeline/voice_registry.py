"""
voice_registry.py - cross-session speaker naming via voice fingerprints.

Pipeline stage (match):  transcript.v3.json + audio.wav + registry.json
                         -> mapping.json (SPEAKER_xx -> name) + auto-map report

Fingerprints: pyannote/wespeaker-voxceleb-resnet34-LM via pyannote Inference
(window='whole') - the same model speaker_verify.py uses. Per speaker: embed
that speaker's longest transcribed runs (>= 2s, up to 12, each capped at 20s),
then mean + L2-normalize -> one centroid per speaker per session.

Build mode (v2, sessions MERGE): harvest one labeled session into the registry.
  Each speaker keeps a per-session source centroid; matching uses the combined
  centroid (normalized mean of the sources). Re-building the same session
  replaces that session's entry. The registry at --out is created if missing,
  otherwise merged into. Only add sessions that passed review.

Match mode: embed a new session's speakers, compare against every registry
name (cosine similarity), and assign a name only when confident:
  best similarity >= --min-sim  AND  advantage over the runner-up >= --min-gap,
  one name per speaker and one speaker per name.
Anything uncertain stays SPEAKER_xx for a manual pass - the pipeline never
guesses names.

Second cluster (2026-10-08): a real person speaking through a second
device/mic is a second VOICE CLUSTER for a name the auction already gave
away. One-name-one-voice left a session's SPEAKER_02 (matched "DM" at 0.65)
unmapped forever, because a stronger cluster had already claimed DM. So
after the primary auction a name may hold ONE more cluster when the match
clears --cluster2-floor and its advantage over the best OTHER name is real.
Those are written to mapping.json (so the transcript reads the name) AND
listed in a sidecar (mapping.cluster2.json) and the report, flagged for the
ear. Disable with --no-cluster2.

Usage:
  python voice_registry.py --build --session session-01 --json v3.json --wav a.wav --mapping m.json --out registry.json [--report r.txt]
  python voice_registry.py --match --json v3.json --wav a.wav --registry registry.json --out mapping.json [--report r.txt] [--min-sim 0.55] [--min-gap 0.08] [--cluster2-floor 0.60]
"""
import json
import argparse
import sys
from pathlib import Path
from collections import defaultdict
from datetime import datetime

import numpy as np
import whisperx
import torch
from pyannote.audio import Model, Inference

MODEL_NAME = "pyannote/wespeaker-voxceleb-resnet34-LM"
SR = 16000


def load_words(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    words = []
    for seg in data.get("segments", []):
        seg_spk = seg.get("speaker")
        for w in (seg.get("words") or []):
            words.append({
                "start": float(w.get("start") or 0.0),
                "end": float(w.get("end") or 0.0),
                "spk": w.get("speaker") or seg_spk,
            })
    if not words:
        print("voice_registry: no words in " + str(path), file=sys.stderr)
        sys.exit(2)
    return words


def speaker_runs(words, min_dur=2.0):
    """Consecutive same-speaker runs of at least min_dur seconds."""
    runs = []
    cur = None
    for w in words:
        if cur and cur["spk"] == w["spk"]:
            cur["end"] = w["end"]
        else:
            if cur:
                runs.append(cur)
            cur = {"start": w["start"], "end": w["end"], "spk": w["spk"]}
    if cur:
        runs.append(cur)
    by = defaultdict(list)
    for r in runs:
        d = r["end"] - r["start"]
        # A word carries no speaker when the diarizer left a gap, so a run can be
        # keyed by None - and every caller sorts this dict, where None against a
        # string is a TypeError. Skip those runs at the one place all three callers
        # read: there is no voice to fingerprint, and label_transcript prints the
        # same words as (unlabeled). Found 2026-12-06 by Carrious on a real session
        # (10 words of 18,864); reproduced and fixed here.
        if d >= min_dur and r["spk"]:
            by[r["spk"]].append((d, r["start"], r["end"]))
    return by


class Embedder:
    def __init__(self, device=""):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        model = Model.from_pretrained(MODEL_NAME).to(torch.device(self.device))
        self.inference = Inference(model, window="whole")
        print("device:", self.device)

    def embed(self, audio, a, b):
        s = max(0, int(a * SR))
        e = min(len(audio), int(b * SR))
        if e - s < int(0.3 * SR):
            return None
        clip = audio[s:e]
        if len(clip) > 20 * SR:
            clip = clip[: 20 * SR]
        wav = torch.from_numpy(clip[None, :]).float().to(torch.device(self.device))
        v = self.inference({"waveform": wav, "sample_rate": SR})
        v = np.asarray(v, dtype=np.float32).reshape(-1)
        n = float(np.linalg.norm(v))
        return v / n if n > 0 else None

    def centroid(self, audio, runs, top_n=12):
        vecs = []
        for dur, st, en in sorted(runs, reverse=True)[:top_n]:
            v = self.embed(audio, st, en)
            if v is not None:
                vecs.append(v)
        if len(vecs) < 2:
            return None, len(vecs)
        c = np.mean(vecs, axis=0)
        n = float(np.linalg.norm(c))
        return (c / n if n > 0 else None), len(vecs)


def cos(a, b):
    return float(np.dot(a, b))


def load_registry(path):
    p = Path(path)
    if not p.exists():
        return None
    try:
        reg = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return None
    if not isinstance(reg, dict):
        return None
    return reg


def entry_sources(entry):
    """Per-source dicts for a speaker entry (v1 and v2 aware)."""
    if not isinstance(entry, dict):
        return []
    srcs = entry.get("sources")
    if isinstance(srcs, list) and srcs:
        return srcs
    if "vec" in entry:
        return [{"source": "(v1)", "vec": entry.get("vec"),
                 "runs": entry.get("runs", 0), "minutes": entry.get("minutes", 0)}]
    return []


def combined_centroid(entry):
    """Normalized mean over all source centroids of a speaker entry."""
    vecs = []
    for s in entry_sources(entry):
        v = s.get("vec")
        if v:
            vecs.append(np.asarray(v, dtype=np.float32))
    if not vecs:
        return None
    c = np.mean(vecs, axis=0)
    n = float(np.linalg.norm(c))
    return c / n if n > 0 else None


def run_build(args):
    mapping = json.loads(Path(args.mapping).read_text(encoding="utf-8-sig"))
    words = load_words(args.json)
    by = speaker_runs(words)
    audio = whisperx.load_audio(args.wav)
    emb = Embedder(args.device)

    session = args.session or Path(args.json).parent.name
    reg = load_registry(args.out)
    if reg is None:
        reg = {"version": 2, "model": MODEL_NAME, "updated": "", "sources": [], "speakers": {}}
    if not isinstance(reg.get("speakers"), dict):
        reg["speakers"] = {}
    if not isinstance(reg.get("sources"), list):
        reg["sources"] = []
    reg["version"] = 2
    reg["model"] = MODEL_NAME
    reg["updated"] = datetime.now().isoformat(timespec="seconds")
    if session not in reg["sources"]:
        reg["sources"].append(session)

    lines = ["voice-registry build report (merge mode)", "model:   " + MODEL_NAME,
             "session: " + session, "json:    " + str(args.json), ""]

    for spk, runs in sorted(by.items()):
        name = mapping.get(spk)
        if not name or name.startswith("("):
            lines.append("%-12s skipped (no named mapping)" % spk)
            continue
        c, used = emb.centroid(audio, runs)
        total = sum(d for d, _, _ in runs)
        if c is None:
            lines.append("%-12s -> %-10s NOT BUILT (only %d long runs)" % (spk, name, used))
            continue
        vec = [round(float(x), 6) for x in c.tolist()]
        entry = reg["speakers"].get(name)
        if entry is None:
            entry = {"sources": []}
            reg["speakers"][name] = entry
        srcs = [s for s in entry_sources(entry) if s.get("source") != session]
        srcs.append({"source": session, "vec": vec, "runs": used,
                     "minutes": round(total / 60.0, 1)})
        entry["sources"] = srcs
        entry.pop("vec", None)
        entry.pop("runs", None)
        entry.pop("minutes", None)
        others = ", ".join(s.get("source", "?") for s in srcs if s.get("source") != session)
        lines.append("%-12s -> %-10s built  (%d runs, %.1f min)  [sources: %s%s]"
                     % (spk, name, used, total / 60.0, session, (", " + others) if others else ""))

    names = sorted(reg["speakers"].keys())
    vecs = {}
    for n in names:
        c = combined_centroid(reg["speakers"][n])
        if c is not None:
            vecs[n] = c

    lines.append("")
    lines.append("cross-speaker sims of COMBINED centroids (off-diagonal = wrong-match ceiling):")
    lines.append("           " + " ".join("%-8s" % n for n in names))
    for a in names:
        if a not in vecs:
            continue
        row = "%-10s " % a + " ".join("%-8.2f" % (cos(vecs[a], vecs[b]) if b in vecs else -1.0) for b in names)
        lines.append(row)

    lines.append("")
    lines.append("holdout check (this session's spare runs vs combined centroids):")
    for spk, runs in sorted(by.items()):
        name = mapping.get(spk)
        if not name or name.startswith("("):
            continue
        rs = sorted(runs, reverse=True)
        if len(rs) <= 12:
            lines.append("%-12s -> %-10s no spare runs" % (spk, name))
            continue
        c2, used2 = emb.centroid(audio, rs[12:24])
        if c2 is None:
            lines.append("%-12s -> %-10s spare runs too few" % (spk, name))
            continue
        sims = sorted(((cos(c2, vecs[n]), n) for n in vecs), reverse=True)
        top = ", ".join("%s %.2f" % (n, s) for s, n in sims)
        verdict = "OK" if (sims[0][1] == name and (sims[0][0] - sims[1][0]) >= 0.05) else "CHECK"
        lines.append("%-12s -> %-10s | %-5s | %s" % (spk, name, verdict, top))

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(reg, indent=2), encoding="utf-8")
    report = "\n".join(lines) + "\n"
    if args.report:
        Path(args.report).write_text(report, encoding="utf-8")
    print(report)
    print("registry written:", args.out, "| sources:", ", ".join(reg["sources"]))


def run_match(args):
    registry = json.loads(Path(args.registry).read_text(encoding="utf-8-sig"))
    reg_names = []
    reg_vecs = {}
    for n, entry in registry["speakers"].items():
        c = combined_centroid(entry)
        if c is not None:
            reg_names.append(n)
            reg_vecs[n] = c
    reg_names = sorted(reg_names)

    words = load_words(args.json)
    by = speaker_runs(words)
    audio = whisperx.load_audio(args.wav)
    emb = Embedder(args.device)

    new = {}
    meta = {}
    for spk, runs in sorted(by.items()):
        c, used = emb.centroid(audio, runs)
        meta[spk] = {"built": c is not None, "runs": used}
        if c is not None:
            new[spk] = c

    cand = {}
    for spk, c in new.items():
        cand[spk] = sorted(((cos(c, reg_vecs[n]), n) for n in reg_names), reverse=True)

    pairs = []
    for spk, sims in cand.items():
        if not sims:
            continue
        best_s, best_n = sims[0]
        second_s = sims[1][0] if len(sims) > 1 else -1.0
        pairs.append((best_s, spk, best_n, second_s))
    pairs.sort(reverse=True)

    assigned = {}
    used_names = set()
    for best_s, spk, best_n, second_s in pairs:
        if spk in assigned or best_n in used_names:
            continue
        if best_s >= args.min_sim and (best_s - second_s) >= args.min_gap:
            assigned[spk] = best_n
            used_names.add(best_n)

    # SECOND CLUSTER (2026-10-08). The primary auction is one-name-one-voice. A person on a second
    # device/mic then has nowhere to go: their best match is a name already claimed by a stronger
    # cluster, so they stay SPEAKER_xx forever (a session's SPEAKER_02 -> DM at 0.65, blocked by
    # SPEAKER_01's DM at 0.94). So a claimed name may hold ONE more cluster when the match clears
    # --cluster2-floor AND its advantage over the best OTHER name is real. This is a PROPOSAL, not
    # a blind guess: it is written down and flagged for the ear, never silently applied.
    second = {}
    if not args.no_cluster2:
        for best_s, spk, best_n, _ in pairs:
            if spk in assigned or best_n not in used_names:
                continue
            if best_s < args.cluster2_floor:
                continue
            others = [s for s, n in cand[spk] if n != best_n]
            best_other = max(others) if others else -1.0
            if (best_s - best_other) < args.min_gap:
                continue
            second[spk] = (best_n, best_s)

    lines = ["voice-registry match report", "registry: " + str(args.registry),
             "sources:  " + ", ".join(registry.get("sources", [])) +
             "  (updated " + registry.get("updated", registry.get("created", "?")) + ")",
             "", "accept rule: best sim >= %.2f AND advantage >= %.2f" % (args.min_sim, args.min_gap),
             ("second cluster: best match claimed + sim >= %.2f AND advantage over the best OTHER name >= %.2f"
              % (args.cluster2_floor, args.min_gap)) if not args.no_cluster2 else "second cluster: OFF",
             ""]
    for spk in sorted(meta.keys()):
        if not meta[spk]["built"]:
            lines.append("%-12s no centroid (long runs=%d) -> unmapped" % (spk, meta[spk]["runs"]))
            continue
        sims = cand.get(spk, [])
        top = ", ".join("%s %.2f" % (n, s) for s, n in sims[:4])
        if spk in assigned:
            lines.append("%-12s -> %-10s | %s" % (spk, assigned[spk], top))
        elif spk in second:
            _n, _s = second[spk]
            lines.append("%-12s -> %-10s (cluster 2, sim %.2f) | %s" % (spk, _n, _s, top))
        else:
            # REPORT EVERY GATE THAT FAILED, not the one we assumed (2026-10-08).
            # SPEAKER_02 in a session was told "margin under 0.08" while its printed margin was 0.46:
            # the real gate was the ONE-NAME-ONE-VOICE rule (its best match, DM, had already been
            # claimed by a stronger cluster). A report that names the wrong cause is a report that
            # sends a reviewer looking in the wrong place.
            reasons = []
            if not sims:
                reasons.append("no candidates")
            else:
                if sims[0][0] < args.min_sim:
                    reasons.append("below floor (%.2f < %.2f)" % (sims[0][0], args.min_sim))
                if sims[0][1] in used_names:
                    reasons.append("best match %s already claimed by a stronger voice" % sims[0][1])
                if len(sims) > 1 and (sims[0][0] - sims[1][0]) < args.min_gap:
                    reasons.append("margin under %.2f" % args.min_gap)
            note = "; ".join(reasons) if reasons else "unassigned"
            lines.append("%-12s unmapped (%s) | %s" % (spk, note, top))
    combined = dict(assigned)
    for s, (n, _v) in second.items():
        combined[s] = n
    unmapped = [s for s in new if s not in combined]
    lines.append("")
    lines.append("mapped: %d / %d speakers with centroids" % (len(combined), len(new)))
    if second:
        lines.append("second clusters (CHECK BY EAR): " +
                     ", ".join("%s -> %s %.2f" % (s, n, v) for s, (n, v) in sorted(second.items())))
    if unmapped:
        lines.append("left as SPEAKER_xx (manual pass): " + ", ".join(sorted(unmapped)))

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(combined, indent=2), encoding="utf-8")
    if second:
        side = Path(args.out).with_name("mapping.cluster2.json")
        side.write_text(json.dumps({s: {"name": n, "sim": round(v, 3)}
                                    for s, (n, v) in sorted(second.items())}, indent=2), encoding="utf-8")
    report = "\n".join(lines) + "\n"
    if args.report:
        Path(args.report).write_text(report, encoding="utf-8")
    print(report)
    print("mapping written:", args.out)
    if second:
        print("second-cluster sidecar written:", side)


ap = argparse.ArgumentParser()
ap.add_argument("--build", action="store_true")
ap.add_argument("--match", action="store_true")
ap.add_argument("--json", required=True)
ap.add_argument("--wav", required=True)
ap.add_argument("--mapping")
ap.add_argument("--registry")
ap.add_argument("--session", default="", help="session label for build mode (default: json parent folder name)")
ap.add_argument("--out", required=True)
ap.add_argument("--report")
ap.add_argument("--min-sim", type=float, default=0.55)
ap.add_argument("--min-gap", type=float, default=0.08)
ap.add_argument("--cluster2-floor", type=float, default=0.60,
                help="a claimed name may hold a second cluster when the match clears this sim")
ap.add_argument("--no-cluster2", action="store_true",
                help="disable second-cluster proposals (strict one-name-one-voice)")
ap.add_argument("--device", default="", help="cuda or cpu (default: auto)")
args = ap.parse_args()

if args.build:
    if not args.mapping:
        print("voice_registry: --build needs --mapping", file=sys.stderr)
        sys.exit(2)
    run_build(args)
elif args.match:
    if not args.registry:
        print("voice_registry: --match needs --registry", file=sys.stderr)
        sys.exit(2)
    run_match(args)
else:
    print("voice_registry: choose --build or --match", file=sys.stderr)
    sys.exit(2)
