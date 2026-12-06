"""Collect diagnostic responses or score a frozen, human-reviewed CSV."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import statistics
import time

from scenario_extraction import OUTPUT_FIELDS, SYSTEM_PROMPT, normalize_record, score_record
from scenario_runtime import extract


def load_cases(path, diagnostic=False):
    with Path(path).open(newline='') as handle:
        rows = list(csv.DictReader(handle))
    if not rows or len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Cases must be nonempty and have unique IDs')
    for row in rows:
        if not row['scenario_text'].strip():
            raise ValueError('Empty scenario')
        if diagnostic:
            continue
        reviewers = [row.get(k, '').strip() for k in ('reviewer_1', 'reviewer_2')]
        if row.get('review_status') != 'reviewed' or not all(reviewers) or reviewers[0] == reviewers[1]:
            raise ValueError(f"{row['id']}: two distinct human reviewers and reviewed status required")
        for field in ('reviewer_1_expected_json', 'reviewer_2_expected_json', 'adjudicated_expected_json'):
            normalize_record(json.loads(row[field]))
    return rows


def run(cases, output, endpoint, diagnostic=False):
    rows = load_cases(cases, diagnostic)
    output.mkdir(parents=True, exist_ok=False)
    data = Path(cases).read_bytes()
    (output / 'frozen_cases.csv').write_bytes(data)
    metadata = {'mode': 'UNREVIEWED DIAGNOSTIC - NO ACCURACY CLAIM' if diagnostic else 'reviewed evaluation',
                'cases_sha256': hashlib.sha256(data).hexdigest(), 'endpoint': endpoint,
                'prompt_sha256': hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest(),
                'system_prompt': SYSTEM_PROMPT}
    (output / 'run.json').write_text(json.dumps(metadata, indent=2))
    results = []
    with (output / 'responses.jsonl').open('x') as handle:
        for row in rows:
            item = {'id': row['id'], 'json_valid': False, 'schema_valid': False,
                    'raw_matches': {}, 'effective_matches': {}}
            start = time.monotonic()
            try:
                item['result'] = value = extract(row['scenario_text'], endpoint)
                choice = value['api_response']['choices'][0]
                raw = json.loads(choice['message']['content'])
                item['json_valid'] = True
                normalize_record(raw)
                item['schema_valid'] = True
                if choice['finish_reason'] != 'stop' or value['status'] == 'invalid_extraction':
                    raise ValueError(value.get('error', 'Incomplete generation'))
                if not diagnostic:
                    expected = json.loads(row['adjudicated_expected_json'])
                    item['raw_matches'] = score_record(raw, expected)
                    item['effective_matches'] = score_record(value['effective_inputs'], expected)
                item['runtime_changed_fields'] = [k for k in OUTPUT_FIELDS
                    if normalize_record(raw)[k] != normalize_record(value['effective_inputs'])[k]]
            except Exception as exc:
                item['error'] = str(exc)
            item['latency_seconds'] = time.monotonic() - start
            results.append(item)
            handle.write(json.dumps(item) + '\n'); handle.flush()
            print(row['id'], 'ERROR' if 'error' in item else 'collected', flush=True)
    summary = {'mode': metadata['mode'], 'cases': len(rows),
               'json_valid': sum(r['json_valid'] for r in results),
               'schema_valid': sum(r['schema_valid'] for r in results),
               'errors': [r['id'] for r in results if 'error' in r],
               'median_latency_seconds': statistics.median(r['latency_seconds'] for r in results),
               'max_latency_seconds': max(r['latency_seconds'] for r in results),
               'runtime_changed_cases': [r['id'] for r in results if r.get('runtime_changed_fields')]}
    if not diagnostic:
        for variant in ('raw_matches', 'effective_matches'):
            summary[variant] = {field: sum(r[variant].get(field, False) for r in results) / len(rows)
                                for field in (*OUTPUT_FIELDS, 'all_fields')}
    (output / 'summary.json').write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cases', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--endpoint', default='http://ministral-inference:8080')
    parser.add_argument('--diagnostic', action='store_true', help='Collect unreviewed responses without accuracy scoring')
    args = parser.parse_args()
    run(args.cases, args.output, args.endpoint, args.diagnostic)
