# cocoa-cluster-pipeline

Run Cobaya (Cocoa) MCMC / nested sampling on a SLURM cluster from your own computer, then bring the chains back
and plot the posteriors.

```
  your computer                                   cluster
  ─────────────                                   ───────
  yamls/  (you edit)  ── push_yamls.py ──────────▶ yamls/  + run_slurm.sh
                       ── submit_jobs.py ────────▶ sbatch: one array task per YAML (cobaya-run -r)
  chains/, logs/      ◀── fetch_results.py ─────── chains/, logs/
  posteriors/*.png    ◀── status.py, posteriors/plot_posteriors.py
```

Nothing is model specific: any Cocoa/Cobaya YAML works. The default plots show the cosmological parameters and the
free parameters of the model, found automatically in each run.

## Commands (run from this folder)

| command | what it does |
|---|---|
| `python push_yamls.py [YAMLs]` | send YAMLs (default: all of `yamls/`) and the SLURM script to the cluster; shows what is new/changed and asks |
| `python submit_jobs.py YAMLs` | submit them: one SLURM array task per YAML |
| `python submit_jobs.py --unconverged` | resubmit every MCMC that has not converged (continues the chains) |
| `python fetch_results.py` | copy new results (chains + SLURM logs), print the status, redraw the default plots |
| `python status.py` | runs, samples, R−1, converged?, last SLURM outcome; full history in `posteriors/jobs_table.md` |
| `python posteriors/plot_posteriors.py ...` | plots: see [posteriors/README.md](posteriors/README.md) |

Every script has `-h`. YAMLs can be given as files, folders or globs, relative to `yamls/`
(`lcdm/cmb.yaml`, `mymodel`, `'*/cmb*.yaml'`).

## Setup

### 1. On your computer

Clone this repository inside your Cocoa folder, one copy per project, e.g. in `Cocoa/projects/<project>/`:

```bash
cd ~/cocoa/Cocoa/projects/myproject
git clone https://github.com/<you>/cocoa-cluster-pipeline.git runs
cd runs
cp config.example.yaml config.yaml          # then edit it (cluster address, resources, ...)
```

Requirements: the `cocoa` conda environment (python, pyyaml, numpy, matplotlib, getdist), `rsync` and `ssh`.
LaTeX is optional (`tex: false` in `posteriors/plot_config.yaml`).

### 2. On the cluster

Cocoa must be installed there, with the same likelihoods your YAMLs use. This folder is created there
automatically, at the same place inside Cocoa as here (e.g. `Cocoa/projects/myproject/runs`), unless you set
`cluster: workdir:` in `config.yaml`.

### 3. Test

```bash
python push_yamls.py examples                 # the example LCDM BAO+SN run
python submit_jobs.py examples
python fetch_results.py                       # some minutes later
```

## How it works

- **Where things go.** A YAML `yamls/<path>/<name>.yaml` writes its chains to `chains/<path>/<name>/<name>.*`
  (push_yamls.py sets `output:` in the copy it sends; your file is not changed). Its **run name** is
  `<path>/<name>`, used everywhere (status, plots, resubmission).
- **Paths in the YAMLs** are relative to the Cocoa root, as usual in Cocoa (Cobaya is started there):
  `./external_modules/...`. If a YAML mentions this folder (e.g. a covmat in `./projects/myproject/runs/...`),
  that path is changed to the cluster one when sent.
- **Submitting.** Each `submit_jobs.py` writes its own job list on the cluster (`jobs/jobs_<date>.txt`), so pending
  tasks are never affected by YAMLs added later. It refuses to submit a YAML that differs from the one on the
  cluster (push first). Submissions are recorded in `submissions.txt`.
- **Resuming.** Cobaya runs with `-r`: resubmitting a run continues its chains (e.g. after the time limit).
  A YAML cannot be changed once its run has chains (Cobaya refuses to resume): push_yamls.py warns about it.
  Give the YAML a new name, or delete the chains on the cluster.
- **The SLURM script** (`run_slurm.sh`) is written from `config.yaml` at each push. It loads the conda env,
  sources `start_cocoa.sh` (one task at a time, with a lock: tasks starting together otherwise break each other's
  symbolic links) and runs `mpirun ... cobaya-run <yaml> -r`.
- **Fetching** only copies new or changed files (`rsync --update`) and never deletes anything on either side.
- **Password.** All scripts use one ssh connection per call (ControlMaster), so you type the password once.
  With an ssh key (`ssh-copy-id user@cluster`) you never type it.

## Folder layout

```
config.example.yaml   template of config.yaml (yours is not tracked by git)
common.py             shared code
push_yamls.py  submit_jobs.py  fetch_results.py  status.py
yamls/                your YAMLs (not tracked, except yamls/examples/)
chains/  logs/        copied from the cluster (not tracked)
submissions.txt       what was submitted (not tracked)
posteriors/           plot_posteriors.py, plot_config.yaml, README.md and the figures
```

## Troubleshooting

- `rsync failed` / `cannot reach the cluster`: check `ssh <host>` works and `cluster: cocoa:` in config.yaml.
- A task dies at once with `cobaya-run: command not found`: the conda env name (`conda_env`) or
  `start_cocoa.sh` failed; see `logs/<job>_<task>.err`.
- InfiniBand / UCX errors with MPI: add `--mca btl tcp,self` to `slurm: mpirun:` in config.yaml.
- Plot labels fail with LaTeX: `python posteriors/plot_posteriors.py ... --no-tex`.
