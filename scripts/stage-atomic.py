"""Stage the pinned Atomic Engine and isolated CPython runtime. No model files."""
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import zipfile

root = Path(__file__).resolve().parents[1]
src = root / "vendor/atomic-engine"
build = src / "build/hip-gfx1031"
dest = root / "target/release/atomic"
runtime = dest / "python"
runtime.mkdir(parents=True, exist_ok=True)
prefix = Path(sys.base_prefix)
if sys.platform != "win32" or sys.version_info[:2] != (3, 13):
    sys.exit("Use Windows CPython 3.13 x64")
for name in ("python.exe", "python313.dll", "python3.dll", "LICENSE.txt", "vcruntime140.dll", "vcruntime140_1.dll"):
    shutil.copy2(prefix / name, runtime)
for file in (prefix / "DLLs").iterdir():
    if file.suffix in {".pyd", ".dll"} and not file.name.startswith(("_test", "_tk", "tk", "tcl")):
        shutil.copy2(file, runtime)
with zipfile.ZipFile(runtime / "python313.zip", "w", compression=zipfile.ZIP_DEFLATED) as archive:
    lib = prefix / "Lib"
    for path in lib.rglob("*.py"):
        rel = path.relative_to(lib)
        if rel.parts[0] not in {"test", "tests", "site-packages", "idlelib", "tkinter", "ensurepip", "turtledemo"}:
            archive.write(path, rel.as_posix())
(runtime / "python313._pth").write_text("python313.zip\n.\n", encoding="ascii")

packages = root / ".scratch/atomic-python"
if not packages.exists():
    subprocess.run([sys.executable, "-m", "pip", "install", "--only-binary=:all:", "--no-compile",
                    "--target", str(packages), "-r", str(src / "terminal/requirements.txt")], check=True)
shutil.copytree(packages, dest / "packages", dirs_exist_ok=True, ignore=shutil.ignore_patterns("bin", "__pycache__", "tests"))
ignore_dev = shutil.ignore_patterns("test_*", "tests", "__pycache__", ".git", "*.gguf", "*.safetensors", "*.exe", "*.bin")


def runtime_files(directory, names):
    skip = ignore_dev(directory, names)
    if Path(directory) == src / "terminal/tools/image":
        skip.add("gate")  # Strata's image test harness. Nekko uses stable-diffusion.cpp.
    return skip


for sub in ("terminal/serve", "terminal/tools", "terminal/strata_control", "terminal/strata_cli", "terminal/data"):
    shutil.copytree(src / sub, dest / sub, dirs_exist_ok=True, ignore=runtime_files)
shutil.copytree(build / "bin", dest / "bin", dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("*test.exe", "*tests.exe", "*parity.exe", "hip_intrinsics.exe", "*bench.exe"))
shutil.copytree(build / ".kpack", dest / ".kpack", dirs_exist_ok=True)
stream = build / ("_fast_stream" + sysconfig.get_config_var("EXT_SUFFIX"))
shutil.copy2(stream, dest / "terminal/serve")
shutil.copy2(root / "apps/desktop/atomic/launch.py", dest)
shutil.copy2(src / "LICENSE", dest)
# Keep Glimmer's chat grammar and tokenizer isolated from the Swift worker.
shutil.copytree(src / "muse/terminal", dest / "muse/terminal", dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
shutil.copy2(src / "LICENSE.Strata", dest / "muse")
shutil.copy2(src / "LICENSE", dest / "muse/LICENSE.Atomic")
if not (dest / "bin/strata-glimmer.exe").is_file():
    sys.exit("Missing Atomic Muse worker")
(dest / "version.txt").write_text("398793e4e-gfx1031.16\n", encoding="ascii")
