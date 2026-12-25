"""Check AIO GPT model filenames and optional contents without network requests."""
import argparse
import hashlib
from pathlib import Path
import re
import sys

MANIFEST = Path(__file__).resolve().parents[1] / 'docs/aio-gpt.sha256'


def files(root):
    seen = set()
    for row in MANIFEST.read_text(encoding='utf8').splitlines():
        expected, name = row.split('  ', 1)
        path = (root / name).resolve()
        if not (re.fullmatch('[a-f0-9]{64}', expected) and path.is_relative_to(root) and path not in seen):
            raise ValueError('Некорректный список AIO GPT')
        seen.add(path)
        yield name, path, expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('C:/AI/MODELS'))
    parser.add_argument('--sha256', action='store_true', help='Read and hash every file')
    args = parser.parse_args()
    ok = total = 0
    for name, path, expected in files(args.root.resolve()):
        total += 1
        if not path.is_file():
            print('Нет файла ·', name)
            continue
        if args.sha256:
            with path.open('rb') as buf:
                if hashlib.file_digest(buf, 'sha256').hexdigest() != expected:
                    print('Другой SHA-256 ·', name)
                    continue
        ok += 1
    print(f'Совпало {ok} из {total}', 'по SHA-256' if args.sha256 else 'по имени')
    return int(ok != total)


if __name__ == '__main__':
    sys.exit(main())
