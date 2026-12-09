#!/usr/bin/env python3
"""Posterior (triangle) plots of the runs copied by fetch_results.py. Figures are saved in this folder.
Style and default content: plot_config.yaml (this folder). See README.md for examples.

  --list                 runs available: sampler, chains, samples, R-1, converged?, last update
  --converged            only the converged runs (names ready to paste after -r)
  --param-list [RUNS]    parameters of the runs: name, label, kind (model / cosmology / nuisance / derived)
  --stats -r RUNS        mean and 68% limits (-p parameters), no plot
  --only-config          only the plots listed in plot_config.yaml
  (no option)            default plots (one per dataset) + the plots of plot_config.yaml

  -r/--runs    runs to overlay (names as in --list)
  -p/--params  parameters (names as in --param-list). Default: model + cosmology parameters
  -c/--colors  one colour per run      -l/--labels  one legend label per run (LaTeX between $ $)
  --levels     contour levels          --burn  MCMC burn-in fraction
  --filled     fill all runs           --lines  fill none        (default: first run filled)
  --no-best    no best-fit stars       -o/--out file name        --pdf  also a PDF     --title  text on top
  --no-tex     no LaTeX (faster)"""
import argparse
import contextlib
import io
import logging
import os
import re
import sys

import numpy as np
import yaml
import matplotlib
import matplotlib.contour
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from getdist import loadMCSamples, plots  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import common as C  # noqa: E402

logging.getLogger().setLevel(logging.ERROR)
TWO_PI = 2 * np.pi
DEFAULTS = dict(default_plots=True, cosmo_params=['H0', 'omegam', 'omegabh2', 'omegach2', 'ns', 'logA', 'tau', 'S8',
                                                  'mnu'],
                model_params=None, exclude_params=[], min_samples=500, plots=[], run_labels={}, param_labels={},
                periodic={}, colors=['#4a78d0', '#4c9c98', '#c0392b', '#d18f00', '#7b4fa0', '#8c6d1f', '#3fa7c4'],
                reference_color='k', fill_first=True, fill_alpha=0.6, levels=[0.68, 0.95], burn=0.3, best_fit=True,
                tex=True, pdf=False, dpi=300, panel_size=2.1, label_size=18, tick_size=12, legend_size=16,
                title_size=20, line_width=1.8)


def settings():
    s = dict(DEFAULTS)
    f = os.path.join(HERE, 'plot_config.yaml')
    if os.path.exists(f):
        s.update({k: v for k, v in (yaml.safe_load(open(f)) or {}).items() if v is not None})
    return s


S = settings()
CFG = C.config()
RUNS = C.runs(CFG)


# ---------------------------------------------------------------- runs and parameters
def check(runs):
    missing = [r for r in runs if r not in RUNS]
    if missing:
        print('not available here: %s' % ', '.join(missing))
        print('available runs (python plot_posteriors.py --list):')
        print('\n'.join('  ' + r for r in RUNS) or '  none: run fetch_results.py')
        sys.exit(1)
    nc = [r for r in runs if C.sampler(RUNS[r]) == 'mcmc' and C.status(RUNS[r])[3] != 'yes']
    if nc:
        print('  note: not converged yet: ' + ', '.join(nc))


def model_params(run):
    if S['model_params']:
        return list(S['model_params'])
    return C.classify(RUNS[run])[0]


def is_reference(run):
    """a run without model parameters (e.g. LCDM): drawn in reference_color with its outer (95%) contour dashed, 68% solid"""
    if S['model_params']:
        names = C.read_yaml(RUNS[run] + '.updated.yaml').get('params') or {}
        return not any(p in names for p in S['model_params'])
    return not C.classify(RUNS[run])[0]


def tex_escape(text):
    return text if '$' in text else text.replace('_', '\\_')


def label(run):
    return S['run_labels'].get(run) or (tex_escape(run) if S['tex'] else run)


def default_params(runs, samples):
    model, seen = [], set()
    for r in runs:
        for p in model_params(r):
            if p not in seen:
                seen.add(p)
                model.append(p)
    cosmo = [p for p in S['cosmo_params'] if p not in seen]
    out = []
    for p in model + cosmo:
        if p in S['exclude_params']:
            continue
        if any(p in s.index and np.std(s.samples[:, s.index[p]]) > 0 for s in samples):
            out.append(p)
    return out


