# The mirror that learned to speak

A 90-second interactive animated film. Open `index.html` in any modern browser; it is one self-contained file with no network requests.

- **Made for:** iPad Safari in landscape. It also fits desktop and phone screens.
- **Viewer's part:** wake the cursor, type one word, talk to ELIZA, rub the ice, place a Go stone, touch a word. After three seconds of waiting, the film does each of these itself.
- **Controls:** play/pause, scrubber, mute and replay. Keys: space, left/right arrows, `M`, `R`.
- **Paused:** touch any particle to open it into the word it has been all along.
- **Privacy:** what the viewer types stays in the page and is gone on reload.

Every scene is a function of film time (`t`), so the scrubber can land anywhere. Timings live in four tables in the script: `KF` (shapes), `CK` (cursor), `SAY` (narration) and `MIX` (sound).

Fonts are embedded subsets of Ysabeau, Courier Prime, Noto Serif Devanagari and Noto Serif SC, all under the SIL Open Font License 1.1.
