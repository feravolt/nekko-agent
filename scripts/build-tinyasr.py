"""Build only the CPU recognizer. No model files enter the app or its archives."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCHES = ROOT / 'patches/tinyasr'
REV = (PATCHES / 'base-commit').read_text(encoding='ascii').strip()
URL = "https://github.com/dkaraush/tinyasr.git"


def build():
    output = ROOT / 'apps/desktop/resources/bin'
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        def git(*args):
            subprocess.run(['git', '-c', 'core.autocrlf=false', *args], cwd=repo, check=True)

        # Fetch only the pinned dependency-free Rust sources, never upstream's model tree.
        git('init', '-q')
        git('remote', 'add', 'origin', URL)
        git('config', 'remote.origin.promisor', 'true')
        git('config', 'remote.origin.partialclonefilter', 'blob:none')
        git('fetch', '-q', '--depth=1', '--filter=blob:none', 'origin', REV)
        git('sparse-checkout', 'set', '--cone', 'src')
        git('checkout', '-q', '--detach', REV)
        if (repo / 'LICENSE').read_text('utf8') != (ROOT / 'vendor/model-licenses/tinyasr-Apache-2.0.txt').read_text('utf8'):
            raise ValueError('Review the TinyASR license before building')
        for patch in (PATCHES / 'series').read_text(encoding='ascii').splitlines():
            git('apply', '--index', str(PATCHES / patch))
        tree = subprocess.check_output(['git', 'write-tree'], cwd=repo, text=True).strip()
        if tree != '8cfed6bbfa14c61f9dd6df65b26295565cbdb676':
            raise ValueError('Check the TinyASR patch series')
        (repo / 'src/bin').mkdir(exist_ok=True)
        shutil.copyfile(ROOT / 'apps/desktop/diffusion/tinyasr.rs', repo / 'src/bin/nekko-tinyasr.rs')
        env = dict(os.environ, CARGO_PROFILE_RELEASE_OPT_LEVEL='3', CARGO_PROFILE_RELEASE_LTO='fat',
                   CARGO_PROFILE_RELEASE_CODEGEN_UNITS='1', CARGO_TARGET_DIR=str(repo / 'target'),
                   RUSTFLAGS='-Ctarget-cpu=haswell')
        subprocess.run(['cargo', 'build', '--offline', '--release', '--bin', 'nekko-tinyasr'],
                       cwd=repo, env=env, check=True)
        shutil.copy2(repo / 'target/release/nekko-tinyasr.exe', output)
        shutil.copy2(repo / 'LICENSE', output / 'LICENSE.tinyasr')
        shutil.copy2(ROOT / 'vendor/model-licenses/silero-vad-MIT.txt', output / 'LICENSE.silero-vad')


if __name__ == '__main__':
    build()
