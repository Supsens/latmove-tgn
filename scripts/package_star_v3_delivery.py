"""Build a bounded, allowlisted source/document snapshot without private state.

Run only after the final paper and cloud handoff are stable. This performs no
training, model fitting, dataset preparation, network access or recursive delete.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
SOURCE_SUFFIXES = {'.py', '.ps1', '.sh', '.toml', '.yaml', '.yml', '.md', '.json',
                   '.txt', '.csv', '.ts', '.tsx', '.js', '.mjs', '.cjs', '.css',
                   '.html', '.svg', '.ico', '.png', '.jpg', '.jpeg'}
EXCLUDED_PARTS = {'__pycache__', '.git', '.venv', 'node_modules', '.next', '.build',
                  '.pytest_cache', '.mypy_cache', '.ruff_cache', 'test-results',
                  'playwright-report', '.turbo'}
DENIED_NAMES = {'.env', '.env.local', '.env.production', '.env.development',
                'credentials', 'credentials.json', 'id_rsa', 'id_ed25519',
                'stop-keep-awake'}


def select_files() -> list[Path]:
    files: set[Path] = set()
    for folder in ('src', 'tests', 'configs', 'scripts', 'cloud/star_v3',
                   'data/fixtures', 'third_party/tgn', 'dashboard/app',
                   'dashboard/components', 'dashboard/lib', 'dashboard/e2e',
                   'dashboard/public', 'docs/implementation'):
        base = ROOT / folder
        if not base.exists():
            continue
        for path in base.rglob('*'):
            relative = path.relative_to(ROOT)
            if not path.is_file() or path.is_symlink():
                continue
            if set(relative.parts) & EXCLUDED_PARTS or path.name in DENIED_NAMES:
                continue
            if path.name.startswith('.env') or path.suffix.lower() in {'.pem', '.key'}:
                continue
            if path.suffix.lower() in SOURCE_SUFFIXES or path.name == 'LICENSE':
                files.add(path)
    for name in ('README.md', 'pyproject.toml', 'uv.lock', 'start_hybrid.ps1',
                 'LICENSE', 'LICENSE.md', 'LICENSE.txt', 'dashboard/package.json',
                 'dashboard/package-lock.json', 'dashboard/tsconfig.json',
                 'dashboard/next.config.ts', 'dashboard/next-env.d.ts',
                 'dashboard/vitest.config.ts', 'dashboard/vitest.setup.ts',
                 'dashboard/playwright.config.ts', 'dashboard/AGENTS.md',
                 'submission/START_HERE.md', 'submission/STAR_TGN_Phase_I_Report.docx',
                 'submission/STAR_TGN_Phase_I_Report.pdf',
                 'submission/STAR_TGN_External_Review.pptx'):
        path = ROOT / name
        if path.is_file():
            files.add(path)
    paper = ROOT / 'paper/star_tgn_hybrid_v3'
    for path in paper.rglob('*'):
        if path.is_file() and not path.is_symlink() and not (set(path.relative_to(ROOT).parts) & EXCLUDED_PARTS) and path.suffix.lower() in {'.tex', '.bib', '.pdf', '.md', '.py', '.csv', '.json'}:
            files.add(path)
    required = ['submission/STAR_TGN_Phase_I_Report.docx', 'submission/STAR_TGN_External_Review.pptx',
                'paper/star_tgn_hybrid_v3/main.pdf', 'paper/star_tgn_hybrid_v3/supplement.pdf',
                'third_party/tgn/LICENSE', 'uv.lock', 'dashboard/package-lock.json']
    missing = [name for name in required if ROOT / name not in files]
    if missing:
        raise ValueError(f'Required package inputs missing: {missing}')
    for path in files:
        if not path.resolve().is_relative_to(ROOT.resolve()):
            raise ValueError(f'Input escaped project workspace: {path}')
        if path.stat().st_size > 25 * 1024 * 1024:
            raise ValueError(f'Unexpected large package input: {path}')
    return sorted(files, key=lambda p: p.relative_to(ROOT).as_posix())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default='submission/STAR_TGN_Implementation_Package.zip')
    parser.add_argument('--inventory-only', action='store_true')
    args = parser.parse_args()
    files = select_files()
    entries = [{'path': p.relative_to(ROOT).as_posix(), 'bytes': p.stat().st_size,
                'sha256': hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
    if args.inventory_only:
        print(json.dumps({'files': len(entries), 'bytes': sum(e['bytes'] for e in entries),
                          'paths': [e['path'] for e in entries]}, indent=2))
        return
    output = (ROOT / args.output).resolve()
    if not output.is_relative_to((ROOT / 'submission').resolve()) or output.suffix.lower() != '.zip':
        raise ValueError('Package output must be a .zip inside this project submission directory')
    if output.exists():
        raise FileExistsError('Preserve the existing delivery package; choose a versioned output name')
    manifest = {'created_utc': datetime.now(timezone.utc).isoformat(),
                'scope': 'allowlisted source and documents; partial-results research draft',
                'excluded': ['credentials', 'virtual environments', 'node_modules',
                             'large datasets/checkpoints', 'historical result folders',
                             'original user templates', 'build intermediates'],
                'files': entries}
    temporary = output.with_suffix('.zip.tmp')
    if temporary.exists():
        raise FileExistsError('Preserve the previous incomplete package for inspection; choose a versioned output name')
    with ZipFile(temporary, 'w', compression=ZIP_DEFLATED) as archive:
        for path, entry in zip(files, entries, strict=True):
            payload = path.read_bytes()
            if hashlib.sha256(payload).hexdigest() != entry['sha256']:
                raise RuntimeError(f'Input changed during packaging: {path}')
            archive.writestr(entry['path'], payload)
        archive.writestr('PACKAGE_MANIFEST.json', json.dumps(manifest, indent=2))
    with ZipFile(temporary) as archive:
        if archive.testzip() is not None:
            raise RuntimeError('Archive CRC verification failed')
        for entry in entries:
            if hashlib.sha256(archive.read(entry['path'])).hexdigest() != entry['sha256']:
                raise RuntimeError(f'Archive content verification failed: {entry["path"]}')
    temporary.replace(output)
    receipt = {'path': output.relative_to(ROOT).as_posix(), 'files': len(entries),
               'bytes': output.stat().st_size,
               'sha256': hashlib.sha256(output.read_bytes()).hexdigest(),
               'verified': 'ZIP CRC and every uncompressed file SHA-256'}
    receipt_path = output.with_suffix('.manifest.json')
    receipt_path.write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    main()
