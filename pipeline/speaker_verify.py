"""
speaker_verify.py — sentence-level voice-verification pass (v3).

Pipeline stage:  transcript.json + audio.wav  ->  transcript.v3.json (+ audit)

- Builds a voice fingerprint (centroid) for each speaker from that speaker's
  longest transcribed runs (labels taken from the transcript's own word timeline).
- Pass 1: re-embeds each sentence (>= 0.8s) and flips it only when another
  speaker's centroid is clearly closer (advantage >= --gap, target >= --floor).
- Pass 2: very short fragments (0.3–0.8s, e.g. one-word lines) flip only when
  BOTH neighbors (after pass 1) belong to the candidate speaker and similarity
  is decisive (advantage >= 0.10). This fixes fragments the diarizer swallowed.
- Writes an audit file listing every flip next to the output.

Usage:
  python speaker_verify.py --json transcript.json --wav audio.wav --out transcript.v3.json
"""
import json
import argparse
import sys
from pathlib import Path
from collections import defaultdict

sys.path.insert(0, str(Path(__file__).resolve().parent))
from segmentation import group_turns, majority_speaker  # noqa: E402

import numpy as np
import torch
import whisperx
from pyannote.audio import Model, Inference

ap = argparse.ArgumentParser()
ap.add_argument("--json", required=True)
ap.add_argument("--wav", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--gap", type=float, default=0.07, help="required similarity advantage (pass 1)")
ap.add_argument("--floor", type=float, default=0.30, help="minimum similarity for the target speaker")
ap.add_argument("--turn-gap", type=float, default=0.75, help="silence (s) that ends a turn even without punctuation")
ap.add_argument("--turn-max", type=float, default=12.0, help="longest span (s) before the duration guard splits it")
ap.add_argument("--turn-min", type=float, default=0.6, help="shortest span (s) a speaker change may split")
ap.add_argument("--device", default="", help="cuda or cpu (default: auto)")
args = ap.parse_args()

data = json.loads(Path(args.json).read_text(encoding="utf-8-sig"))
words = []
for seg in data.get("segments", []):
    seg_spk = seg.get("speaker")
    for w in (seg.get("words") or []):
        words.append([
            w.get("word", ""),
            float(w.get("start") or 0.0),
            float(w.get("end") or 0.0),
            w.get("speaker") or seg_spk,
        ])
if not words:
    print("speaker_verify: no words in transcript", file=sys.stderr)
    sys.exit(2)

audio = whisperx.load_audio(args.wav)
sr = 16000

device = args.device or ("cuda" if torch.cuda.is_available() else "cpu")
print("device:", device)
model = Model.from_pretrained("pyannote/wespeaker-voxceleb-resnet34-LM").to(torch.device(device))
inference = Inference(model, window="whole")


def embed(a, b):
    s = max(0, int(a * sr))
    e = min(len(audio), int(b * sr))
    if e - s < int(0.3 * sr):
        return None
    clip = audio[s:e]
    if len(clip) > 20 * sr:
        clip = clip[: 20 * sr]
    wav = torch.from_numpy(clip[None, :]).float().to(torch.device(device))
    v = inference({"waveform": wav, "sample_rate": sr})
    v = np.asarray(v, dtype=np.float32).reshape(-1)
    n = float(np.linalg.norm(v))
    return v / n if n > 0 else None


# --- turns with word index ranges (run-based segmentation, 2026-10-15) ---
# This used to split on terminal punctuation only, so a 37-second unpunctuated
# stretch became one "sentence" - past pass 1's 25s ceiling, so it was never even
# verified. These are now the same spans the reading copy prints.
sentences = []
for a, b, t0, t1 in group_turns(words, gap=args.turn_gap, max_dur=args.turn_max, min_turn=args.turn_min):
    win, _share = majority_speaker(words, a, b)
    sentences.append((t0, t1, win, a, b))

# --- centroids from longest runs per speaker ---
runs = []
cur = None
for tok, st, en, spk in words:
    if cur and cur[3] == spk:
        cur[2] = en
    else:
        if cur:
            runs.append((cur[2] - cur[1], cur[1], cur[2], cur[3]))
        cur = [tok, st, en, spk]
if cur:
    runs.append((cur[2] - cur[1], cur[1], cur[2], cur[3]))

by_spk = defaultdict(list)
for dur, st, en, spk in runs:
    if dur >= 2.0:
        by_spk[spk].append((dur, st, en))

centroids = {}
for spk, rs in by_spk.items():
    rs.sort(reverse=True)
    vecs = []
    for dur, st, en in rs[:12]:
        v = embed(st, en)
        if v is not None:
            vecs.append(v)
    if len(vecs) >= 2:
        c = np.mean(vecs, axis=0)
        n = float(np.linalg.norm(c))
        if n > 0:
            centroids[spk] = c / n
print("centroid runs used:", {k: len(v) for k, v in by_spk.items()})
print("centroids built for:", sorted(centroids.keys()))

# --- verification (two passes) ---
cur_spk = [s[2] for s in sentences]
overrides = []


def try_flip(k, extra_gap):
    global overrides
    st, en, spk, a, b = sentences[k]
    if cur_spk[k] not in centroids:
        return
    v = embed(st, en)
    if v is None:
        return
    sims = {s: float(np.dot(v, c)) for s, c in centroids.items()}
    cur_sim = sims.get(cur_spk[k], -1.0)
    others = [(s, x) for s, x in sims.items() if s != cur_spk[k]]
    if not others:
        return
    best_s, best_x = max(others, key=lambda kv: kv[1])
    gap_need = max(args.gap, extra_gap)
    if best_x - cur_sim >= gap_need and best_x >= args.floor:
        overrides.append((st, en, cur_spk[k], best_s, cur_sim, best_x))
        for i in range(a, b):
            words[i][3] = best_s
        cur_spk[k] = best_s


# pass 1: normal sentences
for k, (st, en, spk, a, b) in enumerate(sentences):
    if 0.8 <= (en - st) <= 25:
        try_flip(k, 0.0)

# pass 2: short fragments — only with both-neighbor consensus
for k, (st, en, spk, a, b) in enumerate(sentences):
    if 0.3 <= (en - st) < 0.8:
        prev = cur_spk[k - 1] if k > 0 else None
        nxt = cur_spk[k + 1] if k + 1 < len(sentences) else None
        if prev is None or nxt is None or prev != nxt or prev == cur_spk[k]:
            continue
        st_, en_, spk_, a_, b_ = sentences[k]
        if cur_spk[k] not in centroids:
            continue
        v = embed(st_, en_)
        if v is None:
            continue
        sims = {s: float(np.dot(v, c)) for s, c in centroids.items()}
        cur_sim = sims.get(cur_spk[k], -1.0)
        cand = sims.get(prev, -1.0)
        if cand - cur_sim >= 0.10 and cand >= args.floor:
            overrides.append((st_, en_, cur_spk[k], prev, cur_sim, cand))
            for i in range(a_, b_):
                words[i][3] = prev
            cur_spk[k] = prev

print(f"overrides: {len(overrides)}")
for st, en, a, b, sa, sb in overrides:
    print(f"  {st:7.1f}-{en:7.1f}  {a} -> {b}   (sim {sa:.2f} -> {sb:.2f})")

# --- write v3 json + audit ---
i = 0
for seg in data.get("segments", []):
    for w in (seg.get("words") or []):
        w["speaker"] = words[i][3]
        i += 1
Path(args.out).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
audit = Path(args.out).with_suffix(".overrides.txt")
audit.write_text(
    "\n".join(f"{st:7.1f}-{en:7.1f}  {a} -> {b}   (sim {sa:.2f} -> {sb:.2f})"
              for st, en, a, b, sa, sb in overrides) + "\n",
    encoding="utf-8",
)
print("wrote", args.out)
print("audit ", audit)
