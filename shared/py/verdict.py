# verdict.py — the one pass/fail format every check prints (shared/README.md#passfail; verdict.js is the same in
# JavaScript). One line per check, `PASS name: detail` or `FAIL name: detail`, then a last line `PASS n/n` (exit 0)
# or `FAIL k of n: names` (exit 1); no case at all is `FAIL 0 of 0: nothing was checked` (exit 1).
#   from verdict import Verdict      (sys.path: shared/py)
#   v = Verdict(); v.ok('prog.js', got == want, f'{steps} steps'); ...; v.done()
# quiet=True prints only the failures and the last line (for checks with hundreds of cases).
import sys

PASS_RE = r'^PASS ([1-9][0-9]*)/\1$'


class Verdict:
    def __init__(self, quiet=False):
        self.n, self.fails, self.quiet = 0, [], quiet

    def ok(self, name, cond, detail=''):
        self.n += 1
        if not cond or not self.quiet:
            print(f"{'PASS' if cond else 'FAIL'} {name}{': ' + detail if detail else ''}", flush=True)
        if not cond:
            self.fails.append(name)
        return bool(cond)

    def summary(self):
        if not self.n:
            return 'FAIL 0 of 0: nothing was checked'
        if not self.fails:
            return f'PASS {self.n}/{self.n}'
        more = ', …' if len(self.fails) > 10 else ''
        return f"FAIL {len(self.fails)} of {self.n}: {', '.join(map(str, self.fails[:10]))}{more}"

    def done(self):
        print(self.summary(), flush=True)
        sys.exit(1 if self.fails or not self.n else 0)
