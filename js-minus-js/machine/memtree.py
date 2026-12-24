"""memtree.py — RAM for the CSS VMs: remembered-size leaves written through a decode tree.

Each leaf is a content-visibility: hidden element whose remembered width is the word (+ WOFF); a write makes it
visible with width = data until the next write on that channel, so its remembered size updates at the frame end.

The tree keeps per-pass style work off the leaves. Its root sits outside #cpu (so the registers and the wall
clock don't inherit into it) and gets the write channels from its own non-inherited copies of the wa/wd
registers (same view timelines, declared in a timeline-scope on body). Level l turns parity-X properties into
parity-Y ones for its digit of the cell index; a node off the write path computes constants, so restyling stops
one level below it. Measured on the font CPU: style+layout per pass 70 ms -> ~20 ms.

Banks: css()/html() take a prefix; each bank is its own tree over its own cells with its own channels
(register names wa{prefix}{c}/wd{prefix}{c}); leaves keep their global anchor names --c{index}.

Sparse: below one tree level the leaves are wrapped in groups (GROUP leaves each) that are display: none until a write
reaches them. The group node latches --live with a transition (0 s to take a write, a 1,000,000 s delay to hold it), and
its wrapper child is shown by it. Blink restyles a whole subtree whenever an inherited property changes above it (every
write pass here), merges every rendered anchor into the containing block's anchor query on each layout pass, and walks
every child of a laid-out block; hidden groups cost none of that, so the page's per-pass cost follows the cells the
program has touched, not the RAM size. A hidden cell has no anchor, and the read ports fall back to 0: unwritten RAM.
Cells the page needs from the start (the console, and the static areas on a page without a compile chain) are in
groups that are live from the start.
"""
import os
import ffox
GROUP = int(os.environ.get("MEMGROUP", 256))    # leaves per group (words of one bank: 4 x this of address space); 256 measured best

def group_level(R):
    """the tree level whose nodes become groups: the deepest level with at least GROUP leaves below it"""
    S = _strides(R)
    return max([l for l in range(len(R)) if S[l] >= GROUP] or [0])

def radix(n):
    r = []
    while n % 4 == 0 and n > 4: r.append(4); n //= 4
    return [n] + r

def _strides(R):
    S = [1] * len(R)
    for l in range(len(R) - 2, -1, -1): S[l] = S[l + 1] * R[l + 1]
    return S

