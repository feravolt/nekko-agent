"""Stage both isolated gfx1031 runtimes and their redistribution notices."""
from pathlib import Path
import shutil
import sys

root = Path(__file__).resolve().parents[1]
sd = root / "vendor/stable-diffusion.cpp"
atomic = root / "target/release/atomic"
output = root / "target/release/diffusion"
rocm = Path(sys.argv[1])
omp = root / ".scratch/openmp"
output.mkdir(parents=True, exist_ok=True)
for name in ("sd-cli.exe", "sd-server.exe"):
    shutil.copy2(sd / "build-hip/bin" / name, output)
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
(output / "version.txt").write_text("397255483-gfx1031.1\n", encoding="ascii")
