"""Repackage a staged Windows build for private use. Keep public artifacts separate."""
import argparse
import json
import shutil
from contextlib import contextmanager
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / 'apps/desktop'


def upstream(path):
    base = (ROOT / 'patches/base-commit').read_text().strip()
    return subprocess.check_output(['git', 'show', f'{base}:{path.relative_to(ROOT).as_posix()}'],
                                   cwd=ROOT).decode('utf-8')


def remember(directory):
    # Keep only static files in a per-user directory outside the installation.
    # There is no mark, icon or personal flag in the public update package.
    directory.mkdir(parents=True, exist_ok=True)
    components = DESKTOP / 'src/renderer/components'
    mark = re.search(r"const BRAND_HEAD =\s*'([^']+)'", upstream(components / 'BrandMark.tsx'))
    face = re.search(r'<path d="([^"]+)" fill="#16161c"', upstream(components / 'Mascot.tsx'))
    if not mark or not face:
        raise ValueError('Check the upstream icon and mascot paths.')
    paths = dict(mark=mark[1], face=face[1])
    if not all(re.fullmatch(r'M[MLHVCSQTAZ0-9., -]+Z', d) for d in paths.values()):
        raise ValueError('Unexpected SVG command.')
    for name in ('icon.ico', 'icon.png'):
        shutil.copyfile(DESKTOP / 'build' / name, directory / name)
    marker = directory / 'art.json'
    stage = marker.with_suffix('.tmp')
    stage.write_text(json.dumps(paths), encoding='utf8')
    stage.replace(marker)


def identity(path, text):
    if path.name in {'BrandMark.tsx', 'Mascot.tsx'}:
        return upstream(path)
    if path.name == 'scene.rs':
        # Preserve the localized controls and model links in the installer.
        base = upstream(path)
        for start, end in [('const MARK:', 'const MARK_X:'), ('fn static_svg(', 'fn paint_backdrop(')]:
            text = text[:text.index(start)] + base[base.index(start):base.index(end)] + text[text.index(end):]
    return text.replace('FeraVolt AIO', 'Nekko Agent').replace('build/feravolt.ico', 'build/icon.ico')


@contextmanager
def personal_assets():
    files = [DESKTOP / path for path in (
        'electron-builder.yml', 'src/main/index.ts', 'src/main/appIdentity.ts', 'src/renderer/personal.ts', 'src/renderer/index.html',
        *('src/renderer/components/' + name + '.tsx' for name in ('BrandMark', 'Mascot', 'NavRail', 'TitleBar')),
    )] + [ROOT / 'crates/nekko-setup' / path for path in (
        'build.rs', 'windows/nekko-setup.rc', 'src/ui.rs', 'src/scene.rs', 'src/windows.rs', 'src/install.rs', 'src/main.rs',
    )]
    changes = {}
    try:
        for path in files:
            original = path.read_bytes()
            replacement = identity(path, original.decode('utf-8')).encode('utf-8')
            if original != replacement:
                changes[path] = (original, replacement)
                path.write_bytes(replacement)
        yield
    finally:
        for path, (original, replacement) in changes.items():
            if path.read_bytes() == replacement:
                path.write_bytes(original)


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('version', nargs='?')
    args.add_argument('--remember', action='store_true', help='Keep private artwork across Windows updates for this user.')
    opts = args.parse_args()
    version = opts.version
    if opts.remember:
        remember(Path(os.environ['LOCALAPPDATA']) / 'FeraVolt AIO/personal-v1')
        if not version:
            sys.exit(0)
    if not version:
        args.error('Specify a version or --remember.')
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        args.error('Specify the public build version.')
    if not (DESKTOP / 'resources/bin/nekkod.exe').is_file():
        args.error('Stage the public build and retain its toolchain environment first.')
    os.environ['NEKKO_SETUP_VERSION'] = version
    os.environ['CSC_IDENTITY_AUTO_DISCOVERY'] = 'false'
    with personal_assets():
        subprocess.run(['npm.cmd', 'run', 'build'], cwd=DESKTOP, check=True)
        subprocess.run(['node', 'scripts/third-party.mjs', 'notices'], cwd=ROOT, check=True)
        subprocess.run([str(ROOT / 'node_modules/.bin/electron-builder.cmd'), '--win', 'nsis', '--x64',
                        '--publish', 'never', '-c.extraMetadata.version=' + version,
                        '-c.directories.output=release-private', '-c.electronDist=../../node_modules/electron/dist',
                        '-c.nsis.runAfterFinish=false'], cwd=DESKTOP, check=True)
