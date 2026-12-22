#!/usr/bin/env python3
"""Download the CC0 textures css-physics's art styles and css-fps use and record where each file came from.

  python3 textures/fetch.py            # (from css-physics/) files into textures/files/, then sources.json and SOURCES.md

Every asset is CC0 1.0 (public domain dedication): no attribution is required, but we keep it anyway (SOURCES.md),
with the asset page, the download URL, the date and a SHA-256 of every file kept. The downloads are not in git
(textures/files/ is ignored); derive.js writes the downscaled copies pages inline into textures/derived/, which is.
Only the colour (albedo) map is kept, at 1K (1024 px) JPEG.
"""
import datetime
import hashlib
import io
import json
import os
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'files')
UA = {'User-Agent': 'css-energy-texture-fetch/1.0'}   # (Poly Haven asks API clients to send one)

# (library, asset id, where it's used: css-physics's materials style (art3d.py), css-fps (__TEX_<name>__ in ui.css))
ASSETS = [
    ('ambientcg', 'WoodFloor051', 'parquet: the materials floor'),
    ('ambientcg', 'Planks037A', 'planks: a css-fps box'),
    ('ambientcg', 'Marble012', 'marble: balls'),
    ('ambientcg', 'Fabric034', 'felt: balls'),
    ('ambientcg', 'PaintedMetal004', 'paint: boxes'),
    ('ambientcg', 'Cardboard004', 'cardboard: boxes'),
    ('ambientcg', 'Leather037', 'leather: balls'),
    ('polyhaven', 'metal_plate', 'plate: boxes'),
    ('polyhaven', 'oak_veneer_01', 'oak: boxes and balls'),
]


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


def save(asset_dir, name, data):
    os.makedirs(asset_dir, exist_ok=True)
    with open(os.path.join(asset_dir, name), 'wb') as f:
        f.write(data)
    return {'file': os.path.relpath(os.path.join(asset_dir, name), HERE), 'bytes': len(data),
            'sha256': hashlib.sha256(data).hexdigest()}


def ambientcg(aid):
    meta = json.loads(get(f'https://ambientcg.com/api/v2/full_json?id={aid}&include=downloadData,displayData,dimensionsData'))
    a = meta['foundAssets'][0]
    dl = next(d for cat in a['downloadFolders'].values() for t in cat['downloadFiletypeCategories'].values()
              for d in t['downloads'] if d['attribute'] == '1K-JPG')
    z = zipfile.ZipFile(io.BytesIO(get(dl['downloadLink'])))
    files = []
    for kind, suffix in (('color', 'Color'),):
        member = f'{aid}_1K-JPG_{suffix}.jpg'          # (named members only: nothing else in the zip is written)
        if member in z.namelist():
            files.append({'map': kind, **save(os.path.join(OUT, f'ambientcg-{aid}'), f'{kind}.jpg', z.read(member)),
                          'source': f'{dl["downloadLink"]} ({member})'})
    dims = [a.get(f'dimension{c}') for c in 'XYZ']
    return {'title': a.get('displayName') or aid, 'page': f'https://ambientcg.com/view?id={aid}',
            'authors': 'ambientCG (no per-asset author given)', 'released': (a.get('releaseDate') or '')[:10] or None,
            'real_size_cm': dims if any(dims) else None, 'files': files,
            'credit': f'Created using {a.get("displayName") or aid} from ambientCG.com, licensed under the Creative Commons CC0 1.0 Universal License.'}


def polyhaven(pid):
    info = json.loads(get(f'https://api.polyhaven.com/info/{pid}'))
    fl = json.loads(get(f'https://api.polyhaven.com/files/{pid}'))
    files = []
    # (a few assets have colour variants instead of one Diffuse: col_1, col_2, …; the first is kept)
    for kind, keys in (('color', ('Diffuse', 'col_1')),):
        key = next((k for k in keys if k in fl), keys[0])
        f = fl.get(key, {}).get('1k', {}).get('jpg')
        if f:
            data = get(f['url'])
            assert hashlib.md5(data).hexdigest() == f['md5'], f'{pid} {key}: md5 differs from the API\'s'
            files.append({'map': kind, **save(os.path.join(OUT, f'polyhaven-{pid}'), f'{kind}.jpg', data), 'source': f['url']})
    return {'title': info['name'], 'page': f'https://polyhaven.com/a/{pid}',
            'authors': ', '.join(f'{k} ({v})' for k, v in info.get('authors', {}).items()),
            'released': datetime.datetime.fromtimestamp(info['date_published'], datetime.timezone.utc).date().isoformat(),
            'real_size_cm': [d / 10 for d in info['dimensions']] if info.get('dimensions') else None, 'files': files,
            'credit': f'{info["name"]} by {", ".join(info.get("authors", {}))}, from polyhaven.com (CC0).'}


def main():
    today = datetime.date.today().isoformat()
    out = []
    for lib, aid, use in ASSETS:
        rec = (ambientcg if lib == 'ambientcg' else polyhaven)(aid)
        out.append({'library': lib, 'id': aid, 'use': use, 'license': 'CC0 1.0 Universal',
                    'license_url': 'https://creativecommons.org/publicdomain/zero/1.0/', 'retrieved': today, **rec})
        print(f'{lib:9} {aid:24} {len(rec["files"])} maps, {sum(f["bytes"] for f in rec["files"]) / 1e6:.1f} MB')
    with open(os.path.join(HERE, 'sources.json'), 'w') as f:
        json.dump(out, f, indent=1)
    write_md(out)


def write_md(out):
    """SOURCES.md from sources.json's records."""
    lic = {'ambientcg': 'https://docs.ambientcg.com/license', 'polyhaven': 'https://polyhaven.com/license'}
    md = ['# CC0 textures: where they came from', '',
          'The textures in use, all CC0 1.0 (public domain: no attribution required, kept anyway). '
          '`python3 textures/fetch.py` (in `css-physics/`) downloads them into `textures/files/` (not in git) and rewrites '
          'this file and `sources.json` (every file\'s download URL and SHA-256). Licence pages: '
          f'[ambientCG]({lic["ambientcg"]}), [Poly Haven]({lic["polyhaven"]}). `textures/derive.js` makes the '
          'downscaled copies in `textures/derived/` that pages inline.', '',
          '| Asset | Library | Authors | Released | Real size (cm) | Used as |', '|---|---|---|---|---|---|']
    for r in out:
        size = '×'.join(f'{d:g}' for d in r['real_size_cm'] if d) if r['real_size_cm'] else '—'
        md.append(f'| [{r["title"]}]({r["page"]}) (`{r["id"]}`) | {"ambientCG" if r["library"] == "ambientcg" else "Poly Haven"} | '
                  f'{r["authors"]} | {r["released"] or "—"} | {size} | {r["use"]} |')
    md += ['', f'Retrieved {out[0]["retrieved"]}; colour maps, 1K JPEG.', '',
           '## Credit lines', ''] + [f'- {r["credit"]}' for r in out] + ['']
    with open(os.path.join(HERE, 'SOURCES.md'), 'w') as f:
        f.write('\n'.join(md))


if __name__ == '__main__':
    main()
