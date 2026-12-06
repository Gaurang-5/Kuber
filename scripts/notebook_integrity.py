"""Verify bundle files while allowing notebook outputs and execution metadata."""
import hashlib
import json


def notebook_sources(notebook):
    cells = []
    for cell in notebook['cells']:
        source = cell.get('source', '')
        if isinstance(source, list):
            source = ''.join(source)
        kind = cell['cell_type']
        # Jupyter adds an empty trailing code cell after Shift+Enter.
        if kind == 'code' and not source.strip():
            continue
        cells.append({'cell_type': kind, 'source': source})
    return cells


def verify_bundle(root):
    manifest = json.loads((root / 'manifest.json').read_text())
    sources = None
    for name, expected in manifest.items():
        path = (root / name).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError('Manifest path escapes bundle')
        if name.endswith('.ipynb') and 'notebook_sources.json' in manifest:
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Bundle checksum mismatch: {name}')
    if 'notebook_sources.json' in manifest:
        sources = json.loads((root / 'notebook_sources.json').read_text())
        for name in manifest:
            if name.endswith('.ipynb'):
                actual = notebook_sources(json.loads((root / name).read_text()))
                if actual != sources[name]:
                    raise ValueError(f'Notebook source changed: {name}')
