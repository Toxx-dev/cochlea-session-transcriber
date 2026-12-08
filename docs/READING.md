# Reading the picture

The spectrogram is the eye pass: it turns "it sounds thin" into something you can point at. Read
the picture for **shape**, the three numbers for **level**, and change one thing at a time.

## What you are looking at

- **Left edge, up** — frequency, from DC at the bottom to half the sample rate at the top
  (16 kHz audio tops out at 8 kHz).
- **Across** — time, in seconds.
- **Colour** — how loud that frequency is at that moment. The legend on the right is dBFS: bright
  is loud, dark is quiet, black is nothing.

A steady tone draws one horizontal line. Speech draws a moving cloud with a strong pulse rate.
Drums draw vertical stripes; a bass note draws a thick bar near the bottom; a cymbal draws a
bright smear at the top. Once you can see those four shapes, the picture stops being abstract.

## The five shapes worth naming

| what you see | what it usually means | what to change |
|---|---|---|
| a bright band near the bottom that never stops | rumble, a fan, handling noise | raise the highpass frequency |
| the top third nearly black | dull — no air above ~8 kHz | check the source; a lowpass may have taken it |
| vertical stripes running through everything | clicks, clipping, a bad stitch | find the seconds and repair the cut, not the flags |
| one flat brightness from bottom to top, all through | over-compressed — no dynamics left | lower the compression; a loudness range under ~4 LU is the tell |
| sudden dark gaps in a continuous voice | a gate that is clipping word onsets | slow the gate, or lower its threshold |

## The three numbers

- **Loudness (LUFS)** — the level the whole file sits at. Streaming platforms normalise to **-14**;
  broadcast to **-23**; a CD master is around -9 to -12. *Your* number matters less than it being
  deliberate: two tracks at -14 and -9 sound the same on a streaming service after normalisation,
  and the -9 one has given up its headroom for nothing.
- **Range (LU)** — how much the level moves across the file. **Under 4 LU** is squeezed: the quiet
  parts are gone. **8–12 LU** is a natural mix. **Over 15 LU** is a film score or a lecture with
  real dynamics.
- **True peak (dBTP)** — the real maximum, measured after reconstruction, not just the sample peak.
  Leave **-1.5** for streaming, **-2** for anything that will be encoded twice.

## The loop

1. `spectrogram.ps1 -In mix.wav` — look before you touch anything.
2. Change **one** thing. One setting, or one fader, not both.
3. Render the audio, then render the picture again.
4. Compare the two pictures and the two sets of numbers. If the change did not move either, it was
   not the problem.

## Grading a mix (the short rubric)

The same three questions every time, and the picture answers all three:

1. **Is there anything in the bottom that is not music?** Look below 60 Hz before you believe the
   bass is weak — it is usually rumble eating the headroom.
2. **Is the top alive?** A dead top third reads as "muffled" long before anyone says the word.
3. **Does it breathe?** If the picture is one brightness from start to finish, the range number
   will be under 4 LU and the mix will feel flat no matter how good the arrangement is.

Fix in that order. Loudness last: it is the only one that changes the others' numbers, and doing it
first hides everything else.
