#!/usr/bin/env python3
"""branches.py — the branch status board: what git says about every local branch, next to what the memory notes claim.

  python3 shared/py/branches.py [--json] [--html PATH] [--days N] [--fetch] [--no-memory] [--checks]
  make branches                   (root Makefile: the table, and build/branches.html)

Per branch: ahead/behind main; merged (ancestor of main, with the commit that brought it in) or content-merged (its
merge with main changes nothing, or every commit has a patch-equivalent in main: `git cherry`); last commit; whether it
merges cleanly today (`git merge-tree --write-tree`: no worktree touched) and the conflicting files; its worktree
(dirty/untracked counts, the check logs make recorded there: shared/make/checks.mk, and whether a file they cover
changed since); origin/<branch> and origin/preview-<branch> (as of the last fetch; --fetch fetches first); the status
the memory notes (~/.claude/projects/<repo>/memory/*.md: description and MEMORY.md's index line) claim, and where the
two disagree.

Read-only, apart from --fetch and the tree objects merge-tree writes to the object store. Worktrees under .auberon/
are never read: only their branch refs are.
"""
import argparse, concurrent.futures as cf, datetime as dt, html, json, os, re, subprocess, sys, textwrap, time

DAY = 86400
GROUPS = ['main', 'active', 'stale', 'parked', 'merged', 'memory-only']
GROUP_TITLE = {'main': 'main', 'active': 'active (recent commits or a dirty worktree)', 'stale': 'stale (unmerged commits or uncommitted work, quiet for a while)',
               'parked': 'parked (memory says PARKED/DROPPED)', 'merged': 'merged into main (cleanup candidates)',
               'memory-only': 'named in memory, no local branch'}
# where make writes check logs (shared/make/checks.mk) -> the paths whose files a pass covers
LOG_DIRS = {'js-minus-js/build': ['js-minus-js', 'shared'], 'paint/build': ['paint', 'shared'],
            'css-fps/out': ['css-fps', 'css-physics/src', 'css-physics/textures', 'shared'], 'css-physics/out': ['css-physics', 'shared'],
            'engine/build': ['engine', 'shared']}
HASH10 = re.compile(r'\.[0-9a-f]{10}(?=\.|_|$)')
LOG_RE = re.compile(r'^(.*)\.([0-9a-f]{10})\.log(\.failed)?$')
VERDICT_RE = re.compile(r'^(PASS [0-9]+/[0-9]+|FAIL [0-9]+ of [0-9]+.*)$')


def git(*args, cwd=None, ok=(0,)):
    p = subprocess.run(['git', '--no-optional-locks', *args], cwd=cwd, capture_output=True, text=True)
    if p.returncode not in ok:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p.stdout, p.returncode


def age(ts, now):
    d = (now - ts) / DAY
    return f'{d * 24:.0f}h' if d < 1 else f'{d:.0f}d'


# ---------------------------------------------------------------- git truth

def refs():
    out, _ = git('for-each-ref', '--format=%(refname)%00%(objectname)%00%(committerdate:unix)%00%(subject)',
                 'refs/heads', 'refs/remotes/origin')
    heads, remotes = {}, {}
    for line in out.splitlines():
        name, sha, ts, subj = line.split('\0', 3)
        if name.startswith('refs/heads/'):
            heads[name[11:]] = {'sha': sha, 'ts': int(ts), 'subject': subj}
        elif not name.endswith('/HEAD'):
            remotes[name[len('refs/remotes/origin/'):]] = sha
    return heads, remotes


def worktrees():
    out, _ = git('worktree', 'list', '--porcelain')
    wts = []
    for block in out.strip().split('\n\n'):
        w = {}
        for line in block.splitlines():
            k, _, v = line.partition(' ')
            w[k] = v
        wts.append({'path': w['worktree'], 'branch': w.get('branch', '').removeprefix('refs/heads/') or None,
                    'head': w.get('HEAD'), 'prunable': 'prunable' in w, 'locked': 'locked' in w})
    return wts


def branch_facts(b, h, main_sha, main_tree, main_fp, remotes):
    sha = h['sha']
    f = {}
    out, _ = git('rev-list', '--left-right', '--count', f'{main_sha}...{sha}')
    behind, ahead = map(int, out.split())
    f.update(ahead=ahead, behind=behind, merged=None, merge_commit=None, conflicts=None, clean=None)
    if ahead == 0:
        f['merged'] = 'ancestor'
        if sha in main_fp:
            f['merged'] = 'on main'  # a commit of main's own line: no commits of its own (or fast-forwarded)
        else:  # the oldest commit on main's first-parent line that contains the tip: the merge that brought it in
            out, _ = git('rev-list', '--ancestry-path', f'{sha}..{main_sha}')
            mc = max((c for c in out.split() if c in main_fp), key=main_fp.get, default=None)
            if mc:
                o, _ = git('log', '-1', '--format=%ct%x00%s', mc)
                ts, subj = o.strip().split('\0', 1)
                f['merge_commit'] = mc
                f['merge_ts'], f['merge_subject'] = int(ts), subj
    else:
        out, rc = git('merge-tree', '--write-tree', '--name-only', '--no-messages', main_sha, sha, ok=(0, 1))
        lines = out.splitlines()
        f['clean'] = rc == 0
        f['conflicts'] = sorted(set(lines[1:])) if rc == 1 else []
        if rc == 0 and lines and lines[0] == main_tree:
            f['merged'] = 'tree'  # merging it would change nothing: its content is in main
        else:
            out, _ = git('cherry', main_sha, sha)
            marks = [l[0] for l in out.splitlines() if l]
            f['cherry_in_main'] = marks.count('-')
            if marks and all(m == '-' for m in marks):
                f['merged'] = 'cherry'  # every commit has a patch-equivalent in main
    # pushed?
    push = {}
    for rname in (b, f'preview-{b}'):
        r = remotes.get(rname)
        if not r:
            continue
        if r == sha:
            push[rname] = {'ahead': 0, 'behind': 0}
        else:
            out, _ = git('rev-list', '--left-right', '--count', f'{r}...{sha}')
            rb, la = map(int, out.split())
            push[rname] = {'ahead': la, 'behind': rb}  # ahead: local commits not on origin
    for rname, r in remotes.items():
        if r == sha and rname not in push:
            push[rname] = {'ahead': 0, 'behind': 0}
    f['push'] = push
    return f


