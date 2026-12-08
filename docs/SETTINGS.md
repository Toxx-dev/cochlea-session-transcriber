# Settings

Every number the tool will let you move, what it does, and when to move it. The defaults are what
the chain was tuned to on real recordings — a long session in a bad room, and a voice that needed
repair — so they are a starting point, not a law.

Nothing here needs a config file. Every setting is a flag, and the flag says what it does when you
run the command with no arguments.

---

## `clean-audio` — which chain

**`-Profile speech`** (default) — highpass → denoise → gate → compressor → limiter → loudness.

For a voice recorded on a phone, a headset, or in a room that is not a studio. The gate closes the
room between turns; the compressor evens the delivery; the noise reduction is ffmpeg's own floor
estimate, gentle by design.

**`-Profile natural`** — EQ → compressor → de-esser → limiter → loudness.

For a voice or an instrument that is already clean but sits wrong: a little low-end weight, a soft
compressor, a gentle de-esser, the top rolled off where hiss lives. This is the one to use on a
mix, and the one `-Deess`, `-Thump` and `-Linear` belong to.

---

## `clean-audio` — the numbers

| setting | PowerShell | shell | default | what it does | when to change it |
|---|---|---|---|---|---|
| target | `-Target` | `--target` | `-14` | the integrated loudness the output is driven to, in LUFS | `-16` for speech on headphones; `-23` for broadcast; `-9` for a club master |
| ceiling | `-Ceiling` | `--ceiling` | `-1.5` | true peak in dBTP — the ceiling nothing is allowed above | `-2` if the file will be encoded again (AAC, Opus, YouTube) |
| lra | `-Lra` | `--lra` | `11` | loudness range in LU: how much the level may move | `7` for a lecture; `15` for music with quiet passages |
| highpass | `-Highpass` | `--highpass` | `75` | cuts everything below this frequency, in Hz | `60` for a deep voice; `90` for traffic or a fan |
| deess | `-Deess` | `--deess` | `0` | de-esser strength, 0–1 (*natural* only) | `0.3` when "s" and "sh" bite |
| thump | `-Thump` | `--thump` | — | `"s,e;s,e"` windows where a low-end bump gets two narrow notches (*natural* only) | after a stitch or a repair left a bump — name the seconds |
| linear | `-Linear` | `--linear` | off | static gain to the target instead of compression (*natural* only) | a quiet but even source you do not want squashed |
| mode | `-Mode` | `--mode` | `analyze` | `analyze` measures · `sample` renders the first 90 s · `full` renders everything | always `analyze` first |

**`-Mode sample` is the one to use most.** Ninety seconds through the chain tells you whether the
gate is clipping word-onsets, whether the compressor is breathing, and whether the denoiser is
eating the room tone you wanted. Fixing two hours and then deciding is the slow way round.

---

## What each stage actually does

- **highpass** — removes rumble, handling noise and fan low end that no voice needs.
- **afftdn** (speech only) — subtracts a measured noise floor. Gentle: it is not a studio gate.
- **agate** (speech only) — closes the gaps between turns so breaths and room do not swell.
- **acompressor** — narrows the distance between the loudest and quietest syllables.
- **deesser** (natural only) — turns down the band where sibilance lives, so "s" does not cut.
- **treble/lowpass** (natural only) — trims hiss above the speech band without dulling the middle.
- **loudnorm** — drives the whole file to the target with a ceiling and a range. Two-pass by default.
- **alimiter** — the last guard, *after* loudnorm, so nothing overshoots the ceiling. It runs with
  `level=0` on purpose: the limiter's own auto-makeup would undo the work loudnorm just did.

---

## `spectrogram` — the knobs

| setting | PowerShell | shell | default | what it does |
|---|---|---|---|---|
| out | `-Out` | `--out` | `<input>.spectrogram.png` beside the file | where the picture lands |
| scale | `-Scale` | `--scale` | `log` | `log` shows octaves evenly — what you want for a mix. `lin` is honest about energy but hides the low end |
| width / height | `-Width` / `-Height` | `--width` / `--height` | 1400 × 600 | bigger is easier to read and slower to render |
| numbers only | `-NoPicture` | `--numbers-only` | off | skip the render, print loudness / range / true peak |

---

## What the defaults are not

They are **not a master**. If the result sounds worse than the input, the chain overcorrected:
drop `-Deess`, raise `-Highpass`'s frequency, or switch to `-Linear` and move the level alone.
Measure before and after with `spectrogram.ps1` — the numbers will tell you which stage did it,
and the picture will show you where.
