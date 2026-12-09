"""Shared helpers: configuration, paths, ssh/rsync to the cluster, YAML staging, run discovery.

Nothing here is model specific. The scripts of this folder (push_yamls.py, submit_jobs.py, fetch_results.py,
status.py, posteriors/plot_posteriors.py) all import it."""
import glob
import hashlib
import os
import re
import subprocess
import sys

import yaml

ROOT = os.path.dirname(os.path.abspath(__file__))           # this folder = the work folder
CONFIG = os.path.join(ROOT, 'config.yaml')
SSH_OPTS = ['-o', 'ControlMaster=auto', '-o', 'ControlPath=~/.ssh/cm-%C', '-o', 'ControlPersist=300']

# Parameters that are standard cosmology (never "model" parameters). Anything else that is sampled and is not a
# likelihood nuisance parameter is treated as a parameter of the model being tested.
STANDARD = {'H0', 'h', 'omegabh2', 'omegach2', 'ombh2', 'omch2', 'omegab', 'omegac', 'omegam', 'omegal', 'omegak',
            'omk', 'logA', 'As', 'ns', 'nrun', 'tau', 'mnu', 'nnu', 'num_massive_neutrinos', 'cosmomc_theta',
            'theta_MC_100', 'thetastar', 'theta_s_100', 'theta_s_1e2', 'YHe', 'yheused', 'zrei', 'sigma8', 'S8',
            'rdrag', 'Alens', 'r'}


# ---------------------------------------------------------------------------------------------- configuration
def config():
    if not os.path.exists(CONFIG):
        sys.exit('config.yaml not found. Copy the template and edit it:\n    cp %s %s'
                 % (os.path.join(ROOT, 'config.example.yaml'), CONFIG))
    with open(CONFIG) as fh:
        cfg = yaml.safe_load(fh) or {}
    cfg.setdefault('cluster', {})
    cfg.setdefault('slurm', {})
    cfg.setdefault('local', {})
    return cfg


def local_dir(cfg, key):
    """local folders (yamls, chains, logs, posteriors), relative to this folder unless absolute"""
    default = {'yamls': 'yamls', 'chains': 'chains', 'logs': 'logs', 'posteriors': 'posteriors'}[key]
    return os.path.join(ROOT, cfg['local'].get(key) or default)


def local_cocoa_root():
    """the Cocoa folder that contains this folder (has start_cocoa.sh), or None"""
    d = ROOT
    while d != os.path.dirname(d):
        if os.path.exists(os.path.join(d, 'start_cocoa.sh')):
            return d
        d = os.path.dirname(d)
    return None


def remote_workdir(cfg):
    """this folder on the cluster, relative to the cluster Cocoa root"""
    w = cfg['cluster'].get('workdir')
    if w:
        return w.strip('/')
    root = local_cocoa_root()
    if root is None:
        sys.exit('This folder is not inside a Cocoa folder, so its place on the cluster cannot be guessed:\n'
                 'set cluster: workdir: in config.yaml (path relative to the Cocoa root on the cluster).')
    return os.path.relpath(ROOT, root)


def remote_cocoa(cfg):
    c = cfg['cluster'].get('cocoa') or 'cocoa/Cocoa'
    return c.rstrip('/')


def host(cfg):
    return (cfg['cluster'].get('host') or '').strip()


def remote(cfg, path=''):
    """rsync spec of a path inside the cluster work folder"""
    p = os.path.join(remote_cocoa(cfg), remote_workdir(cfg), path).rstrip('/')
    if not host(cfg):                                        # local mode (tests): relative to $HOME
        return p if os.path.isabs(p) else os.path.join(os.path.expanduser('~'), p)
    return '%s:%s' % (host(cfg), p)