def porcelain(path):
    out, _ = git('status', '--porcelain=v1', '-z', '--untracked-files=normal', cwd=path)
    mod, unt, files = 0, 0, []
    items = out.split('\0')
    i = 0
    while i < len(items):
        it = items[i]
        i += 1
        if not it:
            continue
        xy, p = it[:2], it[3:]
        if xy[0] in 'RC':
            i += 1  # the rename's source path follows
        if xy == '??':
            unt += 1
        else:
            mod += 1
        files.append(p)
    return mod, unt, files


def idinfo(d, h):
    """What a config hash stands for (the <name>.<hash>.id runid.js wrote): the browser, or the profile name."""
    try:
        for fn in os.listdir(d):
            if fn.endswith(f'.{h}.id'):
                prof = fn[:-(len(h) + 4)]
                txt = open(os.path.join(d, fn), errors='replace').read()
                m = re.search(r'^browser \S+ (.+)$', txt, re.M)
                br = re.search(r'^BROWSER=(\S+)$', txt, re.M)
                if m:  # "Google Chrome for Testing 153.0.8010.12" -> "Chrome 153"
                    v = re.search(r'(Chrom\w*|Firefox|WebKit)\D*(\d+(?:\.\d+)?)', m.group(1))
                    return f'{v.group(1)} {v.group(2)}' if v else m.group(1)
                return (br.group(1) if br else prof)
    except OSError:
        pass
    return '?'


def checks(path, dirty_files):
    """The last result make recorded per check in this worktree, and whether a file it covers changed since."""
    found = {}
    for d in LOG_DIRS:
        full = os.path.join(path, d)
        try:
            names = os.listdir(full)
        except OSError:
            continue
        for fn in names:
            m = LOG_RE.match(fn)
            if not m:
                continue
            name = HASH10.sub('', m.group(1)).replace('.smoke-12000', '')
            fp = os.path.join(full, fn)
            st = os.stat(fp)
            kind = idinfo(full, m.group(2))
            key = (d, name, kind.split()[0] if kind else '')
            if key in found and found[key]['ts'] >= st.st_mtime:
                continue
            verdict = ''
            try:
                with open(fp, 'rb') as fh:
                    fh.seek(max(0, st.st_size - 4096))
                    for line in fh.read().decode('utf-8', 'replace').splitlines():
                        if VERDICT_RE.match(line.strip()):
                            verdict = line.strip()
            except OSError:
                pass
            found[key] = {'dir': d, 'name': name, 'config': kind, 'ts': st.st_mtime,
                          'result': 'FAIL' if m.group(3) else 'PASS', 'verdict': verdict[:80], 'log': os.path.join(d, fn)}
    if not found:
        return []
    # staleness: the newest file (tracked, or untracked and not ignored) under the paths each log dir covers
    scopes = sorted({p for d in {k[0] for k in found} for p in LOG_DIRS[d]})
    out, _ = git('ls-files', '-z', '--', *scopes, cwd=path)
    newest = {}
    for rel in out.split('\0') + dirty_files:
        if not rel:
            continue
        try:
            mt = os.lstat(os.path.join(path, rel)).st_mtime
        except OSError:
            continue
        for s in scopes:
            if (rel == s or rel.startswith(s + '/')) and not any(rel.startswith(ld + '/') for ld in LOG_DIRS):
                if mt > newest.get(s, (0,))[0]:
                    newest[s] = (mt, rel)
    res = []
    for c in found.values():
        cand = [newest[s] for s in LOG_DIRS[c['dir']] if s in newest and newest[s][0] > c['ts']]
        c['stale_by'] = max(cand)[1] if cand else None
        res.append(c)
    res.sort(key=lambda c: (c['dir'], c['name']))
    return res


# ---------------------------------------------------------------- memory claims

STATUS = [('unmerged', r'\bun-?merged\b|\bnot (?:yet )?merged\b'), ('merged', r'\bmerged\b'),
          ('parked', r'\bparked\b|\bdropped\b'), ('not pushed', r'\bnot (?:yet )?pushed\b|\bunpushed\b'),
          ('pushed', r'\bpushed\b'), ('uncommitted', r'\buncommitted\b')]
