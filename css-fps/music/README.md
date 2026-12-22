# The show's music

`miami-nights.opus`: **"Miami Nights - Extended Theme"** by Kevin MacLeod (incompetech.com), licensed under
[Creative Commons: By Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). Source:
https://incompetech.com/music/royalty-free/mp3-royaltyfree/Miami%20Nights%20-%20Extended%20Theme.mp3 (ISRC USUAN1700078,
3:21, 105 BPM; incompetech's `pieces.json` lists its instruments: percussion, synths, tenor sax, trumpet, drums,
strings). Re-encoded from the 256 kbps MP3 to Opus at 128 kbps (3.5 MB, ffmpeg `-c:a libopus -b:a 128k`), its tags
replaced by the title, artist and license. CC BY asks for the credit: the show page shows it bottom left until the HUD
comes in (`timeline.json` `song.credit`).

## How the show plays it (no script)

`src/show.py` (SONG): `<object class="song" data="music/miami-nights.<hash>.opus#t=0.1" type="audio/ogg">`, a sibling
after the button's checkbox `#go`, `display: none` until `#go:checked`.

- An `<object>` that isn't rendered doesn't load at all (HTML's object steps: "not being rendered" means fallback), so
  the page loads nothing of the song before the click, and the click's style change makes it load.
- Chrome draws an audio file in a frame as a media document, a `<video controls autoplay>` of its own. It's
  same-origin with the page, and the click is the page's user activation, so Chrome's autoplay rule lets it play
  with sound (checked with `--autoplay-policy=document-user-activation-required`, desktop Chrome's default).
- The media fragment `#t=` skips `song.lead_in` (0.1 s) of the song: the browser takes about that long from the click
  to the first sound. `tools/show.js` checks that the song starts from the right point of the file, within
  400 ms or 20 frames of the click, and then stays with the animations' clock at four points (steady within 150 ms).
  Offset from that clock: within ±30 ms on an idle machine (headless, 2026-12-16); late by 10-95 ms at load average 10, 210 ms once.
  The media document shares the page's process, so its start waits behind the engine's style passes on the main
  thread; the offset then holds (no drift: the animations and the song both run on real time). `start_at` (a preview from partway in) moves the fragment by the same amount.
- The file is copied beside the page, named by its content (`music/miami-nights.245e625640.opus`): `make dist` and
  `deploy/assemble.sh` write `_headers` caching `/music/*` for good, and the page has a `<link rel="prefetch">` to
  it, so the click finds it cached instead of paying a download or a revalidation round trip before the music starts.
- The song plays on through the game (3:21, once). Nothing stops it but leaving the page.
- Firefox (162) loads an unrendered `<object>` anyway ([bugzilla 2030271](https://bugzilla.mozilla.org/show_bug.cgi?id=2030271),
  a fix in review): the song's media document is there from page load, paused (no activation yet, so no autoplay), and
  the click's rendering plays it, 60-110 ms behind the animations in headless Firefox. Same sound, same timing; only
  the fetch comes at load (as the prefetch already does).

Tried first: an `<object>` on a wrapper page with `<audio autoplay>` (the same, ~0.1 s); the old sound effects'
form submitted into a sandboxed iframe (`docs/SOUND.md`) would need the label to do two things at once (check `#go`
and submit), which a label can't.

## The cues

Found with `experiments/song/cues.py` (README there): demucs splits the song into stems, then each stem's entries
and jumps, noise swells, pitched percussive voices by band, and the beat grid. Named by looking at the stems'
spectrograms against the instrument list. In `timeline.json` `song.cues`:

| cue | s | what | evidence |
|---|---|---|---|
| swoosh | 1.45 | a noise swell becomes audible | drums stem: 30 dB under its peak at 1.56, 40 dB at 1.44 |
| swoosh_peak | 2.33 | its peak; it rings out to ~5 s | drums stem's level peaks at 2.33-2.35; the pads and the first woodblock start on it |
| sax | 10.85 | the tenor sax comes in | "other" jumps +6 dB at 10.98: a breath from 10.77, a scooped first note at 10.99, then a held F#3 (the tenor's range; the synths sit above) |
| woodblock2 | 20.03 | the second woodblock | a ~1.0 kHz pitched voice under the first one's ~1.6 kHz (which starts at 2.31, beat 4): first hit 20.03 (beat 35), then 20.32, 20.89, 22.32, 27.17 |
| brass | 29.08 | the trumpets go hard | "other" turns to dense harmonics up to 5 kHz at 29.08; bass and kick come in on the downbeat at 29.73 (beat 52) |

The song moves in 4-bar sections (9.15 s): 2.3, 11.0, 20.1, 29.2, 38.4 (the strings come in: the "vocals" stem's held
C5/C6). Beat k is at 0.032 + 0.5716 k s (cues.py's fit through the drums; 105.0 BPM).

How the show uses them (`timeline.json` `times`): the room grows over the swoosh, fastest on its peak (grow from
swoosh-0.1 to swoosh_peak+0.92 with `cubic-bezier(.75,0,.3,1)`, whose steepest point is 52% in); the walls rise from
the sax; the ceiling lands just before the second woodblock, on which the camera reaches the eye and the first
platform starts (the others two beats apart, on the off-beats as that woodblock's hits); the wipe (the textures)
starts on the brass; the logo on beat 62.
