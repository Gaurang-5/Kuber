import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import evaluate_release_extraction as evaluation


class ReleaseEvaluationTests(unittest.TestCase):
    def test_pending_labels_rejected_before_model_call(self):
        with TemporaryDirectory() as tmp, patch.object(evaluation, 'extract') as model:
            path = Path(tmp) / 'synthetic-pending.csv'
            path.write_text('id,scenario_text,review_status\nfixture,Synthetic scenario,pending\n')
            with self.assertRaises(ValueError):
                evaluation.run(path, Path(tmp) / 'run', 'http://unused')
            model.assert_not_called()
            self.assertFalse((Path(tmp) / 'run').exists())

    def test_invalid_response_retained_and_diagnostic_never_scores(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp); path = root / 'cases.csv'
            with path.open('w', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=['id', 'scenario_text'])
                writer.writeheader(); writer.writerow({'id': 'one', 'scenario_text': 'test'})
            response = {'api_response': {'choices': [{'message': {'content': 'bad json'}}]}}
            with patch.object(evaluation, 'extract', return_value=response):
                summary = evaluation.run(path, root / 'out', 'http://unused', True)
            self.assertEqual(summary['errors'], ['one'])
            self.assertNotIn('raw_matches', summary)
            saved = json.loads((root / 'out/responses.jsonl').read_text())
            self.assertEqual(saved['result'], response)


if __name__ == '__main__':
    unittest.main()
