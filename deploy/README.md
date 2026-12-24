# Deploying to Cloudflare Workers

`.github/workflows/deploy.yml` uploads each project's built site to its own Worker as static assets (no Worker
script). `deploy/assemble.sh <project> <dir>` builds exactly what CI uploads.

| Event | Result |
|---|---|
| push to `main` | production deploy of each project that changed since the last push whose run succeeded: `https://<worker>.auberon.workers.dev` |
| push to a branch whose name starts with `preview` (`preview-x`, `preview/x`) | a preview version (no production traffic) of each project changed since leaving `main`: `https://<version>-<worker>.auberon.workers.dev` (this commit) and `https://<branch>-<worker>.auberon.workers.dev` (latest) |
| push to any other branch | nothing (no run) |
| Actions → deploy → Run workflow | the projects you name, from the branch you pick (any branch) |

To preview a branch, push it under a `preview` name: `git push origin <branch>:preview-<branch>`.

**What a project is built from** is listed in `deploy/inputs`: its own directory, and what it reads outside it (css-fps: css-physics's solver,
image helpers and textures; css-fps and css-physics: `shared/py/cssgraph/`, `csslabel.py`, `fingers.py`). A push deploys the projects whose
inputs it changed; how sites are assembled, or the workflow, is every project's input; top-level docs, `engine/`, the rest of `shared/` and of
`deploy/` are nobody's. The plan job runs `deploy/plan.sh`, which reads the list from the pushed commit. `make deploy-check` (in `make check`)
tests both: the plan's cases in a scratch repository, and each site built in a directory holding its inputs and nothing else, where a build
that reads an unlisted file fails. Until 2026-12-23 the workflow had two hand-kept lists of its own, without `shared/py/fingers.py` for either
project, `csslabel.py` for css-physics and `css-physics/src/fx3d.py` for css-fps: a change there left that site on its old build.

**A push whose run failed or was cancelled isn't lost:** the next push to `main` deploys its projects as well. (While one production run is
going, GitHub keeps only the newest waiting: a third push cancels the second's run.) If no push follows, re-run it from the Actions page.

Every push to `main` or `preview…` starts a run, which deploys nothing if no site changed. (With the `paths` filter the workflow had, a push
that brought GitHub no new commit, the branch's tip already there under another name, started none; without it, it should: not seen yet.)

| Project | Site | Worker |
|---|---|---|
| css-physics | built in CI: `src/build3d.py` → `index.html` + `index-N.html`, stylesheets in `index/` (~45 s); the talk's page, `TALK=1 src/build3d.py` → `talk.html` (at `/talk`), its CSS inline (~5 s) | `css-physics` |
| js-minus-js | the committed `dist/js_in_css.xhtml` with its stylesheets `dist/js_in_css/`, and the page it shows in Firefox, `dist/ff/` (`/` redirects to the page); CI warns if `make dist` no longer reproduces them, and prints what differs (a rebuild with the pinned `requirements.txt`: the readback font's bytes depend on fontTools' version) | `js-minus-js` |
| paint | the committed `site/`, unchanged | `paint` |
| css-fps | built in CI: `src/build.py` → `index.html`, one page with its CSS inline; the playtest page, `RTB=10 src/build.py` → `playtest.html` (at `/playtest`); the level editor, `editor/gen.py` → `editor.html` (at `/editor`); the presentation page, `SHOW=1 src/build.py` → `show.html` (at `/show`; `timeline.json`) (as `make dist`; ~11 s). The first two pages' textures are files beside them, in `img/` (`split-images.py`, [below](#how-fast-the-pages-show)) | `css-fps` |

Repo variables can override the names (`WORKER_CSS_PHYSICS`, `WORKER_JS_MINUS_JS`, `WORKER_PAINT`, `WORKER_CSS_FPS`,
`WORKERS_DEV_SUBDOMAIN`); a project with no Worker name fails the deploy. The deploy job writes the Worker's whole configuration (assets directory,
`html_handling: auto-trailing-slash`, `not_found_handling: none`, `workers_dev` and `preview_urls` on, a fixed
compatibility date), so dashboard changes are overwritten.

**Cost:** static-asset requests are free and unlimited. Keep it that way: no Worker script, no `run_worker_first`, no
`cache` block (with Workers Cache on, every request is billed).

## Setup (done)

- Cloudflare API token: *Account · Workers Scripts · Edit*, this account only. It can deploy or delete any Worker in
  the account.
- GitHub: environment `production` restricted to `main`, environment `preview` unrestricted, both with secret
  `CLOUDFLARE_API_TOKEN`; Actions variable `CLOUDFLARE_ACCOUNT_ID`.
- The devcontainer's `GH_TOKEN` (fine-grained, this repo): Contents and Pull requests read/write, Actions read.
  **Workflows, Secrets, Environments, Deployments, Administration: no access** — the trust model depends on it. No
  Cloudflare token in the devcontainer.
- A new Worker is created by its first production deploy, which also turns on its preview URLs.

## Trust model

Agents write code and push branches; a push runs a workflow holding a token that can deploy. The token stays out of
reach of anything an agent writes:

