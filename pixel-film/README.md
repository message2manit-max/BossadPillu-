# The Two Manits

A 90-second pixel film, drawn square by square in plain JavaScript on a 192 x 108 canvas.

One night before a physics exam, the same student opens Claude and the night splits in two.
One Manit asks for the answers. The other asks to understand. Same AI, same night, two very
different exam days. The ending is the point: dependence on AI depends on how you use it.

## Watch it

Open `index.html` in any modern browser. It plays by itself and loops. No build step, no libraries.

- **Sound** is off until you press the Sound button (browsers require a tap first).
- **Big screen** fills the window. On a phone held upright it turns the picture sideways.
- **Squares** toggles the grid that outlines every pixel.
- Keys: Space play/pause, M sound, R restart, G squares, F big screen, arrow keys skip 5 seconds.

## How it is made

Everything is in the one file: a tiny software renderer (pixels, lines, dithered gradients,
glow), two hand-coded bitmap fonts, the sets and characters, a scene timeline that is a pure
function of time (so seeking works), and a chiptune soundtrack generated with the Web Audio API.
