# resize-look: input through a resize corner (no script)

A box with `resize: both` whose resize corner is huge (the corner is as big as the box's `::-webkit-scrollbar`
thickness: `PaintLayerScrollableArea::CornerRect`). A drag in the corner makes Blink write the box's inline
`width`/`height` (`PaintLayerScrollableArea::Resize`): the size at the press plus the pointer's travel, through a
transform taken at the press (it includes the box's CSS transform). CSS reads the size through container query units.

## Mouse (`probe.html`, `probe.js`)

- Any button's press in the corner starts it (no button check; the right button opens the context menu instead).
  `:active` holds for the press; a press without moving still clicks.
- The pointer is captured: the size follows it outside the window. Anchored bottom-right, the corner stays put and
  drags add up.
- Over the corner the cursor is Blink's resize cursor whatever `cursor` says (`EventHandler::SelectCursor`).
- Harness: Playwright's headless `--hide-scrollbars` removes scrollbars before custom ones apply; the corner is then a
  fixed 15 px. Launch with `ignoreDefaultArgs: ['--hide-scrollbars']`.

## Touch (`touch*.html/js` on CDP, `fingers.py` + `android.sh` on the Android emulator)

Blink handles a touch resize in `PointerEventManager::HandleResizerDrag`, before any other touch handling:

- A pointerdown in a corner starts a **session**, or re-bases a running one: one per page, owner = that box, base =
  that point. A pointerdown elsewhere is dispatched as usual.
- While it runs, **every finger's** move writes `size at the press + (finger − base)` into the owner, and is swallowed
  (no DOM pointermove; a range input under that finger starves).
- **Any lift ends it**, and the remaining fingers go back to normal handling (a range whose finger landed on it
  resumes). A finger that landed on the corner has no normal handling to go back to.
- No `:active`, no pointer events for a finger that landed on the corner.

What makes two thumbs readable from one stream (`twin.html`):

- **Constant base.** Clamp the box's used size (`min-width = max-width`): every press then starts from the same base,
  and a child with `width/height: inherit` reads the raw inline value (min/max don't change the computed value). A
  sample is `S0 + (finger − last corner press)`.
- **Zero offsets.** Blink writes an axis only if it differs from the used size, so a zero offset leaves a stale value.
  Flip the clamp by `DQ` (4000 px) on a short animation; the offset is the sample mod `DQ`.
- **Two thumbs.** The right thumb presses the right-half corner; the left thumb lands on a range. During a session
  the left thumb's samples are its position relative to the right thumb's landing, far left of the right thumb's: a
  threshold tells them apart, and each class is held by a transition (`1e9s` delay while the other writes). Two writes
  in one task both latch: each write runs a synchronous style and layout pass (`Resize` calls
  `UpdateStyleAndLayout`).
- A classifier against the tracks' own previous values doesn't work in plain CSS: a property with no running
  transition reads its new target through `var()`. Use registers (last frame's values) for an adaptive threshold.

Android (Chromium 158, kernel touches through Android's input path):

- **A touch handler must be under the first finger.** With none, Android's compositor acks "no consumer" and the
  sequence never reaches the main thread: no session. A transparent full-screen range under everything (`#floor`)
  fixes it (a range registers a passive touch handler). The reader child is `position: fixed` so the grip has no
  scrollable overflow and isn't a separate layer over that region.
- Seen working: one thumb alone (40,0 then 40,40, exact); the left thumb landing on the range during a session
  (−215,155, its position relative to the right thumb's landing; the range starved); both moving in the same frames
  (both tracks updated); the range resuming after the right thumb lifted; the left thumb's lift ending the session.
- Not settled: on later runs, moves after the first batch sometimes never reached Blink, and once the range's pointer
  was cancelled. The emulator (TCG, host load ~15) loses and delays input (`shared/android/README.md`); a phone has to
  tell.
- Not settled: Blink holds lone non-cancelable touchmoves to one per 200 ms unless the last scroll update went
  unconsumed (`MainThreadEventQueue::ShouldThrottleAsyncTouchMoves`); a session sets touch-action none, so no scroll
  updates. Desktop CDP (blocking events, and the SyntheticPointerActions path) showed no throttling: 60 writes for 60
  moves. The emulator's ~5 fps can't tell.
- A session sets touch-action none for the whole sequence (`TouchActionFilter::OnSetTouchAction` intersects): no
  scroll gestures until every finger lifts, so css-fps's follower ("a finger is down") reads 0 during one.

## Files

- `probe.html` / `probe.js`: mouse drag-look (a cube), and the harness.
- `touch.html`, `touch2.html`, `touch3.html` (+ `.js`): CDP probes: two fingers on one corner, fingers off the
  corner, clamp + inherit + latch. `touch4.html` / `.js`: the self-referencing classifier (doesn't work, see above).
- `twin.html` / `twin.js`: the twin-stick probe; `grip.html`: the same without the left range.
- `rate.js`: writes per move on a slow drag (`FEAT=SyntheticPointerActions`).
- `fingers.py`, `android.sh`: scripted multi-finger kernel touches on the emulator and the readings.