HEX = re.compile(r'(?<![\w/.-])([0-9a-f]{7,12})(?![\w-])')


def status_words(text):
    t, found = text, []
    for name, rx in STATUS:  # the negative forms first, removed so `merged` doesn't match inside `unmerged`
        if re.search(rx, t, re.I):
            found.append(name)
            t = re.sub(rx, ' ', t, flags=re.I)
    if 'unmerged' in found and 'merged' in found:
        found.remove('merged')  # "unmerged (its MRE merged)": the branch is the unmerged part
    return found


def hashes(text):
    return [h for h in HEX.findall(text) if re.search('[a-f]', h) and re.search('[0-9]', h)]


def split_depth0(s, sep):
    parts, depth, cur = [], 0, ''
    for ch in s:
        depth += ch in '([{'
        depth -= ch in ')]}'
        if ch in sep and depth <= 0:
            parts.append(cur)
            cur = ''
        else:
            cur += ch
    return parts + [cur]


def tail_status(clause):
    """A list's last clause without its asides, a bracket that ends it kept: "a, b, c (unmerged)", "a, b, c unmerged"."""
    c = clause.strip()
    end = ''
    if c.endswith(')') and '(' in c:
        end = c[c.rfind('('):]
        c = c[:c.rfind('(')]
    return re.sub(r'\([^()]*\)', ' ', c) + end


