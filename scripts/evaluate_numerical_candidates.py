"""Chronological comparison of nonlinear oil/yield/VIX median-return candidates."""
import csv
import json
from collections import defaultdict
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/processed'


def main():
    rows = list(csv.DictReader((DATA / 'scenario_response_daily.csv').open()))
    baseline = {(r['shock_date'], r['ticker'], int(r['horizon_trading_days'])): r
                for r in csv.DictReader((DATA / 'baseline_predictions.csv').open())}
    grouped = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r['split'] not in ('train', 'validation', 'test'):
            continue
        features = [float(r[k]) for k in ('oil_change_percent', 'treasury_10y_change_basis_points', 'vix_prior_level')]
        for h in (1, 5, 20):
            grouped[(r['ticker'], h)][r['split']].append((features, float(r[f'return_{h}d']), r['shock_date']))
    out = []
    specs = [(2, 100, .05), (3, 100, .05), (2, 250, .05), (3, 250, .05)]
    for (ticker, h), parts in sorted(grouped.items()):
        xtr = np.array([x for x, _, _ in parts['train']]); ytr = np.array([y for _, y, _ in parts['train']])
        xv = np.array([x for x, _, _ in parts['validation']]); yv = np.array([y for _, y, _ in parts['validation']])
        xt = np.array([x for x, _, _ in parts['test']]); yt = np.array([y for _, y, _ in parts['test']])
        models = []
        for depth, leaf, rate in specs:
            model = HistGradientBoostingRegressor(loss='absolute_error', max_iter=150, max_depth=depth,
                    min_samples_leaf=leaf, learning_rate=rate, l2_regularization=1, random_state=1)
            model.fit(xtr, ytr)
            val_mae = float(np.mean(np.abs(yv - model.predict(xv))))
            models.append((val_mae, (depth, leaf, rate), model))
        best = min(models, key=lambda x: x[0])
        prediction = best[2].predict(xt)
        baseline_test = np.array([float(baseline[(date, ticker, h)]['median']) for _, _, date in parts['test']])
        result = {'ticker': ticker, 'horizon': h, 'selected': best[1], 'validation_mae': best[0],
                  'test_mae': float(np.mean(np.abs(yt-prediction))),
                  'baseline_test_mae': float(np.mean(np.abs(yt-baseline_test))),
                  'zero_test_mae': float(np.mean(np.abs(yt))),
                  'test_rows': len(yt)}
        out.append(result)
        print(ticker,h,round(result['test_mae'],5),round(result['baseline_test_mae'],5),round(result['zero_test_mae'],5),flush=True)
    report={'protocol':'Train 1999-2018; select hyperparameters on 2019-2022; one 2023+ test evaluation',
            'features':['same-day WTI percent','same-day US 10-year yield change in bps','prior-day VIX'],
            'test_groups_beat_bins':sum(r['test_mae']<r['baseline_test_mae'] for r in out),
            'test_groups_beat_zero':sum(r['test_mae']<r['zero_test_mae'] for r in out),
            'results':out}
    (DATA/'numerical_candidate_report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!='results'},indent=2))
if __name__=='__main__': main()