# ---------------------------------------------------------------------------------------------- ssh / rsync
def ssh(cfg, command, stdin=None):
    """run a shell command on the cluster (in the home folder); returns CompletedProcess"""
    if not host(cfg):
        return subprocess.run(['bash', '-c', command], cwd=os.path.expanduser('~'), input=stdin,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return subprocess.run(['ssh'] + SSH_OPTS + [host(cfg), command], input=stdin, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True)


def rsync(cfg, args, capture=False):
    cmd = ['rsync'] + (['-e', 'ssh ' + ' '.join(SSH_OPTS)] if host(cfg) else []) + args
    if capture:
        return subprocess.run(cmd, stdout=subprocess.PIPE, text=True)
    return subprocess.run(cmd)


def cd_cocoa(cfg):
    """shell snippet: cd to the Cocoa root on the cluster"""
    c = remote_cocoa(cfg)
    return 'cd %s' % (c if os.path.isabs(c) else '"$HOME/%s"' % c)


# ---------------------------------------------------------------------------------------------- YAMLs
def find_yamls(cfg, selection):
    """YAML files (relative to yamls/) from file/folder/glob arguments; all YAMLs when empty"""
    ydir = local_dir(cfg, 'yamls')
    if not selection:
        out = glob.glob(os.path.join(ydir, '**', '*.yaml'), recursive=True)
    else:
        out = []
        for s in selection:
            cands = [s, os.path.join(ydir, s)]
            hits = []
            for c in cands:
                hits = [h for h in glob.glob(c, recursive=True)] or ([c] if os.path.exists(c) else [])
                if hits:
                    break
            if not hits and not s.endswith('.yaml'):
                hits = glob.glob(os.path.join(ydir, s + '.yaml'))           # a run name
            if not hits:
                sys.exit('not found: %s' % s)
            for h in hits:
                h = os.path.abspath(h)
                out += glob.glob(os.path.join(h, '**', '*.yaml'), recursive=True) if os.path.isdir(h) else [h]
    out = sorted(set(os.path.abspath(f) for f in out))
    bad = [f for f in out if not f.startswith(ydir + os.sep)]
    if bad:
        sys.exit('only YAMLs inside %s can be used: %s' % (ydir, bad[0]))
    return [os.path.relpath(f, ydir) for f in out]


def output_prefix(cfg, rel):
    """Cobaya output of yamls/<rel>, relative to the Cocoa root on the cluster: <workdir>/chains/<rel>/<name>"""
    stem = os.path.splitext(rel)[0]
    return './%s/chains/%s/%s' % (remote_workdir(cfg), stem, os.path.basename(stem))


def staged_text(cfg, rel):
    """the YAML as it is sent to the cluster: output set by output_prefix(); the local work-folder path (if
    any appears, e.g. for a covmat) replaced by the cluster one. The local file is not changed."""
    with open(os.path.join(local_dir(cfg, 'yamls'), rel)) as fh:
        text = fh.read()
    root = local_cocoa_root()
    if root is not None:
        here = os.path.relpath(ROOT, root)
        if here != remote_workdir(cfg):
            text = text.replace(here + '/', remote_workdir(cfg) + '/')
    line = 'output: %s' % output_prefix(cfg, rel)
    if re.search(r'^output\s*:.*$', text, re.M):
        text = re.sub(r'^output\s*:.*$', line, text, count=1, flags=re.M)
    else:
        text = text.rstrip('\n') + '\n' + line + '\n'
    return text


def md5(text):
    return hashlib.md5(text.encode()).hexdigest()


# ---------------------------------------------------------------------------------------------- SLURM script
SLURM_TEMPLATE = r'''#!/bin/bash
# Written by push_yamls.py from config.yaml (edit config.yaml, not this file). Submitted by submit_jobs.py:
#   sbatch --array=1-N --export=ALL,JOBS=jobs/<list>.txt run_slurm.sh     (from the Cocoa root)
# Array task i runs Cobaya on the YAML in line i of jobs/<list>.txt (paths relative to yamls/).
#SBATCH --job-name={job_name}
#SBATCH --time={time}
#SBATCH --nodes={nodes}
#SBATCH --ntasks-per-node={ntasks_per_node}
#SBATCH --cpus-per-task={cpus_per_task}
#SBATCH --output={workdir}/logs/%x_%A_%a.out
#SBATCH --error={workdir}/logs/%x_%A_%a.err
{extra}
{cd_cocoa}
W={workdir}
YAML=$W/yamls/$(sed -n "${{SLURM_ARRAY_TASK_ID}}p" "$W/$JOBS")
echo "Job ${{SLURM_ARRAY_JOB_ID}}_${{SLURM_ARRAY_TASK_ID}} on $(hostname) at $(date): ${{YAML}}"

eval "$(conda shell.bash hook)"
conda activate {conda_env}
# start_cocoa.sh creates symbolic links: two tasks starting together can break each other -> one at a time
exec 9>"$HOME/.cocoa_start_cocoa.lock"
flock -w 600 9 || true
source start_cocoa.sh
flock -u 9
exec 9>&-
{setup}
export OMP_NUM_THREADS=${{SLURM_CPUS_PER_TASK}}
export MKL_NUM_THREADS=${{SLURM_CPUS_PER_TASK}}
export OPENBLAS_NUM_THREADS=${{SLURM_CPUS_PER_TASK}}
export NUMEXPR_NUM_THREADS=${{SLURM_CPUS_PER_TASK}}
export OMP_PROC_BIND=false

{mpirun} cobaya-run "${{YAML}}" {cobaya_args}
echo "Job ended at $(date)"
'''


def slurm_script(cfg):
    s = dict(job_name='cocoa', time='4-00:00', partition='', nodes=1, ntasks_per_node=4, cpus_per_task=7,
             mail_user='', mail_type='ALL', extra_sbatch=[], setup=[],
             mpirun='mpirun -n ${SLURM_NTASKS_PER_NODE} --bind-to none', cobaya_args='-r')
    s.update({k: v for k, v in cfg['slurm'].items() if v is not None})
    extra = []
    if s['partition']:
        extra.append('#SBATCH --partition=%s' % s['partition'])
    if s['mail_user']:
        extra += ['#SBATCH --mail-user=%s' % s['mail_user'], '#SBATCH --mail-type=%s' % s['mail_type']]
    extra += ['#SBATCH %s' % e for e in s['extra_sbatch']]
    return SLURM_TEMPLATE.format(
        job_name=s['job_name'], time=s['time'], nodes=s['nodes'], ntasks_per_node=s['ntasks_per_node'],
        cpus_per_task=s['cpus_per_task'], workdir=remote_workdir(cfg), extra='\n'.join(extra), cd_cocoa=cd_cocoa(cfg),
        conda_env=cfg['cluster'].get('conda_env') or 'cocoa', setup='\n'.join(s['setup']), mpirun=s['mpirun'],
        cobaya_args=s['cobaya_args'])


# ---------------------------------------------------------------------------------------------- runs (local copy)
class _Loader(yaml.SafeLoader):
    pass


_Loader.add_multi_constructor('', lambda loader, suffix, node: None)     # ignore python/object tags


def read_yaml(path):
    try:
        with open(path) as fh:
            return yaml.load(fh, Loader=_Loader) or {}
    except (OSError, yaml.YAMLError):
        return {}


def runs(cfg):
    """{run name: Cobaya output prefix} for every run in chains/. Run name = path of the YAML relative to
    yamls/ without .yaml (what push_yamls.py makes), or the prefix relative to chains/ otherwise."""
    cdir = local_dir(cfg, 'chains')
    out = {}
    for up in glob.glob(os.path.join(cdir, '**', '*.updated.yaml'), recursive=True):
        if '_raw' in up.split(os.sep)[-2]:
            continue
        p = up[:-len('.updated.yaml')]
        rel = os.path.relpath(p, cdir)
        d, b = os.path.split(rel)
        name = d if os.path.basename(d) == b else rel
        if glob.glob(p + '.*txt') or glob.glob(p + '.txt'):
            out[name] = p
    return dict(sorted(out.items()))


def sampler(prefix):
    return next(iter(read_yaml(prefix + '.updated.yaml').get('sampler') or {'?': 0}))


def chain_files(prefix):
    return sorted(f for f in glob.glob(prefix + '.*.txt') if re.search(r'\.\d+\.txt$', f)) or \
        sorted(glob.glob(prefix + '.txt'))


def status(prefix):
    """(chains, samples, R-1, converged, last update)"""
    files = chain_files(prefix)
    n = 0
    for c in files:
        with open(c, 'rb') as fh:
            n += sum(1 for line in fh if not line.startswith(b'#'))
    r, when = '-', '-'
    if os.path.exists(prefix + '.progress'):
        last = [line.split() for line in open(prefix + '.progress') if line.strip() and not line.startswith('#')]
        if last and len(last[-1]) > 3:
            r, when = last[-1][3], last[-1][1][:16].replace('T', ' ')
    conv = '-'
    if sampler(prefix) == 'mcmc':
        if os.path.exists(prefix + '.checkpoint'):
            text = open(prefix + '.checkpoint').read()
            conv = 'yes' if 'converged: true' in text else 'no'
    elif files:                                   # nested samplers write the samples only at the end
        conv = 'yes'
    if when == '-' and files:
        import time
        when = time.strftime('%Y-%m-%d %H:%M', time.localtime(max(os.path.getmtime(f) for f in files)))
    return len(files), n, r, conv, when


def classify(prefix):
    """parameters of a run: (model, cosmology, nuisance, derived) from its .updated.yaml"""
    info = read_yaml(prefix + '.updated.yaml')
    params = info.get('params') or {}
    nuis = set()
    for lk in (info.get('likelihood') or {}).values():
        if isinstance(lk, dict):
            nuis.update(lk.get('input_params') or [])
            nuis.update((lk.get('params') or {}).keys())
    sampled = [k for k, v in params.items() if isinstance(v, dict) and 'prior' in v]
    model = [p for p in sampled if p not in nuis and p not in STANDARD]
    cosmo = [p for p in params if p in STANDARD]
    derived = [k for k, v in params.items() if isinstance(v, dict) and 'prior' not in v and k not in nuis]
    return model, cosmo, sorted(nuis), derived