def css(CH, wregs, n, WOFF, prefix='', ni=False, unit=1):
    """CH: channel letters; wregs: {name: (H, OFF)} for wa{prefix}*/wd{prefix}*; n: cells in this tree. unit: a leaf's px per 1 of its word.
    Returns (props, rules).
    ni: the trees' properties don't inherit; each node takes its parent's parity by explicit inherit, so a node whose
    computed values didn't change stops the restyle at its children (ENGINE_NOTES 87)."""
    R = radix(n); D = len(R); S = _strides(R); p = prefix
    inh = "false" if ni else "true"
    reg = lambda nm, inh: f'@property --{nm} {{ syntax: "<integer>"; inherits: {inh}; initial-value: 0; }}'
    props = [reg(f"m{nm}", "false") for nm in wregs]
    # Chrome (IFS): a channel is its cell + 1 (--a, 0: idle or not this way) and its word (--d), and an if() tests --a first: most of a
    # node's channels are idle, and the test skips their arithmetic (Firefox has no if(): an enable, --e, times the rest)
    IFS = not ffox.ON; VS = "ad" if IFS else "ead"
    props += [reg(f"{x}{p}{c}{P}", inh) for c in CH for P in "AB" for x in VS]
    def take(P, cell=False):
        """ni: a node's explicit inherit of its parent's parity P (a leaf takes the write enables and data only)"""
        if not ni: return ""
        return " ".join(f"--{x}{p}{c}{P}: inherit;" for c in CH for x in ("ed" if cell and not IFS else VS))
    out = [f"@keyframes m-{nm} {{ from {{ --m{nm}: {H - OFF}; }} to {{ --m{nm}: {-1 - OFF}; }} }}" for nm, (H, OFF) in wregs.items()]
    # (FF: and a clock. Firefox doesn't tick an animation of custom properties alone on an element out of view, as the root is (bugs/firefox-custom-property-throttled.html); a frame's second
    # style pass takes what the first pass exported all the same, but what the second exports would wait for the tree's next word from a first pass,
    # and be lost if its channel got another before. An animation that can change the layout ticks every frame, and the root's others with it. --mrun: paused, set by the
    # page while Run is off)
    names, tls, dur = [f"m-{nm}" for nm in wregs], ["--" + nm for nm in wregs], "auto"
    if ffox.ON: names.append("m-clock"); tls.append("auto"); dur = ", ".join(["auto"] * len(wregs) + ["100s"]) + "; animation-iteration-count: " + ", ".join(["1"] * len(wregs) + ["infinite"]) + "; animation-play-state: " + ", ".join(["running"] * len(wregs) + ["var(--mrun, running)"])
    out.append(f"#mem{p} {{ animation-name: " + ", ".join(names) + "; animation-timeline: " + ", ".join(tls) +
               f"; animation-duration: {dur}; animation-timing-function: linear; animation-fill-mode: both;\n  " +
               " ".join(f"--a{p}{c}A: var(--mwa{p}{c}); --d{p}{c}A: var(--mwd{p}{c});" if IFS else f"--e{p}{c}A: min(1, var(--mwa{p}{c})); --a{p}{c}A: max(0, calc(var(--mwa{p}{c}) - 1)); --d{p}{c}A: var(--mwd{p}{c});" for c in CH) + " }")
    for l in range(D):
        X, Y = ("A", "B") if l % 2 == 0 else ("B", "A")
        decl = []
        for c in CH:
            if IFS:
                a = f"var(--a{p}{c}{X})"; at = f"({a} - 1)" if S[l] == 1 else f"round(down, ({a} - 1) / {S[l]})"
                decl.append(f"--a{p}{c}{Y}: if(style(--a{p}{c}{X}: 0): 0; else: calc({a} * (1 - min(1, abs({at if l == 0 else f'mod({at}, {R[l]})'} - var(--dg))))));"
                            f" --d{p}{c}{Y}: if(style(--a{p}{c}{Y}: 0): 0; else: var(--d{p}{c}{X}));")
                continue
            dig = f"mod(round(down, var(--a{p}{c}{X}) / {S[l]}), {R[l]})"
            decl.append(f"--e{p}{c}{Y}: calc(var(--e{p}{c}{X}) * (1 - min(1, max({dig} - var(--dg), var(--dg) - {dig}))));"
                        f" --a{p}{c}{Y}: calc(var(--e{p}{c}{Y}) * var(--a{p}{c}{X})); --d{p}{c}{Y}: calc(var(--e{p}{c}{Y}) * var(--d{p}{c}{X}));")
        out.append(f".L{p}_{l} {{ {take(X)} {' '.join(decl)} }}")
    Z = "B" if D % 2 == 1 else "A"
    wv = " + ".join(f"var(--e{p}{c}{Z}) * var(--d{p}{c}{Z})" for c in CH)
    if ffox.ON:     # (a leaf's enables are its parent's, .w's: a style query asks those)
        out.append(f".cell{p} {{ {take(Z, cell=True)} --wv: calc({wv}); }} @container " + " or ".join(f"style(--e{p}{c}{Z}: 1)" for c in CH) +
                   f" {{ .cell{p} {{ content-visibility: visible; width: calc((var(--wv) + {WOFF}) * 1px); }} }}")
    else: out.append(f".cell{p} {{ {take(Z, cell=True)} --hit: min(1, " + " + ".join(f"var(--a{p}{c}{Z})" for c in CH) + "); --wv: calc(" + " + ".join(f"var(--d{p}{c}{Z})" for c in CH) + ");\n"
               f"  content-visibility: if(style(--hit: 1): visible; else: hidden);"
               f" width: if(style(--hit: 1): calc((var(--wv) + {WOFF}) * {unit}px); else: fit-content); }}")
    # groups: the node at level G sees a write to its subtree as one of its own channel enables; the latch holds it forever
    G = group_level(R); YG = "B" if G % 2 == 0 else "A"
    # (min: two channels may reach the group in one pass, and display: if(style(--live: 1)) must still match)
    if ni: out.append(f".gc{p} {{ {take(YG)} }}")     # the group's wrapper passes the group node's parity on
    if ffox.ON:     # (Firefox starts no transition for a change inherited from an animation, and the channels are animations. It does for a style
        # query's: the latch is on a box of its own between the group node and its wrapper, that asks the group node)
        out.append(f".g{p} {{ {take(YG)} --live: 0; transition: --live 0s 1000000s; }} @container " + " or ".join(f"style(--e{p}{c}{YG}: 1)" for c in CH) +
                   f" {{ .g{p} {{ --live: 1; transition: none; }} }}")
    else:
        out.append(f".g{p} {{ --wnow: min(1, calc(" + " + ".join(f"var(--a{p}{c}{YG})" for c in CH) + ")); --live: var(--wnow);"
                   f" transition: --live 0s calc((1 - var(--wnow)) * 1000000s); }}")
    return props, out

