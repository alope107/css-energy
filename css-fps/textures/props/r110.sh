#!/bin/sh
# r110.sh: the wall monitors' Rule 110 (src/props.py "animated textures"), from ffmpeg's cellauto: a 4 s VP9 loop, the
# same as an animated WebP, an 8-frame flipbook strip and a tall still for the scrolling screens. Run in this directory.
set -e
SRC="cellauto=rule=110:s=160x90:rate=15:scroll=1:pattern=1"
LOOK="format=rgb24,colorchannelmixer=rr=0.08:gg=0.83:bb=0.77,geq=r='r(X,Y)*(0.62+0.38*mod(Y,4)/3)+8':g='g(X,Y)*(0.62+0.38*mod(Y,4)/3)+16':b='b(X,Y)*(0.62+0.38*mod(Y,4)/3)+20'"
VF="scale=320:180:flags=neighbor,$LOOK"
ffmpeg -y -f lavfi -i "$SRC" -ss 6 -t 4 -vf "$VF" -c:v libvpx-vp9 -b:v 0 -crf 36 -pix_fmt yuv420p -an r110.webm
ffmpeg -y -f lavfi -i "$SRC" -ss 6 -t 4 -vf "$VF" -c:v libwebp_anim -lossless 0 -q:v 60 -loop 0 r110.webp
ffmpeg -y -f lavfi -i "$SRC" -ss 6 -t 4 -vf "$VF,select='not(mod(n\,8))',tile=1x8" -frames:v 1 r110_flip.png
ffmpeg -y -f lavfi -i "cellauto=rule=110:s=160x180:rate=15:scroll=0:pattern=1" -ss 12 -frames:v 1 -vf "scale=320:360:flags=neighbor,$LOOK" r110_strip.png
