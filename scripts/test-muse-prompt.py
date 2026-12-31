"""Validate the RDNA2 prompt kernels at full and partial tile widths on local Muse weights."""
from pathlib import Path
import argparse
import os
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
engine = root / "vendor/atomic-engine"
sys.path[:0] = [str(engine/"muse/terminal/tools"), str(root/"target/release/atomic/packages")]
from gguf_reader import GGUFFile


def check(model, r3):
    # Reuse the MSVC environment from build-gfx1031.ps1.
    sdk = Path(os.environ["NEKKO_BUILD_TOOLS"]) / "hip/Scripts/python.exe"
    rocm = Path(subprocess.check_output([sdk, "-m", "rocm_sdk", "path", "--root"], text=True).strip())
    llvm = rocm / "lib/llvm"
    bin_dir = root / "target/release/atomic/bin"
    env = os.environ.copy()
    env["GLIMMER_COMPACT_TILE"] = "1"
    env["GLIMMER_ADAPTIVE_TILES"] = "1"
    if r3:
        env["GLIMMER_R3_TILES"] = "31"
    env["PATH"] = os.pathsep.join(map(str, [llvm/"bin", rocm/"bin", bin_dir, env["PATH"]]))
    gguf = GGUFFile(model)
    formats = ((8, 272), (10, 84), (14, 210), (19, 50), (29, 56), (42, 72),
               (16, 66), (17, 74), (18, 98), (21, 110), (22, 82))
    if r3:
        # F32 and BF16 are not handled by the RDNA2 quantized prompt kernels.
        expected = {8, 14, 18, 21, 22}
        actual = {t.type_id for t in gguf.tensors} - {0, 30}
        if actual != expected:
            raise ValueError(f"Unexpected R3 quantization types: {sorted(actual)}")
        formats = [pair for pair in formats if pair[0] in expected]
    print("Checking prompt kernel types", [code for code, _ in formats], flush=True)
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        sample = work/"blocks.bin"
        with sample.open("wb") as out, model.open("rb") as src:
            for code, stride in formats:
                tensor = next((t for t in gguf.tensors if t.type_id == code), None)
                if tensor is None:
                    raise ValueError(f"Model has no type {code}. Use the reference GSQ IQ2_S.")
                src.seek(gguf.data_start + tensor.offset)
                out.write(src.read(128 * stride))
        exe = work/"test.exe"
        subprocess.run([
            llvm/"bin/clang++.exe", f"--rocm-path={rocm.as_posix()}",
            f"--rocm-device-lib-path={llvm.as_posix()}/amdgcn/bitcode",
            "-DMUSE_PROMPT_TYPES=" + ",".join(str(code) for code, _ in formats),
            "--offload-arch=gfx1031", "-std=c++20", "-O3", "-march=haswell", "-mtune=haswell",
            "-fuse-ld=lld", "-D_DLL", "-D_MT", "-DSTRATA_USE_HIP=1", "-DSTRATA_GLIMMER_HIP=1",
            "-D__HIP_PLATFORM_AMD__=1", "-Xclang", "--dependent-lib=msvcrt",
            "-I", engine/"engine/third_party/strata-ggml/ggml/include",
            "-I", engine/"engine/src/glimmer", "-I", engine/"engine/include",
            "-I", engine/"engine/third_party/stb", Path(__file__).with_suffix(".hip").resolve(),
            engine/"build/hip-gfx1031/ggml/src/ggml-base.lib",
            "-L", rocm/"lib", "-lamdhip64", "-o", exe,
        ], cwd=work, env=env, check=True)
        subprocess.run([exe, sample], cwd=work, env=env, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--r3", action="store_true", help="Require all five formats of the R3 calibration")
    args = parser.parse_args()
    check(args.model, args.r3)
