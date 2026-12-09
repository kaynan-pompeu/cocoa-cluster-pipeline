# Posterior plots

All figures are saved in this folder. Run from the main folder (`python posteriors/plot_posteriors.py ...`)
or from here (`python plot_posteriors.py ...`).

## Useful commands

| command | what it does |
|---|---|
| `python plot_posteriors.py --list` | runs available: sampler, chains, samples, R−1, converged?, last update |
| `python plot_posteriors.py --converged` | only the converged runs (names ready to paste after `-r`) |
| `python plot_posteriors.py --param-list [RUNS]` | parameters: name, label, kind (model / cosmology / derived / nuisance), which runs |
| `python plot_posteriors.py --stats -r RUN RUN -p PAR PAR` | mean and 68% limits, no plot |
| `python plot_posteriors.py` | default plots + the plots listed in `plot_config.yaml` |
| `python plot_posteriors.py --only-config` | only the plots listed in `plot_config.yaml` |
| `python plot_posteriors.py -r RUN RUN ...` | your own plot (options below) |

Options of your own plot:

| option | meaning | default |
|---|---|---|
| `-r` | runs to overlay (names as in `--list`) | required |
| `-p` | parameters (names as in `--param-list`) | model + cosmology parameters |
| `-c` | one colour per run (`red`, `'#1c5f9e'`, `C0`, ...) | `colors` of plot_config.yaml |
| `-l` | one legend label per run, LaTeX between `$ $` | `run_labels`, else the run name |
| `--levels` | contour levels | `0.68 0.95` |
| `--filled` / `--lines` | fill all runs / fill none | first run filled |
| `--no-best` | no best-fit stars | stars |
| `--burn` | MCMC burn-in fraction | `0.3` (nested samplers: 0) |
| `-o` | file name without extension | built from the runs |
| `--pdf` | also save a PDF | png only |
| `--title` | title above the figure | none |
| `--no-tex` | no LaTeX (faster; use it if LaTeX fails) | LaTeX |

## What the default plots show

- One figure per **dataset**: runs whose YAMLs have the same file name are plotted together
  (`yamls/lcdm/cmb_bao.yaml` + `yamls/mymodel/cmb_bao.yaml` → `cmb_bao.png`).
- Parameters: the **model parameters** + the **cosmological parameters** in `cosmo_params` that the runs vary.
  Model parameters = sampled parameters that are neither standard cosmology nor nuisance parameters of a likelihood
  (read from each run's `.updated.yaml`); set `model_params:` to choose them yourself.
- A run without model parameters (e.g. ΛCDM) is a **reference**: black, 95% contour dashed (and 99.7% if plotted), 68% solid, drawn last.
  The first model run is filled, the others are lines.
- ★ = best fit of each run in every 2D panel: its highest-posterior sample (after burn-in), not a minimization.
- Runs with fewer than `min_samples` samples are left out. Unconverged runs are plotted, with a note.

## Customizing: plot_config.yaml

Every key is optional; the file has comments. The most useful:

```yaml
cosmo_params: [H0, omegam, S8]            # fewer cosmological parameters in the default plots
model_params: [w0, wa]                    # choose the model parameters (null = automatic)
exclude_params: [tau]
run_labels:                               # legend labels
  mymodel/cmb_bao: 'My model'
  lcdm/cmb_bao: '$\Lambda$CDM'
param_labels: {H0: 'H_0\,[\mathrm{km/s/Mpc}]'}
periodic: {theta_i: 6.283185307179586}    # fold into [0, 2pi], ticks 0, pi/2, ..., 2pi
colors: ['#4a78d0', '#4c9c98', '#c0392b'] # one per run, in order (reference runs: reference_color)
fill_first: true
levels: [0.68, 0.95, 0.997]
pdf: true
tex: false
label_size: 18                            # also tick_size, legend_size, title_size, panel_size, dpi
plots:                                    # extra figures, made every time with the default ones
  - name: paper_fig3
    runs: [mymodel/cmb_bao, lcdm/cmb_bao]
    params: [w0, H0, omegam, S8]
    labels: ['My model', '$\Lambda$CDM']
    colors: ['#4a78d0', k]
    title: 'CMB + BAO'
    pdf: true
```

## Examples

```bash
python plot_posteriors.py -r mymodel/cmb_bao lcdm/cmb_bao -p w0 H0 omegam S8 -o w0_vs_lcdm --pdf
python plot_posteriors.py -r mymodel/cmb_bao mymodel/bao_sn -l 'CMB + BAO' 'BAO + SN' --levels 0.68 0.95 0.997
python plot_posteriors.py -r mymodel/cmb_bao -p w0 wa --lines -c '#c0392b' --no-best
python plot_posteriors.py --stats -r mymodel/cmb_bao lcdm/cmb_bao -p H0 S8
```