def load(run, burn, levels):
    p = RUNS[run]
    with contextlib.redirect_stdout(io.StringIO()):                  # getdist lists every file it reads
        s = loadMCSamples(p, settings={'ignore_rows': burn if C.sampler(p) == 'mcmc' else 0,
                                       'contours': ' '.join(str(x) for x in levels)})
    for name, lab in S['param_labels'].items():
        if s.paramNames.parWithName(name) is not None:
            s.paramNames.parWithName(name).label = lab
    for name, period in S['periodic'].items():
        if name in s.index:
            col = s.samples[:, s.index[name]]
            if col.max() > period + 1e-9 or col.min() < -1e-9:
                s.samples[:, s.index[name]] = np.mod(col, period)
                par = s.paramNames.parWithName(name)
                per = '2\\pi' if abs(period - TWO_PI) < 1e-6 else '%g' % period
                par.label = '%s\\ (\\mathrm{mod}\\ %s)' % (par.label, per)
            s.ranges.setRange(name, [0, period])
    s.updateBaseStatistics()
    return s


# ---------------------------------------------------------------- style
def paper_style(tex):
    plt.rcParams.update({'font.family': 'serif', 'mathtext.fontset': 'cm', 'xtick.direction': 'in',
                         'ytick.direction': 'in', 'xtick.top': True, 'ytick.right': True,
                         'xtick.major.size': 4, 'ytick.major.size': 4, 'axes.linewidth': 1.2,
                         'xtick.major.width': 1.0, 'ytick.major.width': 1.0, 'axes.edgecolor': 'k',
                         'text.usetex': bool(tex)})
    if tex:
        plt.rcParams.update({'font.serif': ['Computer Modern Roman'], 'text.latex.preamble': r'\usepackage{amsmath}'})


def periodic_ticks(g, params):
    for name, period in S['periodic'].items():
        if name not in params or abs(period - TWO_PI) > 1e-6:
            continue
        j = params.index(name)
        ticks = [0, np.pi / 2, np.pi, 3 * np.pi / 2, TWO_PI]
        names = ['$0$', '$\\pi/2$', '$\\pi$', '$3\\pi/2$', '$2\\pi$']
        for i in range(len(params)):
            for ax, axis in ((g.subplots[i, j], 'x'), (g.subplots[j, i] if i < j else None, 'y')):
                if ax is None:
                    continue
                getattr(ax, 'set_%sticks' % axis)(ticks)
                if (axis == 'x' and i == len(params) - 1) or (axis == 'y' and i == 0 and j > 0):
                    lab = getattr(ax, 'set_%sticklabels' % axis)(names)
                    if axis == 'x':
                        lab[0].set_ha('left'); lab[-1].set_ha('right')
                    else:
                        lab[0].set_va('bottom'); lab[-1].set_va('top')
                else:
                    getattr(ax, 'set_%sticklabels' % axis)([])