def mentions(text, branches):
    """Branch names a text mentions: known branches (hyphenated ones as plain words, one-word ones only as `x`,
    `branch x` or `x branch`; `a-b/c/d` = a-b, a-c, a-d), and unknown names after `branch`/`branches`."""
    found = []
    for m in re.finditer(r'`?([A-Za-z0-9][\w.-]*(?:/[\w-]+)*)`?', text):
        tok, raw = m.group(1).rstrip('.-'), m.group(0)
        names = [tok]
        if '/' in tok:
            first, *rest = tok.split('/')
            stem = first.rsplit('-', 1)[0] if '-' in first else ''
            names = [first] + [f'{stem}-{r}' if stem else r for r in rest]
        before = text[max(0, m.start() - 12):m.start()].lower()
        after = text[m.end():m.end() + 8].lower()
        explicit = raw.startswith('`') or re.search(r'branch(es)?\s+$', before) or after.startswith(' branch')
        listed = re.search(r'branches\s+(?:[\w./-]+,\s*)+$', text[max(0, m.start() - 200):m.start()])
        for n in names:
            if n in branches and n != 'main' and ('-' in n or re.search(r'\d', n) or explicit or listed):
                found.append(n)
            elif (re.search(r'branch(es)?\s+$', before) or listed) and re.fullmatch(r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*', n) and \
                    (('-' in n) or re.search(r'\d', n)) and not raw.startswith('`'):
                found.append(n)  # `branch foo-bar` that git doesn't have
    return list(dict.fromkeys(found))


def claims_from(text, branches, primary):
    """{branch: {'status': [...], 'hashes': [...], 'text': clause}} for one note text. One branch named (or none, with
    the note's own branch) -> the whole text is about it. Several -> each gets the clauses (`;` then `,` outside
    brackets) naming it, the segment's status words when its clauses have none, and the note's own branch gets what's
    left."""
    named = mentions(text, branches)
    if primary and primary not in named and not named:
        named = [primary]
    if len(named) <= 1 and (not named or named[0] == primary or not primary):
        return {n: {'status': status_words(text), 'hashes': hashes(text), 'text': text} for n in named}
    out, rest = {}, []
    for seg in split_depth0(text, ';'):
        clauses = split_depth0(seg, ',')
        seg_named = mentions(seg, branches)
        for c in clauses:
            if not mentions(c, branches):
                rest.append(c)
        for n in seg_named:
            mine = [c for c in clauses if n in mentions(c, branches)]
            # an unnamed clause right after a list of names ("a, b, c (unmerged, unpushed)") belongs to the list too
            txt = ', '.join(mine)
            st = status_words(txt) or status_words(tail_status(clauses[-1]))
            o = out.setdefault(n, {'status': [], 'hashes': [], 'text': ''})
            o['status'] += [s for s in st if s not in o['status']]
            o['hashes'] += [h for h in hashes(txt) if h not in o['hashes']]
            o['text'] = (o['text'] + '; ' if o['text'] else '') + txt.strip()
    if primary and primary not in out:
        txt = ','.join(rest)
        out[primary] = {'status': status_words(txt), 'hashes': hashes(txt), 'text': txt.strip()}
    return out


def read_memory(memdir, branches, wt_dirs):
    """[{note, source, branch, status, hashes, text, date}] from each note's description and its MEMORY.md line."""
    if not memdir or not os.path.isdir(memdir):
        return None
    index = {}
    try:
        for line in open(os.path.join(memdir, 'MEMORY.md')):
            m = re.match(r'\s*-\s*\[[^\]]*\]\(([^)]+\.md)\)\s*[—-]+\s*(.*)', line)
            if m:
                index[m.group(1)] = m.group(2).strip()
    except OSError:
        pass
    res = []
    for fn in sorted(os.listdir(memdir)):
        if not fn.endswith('.md') or fn == 'MEMORY.md':
            continue
        txt = open(os.path.join(memdir, fn), errors='replace').read()
        fm = re.match(r'---\n(.*?)\n---', txt, re.S)
        desc, date = '', None
        if fm:
            m = re.search(r'^description:\s*(.*(?:\n[ \t]+.*)*)', fm.group(1), re.M)
            if m:
                desc = ' '.join(l.strip() for l in m.group(1).splitlines()).strip()
                if desc[:1] in '"\'' and desc[-1:] == desc[:1]:
                    desc = desc[1:-1].replace('\\"', '"')
                desc = desc.lstrip('>|- ').strip()
            m = re.search(r'^\s*modified:\s*(\S+)', fm.group(1), re.M)
            date = m.group(1)[:10] if m else None
        date = date or dt.date.fromtimestamp(os.path.getmtime(os.path.join(memdir, fn))).isoformat()
        stem = fn[:-3]
        base = stem.removesuffix('-branch')
        primary = None
        for cand in (base, wt_dirs.get(base)):
            if cand in branches:
                primary = cand
                break
        if not primary:
            ends = [b for b in branches if len(b) >= 6 and base.endswith('-' + b)]
            primary = max(ends, key=len) if ends else (base if stem.endswith('-branch') else None)
        for source, text in (('note', desc), ('index', index.get(fn, ''))):
            if not text:
                continue
            for b, c in claims_from(text, branches, primary).items():
                res.append({'note': fn, 'source': source, 'branch': b, 'date': date, 'note_hashes': hashes(text), **c})
    return res


# ---------------------------------------------------------------- the board

def resolve(h):
    out, rc = git('rev-parse', '--verify', '-q', f'{h}^{{commit}}', ok=(0, 1, 128))
    return out.strip() if rc == 0 else None


def is_ancestor(a, b):
    return git('merge-base', '--is-ancestor', a, b, ok=(0, 1))[1] == 0


def judge(row, claims, main_sha, remotes):
    """Where a branch's memory claims and git disagree: [(kind, text)]."""
    flags = []
    merged = row.get('merged')
    for c in claims:
        src = f"{c['note']}{' (index)' if c['source'] == 'index' else ''}"
        st = c['status']
        if row.get('missing'):
            r = row.get('origin_sha')
            mm = row.get('merge_named')
            truth = ('origin/' + row['branch'] + (' is in main' if r and is_ancestor(r, main_sha) else ' exists, not in main')) \
                if r else f"no local branch, no origin ref; main has \"{mm[1][:60]}\" ({mm[0][:7]})" if mm else \
                'no local branch, no origin ref, no merge of that name on main'
            if 'unmerged' in st or 'uncommitted' in st or 'not pushed' in st:
                flags.append(('gone', f"{src} says {'/'.join(st)}; git: {truth}"))
            continue
        if 'merged' in st and not merged:
            in_main = [h for h in c['hashes'] if (f := resolve(h)) and is_ancestor(f, main_sha)]
            if in_main:  # "the recorder merged 15f8850": a part of it went in
                flags.append(('partly', f"{src} says merged ({', '.join(in_main)} in main); "
                                        f"the branch still has {row['ahead']} commit(s) main lacks"))
            else:
                flags.append(('merged?', f"{src} says merged; git: not in main (+{row['ahead']})"))
        dirty = bool(row.get('wt') and (row['wt'].get('modified') or row['wt'].get('untracked')))
        if 'unmerged' in st and merged and dirty:
            pass  # its work is the uncommitted part
        elif 'unmerged' in st and merged and row['ahead'] > 0:
            flags.append(('unmerged?', f"{src} says unmerged; git: content already in main ({merged})"))
        elif 'unmerged' in st and merged and row['sha'] != main_sha:
            flags.append(('unmerged?', f"{src} says unmerged; git: merged ({(row.get('merge_commit') or '')[:7]})"))
        on_origin = [r for r, v in row['push'].items()]
        hs_full = [resolve(h) for h in c['note_hashes']]
        hash_pushed = any(f and any(is_ancestor(f, r) for r in remotes.values()) for f in hs_full)
        if 'pushed' in st and not on_origin and not hash_pushed:
            flags.append(('pushed?', f"{src} says pushed; git: no origin/{row['branch']} or preview ref"))
        elif 'pushed' in st:
            for r, v in row['push'].items():
                if v['ahead']:
                    flags.append(('unpushed', f"{src} says pushed; origin/{r} lacks {v['ahead']} local commit(s)"))
        if 'not pushed' in st and on_origin:
            flags.append(('pushed!', f"{src} says not pushed; git: origin/{on_origin[0]} exists"))
        if 'uncommitted' in st and row.get('wt') and not row['wt'].get('skipped') and \
                not (row['wt']['modified'] or row['wt']['untracked']):
            flags.append(('committed', f"{src} says uncommitted; the worktree is clean"))
        hs = c['hashes']
        if hs and not any(row['sha'].startswith(h) for h in c['note_hashes']):
            notes = []
            for h in hs:
                full = resolve(h)
                if not full:
                    notes.append(f'{h} unknown to git')
                elif is_ancestor(full, row['sha']):
                    n = int(git('rev-list', '--count', f'{full}..{row["sha"]}')[0])
                    notes.append(f'{h} is {n} commit(s) behind the tip')
                elif is_ancestor(full, main_sha):
                    continue  # a main commit (the merge, an MRE merged on its own): not a claim about the tip
                else:
                    notes.append(f'{h} is not on the branch')
            if notes:
                flags.append(('commit', f"{src}: {'; '.join(notes)} (tip {row['sha'][:7]})"))
    return list(dict.fromkeys(flags))


_MERGES = {}


def merges_named(main_sha):
    """{branch name: (sha, subject)} of main's "Merge branch 'x'" commits, the newest of each: for deleted branches."""
    if main_sha not in _MERGES:
        out, _ = git('log', '--first-parent', '--merges', '--format=%H%x00%s', main_sha)
        d = {}
        for line in out.splitlines():
            sha, subj = line.split('\0', 1)
            m = re.match(r"Merge (?:remote-tracking )?branch '(?:origin/)?([^']+)'", subj)
            if m:
                d.setdefault(m.group(1), (sha, subj))
        _MERGES[main_sha] = d
    return _MERGES[main_sha]


def reflog_ts(common, b):
    """When the branch ref last moved (commit, merge, reset, creation): its reflog's last line."""
    try:
        with open(os.path.join(common, 'logs', 'refs', 'heads', b), 'rb') as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 2048))
            last = fh.read().decode('utf-8', 'replace').rstrip('\n').split('\n')[-1]
        m = re.search(r'> (\d+) [+-]\d{4}\t', last)
        return int(m.group(1)) if m else None
    except OSError:
        return None


def build(args):
    t0 = time.time()
    top = git('rev-parse', '--show-toplevel')[0].strip()
    if args.fetch:
        git('fetch', '--prune', 'origin')
    heads, remotes = refs()
    main_sha = heads['main']['sha']
    main_tree = git('rev-parse', f'{main_sha}^{{tree}}')[0].strip()
    main_fp = {c: i for i, c in enumerate(git('rev-list', '--first-parent', main_sha)[0].split())}
    wts = worktrees()
    root = wts[0]['path']
    common = git('rev-parse', '--path-format=absolute', '--git-common-dir')[0].strip()
    fetch_head = os.path.join(common, 'FETCH_HEAD')
    fetched = os.path.getmtime(fetch_head) if os.path.exists(fetch_head) else None
    by_branch = {w['branch']: w for w in wts if w['branch']}
    wt_dirs = {os.path.basename(w['path']): w['branch'] for w in wts if w['branch']}

    def wt_info(w):
        rel = os.path.relpath(w['path'], root)
        if rel.split(os.sep)[0] == '.auberon':
            return {'path': rel, 'skipped': True}
        if w['prunable'] or not os.path.isdir(w['path']):
            return {'path': rel, 'missing': True}
        mod, unt, files = porcelain(w['path'])
        info = {'path': rel, 'modified': mod, 'untracked': unt, 'checks': checks(w['path'], files)}
        try:  # when the worktree last changed: its newest dirty file, or HEAD's reflog
            info['dirty_ts'] = max((os.lstat(os.path.join(w['path'], f)).st_mtime for f in files), default=None)
        except OSError:
            info['dirty_ts'] = None
        return info

    with cf.ThreadPoolExecutor(12) as ex:
        facts = {b: ex.submit(branch_facts, b, h, main_sha, main_tree, main_fp, remotes)
                 for b, h in heads.items() if b != 'main'}
        wtf = {w['branch']: ex.submit(wt_info, w) for w in wts if w['branch']}
        rows = []
        for b, h in heads.items():
            row = {'branch': b, **h}
            if b == 'main':
                row.update(ahead=0, behind=0, merged=None, push={r: {'ahead': 0, 'behind': 0} for r in ['main'] if remotes.get('main') == h['sha']})
                if 'main' in remotes and remotes['main'] != h['sha']:
                    o = git('rev-list', '--left-right', '--count', f"{remotes['main']}...{h['sha']}")[0].split()
                    row['push'] = {'main': {'ahead': int(o[1]), 'behind': int(o[0])}}
            else:
                row.update(facts[b].result())
            row['wt'] = wtf[b].result() if b in wtf else None
            rows.append(row)

    memory = None if args.no_memory else read_memory(args.memory, set(heads), wt_dirs)
    now = time.time()
    claims_by = {}
    for c in memory or []:
        claims_by.setdefault(c['branch'], []).append(c)
    for name, cs in claims_by.items():
        if name not in heads and any(c['status'] or c['hashes'] for c in cs):
            rows.append({'branch': name, 'missing': True, 'sha': '', 'ts': 0, 'subject': '', 'push': {},
                         'origin_sha': remotes.get(name), 'wt': None, 'ahead': None, 'behind': None,
                         'merge_named': merges_named(main_sha).get(name)})
    with cf.ThreadPoolExecutor(12) as ex:
        flags = {r['branch']: ex.submit(judge, r, claims_by.get(r['branch'], []), main_sha, remotes) for r in rows}
        for r in rows:
            r['claims'] = claims_by.get(r['branch'], [])
            r['flags'] = flags[r['branch']].result()

    for r in rows:
        wt = r['wt'] if r['wt'] and not r['wt'].get('skipped') and not r['wt'].get('missing') else None
        dirty = bool(wt and (wt['modified'] or wt['untracked']))
        parked = any('parked' in c['status'] for c in r['claims'])
        locked = bool(r['branch'] in by_branch and by_branch[r['branch']]['locked'])
        r['locked'] = locked
        r['moved_ts'] = reflog_ts(common, r['branch'])
        recent = max(r['ts'], r['moved_ts'] or 0, (wt or {}).get('dirty_ts') or 0) > now - args.days * DAY
        if r['branch'] == 'main':
            g = 'main'
        elif r.get('missing'):
            g = 'memory-only'
        elif parked and not (r['merged'] and not dirty):
            g = 'parked'
        elif locked or (recent and (dirty or not r['merged'] or r['merged'] == 'on main')):
            g = 'active'  # a locked worktree is in use; a fresh branch off main has no commits yet
        elif r['merged'] and not dirty:
            g = 'merged'
        else:
            g = 'stale'
        r['group'] = g
        r['age_days'] = round((now - r['ts']) / DAY, 1) if r['ts'] else None
        if g == 'merged':
            r['cleanup'] = ('branch -d' if r['merged'] in ('ancestor', 'on main') else 'branch -D (content-merged)') + \
                (f"; worktree {wt['path']} is clean, removable" if wt else
                 ('; worktree under .auberon (not read)' if r['wt'] and r['wt'].get('skipped') else ''))
    order = {g: i for i, g in enumerate(GROUPS)}
    rows.sort(key=lambda r: (order[r['group']], -r['ts'], r['branch']))
    return {'generated': dt.datetime.now().isoformat(timespec='seconds'), 'repo': root, 'top': top,
            'main': main_sha, 'origin_fetched': fetched, 'memory_dir': args.memory if memory is not None else None,
            'active_days': args.days, 'seconds': round(time.time() - t0, 2), 'rows': rows}


# ---------------------------------------------------------------- output

def cells(r, now):
    if r.get('missing'):
        return dict(ab='', state='no branch', last='', wt='', chk='', push='origin' if r.get('origin_sha') else '')
    ab = f"+{r['ahead']}/-{r['behind']}" if r['branch'] != 'main' else ''
    if r['branch'] == 'main':
        state = ''
    elif r['merged'] == 'ancestor':
        state = 'merged ' + (r.get('merge_commit') or '')[:7]
    elif r['merged'] == 'on main':
        state = 'on main'
    elif r['merged']:
        state = 'in main (' + r['merged'] + ')'
    elif r['clean']:
        state = 'clean merge'
    else:
        state = f"CONFLICT {len(r['conflicts'])}"
    wt = r['wt']
    if not wt:
        w = '-'
    elif wt.get('skipped'):
        w = 'auberon'
    elif wt.get('missing'):
        w = 'gone'
    elif r.get('locked') and not (wt['modified'] or wt['untracked']):
        w = 'locked'
    else:
        w = f"M{wt['modified']} U{wt['untracked']}" if wt['modified'] or wt['untracked'] else 'clean'
    chk = ''
    if wt and wt.get('checks'):
        cs = wt['checks']
        p = sum(c['result'] == 'PASS' for c in cs)
        f = len(cs) - p
        s = sum(bool(c['stale_by']) for c in cs)
        chk = f"P{p}" + (f" F{f}" if f else '') + (f" {s}old" if s else '')
    push = []
    for name, v in r['push'].items():
        tag = 'preview' if name.startswith('preview-') and name != r['branch'] else 'origin'
        push.append(tag + ('' if not v['ahead'] and not v['behind'] else f"+{v['ahead']}" if not v['behind']
                           else f"-{v['behind']}" if not v['ahead'] else f"+{v['ahead']}-{v['behind']}"))
    return dict(ab=ab, state=state, last=dt.date.fromtimestamp(r['ts']).isoformat() + ' ' + age(r['ts'], now).rjust(4),
                wt=w, chk=chk, push=','.join(dict.fromkeys(push)))


SHORT = {'not pushed': '!pushed', 'uncommitted': 'uncommit'}


def claim_short(r, short=False):
    st = []
    for c in r['claims']:
        st += [s for s in c['status'] if s not in st]
    return ','.join(SHORT.get(s, s) if short else s for s in st)


def terminal(board, width=160):
    now = time.time()
    cols = [('branch', 22), ('ahead/behind', 11), ('main', 15), ('last commit', 15), ('worktree', 8),
            ('checks', 12), ('origin', 9), ('memory says', 20)]
    fixed = sum(w for _, w in cols) + len(cols)
    subj_w = max(10, width - fixed - 1)
    hdr = ' '.join(n.ljust(w) for n, w in cols) + ' subject'
    out = []
    group = None
    for r in board['rows']:
        if r['group'] != group:
            group = r['group']
            n = sum(x['group'] == group for x in board['rows'])
            out += ['', f"== {GROUP_TITLE[group]}: {n}", hdr]
        c = cells(r, now)
        mem = ('! ' if r['flags'] else '') + claim_short(r, short=True)
        vals = [r['branch'], c['ab'], c['state'], c['last'], c['wt'], c['chk'], c['push'], mem]
        line = ' '.join((v[:w - 1] + '~' if len(v) > w else v).ljust(w) for v, (_, w) in zip(vals, cols))
        out.append(line + ' ' + r['subject'][:subj_w])
    out.append('')
    flags = [(r['branch'], f) for r in board['rows'] for f in r['flags']]
    out.append(f"Memory vs git ({len(flags)}):" if board['memory_dir'] else 'Memory notes: none found (column skipped)')
    for b, (kind, text) in flags:
        out += textwrap.wrap(f"{b}: [{kind}] {text}", width, initial_indent='  ', subsequent_indent='      ')
    conf = [r for r in board['rows'] if r.get('conflicts')]
    out.append(f"Conflict with main ({len(conf)}):")
    for r in conf:
        fs, line = r['conflicts'], f"  {r['branch']}: "
        for i, f in enumerate(fs):
            more = f' (+{len(fs) - i} more)'
            if i and len(line) + len(f) + 2 + len(more) > width:
                line += more
                break
            line += (', ' if i else '') + f
        out.append(line)
    clean = [r for r in board['rows'] if r.get('cleanup')]
    out.append(f"Cleanup candidates ({len(clean)}; nothing was removed):")
    for r in clean:
        out.append(f"  {r['branch']}: {r['cleanup']}")
    f = board['origin_fetched']
    out.append(f"origin refs as of {dt.datetime.fromtimestamp(f).strftime('%F %H:%M') if f else 'never'} "
               f"(--fetch to refresh); {len(board['rows'])} rows in {board['seconds']} s")
    return '\n'.join(out)


HTML_HEAD = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Branches</title>
<style>
body{font:13px/1.35 system-ui,sans-serif;margin:16px;color:#222;background:#fff}
table{border-collapse:collapse;width:100%}th,td{padding:3px 6px;border-bottom:1px solid #e4e4e4;text-align:left;vertical-align:top}
th{position:sticky;top:0;background:#f4f4f4;cursor:pointer;white-space:nowrap;user-select:none}
th.asc::after{content:" \\25B2"}th.desc::after{content:" \\25BC"}
td.n{text-align:right;font-variant-numeric:tabular-nums}code,.mono{font-family:ui-monospace,monospace;font-size:12px}
tr.flag td{background:#fff1e6}tr.flag td:first-child{box-shadow:inset 4px 0 #e8590c}
.g{display:inline-block;padding:0 6px;border-radius:8px;font-size:11px;background:#eee}
.g.active{background:#d3f9d8}.g.stale{background:#fff3bf}.g.parked{background:#e5dbff}.g.merged{background:#dbe4ff}
.g.memory-only{background:#ffe3e3}.g.main{background:#ced4da}
.bad{color:#c92a2a;font-weight:600}.ok{color:#2b8a3e}.dim{color:#888}.flags{color:#c2410c}
#bar{margin:8px 0;display:flex;gap:6px;flex-wrap:wrap;align-items:center}#bar button{font:inherit;padding:2px 9px;border:1px solid #bbb;background:#fafafa;border-radius:12px;cursor:pointer}
#bar button.on{background:#333;color:#fff;border-color:#333}details summary{cursor:pointer}
ul{margin:2px 0;padding-left:18px}.chk td{border:0;padding:0 6px 0 0}
td.nw{white-space:nowrap}
@media (prefers-color-scheme:dark){body{background:#1b1b1d;color:#ddd}th{background:#2a2a2e}th,td{border-color:#333}
tr.flag td{background:#3a2616}.g{color:#111}#bar button{background:#2a2a2e;color:#ddd;border-color:#555}}
</style></head><body>
"""

HTML_JS = """<script>
const rows=[...document.querySelectorAll('#t tbody tr')];let want=new Set(['all']);
document.querySelectorAll('#bar button').forEach(b=>b.onclick=()=>{
 document.querySelectorAll('#bar button').forEach(x=>x.classList.remove('on'));b.classList.add('on');
 const g=b.dataset.g;rows.forEach(r=>r.hidden=!(g==='all'||r.dataset.group===g||(g==='flag'&&r.classList.contains('flag'))||(g==='conflict'&&r.dataset.conflict)))});
document.querySelectorAll('#t th').forEach((th,i)=>th.onclick=()=>{
 const asc=!th.classList.contains('asc');document.querySelectorAll('#t th').forEach(x=>x.classList.remove('asc','desc'));
 th.classList.add(asc?'asc':'desc');const tb=document.querySelector('#t tbody');
 const key=r=>{const c=r.children[i];const v=c.dataset.v??c.textContent.trim();return v!==''&&!isNaN(v)?+v:v.toLowerCase()};
 rows.sort((a,b)=>{const x=key(a),y=key(b);return (x<y?-1:x>y?1:0)*(asc?1:-1)}).forEach(r=>tb.appendChild(r))});
</script>"""


def render_html(board):
    e = html.escape
    now = time.time()
    rows = board['rows']
    counts = {g: sum(r['group'] == g for r in rows) for g in GROUPS}
    nflag = sum(bool(r['flags']) for r in rows)
    nconf = sum(bool(r.get('conflicts')) for r in rows)
    f = board['origin_fetched']
    o = [HTML_HEAD, f"<h1 style='font-size:18px;margin:0'>Branches of {e(board['repo'])}</h1>",
         f"<p class=dim>Generated {e(board['generated'])} from git (main {board['main'][:7]}); origin refs as of "
         f"{dt.datetime.fromtimestamp(f).strftime('%F %H:%M') if f else 'never'}; active = a commit in the last "
         f"{board['active_days']} days or a dirty worktree. Memory: {e(board['memory_dir'] or 'not read')}. "
         f"Nothing here is committed: it is generated by <code>make branches</code>.</p><div id=bar>"
         f"<button class=on data-g=all>all {len(rows)}</button>"]
    o += [f"<button data-g={g}>{g} {counts[g]}</button>" for g in GROUPS if counts[g]]
    o += [f"<button data-g=flag>memory disagrees {nflag}</button><button data-g=conflict>conflicts {nconf}</button></div>"]
    o.append("<table id=t><thead><tr><th>group</th><th>branch</th><th>ahead</th><th>behind</th><th>main</th>"
             "<th>last commit</th><th>age (d)</th><th>subject</th><th>worktree</th><th>checks</th><th>origin</th>"
             "<th>memory says</th></tr></thead><tbody>")
    for r in rows:
        c = cells(r, now)
        cls = ' class=flag' if r['flags'] else ''
        conf = ' data-conflict=1' if r.get('conflicts') else ''
        state = e(c['state'])
        if r.get('conflicts'):
            state = f"<details><summary class=bad>{state}</summary><ul class=mono>" + \
                ''.join(f'<li>{e(x)}</li>' for x in r['conflicts']) + '</ul></details>'
        elif r.get('merge_commit') and r.get('merge_subject'):
            state = f"<span title='{e(r['merge_subject'])}'>{state}</span>"
        wt = r['wt']
        wcell = e(c['wt'])
        if wt and wt.get('path'):
            wcell = f"<span title='{e(wt['path'])}'>{wcell}</span><br><span class='dim mono'>{e(wt['path'])}</span>"
        chk = ''
        if wt and wt.get('checks'):
            chk = f"<details><summary>{e(c['chk'])}</summary><table class=chk>" + ''.join(
                f"<tr><td class={'ok' if x['result'] == 'PASS' else 'bad'}>{x['result']}</td><td class=mono>"
                f"{e(x['dir'].split('/')[0])}/{e(x['name'])}</td><td class=dim>{e(x['config'])}</td><td>"
                f"{dt.datetime.fromtimestamp(x['ts']).strftime('%m-%d %H:%M')}</td><td>"
                f"{'<span class=flags>old: ' + e(x['stale_by']) + ' newer</span>' if x['stale_by'] else 'current'}</td>"
                f"<td class='dim mono'>{e(x['verdict'])}</td></tr>" for x in wt['checks']) + '</table></details>'
        mem = ''
        if r['claims']:
            mem = f"<details><summary>{e(claim_short(r) or '(no status word)')}</summary><ul>" + ''.join(
                f"<li><span class=dim>{e(cl['note'])}{' index' if cl['source'] == 'index' else ''} {e(cl['date'] or '')}"
                f":</span> {e(cl['text'])}</li>" for cl in r['claims']) + '</ul></details>'
        if r['flags']:
            mem += '<ul class=flags>' + ''.join(f"<li><b>{e(k)}</b> {e(t)}</li>" for k, t in r['flags']) + '</ul>'
        if r.get('cleanup'):
            mem += f"<div class=dim>cleanup: {e(r['cleanup'])}</div>"
        o.append(f"<tr{cls}{conf} data-group={r['group']}><td><span class='g {r['group']}'>{r['group']}</span></td>"
                 f"<td class='mono nw'><b>{e(r['branch'])}</b><br><span class=dim>{e(r['sha'][:7])}</span></td>"
                 f"<td class=n>{'' if r['ahead'] is None else r['ahead']}</td>"
                 f"<td class=n>{'' if r['behind'] is None else r['behind']}</td><td>{state}</td>"
                 f"<td data-v={r['ts']}>{e(c['last'][:10])}</td><td class=n>{'' if r['age_days'] is None else r['age_days']}</td>"
                 f"<td title='{e(r['subject'])}'>{e(r['subject'][:90] + ('…' if len(r['subject']) > 90 else ''))}</td><td>{wcell}</td><td>{chk}</td><td>{e(c['push'])}</td><td>{mem}</td></tr>")
    o.append('</tbody></table>' + HTML_JS + '</body></html>')
    return '\n'.join(o)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--json', action='store_true', help='print the board as JSON instead of the table')
    ap.add_argument('--html', metavar='PATH', help='also write the HTML board there')
    ap.add_argument('--days', type=float, default=7, help='a commit within this many days makes a branch active (7)')
    ap.add_argument('--fetch', action='store_true', help='git fetch --prune origin first')
    ap.add_argument('--no-memory', action='store_true', help="don't read the memory notes")
    ap.add_argument('--memory', help='the memory notes directory (default: ~/.claude/projects/<repo path>/memory)')
    ap.add_argument('--width', type=int, default=160)
    args = ap.parse_args()
    if not args.memory:
        root = worktrees()[0]['path']
        args.memory = os.path.expanduser('~/.claude/projects/' + root.replace('/', '-').replace('.', '-') + '/memory')
    board = build(args)
    if args.html:
        os.makedirs(os.path.dirname(os.path.abspath(args.html)), exist_ok=True)
        with open(args.html, 'w') as fh:
            fh.write(render_html(board))
    if args.json:
        json.dump(board, sys.stdout, indent=1)
        print()
    else:
        print(terminal(board, args.width))
        if args.html:
            print(f'HTML: {os.path.relpath(os.path.abspath(args.html), board["repo"])}')


if __name__ == '__main__':
    main()
