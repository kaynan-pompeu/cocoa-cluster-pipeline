#!/usr/bin/env python3
"""Send YAMLs from yamls/ (edited here) to the cluster, together with the SLURM script run_slurm.sh.

    python push_yamls.py                     all YAMLs in yamls/
    python push_yamls.py lcdm/bao.yaml mcmc  only these files / folders / globs ('mcmc/*/cmb*.yaml')
    python push_yamls.py --yes               do not ask for confirmation

What it does
  1. writes the files to a temporary folder as they must be on the cluster: `output:` is set to
     <workdir>/chains/<yaml path without .yaml>/<name> (so fetch_results.py and the plots find the results),
     and the path of this folder is changed to its cluster path if it appears in the YAML. Files here are NOT changed.
  2. compares with the cluster (by content) and lists what is new / changed. A changed YAML whose run already has
     chains on the cluster is flagged: Cobaya refuses to resume (-r) a run whose YAML changed.
  3. after you confirm, copies them. Replaced cluster files are kept as <file>.backup_<date>; nothing is deleted."""
import argparse
import os
import shutil
import sys
import tempfile
import time

import common as C


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('paths', nargs='*', help='YAMLs, folders or globs inside yamls/ (default: all)')
    ap.add_argument('--yes', action='store_true', help='do not ask for confirmation')
    a = ap.parse_args()
    cfg = C.config()
    rel = C.find_yamls(cfg, a.paths)
    if not rel:
        sys.exit('no YAML in %s' % C.local_dir(cfg, 'yamls'))
    stage = tempfile.mkdtemp(prefix='push_yamls_')
    try:
        for f in rel:
            dst = os.path.join(stage, 'yamls', f)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, 'w') as fh:
                fh.write(C.staged_text(cfg, f))
        with open(os.path.join(stage, 'run_slurm.sh'), 'w') as fh:
            fh.write(C.slurm_script(cfg))
        os.chmod(os.path.join(stage, 'run_slurm.sh'), 0o755)

        # make sure the work folder exists on the cluster
        target = C.remote(cfg)
        path = target.split(':', 1)[-1]
        p = C.ssh(cfg, 'mkdir -p "%s/yamls" "%s/logs" "%s/jobs"' % ((path,) * 3))
        if p.returncode != 0:
            sys.exit('cannot reach the cluster folder %s\n%s' % (target, p.stderr))
        args = ['-r', '--checksum', '--itemize-changes', '--out-format=%i %n', '--backup',
                '--suffix=.backup_' + time.strftime('%Y%m%d-%H%M'), stage + '/', target + '/']
        dry = C.rsync(cfg, ['--dry-run'] + args, capture=True)
        if dry.returncode != 0:
            sys.exit('rsync failed (password or connection?)')
        todo = [line.split(None, 1) for line in dry.stdout.splitlines() if line[:2] in ('<f', '>f')]
        if not todo:
            print('the cluster already has these %d YAMLs (and run_slurm.sh): nothing to send' % len(rel))
            return
        changed = [n[len('yamls/'):] for flag, n in todo if flag[2] != '+' and n.startswith('yamls/')]
        running = set()
        if changed:
            outs = ' '.join('"%s.updated.yaml"' % C.output_prefix(cfg, n) for n in changed)
            q = C.ssh(cfg, '%s && ls -1 %s 2>/dev/null' % (C.cd_cocoa(cfg), outs))
            have = set(q.stdout.split())
            running = {n for n in changed if C.output_prefix(cfg, n) + '.updated.yaml' in have}
        print('to %s' % target)
        for flag, n in todo:
            note = '   <- already has chains: resume (-r) will fail, change its name or delete the chains' \
                if n[len('yamls/'):] in running else ''
            print('  %-8s %s%s' % ('new' if flag[2] == '+' else 'changed', n, note))
        if not a.yes and input('send %d file(s)? [y/N] ' % len(todo)).strip().lower() != 'y':
            print('nothing sent')
            return
        if C.rsync(cfg, args, capture=True).returncode != 0:
            sys.exit('rsync failed')
        print('sent. Replaced cluster files were kept as <file>.backup_<date>.')
        print('next: python submit_jobs.py <yamls>')
    finally:
        shutil.rmtree(stage)


if __name__ == '__main__':
    main()
