"""Jupyter widgets for the scenario runtime. Importing this module needs no widgets."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from html import escape
import json
import os
from tempfile import NamedTemporaryFile
from pathlib import Path

import scenario_runtime as runtime


def save_new_json(path, value):
    """Publish a complete file without replacing an existing run."""
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(value, handle, indent=2, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.link(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class ScenarioSession:
    def __init__(self, root: Path, output_root: Path | None = None, *, base_url="http://127.0.0.1:8080"):
        self.base_url = base_url
        self.root = Path(root)
        self.output_root = output_root or Path.home() / "scenario-results"
        self.extraction = None
        self.scenario = None
        self.directory = None
        self.revision = 0

    def clear(self):
        self.extraction = None
        self.scenario = None

    def begin(self, text):
        self.clear()
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        self.directory = self.output_root / ("notebook-" + stamp)
        self.directory.mkdir(parents=True, exist_ok=False)
        self.revision = 0
        try:
            result = runtime.extract(text, self.base_url)
        except Exception as exc:
            result = {"status": "error", "scenario_text": text, "error": str(exc)}
        result["model_endpoint"] = self.base_url
        save_new_json(self.directory / "extraction.json", result)
        if result["status"] in ("error", "invalid_extraction"):
            raise ValueError(result.get("error", "Extraction failed"))
        self.extraction = deepcopy(result)
        self.scenario = text
        return deepcopy(result)

    def inputs(self, oil, rate, horizon, targets):
        if self.extraction is None:
            raise ValueError("Extract the current scenario first.")
        value = deepcopy(self.extraction["effective_inputs"])
        for key, text in (("oil_change_percent", oil), ("treasury_10y_change_basis_points", rate)):
            try:
                value[key] = None if not text.strip() else runtime.parse_answer(key, text)
            except ValueError as exc:
                raise ValueError(f"{key}: {exc}") from exc
        value["time_horizon_trading_days"] = horizon
        value["affected_sectors"] = list(targets)
        return runtime.validate_inputs(value)

    def calculate(self, text, oil, rate, horizon, targets, confirmed):
        if text != self.scenario:
            raise ValueError("The scenario changed. Extract it again before calculating.")
        record = self.inputs(oil, rate, horizon, targets)
        missing = runtime.missing_inputs(record)
        if missing:
            raise ValueError("Complete these inputs: " + ", ".join(missing))
        if not confirmed:
            raise ValueError("Review the inputs and tick the confirmation box.")
        model_bytes = (self.root / "data/processed/baseline_model.json").read_bytes()
        simulation = runtime.simulate(record, json.loads(model_bytes), confirmed=True)
        result = deepcopy(self.extraction)
        result.update(effective_inputs=record, confirmed=True,
                      confirmation_scope=list(runtime.REQUIRED),
                      status=simulation["status"], simulation=simulation,
                      clarification_questions={},
                      baseline_sha256=hashlib.sha256(model_bytes).hexdigest())
        for key in runtime.REQUIRED:
            previous = self.extraction["effective_inputs"][key]
            if record[key] != previous:
                result["input_sources"][key] = "user_supplied_assumption" if previous is None or previous == [] else "user_edited_assumption"
        path = self.directory / f"result-{self.revision + 1:03d}.json"
        save_new_json(path, result)
        self.revision += 1
        return result, path


def results_html(result, path):
    simulation = result["simulation"]
    rows = []
    for estimate in simulation["estimates"]:
        returns = estimate["return_percent"]
        fallback = "Unconditional fallback" if estimate["used_unconditional_fallback"] else "Oil/yield group"
        cells = [escape(estimate["ticker"]), str(estimate["horizon_trading_days"]),
                 *(f"{returns[key]:+.2f}%" for key in ("p10", "median", "p90")),
                 str(estimate["training_rows_used"]), fallback]
        rows.append("<tr>" + "".join(f'<td style="padding:9px;border-bottom:1px solid #ddd">{c}</td>' for c in cells) + "</tr>")
    calibrated = simulation.get("range_target_coverage") is not None
    headings = ("ETF", "Trading days", "Lower range bound" if calibrated else "10th percentile",
                "Median", "Upper range bound" if calibrated else "90th percentile",
                "Training rows", "Estimate source")
    header = "".join(f'<th scope="col" style="padding:9px;text-align:left">{h}</th>' for h in headings)
    limits = "".join("<li>" + escape(line) + "</li>" for line in simulation["limitations"])
    description = ("Validation-calibrated historical 80% range; observed coverage can vary by period. "
                   if calibrated else "Returns within the selected historical group. ")
    return ("<h3>3. Historical results</h3><p>" + description + "These are not forecasts.</p>"
            f'<div style="overflow-x:auto"><table><thead><tr>{header}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
            f"<details><summary>Method and limitations</summary><ul>{limits}</ul></details>"
            f"<p>Saved to <code>{escape(str(path))}</code></p>")


class ScenarioNotebook:
    def __init__(self, root: Path, output_root: Path | None = None, *, base_url="http://127.0.0.1:8080"):
        import ipywidgets as w
        self.session = ScenarioSession(root, output_root, base_url=base_url)
        self.loading = False
        self.scenario = w.Textarea(
            value="WTI oil rises 4 percent and the US 10-year Treasury yield is unchanged. Analyze SPY and XLE over 5 trading days.",
            description="Scenario", layout=w.Layout(width="100%", height="110px"))
        self.extract_button = w.Button(description="Extract scenario", button_style="primary", icon="search")
        self.status = w.HTML("<p>Start by extracting the example, or enter your own scenario.</p>")
        self.context = w.HTML()
        self.oil = w.Text(description="WTI change (%)", placeholder="Unknown: enter your assumption", style={"description_width": "180px"}, layout=w.Layout(width="100%"))
        self.rate = w.Text(description="10-year yield (bps)", placeholder="Unknown: enter your assumption", style={"description_width": "180px"}, layout=w.Layout(width="100%"))
        self.horizon = w.Dropdown(description="Trading days", options=[("Choose a horizon", None), ("1", 1), ("5", 5), ("20", 20)], style={"description_width": "180px"})
        self.targets = {ticker: w.Checkbox(description=ticker, value=False, indent=False, layout=w.Layout(width="95px")) for ticker in runtime.ALLOWED_TICKERS}
        self.confirm = w.Checkbox(description="I checked the numbers, ETF targets, and trading-day horizon.", value=False, indent=False, layout=w.Layout(width="100%"))
        self.calculate_button = w.Button(description="Calculate historical ranges", button_style="success", layout=w.Layout(width="240px"), disabled=True)
        self.results = w.HTML()
        self.editors = [self.oil, self.rate, self.horizon, *self.targets.values()]
        for editor in self.editors:
            editor.disabled = True
            editor.observe(self._edited, names="value")
        self.confirm.disabled = True
        self.confirm.observe(self._confirmed, names="value")
        self.scenario.observe(self._scenario_changed, names="value")
        self.extract_button.on_click(self._extract)
        self.calculate_button.on_click(self._calculate)
        review = w.VBox([
            w.HTML("<h3>2. Review assumptions</h3><p>Blank means unknown. Enter 0 only when you intend no change. Changes you enter are saved as your assumptions.</p>"),
            self.context, self.oil, self.rate, self.horizon,
            w.HTML("<p>Choose ETF targets:</p>"),
            w.HBox(list(self.targets.values()), layout=w.Layout(flex_flow="row wrap")),
            self.confirm, self.calculate_button,
        ], layout=w.Layout(border="1px solid #ddd", padding="16px", margin="12px 0"))
        self.widget = w.VBox([
            w.HTML("<h2>Market scenario explorer</h2><p>Explore a historical oil/yield baseline using assumptions you review. This prototype does not predict an event's causal market impact.</p><h3>1. Describe a scenario</h3>"),
            self.scenario, self.extract_button, self.status, review, self.results,
        ], layout=w.Layout(max_width="1000px", width="100%", padding="12px"))

    def _read_inputs(self):
        return self.session.inputs(self.oil.value, self.rate.value, self.horizon.value,
                                   [key for key, widget in self.targets.items() if widget.value])

    def _sync(self):
        valid = False
        if self.session.extraction is not None:
            try:
                record = self._read_inputs()
                missing = runtime.missing_inputs(record)
                message = "Fill the missing inputs: " + ", ".join(missing) if missing else "Inputs are complete. Review them and tick the confirmation box."
                valid = not missing
            except ValueError as exc:
                message = str(exc)
            self.status.value = "<p>" + escape(message) + "</p>"
        self.confirm.disabled = not valid
        self.calculate_button.disabled = not (valid and self.confirm.value)

    def _edited(self, change):
        if self.loading:
            return
        self.confirm.value = False
        self.results.value = ""
        self._sync()

    def _confirmed(self, change):
        if not self.loading:
            self._sync()

    def _scenario_changed(self, change):
        if self.loading:
            return
        self.session.clear()
        self.confirm.value = False
        self.confirm.disabled = True
        self.calculate_button.disabled = True
        self.results.value = ""
        self.context.value = ""
        for editor in self.editors:
            editor.disabled = True
        self.status.value = "<p>Scenario changed. Click Extract scenario before reviewing inputs.</p>"

    def _extract(self, button):
        self.loading = True
        self.extract_button.disabled = True
        self.scenario.disabled = True
        self.confirm.value = False
        self.confirm.disabled = True
        self.calculate_button.disabled = True
        self.results.value = ""
        self.context.value = ""
        for editor in self.editors:
            editor.disabled = True
        self.status.value = "<p>Extracting with the local model...</p>"
        try:
            result = self.session.begin(self.scenario.value)
            record = result["effective_inputs"]
            self.oil.value = "" if record["oil_change_percent"] is None else str(record["oil_change_percent"])
            self.rate.value = "" if record["treasury_10y_change_basis_points"] is None else str(record["treasury_10y_change_basis_points"])
            self.horizon.value = record["time_horizon_trading_days"]
            for ticker, widget in self.targets.items():
                widget.value = ticker in record["affected_sectors"]
            countries = ", ".join(record["countries"]) or "None extracted with text evidence"
            associations = ", ".join(item["model_country"] for item in result.get("unverified_country_associations", []))
            self.context.value = (f"<p>Event: {escape(record['event_type'])}<br>Countries: {escape(countries)}</p>"
                                  "<p>Event and country labels are context only; they do not change the return calculation.</p>"
                                  + (f"<p>Unverified country associations, excluded from stated countries: {escape(associations)}</p>" if associations else ""))
            for editor in self.editors:
                editor.disabled = False
            self._sync()
        except Exception as exc:
            self.status.value = "<p>Extraction failed: " + escape(str(exc)) + ". Check that Terminal 1's model server is running, then retry.</p>"
        finally:
            self.loading = False
            self.extract_button.disabled = False
            self.scenario.disabled = False

    def _calculate(self, button):
        self.calculate_button.disabled = True
        self.results.value = ""
        try:
            result, path = self.session.calculate(
                self.scenario.value, self.oil.value, self.rate.value, self.horizon.value,
                [key for key, widget in self.targets.items() if widget.value], self.confirm.value)
            self.results.value = results_html(result, path)
            self.status.value = "<p>Historical ranges calculated and saved.</p>"
        except Exception as exc:
            self.status.value = "<p>Cannot calculate: " + escape(str(exc)) + "</p>"
        finally:
            self.loading = True
            self.confirm.value = False
            self.loading = False
            self.calculate_button.disabled = True

    def display(self):
        from IPython.display import display
        display(self.widget)
        return self
