#!/usr/bin/env python3
"""Copy the results from the cluster (only new or changed files), then redraw the default posterior plots.

    python fetch_results.py              chains/ and logs/ from the cluster, then status + default plots
    python fetch_results.py --no-plot    only copy (and show the status)
    python fetch_results.py --skip-raw   leave out PolyChord *_raw/ folders (large)

Nothing on the cluster is changed or deleted. Asks the cluster password once."""
import argparse
import os
import subprocess
import sys
import time

import common as C


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--no-plot', action='store_true')
    ap.add_argument('--skip-raw', action='store_true')
    a = ap.parse_args()
    cfg = C.config()
    for key in ('chains', 'logs'):
        dst = C.local_dir(cfg, key)
        os.makedirs(dst, exist_ok=True)
        print('%s -> %s' % (C.remote(cfg, key), dst), flush=True)
        p = C.rsync(cfg, ['-a', '--update', '--human-readable', '--info=stats1'] +
                    (['--exclude=*_raw/'] if a.skip_raw else []) + [C.remote(cfg, key) + '/', dst + '/'])
        if p.returncode not in (0, 23, 24):        # 23/24: some files vanished/missing (e.g. no logs yet)
            sys.exit('rsync failed (password, connection, or nothing on the cluster yet?)')
    with open(os.path.join(C.local_dir(cfg, 'chains'), 'last_fetch.txt'), 'w') as fh:
        fh.write(time.strftime('%Y-%m-%d %H:%M:%S') + '\n')
    py = sys.executable
    subprocess.run([py, os.path.join(C.ROOT, 'status.py')])
    if not a.no_plot:
        subprocess.run([py, os.path.join(C.ROOT, 'posteriors', 'plot_posteriors.py')])


if __name__ == '__main__':
    main()