# ---------------------------------------------------------------- the plot
def triangle(runs, params=None, colors=None, labels=None, levels=None, filled=None, burn=None, out=None, pdf=None,
             title=None, tex=None, best=None):
    """filled: None = first run only (fill_first), True = all, False = none"""
    check(runs)
    levels = levels or S['levels']
    burn = S['burn'] if burn is None else burn
    tex = S['tex'] if tex is None else tex
    pdf = S['pdf'] if pdf is None else pdf
    best = S['best_fit'] if best is None else best
    paper_style(tex)
    samples = [load(r, burn, levels) for r in runs]
    params = params or default_params(runs, samples)
    missing = [p for p in params if not any(p in s.index for s in samples)]
    if missing:
        print('  not in any of these chains, left out:', ' '.join(missing))
    params = [p for p in params if p not in missing]
    if not params:
        sys.exit('none of the requested parameters is in these chains')
    ref = [is_reference(r) for r in runs]
    if colors is None:
        k = iter(S['colors'] * 10)
        colors = [S['reference_color'] if ref[i] else next(k) for i in range(len(runs))]
    labels = labels or [label(r) for r in runs]
    if len(colors) != len(runs) or len(labels) != len(runs):
        sys.exit('give one colour (-c) and one label (-l) per run (-r)')
    fill = [(i == 0 and S['fill_first']) if filled is None else bool(filled) for i in range(len(runs))]
    # getdist takes the axis labels from the first sample: put first the runs with most of the parameters
    order = sorted(range(len(runs)), key=lambda i: -sum(p in samples[i].index for p in params))
    g = plots.get_subplot_plotter(width_inch=max(5.0, S['panel_size'] * len(params)))
    g.settings.num_plot_contours = len(levels)
    g.settings.axes_labelsize = S['label_size']
    g.settings.axes_fontsize = S['tick_size']
    g.settings.linewidth = S['line_width']
    g.settings.axis_tick_max_labels = 4
    g.settings.alpha_filled_add = S['fill_alpha']
    limits = {p: (0, per) for p, per in S['periodic'].items() if p in params}
    g.triangle_plot([samples[i] for i in order], params, filled=[fill[i] for i in order],
                    contour_colors=[colors[i] for i in order], contour_lws=1.3, param_limits=limits)
    periodic_ticks(g, params)
    refc = [matplotlib.colors.to_rgba(colors[i]) for i in range(len(runs)) if ref[i] and not fill[i]]
    for ax in g.subplots.flat:                       # reference runs: outer contours dashed, 68% solid
        if ax is None:
            continue
        for cs in ax.collections:
            if isinstance(cs, matplotlib.contour.ContourSet) and len(cs.levels) >= 2 and len(cs.get_edgecolor()) \
                    and any(np.allclose(cs.get_edgecolor()[0][:3], c[:3]) for c in refc):
                cs.set_linestyle([(0, (4, 2.5))] * (len(cs.levels) - 1) + ['solid'])
    if best:                                         # star at the highest-posterior sample of each run
        for i in order:
            s = samples[i]
            b = int(np.argmin(s.loglikes))
            for r in range(1, len(params)):
                for c in range(r):
                    ax = g.subplots[r, c]
                    if ax is not None and params[c] in s.index and params[r] in s.index:
                        ax.plot(s.samples[b, s.index[params[c]]], s.samples[b, s.index[params[r]]], marker='*',
                                ms=11, mfc='white' if fill[i] else colors[i], mec=colors[i] if fill[i] else 'k',
                                mew=0.7, ls='none', zorder=10)
    for leg in g.fig.legends:
        leg.remove()
    handles = [Patch(facecolor=colors[i], edgecolor=colors[i]) if fill[i] else Line2D([], [], color=colors[i], lw=1.8)
               for i in range(len(runs))]
    g.fig.legend(handles, labels, loc='upper right', bbox_to_anchor=(0.98, 0.98), frameon=True, fancybox=False,
                 edgecolor='k', framealpha=1, fontsize=S['legend_size'], handlelength=1.8, borderpad=0.6)
    if title:
        g.fig.suptitle(title, fontsize=S['title_size'], y=1.02)
    out = out or re.sub(r'[^A-Za-z0-9_.+-]', '-', '_'.join(r.replace('/', '-') for r in runs))[:120]
    path = os.path.join(HERE, out)
    for ext in ('png', 'pdf') if pdf else ('png',):
        g.fig.savefig(path + '.' + ext, dpi=S['dpi'], bbox_inches='tight')
    plt.close('all')
    print('  saved', os.path.relpath(path) + ('.png/.pdf' if pdf else '.png'))
    print_stats(runs, samples, params)


def print_stats(runs, samples, params):
    for r, s in zip(runs, samples):
        st = s.getMargeStats()
        row = []
        for p in params:
            d = st.parWithName(p)
            if d is not None:
                row.append('%s = %.4g [%.4g, %.4g]' % (p, d.mean, d.limits[0].lower, d.limits[0].upper))
        print('    %-36s %s' % (r, '   '.join(row)))


# ---------------------------------------------------------------- default and configured plots
def default_plots(tex=None, pdf=None):
    groups = {}
    for r, p in RUNS.items():
        if C.status(p)[1] >= S['min_samples']:
            groups.setdefault(os.path.basename(r), []).append(r)
    for g, runs in sorted(groups.items()):
        runs.sort(key=lambda r: (is_reference(r), r))          # models first (first one filled), references last
        print('default plot %s: %s' % (g, ', '.join(runs)))
        triangle(runs, out=g, title=tex_escape(g) if (S['tex'] if tex is None else tex) else g, tex=tex, pdf=pdf)
    if not groups:
        print('no run with %d samples yet (python plot_posteriors.py --list)' % S['min_samples'])


