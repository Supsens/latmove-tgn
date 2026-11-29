"""Prepare the frozen, bounded RBA prefix without writing raw input or scoring."""

import argparse
import csv
import hashlib
import io
import json
import re
import struct
import zlib
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

import polars as pl

URL = 'https://github.com/das-group/rba-dataset/releases/download/v1.0.0/rba-dataset.zip'
ARCHIVE_SIZE = 1_093_700_330
RANGE_BYTES = 32 * 1024**2
INFLATION_CAP = 128 * 1024**2
MIN_ROWS = 200_000
REQUIRED = ('Login Timestamp', 'IP Address', 'Login Successful', 'Is Account Takeover', 'Is Attack IP')


def clock_second(value):
    if value.isdecimal() and len(value) in (10, 13, 16, 19):
        return int(value[:10])
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return int(parsed.timestamp() // 1)


def normalize(stream, *, min_rows=MIN_ROWS):
    rows = csv.reader(stream, strict=True)
    header = next(rows, [])
    if not all(header.count(field) == 1 for field in REQUIRED):
        raise ValueError('Required login fields not uniquely available')
    indices = [header.index(field) for field in REQUIRED]
    values = {'true': True, 'false': False}
    aliases, records, refs = {}, [], []
    last = None
    for ordinal, row in enumerate(rows, 1):
        if len(row) != len(header):
            raise ValueError(f'Malformed login record {ordinal}')
        stamp = clock_second(row[indices[0]])
        if last is not None and stamp < last:
            raise ValueError('Publisher recording chronology is not nondecreasing')
        if ordinal > min_rows and stamp > last:
            break
        ip = row[indices[1]].strip()
        if not ip:
            raise ValueError('Missing source token')
        alias = aliases.setdefault(ip, len(aliases) + 1)
        try:
            success, ato, attack_ip = (values[row[i].strip().lower()] for i in indices[2:])
        except KeyError:
            raise ValueError(f'Invalid boolean at login record {ordinal}') from None
        records.append((ordinal, stamp, f'rba-src-{alias}', 'rba-sso', 'Unknown', 'Network', success))
        refs.append((ordinal, int(ato), int(attack_ip)))
        last = stamp
    else:
        raise ValueError('Archive prefix cannot prove the terminal second boundary')
    events = pl.DataFrame(records, schema={'event_id': pl.Int64, 'timestamp': pl.Int64,
                         'source_host': pl.String, 'destination_host': pl.String,
                         'authentication_type': pl.String, 'logon_type': pl.String,
                         'success': pl.Boolean}, orient='row')
    labels = pl.DataFrame(refs, schema={'event_id': pl.Int64, 'label': pl.UInt8,
                         'attack_ip_proxy': pl.UInt8}, orient='row')
    return events, labels


def fetch():
    request = Request(URL, headers={'Range': f'bytes=0-{RANGE_BYTES - 1}',
                                    'Accept-Encoding': 'identity', 'User-Agent': 'RBA-study-prefix/1'})
    with urlopen(request, timeout=45) as response:
        if (response.status != 206 or response.headers.get('Content-Range') !=
                f'bytes 0-{RANGE_BYTES - 1}/{ARCHIVE_SIZE}'):
            raise ValueError('Publisher did not serve the locked byte range')
        data = response.read(RANGE_BYTES + 1)
    if len(data) != RANGE_BYTES:
        raise ValueError('Publisher byte range was incomplete')
    return data


def extract_csv(data):
    offset = 0
    while offset + 30 <= min(len(data), 4 * 1024**2):
        signature, _, flags, method, _, _, _, zip_size, _, nlen, xlen = struct.unpack_from('<4s5H3I2H', data, offset)
        if signature != b'PK\x03\x04' or flags & 1:
            raise ValueError('ZIP entry does not have a usable local header')
        name = data[offset + 30:offset + 30 + nlen].decode('utf-8')
        start = offset + 30 + nlen + xlen
        if re.fullmatch(r'(?:rba-dataset/)?rba-dataset\.csv', name) and method == 8:
            compressed = memoryview(data)[start:] if zip_size in (0, 0xFFFFFFFF) else memoryview(data)[start:start + zip_size]
            plain = zlib.decompressobj(-zlib.MAX_WBITS).decompress(compressed, max_length=INFLATION_CAP)
            return name, plain
        known_metadata = name in ('LICENSE', 'README.md', 'RESULTS.md', 'images/') or re.fullmatch(r'images/[a-z0-9_-]+\.png', name)
        if not known_metadata:
            raise ValueError(f'Unexpected ZIP member before the expected CSV ({name!r}, method {method})')
        if flags & 8 or zip_size > 1024**2:
            raise ValueError('Cannot safely skip ZIP metadata entry')
        offset = start + zip_size
    raise ValueError('Expected deflate CSV member unavailable in the release prefix')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def prepare(output):
    if output.exists():
        raise FileExistsError('Output already exists')
    data = fetch()
    name, inflated = extract_csv(data)
    events, labels = normalize(io.TextIOWrapper(io.BytesIO(inflated), encoding='utf-8-sig', newline=''))
    output.mkdir(parents=True, exist_ok=False)
    events.write_parquet(output / 'events.parquet')
    labels.write_parquet(output / 'labels.parquet')
    receipt = {
        'schema': 'rba-authentication-prefix/v1', 'release': 'das-group/rba-dataset v1.0.0',
        'source_url': URL, 'archive_bytes': ARCHIVE_SIZE, 'prefix_bytes': len(data),
        'zip_member': name, 'inflated_bytes': len(inflated), 'compressed_prefix_sha256': digest(data),
        'inflated_prefix_sha256': digest(inflated), 'min_requested_rows': MIN_ROWS,
        'rows': len(events), 'source_nodes': events['source_host'].n_unique(),
        'seconds': [events['timestamp'][0], events['timestamp'][-1]],
        'boundary_ties': len(events) - MIN_ROWS,
        'label_positives': {'account_takeover': labels['label'].sum(),
                            'attack_ip_proxy': labels['attack_ip_proxy'].sum()},
        'files_sha256': {p: digest((output / p).read_bytes()) for p in ('events.parquet', 'labels.parquet')},
        'preparer_sha256': digest(Path(__file__).read_bytes()),
        'protocol_sha256': digest(Path(__file__).with_name('PROTOCOL.md').read_bytes()),
        'scope': 'Synthesized single logical SSO service; not a lateral-movement or real incident benchmark.',
    }
    (output / 'receipt.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(json.dumps(receipt, sort_keys=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    prepare(parser.parse_args().out)
