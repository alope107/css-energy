# regcount.py dir: pages with K unused registered properties (inherits INH) and 20 elements restyling every frame
# (an animated --t on a parent, explicitly inherited by 20 children that compute 5 calc()s from it), for
# experiments/regcount.js: does an element's restyle cost grow with the page's registered property count?
import sys, os
d = sys.argv[1]
for K in (0, 3000, 12000):
    for inh in ('false', 'true'):
        for init in ('0', 'none'):
            if K == 0 and (inh, init) != ('false', '0'):
                continue
            regs = ''.join(f"@property --z{k}{{syntax:'<number>';inherits:{inh};initial-value:0}}" if init == '0' else
                           f"@property --z{k}{{syntax:'*';inherits:{inh}}}" for k in range(K))
            css = (regs + "@property --t{syntax:'<number>';inherits:false;initial-value:0}"
                   "@property --a{syntax:'<number>';inherits:false;initial-value:0}"
                   "@keyframes k{to{--t:100}}#p{animation:k 10s linear infinite}#p>i{display:block;--t:inherit;"
                   + ''.join(f'--a{j}:calc(var(--t) * {j + 1});' for j in range(5)) + 'width:calc(var(--t) * 1px)}')
            html = f'<!doctype html><style>{css}</style><div id=p>' + '<i></i>' * 20 + '</div>'
            open(os.path.join(d, f'r{K}_{inh}_{init}.html'), 'w').write(html)
