#!/usr/bin/env bash
# Assemble one project's deployable site: deploy/assemble.sh <project> <outdir>
# CI runs this in the build job and uploads <outdir> to a Cloudflare Worker unchanged; run it locally to see exactly
# what will be deployed (deploy/serve.js serves it as Cloudflare does). See deploy/README.md.
set -euo pipefail
project=${1:?usage: assemble.sh css-physics|js-minus-js|paint|css-fps <outdir>}
out=${2:?usage: assemble.sh <project> <outdir>}
root=$(cd "$(dirname "$0")/.." && pwd)

rm -rf "$out"
mkdir -p "$out"
out=$(cd "$out" && pwd)

case "$project" in
  css-physics)
    # the 16-body page as index.html, linking index-N.html for 8–32, their stylesheets in index/ (~45 s, stdlib Python)
    (cd "$root/css-physics" && python3 src/build3d.py "$out/index.html")
    # the talk's page at /talk: a 2D triangle, a camera move that shows it is 3D, a pyramid to knock over (make talk); its CSS inline (~5 s)
    (cd "$root/css-physics" && TALK=1 python3 src/build3d.py "$out/talk.html")
    ;;
  js-minus-js)
    # dist/ is the released page, its stylesheets and the page it shows in Firefox (ff/) (make page && make l5-smoke, then make dist); serve it at /
    cp -R "$root/js-minus-js/dist/js_in_css.xhtml" "$root/js-minus-js/dist/js_in_css" "$root/js-minus-js/dist/ff" "$out/"
    printf '/ /js_in_css.xhtml 302\n' > "$out/_redirects"
    ;;
  paint)
    # site/ is committed and deployed as is: its d/*.png bytes must never change (paint/CLAUDE.md)
    cp -R "$root/paint/site/." "$out/"
    ;;
  css-fps)
    # { Cascade }: one page, its CSS inline (~2 MB, ~3 s, stdlib Python), as `make dist` builds it. It builds from
    # css-physics's solver (src/rigid3d.py, rigid3d.css, src/solver/) and textures too, and shared/py/csslabel.py
    # and shared/py/cssgraph
    (cd "$root/css-fps" && python3 src/build.py "$out/index.html")
    # the playtest page at /playtest: the same engine with its 10 block slots read from #INI (src/gen.py RTB), so the
    # level editor's pasted Level CSS moves the blocks as well as the bodies (~3 s)
    (cd "$root/css-fps" && LEVEL=levels/playtest.css RTB=10 python3 src/build.py "$out/playtest.html")
    # the level editor (no JavaScript either; css-fps/editor/README.md) at /editor: its Level CSS goes in the playtest
    # page's level CSS box (~2 s; it reads src/gen.py's and src/build.py's constants and the { Cascade } logo)
    (cd "$root/css-fps" && python3 editor/gen.py "$out/editor.html")
    # the presentation page at /show: css-physics's demo turning into the game (~3 s; make show, css-fps/timeline.json,
    # its level levels/show.css); its song beside it in music/ (css-fps/music/README.md), named by its content, so
    # cached for good: without that, Cloudflare revalidates it on the click, a round trip before the music starts
    (cd "$root/css-fps" && SHOW=1 LEVEL=levels/show.css python3 src/build.py "$out/show.html")
    printf '/music/*\n  Cache-Control: public, max-age=31536000, immutable\n' > "$out/_headers"
    # the game's textures as files beside it, so its first frame doesn't wait for them. Not the show's: it is presented live, and one file is
    # all there or not. Named by their content too, but kept for a week, not for good: a 404 gets the header as well, and a visitor who loads
    # the page while a deployment spreads would keep it
    python3 "$root/deploy/split-images.py" "$out" index.html playtest.html
    printf '/img/*\n  Cache-Control: public, max-age=604800\n' >> "$out/_headers"
    ;;
  *)
    echo "unknown project: $project" >&2
    exit 2
    ;;
esac

echo "$project -> $out: $(find "$out" -type f | wc -l) files, $(du -sh "$out" | cut -f1)" >&2
