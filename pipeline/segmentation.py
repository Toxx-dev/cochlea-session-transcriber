"""
segmentation.py - run-based turn segmentation for the transcriber chain (v1).

The class it closes (the "rapid-turn-cascade" specimen): three or more speakers
collapsing into one line. The old rule split a "sentence" on TERMINAL PUNCTUATION
only - so a 37-second stretch with no full stop became ONE sentence, took a single
majority vote, and merged. Every speaker in it lost their name to whoever held the
most word-duration.

The fix is a labeling-layer change, no new models. A span now ends on any of:

  - terminal punctuation                      (as before)
  - a speaker change, once the span is >= min_turn long
    (so a one-word backchannel does not fragment a real turn)
  - a silence gap longer than `gap`           (a new utterance after a pause)
  - the span reaching `max_dur`               (a duration guard: nothing can grow
                                               into a 37-second sentence again)

The vote stays word-duration majority - but now over a span small enough for the
vote to mean something.

Both label_transcript.py and speaker_verify.py import this, so the sentences the
verifier flips are the sentences the reading copy prints.

Usage:
  from segmentation import ends_sentence, group_turns
  python segmentation.py --selftest
"""
import argparse
import sys


def ends_sentence(tok):
    t = (tok or "").rstrip().rstrip('"\u201d\u2019\'')
    return bool(t) and t[-1] in ".!?\u2026"


def group_turns(words, gap=0.75, max_dur=12.0, min_turn=0.6):
    """words: [(token, start, end, speaker), ...]

    Yields (i0, i1, start, end) - half-open token ranges. Never yields an empty span.
    A span is closed when adding the next token would (a) follow a silence gap
    longer than `gap`, (b) change speaker inside a span already >= min_turn,
    (c) push the span past max_dur, or (d) the token itself ends a sentence.
    """
    n = len(words)
    i0 = 0
    start = None
    cur_spk = None
    prev_end = None

    i = 0
    while i < n:
        tok, st, en, spk = words[i]
        if start is None:                      # opening a span
            i0, start, cur_spk = i, st, spk
        else:
            long_enough = (prev_end - start) >= min_turn
            if long_enough and ((st - prev_end) > gap or spk != cur_spk or (en - start) > max_dur):
                yield (i0, i, start, prev_end)
                i0, start, cur_spk = i, st, spk
        prev_end = en
        if ends_sentence(tok):
            yield (i0, i + 1, start, en)
            start = None
            cur_spk = None
        i += 1

    if start is not None:
        yield (i0, n, start, prev_end)


def majority_speaker(words, i0, i1):
    """Word-duration majority inside a span. Returns (speaker, share)."""
    durs = {}
    total = 0.0
    for j in range(i0, i1):
        _, st, en, spk = words[j]
        d = max(0.0, en - st)
        durs[spk] = durs.get(spk, 0.0) + d
        total += d
    if not durs:
        return None, 0.0
    spk = max(durs.items(), key=lambda kv: kv[1])[0]
    return spk, (durs[spk] / total if total > 0 else 0.0)


def do_selftest():
    """The 37-second cascade, built by hand - three speakers, no full stops."""
    words = []
    t = 100.0
    # speaker A, 12s, no punctuation
    for k in range(12):
        words.append(("word%d" % k, t, t + 0.9, "A"))
        t += 1.0
    # speaker B after a 1.4s pause, 10s
    t += 1.4
    for k in range(10):
        words.append(("b%d" % k, t, t + 0.9, "B"))
        t += 1.0
    # speaker C immediately, 10s
    for k in range(10):
        words.append(("c%d" % k, t, t + 0.9, "C"))
        t += 1.0
    # then one punctuated sentence
    words.append(("Done.", t, t + 0.5, "C"))

    old_one_sentence = [words[0][1], words[-2][2]]          # punctuation-only rule
    spans = list(group_turns(words))
    spk_share = [majority_speaker(words, a, b) for a, b, _, _ in spans]

    longest = max(e - s for _, _, s, e in spans)
    print("selftest - tokens: %d" % len(words))
    print("  under the old rule: 1 sentence spanning %.1fs" % (old_one_sentence[1] - old_one_sentence[0]))
    for (a, b, s, e), (spk, share) in zip(spans, spk_share):
        print("    [%3d:%3d] %7.1f-%7.1f  %4.1fs  %s (%d%%)" % (a, b, s, e, e - s, spk, round(share * 100)))

    speakers = {spk for spk, _ in spk_share}
    ok = (longest <= 12.5                       # the duration guard held
          and speakers == {"A", "B", "C"}       # no speaker was swallowed by a vote
          and len(spans) >= 3)
    print("selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(do_selftest())
    ap.print_help()
