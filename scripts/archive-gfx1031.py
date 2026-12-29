"""Export the patched source trees and the two model-free Windows runtimes."""
from contextlib import contextmanager
from pathlib import Path
import copy
import shutil
import subprocess
import sys
import tempfile
import zipfile

root = Path(__file__).resolve().parents[1]
out = root / "target/artifacts"
out.mkdir(exist_ok=True, parents=True)
runtime = root / "target/release"
names = {"atomic-engine": "fe80adb0c-r11", "stable-diffusion.cpp": "400a53052-r12"}
banned = {".safetensors", ".gguf", ".ckpt", ".pfx", ".key", ".log", ".env"}
def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True, encoding="utf8")

@contextmanager
def new_archive(path):
    # Older release directories can be hard-linked to a previously built ZIP.
    # Replace the directory entry only after a complete, successful export.
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        staged = Path(temp) / path.name
        yield staged
        staged.replace(path)


def snapshot(name, tag):
    repo = root / "vendor" / name
    if git(repo, "status", "--porcelain", "--untracked-files=no").strip():
        raise RuntimeError(f"Commit or restore local changes in {name} before exporting sources")
    parts = [repo]
    for line in git(repo, "submodule", "status", "--recursive").splitlines():
        if not line.startswith(" "):
            raise RuntimeError(f"Unexpected submodule version: {line}")
        parts.append(repo / line.split()[1])
    path = out / f"{name}-{tag}-source.zip"
    with new_archive(path) as staged, zipfile.ZipFile(staged, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as dst:
        partial = staged.parent / "part.zip"
        for part in parts:
            prefix = part.relative_to(repo.parent).as_posix()
            git(part, "archive", "--format=zip", "-0", "--output=" + str(partial), "HEAD")
            with zipfile.ZipFile(partial) as src:
                for f in src.infolist():
                    p = Path(f.filename)
                    if f.is_dir() or p.suffix.lower() in banned or p.name == ".env":
                        continue
                    f = copy.copy(f)
                    f.filename = prefix + "/" + f.filename
                    f.compress_type = zipfile.ZIP_DEFLATED
                    with src.open(f.orig_filename) as stream, dst.open(f, "w") as dest:
                        shutil.copyfileobj(stream, dest)
        helpers = ["apps/desktop/atomic/launch.py"] if name == "atomic-engine" else [
            "apps/desktop/diffusion/" + f for f in ("moss.py", "speech.py", "listen.py", "studio.py")
        ] + ["scripts/build-media.py", "vendor/model-licenses/whisper-net-MIT.txt"]
        for helper in helpers:
            dst.write(root / helper, f"{name}/nekko/{helper.removeprefix('apps/desktop/')}")
    print(path, path.stat().st_size, flush=True)

def binaries(name, tag):
    dirs = ["atomic"] if name == "atomic-engine" else ["diffusion", ".kpack"]
    path = out / f"{name}-{tag}-windows-x64-gfx1031.zip"
    with new_archive(path) as staged, zipfile.ZipFile(staged, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as dst:
        for d in dirs:
            base = runtime / d
            if not base.is_dir():
                raise FileNotFoundError(base)
            for p in sorted(base.rglob("*")):
                if not p.is_file():
                    continue
                if p.suffix.lower() in banned or p.name == ".env" or p.is_symlink():
                    raise ValueError(p)
                dst.write(p, p.relative_to(runtime).as_posix())
    print(path, path.stat().st_size, flush=True)

if __name__ == "__main__":
    for name, tag in names.items():
        if "--binaries-only" not in sys.argv:
            snapshot(name, tag)
        if "--sources-only" not in sys.argv:
            binaries(name, tag)
