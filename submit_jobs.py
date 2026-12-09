#!/usr/bin/env python3
"""Submit YAMLs (already sent with push_yamls.py) to SLURM on the cluster: one array task per YAML.

    python submit_jobs.py lcdm/bao.yaml mcmc/cmb.yaml     these YAMLs (files, folders or globs inside yamls/)
    python submit_jobs.py mcmc                            every YAML in yamls/mcmc/
    python submit_jobs.py --unconverged                   resubmit the MCMC runs that have not converged
                                                          (as seen in the last fetch_results.py)
    python submit_jobs.py ... --dry-run                   show what would be submitted, submit nothing

Each submission writes its own job list on the cluster (jobs/jobs_<date>.txt, line i = YAML of array task i),
so adding or removing YAMLs never changes what an already submitted (pending) task will run.
Before submitting, it checks that the cluster has exactly the YAML you have here (else: run push_yamls.py).
Resubmitting a run continues its chains (Cobaya -r). Submissions are recorded in submissions.txt."""
import argparse
import os
import re
import sys
import time

import common as C


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('paths', nargs='*', help='YAMLs, folders, globs or run names inside yamls/')
    ap.add_argument('--unconverged', action='store_true', help='all MCMC runs fetched here that have not converged')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--yes', action='store_true', help='do not ask for confirmation')
    a = ap.parse_args()
    cfg = C.config()
    rel = C.find_yamls(cfg, a.paths) if a.paths else []
    if a.unconverged:
        ydir = C.local_dir(cfg, 'yamls')
        for name, p in C.runs(cfg).items():
            if C.sampler(p) == 'mcmc' and C.status(p)[3] != 'yes':
                if os.path.exists(os.path.join(ydir, name + '.yaml')):
                    rel.append(name + '.yaml')
                else:
                    print('  skipped %s: no yamls/%s.yaml here' % (name, name))
    rel = sorted(set(rel))
    if not rel:
        sys.exit('nothing to submit (give YAMLs, folders, or --unconverged)')

    # the cluster must have the same YAMLs (as push_yamls.py writes them)
    w = C.remote_workdir(cfg)
    q = C.ssh(cfg, '%s && cd %s/yamls && md5sum %s 2>/dev/null' % (C.cd_cocoa(cfg), w, ' '.join('"%s"' % r for r in rel)))
    remote = {}
    for line in q.stdout.splitlines():
        h, f = line.split(None, 1)
        remote[f.strip()] = h
    if q.returncode not in (0, 1) and not remote:
        sys.exit('cannot reach the cluster:\n' + q.stderr)
    bad = [r for r in rel if remote.get(r) != C.md5(C.staged_text(cfg, r))]
    if bad:
        print('the cluster does not have the current version of:')
        for r in bad:
            print('  ', r, '(missing)' if r not in remote else '(different)')
        sys.exit('run first:  python push_yamls.py ' + ' '.join(bad))

    name = 'jobs_%s.txt' % time.strftime('%Y%m%d-%H%M%S')
    print('%d run(s), job list jobs/%s:' % (len(rel), name))
    for i, r in enumerate(rel, 1):
        print('  task %-3d %s' % (i, r))
    cmd = '%s && mkdir -p %s/jobs %s/logs && cat > %s/jobs/%s && sbatch --array=1-%d --export=ALL,JOBS=jobs/%s %s/run_slurm.sh' \
        % (C.cd_cocoa(cfg), w, w, w, name, len(rel), name, w)
    if a.dry_run:
        print('dry run, would execute on the cluster:\n  ' + cmd)
        return
    if not a.yes and input('submit? [y/N] ').strip().lower() != 'y':
        print('nothing submitted')
        return
    p = C.ssh(cfg, cmd, stdin='\n'.join(rel) + '\n')
    print(p.stdout.strip() or p.stderr.strip())
    m = re.search(r'Submitted batch job (\d+)', p.stdout)
    if not m:
        sys.exit('submission failed')
    with open(os.path.join(C.ROOT, 'submissions.txt'), 'a') as fh:
        fh.write('%s  job %s  jobs/%s\n' % (time.strftime('%Y-%m-%d %H:%M'), m.group(1), name))
        for i, r in enumerate(rel, 1):
            fh.write('    %s_%d  %s\n' % (m.group(1), i, r))
    print('recorded in submissions.txt. Follow with:  ssh %s squeue -u $USER   |   python fetch_results.py'
          % (C.host(cfg) or 'localhost'))


if __name__ == '__main__':
    main()
