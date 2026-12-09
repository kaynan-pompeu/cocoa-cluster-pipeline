#!/usr/bin/env python3
"""Status of every run, from the local copy made by fetch_results.py (run that first for up-to-date numbers).

    python status.py            table in the terminal + posteriors/jobs_table.md (with the SLURM history)
    python status.py --short    terminal table only

Columns: run name (= YAML path without .yaml), sampler, chains, samples, R-1 (MCMC), converged, last update,
last SLURM outcome. "converged = no" with a last outcome that is not "running" means: resubmit it
(python submit_jobs.py --unconverged)."""
import argparse
import glob
import os
import re
from datetime import datetime

import common as C


def parse_date(text):
    text = re.sub(r' [-+]\d\d(\d\d)? | [A-Z]{2,5} ', ' ', ' ' + text.strip() + ' ').strip()
    for fmt in ('%a %b %d %H:%M:%S %Y', '%Y-%m-%dT%H:%M:%S'):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    return None


def history(cfg):
    """run name -> list of SLURM tasks (job, node, start, end, outcome), from the logs"""
    out = {}
    for f in glob.glob(os.path.join(C.local_dir(cfg, 'logs'), '*.out')):
        text = open(f, errors='replace').read()
        err = open(f[:-4] + '.err', errors='replace').read() if os.path.exists(f[:-4] + '.err') else ''
        m = re.search(r'Job (\S+) on (\S+) at (.+?): \S*?/yamls/(\S+)\.yaml', text)
        if not m:
            continue
        start = parse_date(m.group(3))
        end, outcome = None, 'running (or not fetched yet)'
        e = re.search(r'Job ended at (.+)', text)
        t = re.search(r'CANCELLED AT (\S+) DUE TO TIME LIMIT', err + text)
        c = re.search(r'CANCELLED AT (\S+)', err + text)
        if e:
            end = parse_date(e.group(1))
        if re.search(r'The run has converged|PolyChord.*finished|Finished sampling', text):
            outcome = 'finished'
        elif t:
            end, outcome = parse_date(t.group(1)), 'time limit'
        elif c:
            end, outcome = parse_date(c.group(1)), 'cancelled'
        elif 'unable to find the specified executable' in err or 'command not found' in err:
            outcome = 'failed at start (environment)'
        elif re.search(r'Traceback|LoggedError|Error', err) and e:
            outcome = 'error (see %s)' % os.path.basename(f[:-4] + '.err')
        elif e:
            outcome = 'ended'
        out.setdefault(m.group(4), []).append(dict(job=m.group(1), node=m.group(2), start=start, end=end,
                                                   outcome=outcome))
    for v in out.values():
        v.sort(key=lambda s: s['start'] or datetime.min)
    return out


def fmt(d):
    return d.strftime('%d/%m %H:%M') if d else '…'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--short', action='store_true')
    a = ap.parse_args()
    cfg = C.config()
    runs = C.runs(cfg)
    hist = history(cfg)
    names = sorted(set(runs) | set(hist))
    if not names:
        print('nothing here yet: python fetch_results.py')
        return
    rows = []
    for n in names:
        p = runs.get(n)
        nch, ns, r, conv, when = C.status(p) if p else (0, 0, '-', '-', '-')
        s = C.sampler(p) if p else '?'
        last = hist[n][-1]['outcome'] if n in hist else '-'
        rows.append((n, s, nch, ns, r, conv, when, last))
    w = max(len(r[0]) for r in rows)
    print('%-*s %-9s %6s %9s %10s %9s  %-16s  %s' % (w, 'run', 'sampler', 'chains', 'samples', 'R-1', 'converged',
                                                   'last update', 'last SLURM task'))
    for r in rows:
        print('%-*s %-9s %6d %9d %10s %9s  %-16s  %s' % ((w,) + r))
    nconv = sum(1 for r in rows if r[5] == 'yes')
    print('(%d runs, %d converged)' % (len(rows), nconv))
    if a.short:
        return
    fetched = os.path.join(C.local_dir(cfg, 'chains'), 'last_fetch.txt')
    fetched = open(fetched).read().strip() if os.path.exists(fetched) else '?'
    md = ['# Runs', '', 'Made by `python status.py` from the local copy of the cluster files (last fetch: %s).' % fetched,
          '', '| Run | Sampler | Model params | Chains / samples | R−1 | Converged | Last update | SLURM tasks (job, start → end, outcome) |',
          '|---|---|---|---|---|---|---|---|']
    for (n, s, nch, ns, r, conv, when, last) in rows:
        model = ', '.join(C.classify(runs[n])[0]) if n in runs else ''
        h = '; '.join('%s (%s → %s, %s)' % (t['job'], fmt(t['start']), fmt(t['end']), t['outcome'])
                      for t in hist.get(n, []))
        md.append('| `%s` | %s | %s | %s | %s | %s | %s | %s |' % (n, s, model or '— (reference)', '%d / %d' % (nch, ns),
                                                              r, '**yes**' if conv == 'yes' else conv, when, h))
    out = os.path.join(C.local_dir(cfg, 'posteriors'), 'jobs_table.md')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w') as fh:
        fh.write('\n'.join(md) + '\n')
    print('table with the SLURM history:', os.path.relpath(out))


if __name__ == '__main__':
    main()
