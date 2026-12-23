# Experiments

The style-engine microbenchmarks behind [`docs/BENCHMARKS.md`](../docs/BENCHMARKS.md), which holds the current
results. Each generator writes its pages to the **current directory**, so run it in a scratch dir and measure with the
repo tools:

```bash
mkdir -p /tmp/x && cd /tmp/x && python3 ~/repo/experiments/costs/mk2.py
node ~/repo/tools/stylebench.js r_const.html,r_var1.html 500 1500     # median style pass per page
```

| Dir | What it tests | Results |
|---|---|---|
| `costs/mk2.py`, `mk4.py` | cost per registered/unregistered property and per token | §2 |
| `costs/mk_gating.py` | `@container` rules with absent/present names, nested, style() | §2 Container-query gating |
| `costs/mk_part.py`, `part_depth.py`, `part_order.py`, `part_styleform.py` | rule matching at scale: absent-name walk, nesting order, `style()` forms, range queries, `if()` idents | §2 Rule matching |
| `costs/mk_flags.py` | the all-pairs broadphase at 48 bodies | §1 N² costs |
| `costs/mk_regs.py` | register readback floor, per-body readback elements | §2 Register readback |
| `touch/fingers-page.py`, `touch/fingers-android.js` | the touch input alone, on Android's own input path (`../../shared/android/`): two fingers landing in one report, in every order, a long press, taps | ARCHITECTURE.md "Touch" |
| `touch/handles.html`, `touch/android.js` | touch as it was until 2026-12-23 (a scroller over each body, one drag at a time), on the same emulator | HISTORY.md "Touch" |
| `sleep/` (`sweep.sh`, `rewake.js`, `scenes.py`) | the sleep thresholds (`SLEEP_K`, `SLEEP_DX`, `SLEEP_DA`): settle times, and how far bodies move when re-woken at rest | `sleep/README.md` |
| `safari/probe.html`, `safari/static.py` | what the engine needs from a browser, pass/fail without script: the loop in miniature (steps per second, gates that follow animated values), single features; `static.py` makes a page with the solver off (drawing only) | ARCHITECTURE.md §7 |
| `safari/inherit.html`, `inherit.js` | explicit `inherit` from an animated parent (the WebKit bug behind gen3d.py's "WebKit: explicit inherit" copies; `../../bugs/README.md` cites its rows) | ARCHITECTURE.md §7 |

Dead-end experiments were removed once their results were in HISTORY.md (`git log -- css-physics/experiments` finds them).
The orientation encodings' (`orient/`) are on branch `orient-encodings` (`d941fe8`), with the solver that can build them.