- **Agents can't change the workflow:** GitHub rejects pushes touching `.github/workflows/` from a token without the
  Workflows permission.
- **The deploy job runs no repository code.** `build` runs the agent-editable builds with no secrets; `deploy` has no
  checkout, downloads the built site as data, and runs only the workflow's shell and a pinned wrangler, with a Worker
  configuration it writes itself. (`plan` runs the repository's `deploy/plan.sh`, with the run's own token: read-only, contents and earlier runs. From
  it `deploy` takes a project's name, and only the four it knows get a Worker.)
- **Guards run in `deploy`, not `build`** (a build step can tamper with later steps in its own job): no `_worker.js`,
  `_routes.json`, `functions/` or `.assetsignore`; the static-assets limits (20,000 files per version, 25 MiB per
  file); the branch name matches `[A-Za-z0-9._/-]+`; and **every `paint/site/d/*.png` must match the bytes production
  serves** (changed bytes blank every visitor's canvas). Overriding that takes a human running the workflow by hand
  with `reset_dictionaries`; a file production 404s is new and passes.
- **Only a run on `main` calls `wrangler deploy`**; other branches call `wrangler versions upload`. The environment
  branch rule alone wouldn't stop a preview run deploying to production (same token); the two points above do.
- After each deploy the workflow checks the headers the sites need as Cloudflare serves them: `application/xhtml+xml`
  for js-minus-js; `Use-As-Dictionary`, `Content-Encoding: dcz` and a cell's writer as `image/svg+xml` for paint; and that every page is
  text after one decoding.
- Actions are pinned by SHA and wrangler by exact version, each at least two weeks old; Dependabot proposes updates
  monthly after a two-week cooldown.

Stronger later: a separate GitHub identity for agents, so a ruleset can make `main` PR-only and `production` can
require an approval they can't give.

## After a push

`deploy/status.sh` waits for the run on `HEAD`, prints its jobs and each deployment's URL, and exits non-zero on
failure (`gh run view <id> --log-failed` shows why). The `<version>` URL never changes; the `<branch>` URL follows the
branch.

## Workers behaviour the sites depend on (2026-10-18)

- `*.html` 307-redirects to the extensionless path: css-physics's `index-8.html` links rely on it; paint uses
  extensionless URLs throughout.
- A missing path is a 404 with an empty body.
- `_headers` and `_redirects` work as on Pages, `:placeholder`s and 200 rewrites included (paint's cell URLs and
  dictionary headers). Rules match the path asked for, whatever it answers (a redirect and a 404 get their headers too); two rules that set one
  header are joined with `, `; 100 rules, 2,000 characters a line (workers-sdk's asset Worker, read and run locally 2026-12-23).
- `.xhtml` is served as `application/xhtml+xml`; text is compressed at the edge ([below](#bytes)).
- **paint previews share production's dictionary budget.** A dictionary only matches its own origin, so a preview
  never reads or overwrites production's canvas, but `workers.dev` is a public suffix: every Worker and preview is on
  the site `auberon.workers.dev`, and Chrome keeps 500 dictionaries per site (paint uses up to 480). Open paint
  previews in another Chrome profile or a guest window.

## How fast the pages show

`deploy/loadtime.js` times cold loads of two or more assembled sites in turns, on a throttled network and CPU (its header says what the columns
are); `deploy/serve.js` serves a site as Cloudflare does, by hand too: `node deploy/serve.js <site>`. What holds each page up (2026-12-24):

- **css-fps**: one HTML file, so nothing paints until its last byte, and three quarters of the bytes were textures. In the deployed site they are
  files (`split-images.py`), preloaded from the end of the head: the page needs 193 KB to draw, not 617. The objects show in their plain
  colours for the moment the textures take after that. The presentation (`/show`) keeps them inside: it is presented live, and one file is all
  there or not; to split it too, name `show.html` in `assemble.sh`'s `split-images.py` line.
- **js-minus-js**: 16 sheets one after another, a round trip each; now asked for at once (js-minus-js ARCHITECTURE §6). Firefox's own too, which
  it only found after parsing Chrome's 4 MB of markup (§7).
- **css-physics**: nothing cheap. 14 sheets load side by side (0.35 MB); then the first style and layout pass of the engine's levels takes longer
  than the network did. On 4G the CSS is in after 0.6 s, the first frame drawn after 1.4–1.9, the first moving one 0.2 later (32 bodies: 1.4,
  3.2–4.7 and 0.2–0.5 s, 2.5–2.8 of it layout; `/talk`: 0.4, 2.2–2.5 and 0.7–1.0). Hiding the page until its sheets are in, so that Chrome
  doesn't lay out the bare markup first: 1.06 (IQR 1.01–1.07) of the time to the first frame on 4G, 1.00 (0.87–1.20) on a slow CPU, no gain.
- **paint**: a 49 KB page, drawn after 0.5 s on 4G; then its reads, 5,000 to 8,000 requests, not its bytes.

Cold loads of `main` at 3a44827 against 2026-12-24's pages (`loadtime.js`, 6 rounds on a cloud VM with nothing beside it; the ratio's quartiles in
brackets, and `main` against itself as the noise floor):

| Page | until | before | after | ratio | `main` twice |
|---|---|---|---|---|---|
| css-fps, 4G (9 Mbit/s, 85 ms) | the first frame | 918 ms | 528 ms | 0.58 (0.57–0.59) | 1.00 (0.98–1.03) |
| css-fps, slow 4G (1.6 Mbit/s, 150 ms) | the first frame | 3,444 ms | 1,381 ms | 0.40 (0.40–0.41) | 0.99 (0.99–0.99) |
| css-physics, 4G | the first frame | 729 ms | 827 ms | 1.12 (1.10–1.18): 15% more CSS (below), and its first layout is longer | 1.03 (1.00–1.07) |
| js-minus-js, 4G | all its CSS is in | 3,090 ms | 1,619 ms | 0.53 (0.52–0.53) | 1.00 (1.00–1.00) |
| | it is loaded (the editor shows) | 3,636 ms | 1,968 ms | 0.54 (0.53–0.55) | 1.00 (0.98–1.01) |
| | its loading screen shows | 235 ms | 264 ms | 1.12 (1.07–1.18) | 1.00 (0.97–1.06) |

js-minus-js's loading screen comes a little later because `serve.js` shares the line evenly between the sheets, where Cloudflare may send them in the
order asked for, the loading screen's first.

On the mini PC the day before (5–8 rounds, at 40–90% CPU pressure: read the ratios, not the ms; `loadtime.js` drives Chrome: for Firefox, the same
server with the line slowed inside it):

| Page | until | before | after | ratio | same page twice |
|---|---|---|---|---|---|
| css-fps, 4G, CPU 4x slower | the first frame | 5,367 ms | 5,316 ms | 0.97 (0.90–1.25): none, it's all style and layout | 1.21 (1.05–1.21) |
| js-minus-js, 4G, its sheets in zstd 19 (`robo-load-zstd`) | it is loaded | 6,180 ms | 3,021 ms | 0.49 (0.42–0.60); without the zstd 0.68 (0.67–0.72) | 1.07 (0.92–1.15) |
| js-minus-js in Firefox, 4G | all its CSS is in | 4,210 ms | 2,993 ms | 0.69 (0.68–0.83) | 1.05 (0.95–1.29) |
| | it is loaded | 6,112 ms | 5,306 ms | 0.90 (0.85–0.96) | 0.98 (0.93–1.17) |

### Bytes

The edge compresses text on the way out: zstd level 3 to a browser that takes it (Chrome, Firefox), else Brotli 4 or gzip (2026-12-23).
What a first visit downloads, bytes, against compressing harder before the upload:

| Page | raw | the edge's zstd 3 | zstd 19 | Brotli 11 |
|---|---|---|---|---|
| js-minus-js, Chrome | 24,673,034 | 1,643,099 | 1,027,878 | 919,997 |
| css-physics, 16 bodies | 3,225,647 | 349,661 | 239,415 | 223,324 |
| css-physics, 32 bodies | 11,310,819 | 1,277,170 | 749,438 | 695,300 |
| css-fps, `/` (its textures, 476 KB in 28 files, not counted) | 1,935,136 | 193,241 | 135,243 | 122,632 |
| css-fps, `/show` | 3,797,818 | 755,494 | 644,294 | 617,011 |
| paint | 1,340,956 | 52,864 | 47,260 | 35,650 |

**Compressing before the upload** (`_headers`: `Content-Encoding`), read in workers-sdk and workerd and run in `wrangler dev` (4.146.0):

- `br` and `gzip` don't work: the asset Worker puts the `_headers` on its response, and the runtime encodes a body as its header says when that is exactly
  `br` or `gzip` (workerd `getContentEncoding`), so Brotli bytes marked `br` go out as Brotli of Brotli, broken for every browser. (An
  uncompressed file marked `br` is compressed once, at quality 5.) Pages sends such a body as it is, which branch `minify` (2026-11-28) took to hold here too.
- `zstd` passes: same bytes, a strong ETag, a Content-Length. (`BR` in capitals does too, by the same exact comparison: WebKit doesn't read
  it, and a fix there would break it.)
- Nothing negotiates: a client gets those bytes whatever its Accept-Encoding. zstd is read by Chrome 123, Firefox 126 and Safari 26.3; not by link
  previews and search engines, so not for HTML; css-physics has to work in Safari 26.0.
- Minifying isn't worth it (2026-11-28, branch `minify`): 0.5–3% of the compressed bytes, no measurable speed.
- **Not known without a deployment**: whether Cloudflare's edge, in front of the asset Worker, passes `zstd` on for text as it does paint's
  `dcz` for images, and whether it decodes it for a client that can't. Branch `robo-load-zstd` does it for js-minus-js's sheets (1.55 MB → 0.97) and waits
  for a preview to say.

## Not done

- Tests in CI (each suite needs Chromium for minutes; `mcr.microsoft.com/playwright` before the production deploy).
- Preview cleanup: preview aliases outlive their branches.
- Custom domains: add per Worker in the dashboard; deploys don't remove them.