def config_plots(tex=None, pdf=None):
    for i, p in enumerate(S['plots'] or []):
        if 'runs' not in p:
            print('plot_config.yaml: plot %d has no runs, skipped' % (i + 1))
            continue
        print('plot %s' % p.get('name', i + 1))
        triangle(p['runs'], p.get('params'), p.get('colors'), p.get('labels'), p.get('levels'), p.get('filled'),
                 p.get('burn'), p.get('name') or 'plot_%d' % (i + 1), p.get('pdf', pdf), p.get('title'), tex,
                 p.get('best_fit'))


def param_list(runs):
    runs = runs or list(RUNS)
    check(runs)
    info = {}
    for r in runs:
        model, cosmo, nuis, derived = C.classify(RUNS[r])
        up = C.read_yaml(RUNS[r] + '.updated.yaml').get('params') or {}
        with contextlib.redirect_stdout(io.StringIO()):
            s = loadMCSamples(RUNS[r], settings={'ignore_rows': 0})
        for p in s.paramNames.names:
            if p.name.startswith(('chi2', 'minuslogprior')):
                continue
            kind = 'model' if p.name in model else 'cosmology' if p.name in cosmo else \
                'nuisance' if p.name in nuis else 'derived' if p.name in derived else 'other'
            lab = (up.get(p.name) or {}).get('latex') if isinstance(up.get(p.name), dict) else None
            info.setdefault(p.name, [lab or p.label, kind, []])[2].append(r)
    order = {'model': 0, 'cosmology': 1, 'derived': 2, 'other': 3, 'nuisance': 4}
    print('%-22s %-10s %-28s %s' % ('parameter', 'kind', 'label', 'runs'))
    for name, (lab, kind, rr) in sorted(info.items(), key=lambda x: (order[x[1][1]], x[0])):
        print('%-22s %-10s %-28s %s' % (name, kind, lab, 'all' if len(rr) == len(runs) else ', '.join(rr)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--list', '-list', action='store_true')
    ap.add_argument('--converged', '-converged', action='store_true')
    ap.add_argument('--param-list', '--param_list', '-param_list', nargs='*', dest='param_list')
    ap.add_argument('--stats', '-stats', action='store_true')
    ap.add_argument('--only-config', action='store_true')
    ap.add_argument('-r', '--runs', nargs='+')
    ap.add_argument('-p', '--params', nargs='+')
    ap.add_argument('-c', '--colors', nargs='+')
    ap.add_argument('-l', '--labels', nargs='+')
    ap.add_argument('--levels', nargs='+', type=float)
    ap.add_argument('--filled', action='store_const', const=True, default=None)
    ap.add_argument('--lines', action='store_const', const=False, dest='filled')
    ap.add_argument('--no-best', action='store_true')
    ap.add_argument('--burn', type=float)
    ap.add_argument('-o', '--out')
    ap.add_argument('--pdf', action='store_true', default=None)
    ap.add_argument('--title')
    ap.add_argument('--no-tex', action='store_true')
    a = ap.parse_args()
    tex = False if a.no_tex else None
    if a.no_tex:
        S['tex'] = False
    if a.list:
        if not RUNS:
            print('no runs in %s yet: python fetch_results.py' % C.local_dir(CFG, 'chains'))
            return
        w = max(len(r) for r in RUNS)
        print('%-*s %-9s %6s %9s %10s %9s  %s' % (w, 'run', 'sampler', 'chains', 'samples', 'R-1', 'converged',
                                                 'last update'))
        for r, p in RUNS.items():
            print('%-*s %-9s %6d %9d %10s %9s  %s' % ((w, r, C.sampler(p)) + C.status(p)))
    elif a.converged:
        print('\n'.join(r for r, p in RUNS.items() if C.status(p)[3] == 'yes') or 'no converged run yet')
    elif a.param_list is not None:
        param_list(a.param_list or a.runs)
    elif a.stats:
        if not a.runs:
            sys.exit('--stats needs the runs: --stats -r RUN [RUN ...]')
        check(a.runs)
        smp = [load(r, S['burn'] if a.burn is None else a.burn, a.levels or S['levels']) for r in a.runs]
        print_stats(a.runs, smp, a.params or default_params(a.runs, smp))
    elif a.runs:
        triangle(a.runs, a.params, a.colors, a.labels, a.levels, a.filled, a.burn, a.out, a.pdf, a.title, tex,
                 False if a.no_best else None)
    else:
        if S['default_plots'] and not a.only_config:
            default_plots(tex, a.pdf)
        config_plots(tex, a.pdf)


if __name__ == '__main__':
    main()
