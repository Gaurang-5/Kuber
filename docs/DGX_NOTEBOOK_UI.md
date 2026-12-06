# Jupyter scenario interface

Upload `dgx-scenario-ui.zip` into `/home/jovyan` using JupyterLab's file browser. In Terminal 2, run:

```bash
python -m zipfile -e /home/jovyan/dgx-scenario-ui.zip /home/jovyan
```

Open `scenario-ui/Scenario Simulator.ipynb`. Select the Python 3 kernel and run all cells. Keep the model server running in Terminal 1 on `127.0.0.1:8080`.

1. Enter a scenario and click **Extract scenario**.
2. Review the oil change, Treasury yield change, trading-day horizon, and ETF targets. Supply any missing assumptions. Blank means unknown; zero means no change.
3. Tick the confirmation box and click **Calculate historical ranges**.

Editing an input clears the displayed result and requires confirmation again. Editing the scenario requires a new extraction. Event and country labels are shown as context; they do not enter the return calculation.

Each extraction is saved under `/home/jovyan/scenario-results/notebook-<timestamp>/extraction.json`. Calculations are saved separately as `result-001.json`, `result-002.json`, and so on. They preserve the original extraction, effective inputs, input sources, confirmation scope, baseline hash, and result. The interface does not alter earlier scenario-flow folders.

The table shows the historical 10th percentile, median, and 90th percentile returns, with training sample counts and any unconditional fallback. These are conditional historical summaries, not causal effects or calibrated forecasts. Return windows include the shock day. Different changes within the same oil/yield bin receive the same estimate. The repository reports SPY one-day test error worse than predicting zero return; this interface does not improve that baseline. Extraction checks so far use unreviewed development labels, not an independent test set.

If the model connection fails, check Terminal 1 and retry extraction. If Python cannot import `ipywidgets`, select the kernel where widgets are installed. A terminal's Python environment can differ from the notebook kernel. If controls appear as plain text, the Jupyter widget frontend also needs to be available; see the [ipywidgets installation documentation](https://ipywidgets.readthedocs.io/en/stable/user_install.html).

This bundle includes the fitted baseline and Python scripts. It does not download model weights or install packages, and makes model requests only when you click **Extract scenario**.
