"""Audit NRC LMDG's published per-host Windows label CSVs (not a path scorer).

No attack tool or program from the dataset is imported or executed. No host
sequence is promoted to a directed remote-authentication path on timing alone.
"""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / 'data' / 'external' / 'blind_public'
NAME = re.compile(r'Host-(.+)_Log-Security_Sc-(\d+)_Ver-(\d+)_Tri-(\d+)_Stp-(\d+)_StpSucc-([01])\.csv', re.I)


def inventory(directory):
    counts, hosts, trials, schemas = Counter(), set(), set(), set()
    step_files = 0
    for path in sorted(Path(directory).glob('*.csv')):
        matched = NAME.fullmatch(path.name)
        if not matched:
            raise ValueError(f'Unexpected label name: {path.name}')
        host, scenario, version, trial, _, _ = matched.groups()
        hosts.add(host.casefold())
        trials.add((scenario, version, trial))
        step_files += 1
        with path.open(encoding='utf-8-sig', newline='') as file:
            rows = csv.DictReader(file)
            schema = tuple(rows.fieldnames or ())
            if set(schema) != {'RecordId', 'EventID', 'TimeCreated'}:
                raise ValueError(f'Unexpected label columns: {schema}')
            schemas.add(schema)
            counts.update(str(int(row['EventID'])) for row in rows)
    if not step_files:
        raise ValueError('No NRC label files found; extract the official Labelled Malicious Events archive first.')
    return {'step_files': step_files, 'labeled_rows': sum(counts.values()),
            'reporting_hosts': len(hosts), 'unique_trials': len(trials), 'column_schemas': sorted(schemas),
            'event_id_counts': dict(sorted(counts.items())), 'success_logon_ids': counts['4624'],
            'failure_logon_ids': counts['4625'], 'explicit_credential_attempt_ids': counts['4648'],
            'has_directed_host_pairs': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--labels', type=Path, default=ROOT / 'Labeled_Malicious_Events')
    parser.add_argument('--write-receipt', type=Path)
    args = parser.parse_args()
    result = inventory(args.labels)
    archive = args.labels.parent / 'labels.7z'
    if archive.exists():
        result['archive_sha256'] = hashlib.sha256(archive.read_bytes()).hexdigest()
    result['source'] = 'https://doi.org/10.4224/40003589'
    output = json.dumps(result, indent=2) + '\n'
    if args.write_receipt:
        args.write_receipt.write_text(output, encoding='utf-8')
    print(output, end='')
