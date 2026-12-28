"""Compare full FP32 image embeddings on the Haswell release toolchain, without a cache."""
import argparse
import hashlib
import os
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
import tempfile
import time

root = Path(__file__).resolve().parents[2]
repo = root / "vendor/atomic-engine"
source = repo / "engine/src/glimmer"
sys.path.insert(0, str(repo / "terminal/tools/hip"))
from gfx1031 import local_toolchain

driver = r"""
#include "glimmer_vision.hpp"
#include <cstdio>
#include <fstream>
#include <windows.h>
int main(int argc, char** argv) {
    if (argc != 5) return 1;
    const auto mask = std::stoull(argv[4], nullptr, 0);
    if (mask && !SetProcessAffinityMask(GetCurrentProcess(), mask)) return 2;
    strata::glimmer::GlimmerVision model;
    strata::glimmer::VisionImageResult result;
    std::string error;
    if (!model.load(argv[1], error)) {
        std::fprintf(stderr, "%s\n", error.c_str());
        return 3;
    }
    model.set_use_gpu(false);
    if (!model.encode_image_file(argv[2], result, error)) {
        std::fprintf(stderr, "%s\n", error.c_str());
        return 3;
    }
    std::ofstream out(argv[3], std::ios::binary);
    out.write(reinterpret_cast<const char*>(result.emb.data()), result.emb.size()*sizeof(float));
    out.close();
    return !out || result.emb.empty();
}
"""


def compare(args, tmp):
    llvm = local_toolchain(Path(os.environ["NEKKO_BUILD_TOOLS"])) / "lib/llvm/bin"
    os.environ["PATH"] = str(llvm) + os.pathsep + os.environ["PATH"]
    os.environ.update(NCXV_THREADS="8", STRATA_VISION_SIMD="avx2")
    cc = [llvm / "clang++.exe", "-O3", "-march=haswell", "-mtune=haswell", "-DNDEBUG",
          "-std=c++20", "-flto=thin", "-ffp-contract=off", "-D_DLL", "-D_MT", "-Xclang",
          "--dependent-lib=msvcrt", "-Wno-deprecated-declarations", "-I", source,
          "-I", repo / "engine/third_party/stb", "-I", repo / "engine/include", "-I", repo / "engine/src"]
    baseline = subprocess.check_output(["git", "-C", repo, "show",
                                        f"{args.base}:engine/src/glimmer/glimmer_vision.cpp"])
    if baseline == (source / "glimmer_vision.cpp").read_bytes():
        raise RuntimeError("Select the pre-optimization Atomic commit with --base")
    (tmp / "before.cpp").write_bytes(baseline)
    (tmp / "test.cpp").write_text(driver, encoding="ascii")
    for isa, flags in [("avx2", []), ("avx512", ["-mavx512f", "-mavx512bw", "-mavx512vl",
                                                   "-mavx512dq", "-mavx512vnni"])]:
        subprocess.run([*cc, "-mavx2", "-mfma", "-mf16c", *flags, "-c",
                        source / f"glimmer_vision_{isa}.cpp", "-o", isa + ".obj"], check=True, cwd=tmp)
    old = ["-msse4.2", "-mno-avx", "-mno-avx2", "-mno-fma", "-mno-f16c"]
    for name, file, flags in [("before", "before.cpp", old), ("after", source / "glimmer_vision.cpp", [])]:
        subprocess.run([*cc, *flags, "-c", file, "-o", name + ".obj"], cwd=tmp, check=True)
        subprocess.run([*cc, "-fuse-ld=lld", "test.cpp", name + ".obj", "avx2.obj", "avx512.obj",
                        "-o", name + ".exe"], check=True, cwd=tmp)
    for image in args.images:
        times = {"before": [], "after": []}
        expected = None
        for turn in range(args.runs):
            for name in list(times)[::(-1 if turn % 2 else 1)]:
                time.sleep(3)  # Keep a fixed pause between full CPU encodes.
                out = tmp / (name + ".bin")
                run = subprocess.run([tmp / (name + ".exe"), args.projector.resolve(), image.resolve(),
                                      out, args.mask], capture_output=True, text=True)
                print(name, run.stderr.strip(), flush=True)
                run.check_returncode()
                elapsed = re.search(r"in ([\d.]+)s \(backend=avx2, gpu_ops=0/\d+, threads=8\)", run.stderr)
                if not elapsed:
                    raise RuntimeError("Expected a fresh 8-thread CPU encode")
                times[name].append(float(elapsed[1]))
                digest = hashlib.sha256(out.read_bytes()).hexdigest()
                if expected is not None and digest != expected:
                    raise RuntimeError(f"FP32 mismatch for {image.name} on {name} run {turn+1}")
                expected = digest
        print(image.name, expected, {k: median(values) for k, values in times.items()}, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("projector", type=Path)
    parser.add_argument("images", type=Path, nargs="*", default=[
        root / "apps/desktop/src/renderer/public/icon-512.png", root / "apps/desktop/build/background.png"])
    parser.add_argument("--base", default="HEAD^", help="Atomic before shared input packing")
    parser.add_argument("--mask", default="0", help="Optional Windows CPU affinity mask")
    parser.add_argument("--runs", type=int, choices=range(1, 101), default=3, metavar="COUNT")
    with tempfile.TemporaryDirectory(prefix="muse-vision-") as folder:
        compare(parser.parse_args(), Path(folder))
