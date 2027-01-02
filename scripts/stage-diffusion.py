"""Stage both isolated gfx1031 runtimes and their redistribution notices."""
from pathlib import Path
import hashlib
import urllib.request
import zipfile
import shutil
import sys
import subprocess

root = Path(__file__).resolve().parents[1]
sd = root / "vendor/stable-diffusion.cpp"
atomic = root / "target/release/atomic"
output = root / "target/release/diffusion"
rocm = Path(sys.argv[1])
omp = root / ".scratch/openmp"
output.mkdir(parents=True, exist_ok=True)
for name in ("sd-cli.exe", "sd-server.exe"):
    shutil.copy2(sd / "build-hip/bin" / name, output)
shutil.copy2(sd / "thirdparty/opus/COPYING", output / "LICENSE.opus")
# Match the Haswell host baseline used by the rest of the Windows runtime.
subprocess.run([str(rocm / "lib/llvm/bin/clang++.exe"), "-std=c++17", "-O3", "-march=haswell",
                "-mtune=haswell", "-flto=thin", "-ffp-contract=off", "-fuse-ld=lld", "-shared",
                str(root / "apps/desktop/diffusion/rgb8.cpp"), "-o", "nekko-rgb8.dll"],
               cwd=root / ".scratch", check=True)
shutil.copy2(root / ".scratch/nekko-rgb8.dll", output)
for helper in ("moss.py", "speech.py", "studio.py"):
    shutil.copy2(root / "apps/desktop/diffusion" / helper, output)
# Use the same isolated CPython 3.13 as Atomic. Never download code at inference time.
url = ("https://files.pythonhosted.org/packages/60/53/"
       "2bd2696fac19cf8ca55496a0bcfe431f3aff9579eabbb0e231dc238acf6f/"
       "onnxruntime_directml-1.24.4-cp313-cp313-win_amd64.whl")
digest = "2f1031cb2281e5b27cca9efe0b9399317c7286e4d226f7a79d4ab79bbd94d19e"
wheel = root / ".scratch" / url.split("/")[-1]
if not wheel.exists():
    urllib.request.urlretrieve(url, wheel)
if hashlib.sha256(wheel.read_bytes()).hexdigest() != digest:
    raise RuntimeError("ONNX Runtime DirectML wheel checksum mismatch")
with zipfile.ZipFile(wheel) as runtime:
    for member in runtime.namelist():
        path = Path(member)
        if path.name.lower() == "directml.dll":
            continue  # Use the system component from Windows 11.
        if path.parent.as_posix() in ("onnxruntime", "onnxruntime/capi") and (
            path.suffix in (".py", ".pyd", ".dll") or path.name in ("LICENSE", "ThirdPartyNotices.txt", "Privacy.md")
        ):
            runtime.extract(member, output)
shutil.copy2(sd / "LICENSE", output)
shutil.copy2(sd / "ggml/LICENSE", output / "LICENSE.ggml")
shutil.copy2(omp / "Library/bin/libomp.dll", output)
shutil.copy2(omp / "info/licenses/openmp/LICENSE.TXT", output / "LICENSE.openmp")
for dll in (atomic / "bin").glob("*.dll"):
    shutil.copy2(dll, output)
shutil.copytree(atomic / "bin/rocblas", output / "rocblas", dirs_exist_ok=True)
# The kpack loader locates this folder one level above the DLLs.
shutil.copytree(atomic / ".kpack", output.parent / ".kpack", dirs_exist_ok=True)
for runtime in (atomic, output):
    notices = runtime / "licenses/rocm"
    for license_file in (rocm / "share/doc").rglob("*"):
        if license_file.is_file() and license_file.name.lower().startswith(("license", "notice", "copyright")):
            dest = notices / license_file.relative_to(rocm / "share/doc")
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(license_file, dest)
    if not (notices / "rocblas").is_dir():
        raise RuntimeError("The SDK's ROCm notices are missing")
(output / "version.txt").write_text("cf692c31b-gfx1031.20\n", encoding="ascii")