def html(ram, cells, WOFF, prefix='', live=None, box=None, unit=1):
    """cells: global RAM indices in this tree, in tree order (leaf i of the tree = cells[i]). live: cells whose groups are
    rendered from the start (None: all groups; a set: only the groups holding one of these).
    Leaf i is the anchor --c<cell>, or, with box, box(cell, its classes, the leaf element)."""
    R = radix(len(cells)); D = len(R); S = _strides(R); p = prefix; G = group_level(R)
    leaf = lambda i, cls: box(cells[i], f"w{cls}", f'<i class="cell cell{p} c{cells[i]}" style="contain-intrinsic-size: auto {(ram[cells[i]] + WOFF) * unit}px"></i>') if box else (f'<div class="w{cls}" style="anchor-name: --c{cells[i]}"><i class="cell cell{p} c{cells[i]}" '
                           f'style="contain-intrinsic-size: auto {ram[cells[i]] + WOFF}px"></i></div>')
    def tree(l, base):
        if l == D - 1: return "".join(leaf(base + x, f" L{p}_{l} d{x}") for x in range(R[l]))
        if l == G:
            out = []
            for x in range(R[l]):
                b = base + x * S[l]; lv = live is None or any(cells[i] in live for i in range(b, min(b + S[l], len(cells))))
                if ffox.ON: out.append(f'<div class="tn L{p}_{l} d{x}"><div class="tn gn g{p}{" glive" if lv else ""}"><div class="gc gc{p}">' + tree(l + 1, b) + "</div></div></div>")
                else: out.append(f'<div class="tn gn L{p}_{l} d{x} g{p}{" glive" if lv else ""}"><div class="gc gc{p}">' + tree(l + 1, b) + "</div></div>")
            return "".join(out)
        return "".join(f'<div class="tn L{p}_{l} d{x}">' + tree(l + 1, base + x * S[l]) + "</div>" for x in range(R[l]))
    return f'<div id="mem{p}" class="mem">\n' + tree(0, 0) + '\n</div>\n'

def shared():
    """Rules every tree uses (emit once)."""
    reg = lambda nm: f'@property --{nm} {{ syntax: "<integer>"; inherits: false; initial-value: 0; }}'
    return ([reg(nm) for nm in ("dg", "hit", "wv", "wnow")] + ['@property --live { syntax: "<integer>"; inherits: true; initial-value: 0; }'],
            (["@keyframes m-clock { from { min-height: 0; } to { min-height: 0.01px; } }"] if ffox.ON else []) + [f".d{x} {{ --dg: {x}; }}" for x in range(16)] + [".tn { display: contents; }", ".tn.gn { display: block; height: 0; }",   # a group node has a box: its --live transition (the latch) must run
             ".tn.glive { --live: 1; transition: none; }",   # two classes: wins over the per-bank .g<p> rule; no latch delay on the initial 0 -> 1
                                                           ".gc { display: if(style(--live: 1): contents; else: none); }"])

def scope(names):
    return "body { timeline-scope: " + ", ".join("--" + n for n in names) + "; }"
