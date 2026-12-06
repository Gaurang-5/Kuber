import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from package_notebook_ui import build
from notebook_integrity import verify_bundle
from test_scenario_runtime import model


class NotebookIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        synthetic = self.root / 'synthetic-model.json'
        synthetic.write_text(json.dumps(model()))
        with zipfile.ZipFile(build(self.root / 'bundle.zip', model_path=synthetic)) as archive:
            archive.extractall(self.root)
        self.root /= 'scenario-ui'
        self.path = self.root / 'Scenario Simulator.ipynb'

    def test_saved_notebook_outputs_do_not_break_integrity(self):
        notebook = json.loads(self.path.read_text())
        notebook['metadata']['widgets'] = {'saved': True}
        notebook['cells'][1]['execution_count'] = 3
        notebook['cells'][1]['outputs'] = [{'output_type': 'stream', 'name': 'stdout', 'text': 'result'}]
        notebook['cells'][1]['source'] = notebook['cells'][1]['source'].splitlines(keepends=True)
        notebook['cells'].append({'cell_type': 'code', 'source': '', 'outputs': [], 'execution_count': None})
        self.path.write_text(json.dumps(notebook))
        verify_bundle(self.root)

    def test_changed_endpoint_or_extra_executable_cell_is_rejected(self):
        original = json.loads(self.path.read_text())
        for mode in ('endpoint', 'extra'):
            notebook = json.loads(json.dumps(original))
            if mode == 'endpoint':
                notebook['cells'][1]['source'] += '\nprint("changed")'
            else:
                notebook['cells'].append({'cell_type': 'code', 'source': 'print("extra")'})
            self.path.write_text(json.dumps(notebook))
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, 'source changed'):
                verify_bundle(self.root)

    def test_changed_runtime_is_rejected(self):
        (self.root / 'scripts/scenario_runtime.py').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
            verify_bundle(self.root)
