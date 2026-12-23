#!/usr/bin/env python3
"""Image and SVG helpers for the art styles (art3d.py) and css-fps: PNG, JPEG and SVG as data: URIs, the rotation matrix's
declarations (css-fps's textured balls), and neon's filter.

Emitted light (`neon_filter`): one filter on .view, which the compositor runs, on the GPU where there is one, keeps the
bright pixels, blurs them at three radii, adds them back as bloom, multiplies the wide ones into the scene as light
falling on nearby surfaces and smears them downwards as reflections on a wet floor. The light follows the bodies because
it is computed from the picture.
"""
import base64
import struct
import urllib.parse
import zlib


def png(w, h, raw, color=2):
    """A PNG's bytes from its scanlines `raw` (each b'\\0' + the row's pixels); colour type 2 RGB, 6 RGBA."""
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, color, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def svg_uri(svg):
    return 'data:image/svg+xml,' + urllib.parse.quote(' '.join(svg.split()), safe="=/:;,'()")


def jpg_uri(path):
    """A JPEG file as a data: URI (textures/derived/, from textures/derive.js)."""
    with open(path, 'rb') as f:
        return 'data:image/jpeg;base64,' + base64.b64encode(f.read()).decode()


# (rigid3d.css's .bd: the rotation matrix from the pose's --Ri --Rj --Rk, solver/orient.py's encoding; helpers registered in its pose-props)
ROTATION = ('--ohs:calc(1 / (1 + var(--Ri) * var(--Ri) + var(--Rj) * var(--Rj) + var(--Rk) * var(--Rk)));'
            '--Rw:calc(2 * var(--ohs) - 1);--oqx:calc(2 * var(--Ri) * var(--ohs));--oqy:calc(2 * var(--Rj) * var(--ohs));'
            '--oqz:calc(2 * var(--Rk) * var(--ohs));--r00:calc(1 - 2 * (var(--oqy) * var(--oqy) + var(--oqz) * var(--oqz)));'
            '--r01:calc(2 * (var(--oqx) * var(--oqy) - var(--oqz) * var(--Rw)));'
            '--r02:calc(2 * (var(--oqx) * var(--oqz) + var(--oqy) * var(--Rw)));'
            '--r10:calc(2 * (var(--oqx) * var(--oqy) + var(--oqz) * var(--Rw)));'
            '--r11:calc(1 - 2 * (var(--oqx) * var(--oqx) + var(--oqz) * var(--oqz)));'
            '--r12:calc(2 * (var(--oqy) * var(--oqz) - var(--oqx) * var(--Rw)));'
            '--r20:calc(2 * (var(--oqx) * var(--oqz) - var(--oqy) * var(--Rw)));'
            '--r21:calc(2 * (var(--oqy) * var(--oqz) + var(--oqx) * var(--Rw)));'
            '--r22:calc(1 - 2 * (var(--oqx) * var(--oqx) + var(--oqy) * var(--oqy)))')


# ---- emitted light ----------------------------------------------------------------------------------------------------------
def neon_filter(fid, gain=1.15, gamma=2.8, spill=(2.2, 3.5), lit=(1.5, .3), bloom=(1.1, .5), refl=.7):
    """Bloom, light spill and wet-floor reflections from the bright pixels of the picture (on .view)."""
    ft = ''.join(f'<feFunc{c} type="gamma" exponent="{gamma}" amplitude="{gain}"/>' for c in 'RGB')
    return f'''<filter id="{fid}" x="0" y="0" width="1" height="1" color-interpolation-filters="sRGB">
<feComponentTransfer in="SourceGraphic" result="E">{ft}</feComponentTransfer>
<feGaussianBlur in="E" stdDeviation="3" result="b1"/>
<feGaussianBlur in="E" stdDeviation="12" result="b2"/>
<feGaussianBlur in="E" stdDeviation="34" result="b3"/>
<feComposite in="b2" in2="b3" operator="arithmetic" k2="{spill[0]}" k3="{spill[1]}" result="spill"/>
<feComposite in="SourceGraphic" in2="spill" operator="arithmetic" k1="{lit[0]}" k2="{lit[1]}" result="lit"/>
<feGaussianBlur in="E" stdDeviation="1.5 13"/><feOffset dy="20" result="refl"/>
<feComposite in="lit" in2="b1" operator="arithmetic" k2="1" k3="{bloom[0]}"/>
<feComposite in2="b2" operator="arithmetic" k2="1" k3="{bloom[1]}"/>
<feComposite in2="refl" operator="arithmetic" k2="1" k3="{refl}"/>
</filter>'''
