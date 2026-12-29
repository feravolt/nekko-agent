"""Build the local speech recognizer and stage only the model-free media tools."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import urllib.request
import zipfile

root = Path(__file__).resolve().parents[1]
cache = (root / '.scratch/media').resolve()
cache.mkdir(parents=True, exist_ok=True)
bin_dir = root / 'target/release/diffusion'
media = bin_dir / 'media'
base = 'https://github.com'
sa3 = f'{base}/betweentwomidnights/sa3.cpp/releases/download/v0.2.7/sa3-v0.2.7-windows-x64-'


def archive(name, url, checksum):
    path = cache / (name + '.zip')
    if not path.exists():
        urllib.request.urlretrieve(url, path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
        raise RuntimeError(f'Unexpected archive checksum for {name}')
    return zipfile.ZipFile(path)


def stage(folder, package):
    target = media / folder
    target.mkdir(parents=True, exist_ok=True)
    with package:
        for item in package.namelist():
            path = Path(item)
            if not (path.suffix.lower() == '.dll' or path.name.startswith(('LICENSE', 'THIRD_PARTY_NOTICES')) or
                    path.name in ('sa3-generate.exe', 'rife-ncnn-vulkan.exe', 'audiocpp_cli.exe', 'ace_step.json',)):
                continue
            dest = target / 'model_specs' if path.name == 'ace_step.json' else target
            dest.mkdir(exist_ok=True)
            (dest / path.name).write_bytes(package.read(item))


stage('audio', archive('audio', f'{base}/0xShug0/audio.cpp/releases/download/v0.9.9/audio-v0.9.9-bin-windows-x64-vulkan-portable.zip',
                       '99e8a05111441e504b9c3df7a4f8c4a3d79abc3fd2c4ea14e50d09e11718295f'))
stage('sa3', archive('sa3core', sa3+'core.zip', '7a3836038cbc8715ce02800e48f1321741a19426b7d4dd424e771df74cd2575f'))
stage('sa3', archive('sa3', sa3+'vulkan.zip', 'ddce24d132e0c1093b260ce31d0dc59827aa7ec860d4471507beddb648e856fc'))
stage('rife', archive('rife', f'{base}/nihui/rife-ncnn-vulkan/releases/download/20221029/rife-ncnn-vulkan-20221029-windows.zip',
                      'd8e4d772d26cd8006ef0ad0bc82eb191b53c68677d1ae2f42506d74cbbbea606'))

with archive('whisper', 'https://codeload.github.com/ggml-org/whisper.cpp/zip/refs/tags/v1.9.6',
             'b30a7eb598a85356d85ef31e1116b2dd22edeeb45393262cc2ee40ba64745011') as source:
    # Preserve mtimes for identical inputs so Ninja can reuse their HIP objects.
    for entry in source.infolist():
        if entry.is_dir():
            continue
        path = cache / 'sttsrc' / entry.filename
        if path.is_file() and path.stat().st_size == entry.file_size and path.read_bytes() == source.read(entry):
            continue
        source.extract(entry, cache / 'sttsrc')
lib = cache / 'sttsrc/whisper.cpp-1.9.6'
rocm = Path(os.environ['ROCM_PATH']).as_posix()
os.environ['PATH'] = rocm + '/lib/llvm/bin;' + os.environ['PATH']
os.environ.update(CC='clang', CXX='clang++')
subprocess.run(['cmake', '-S', lib, '-B', lib / 'build', '-G', 'Ninja', '-DCMAKE_BUILD_TYPE=Release',
                '-DCMAKE_C_FLAGS_RELEASE=-O3 -flto=thin -DNDEBUG', '-DCMAKE_CXX_FLAGS_RELEASE=-O3 -flto=thin -DNDEBUG',
                '-DCMAKE_EXE_LINKER_FLAGS=-fuse-ld=lld -Xlinker /defaultlib:libcmt -Xlinker /defaultlib:libvcruntime -Xlinker /defaultlib:libucrt',
                '-DGGML_HIP=ON', '-DGGML_NATIVE=OFF', '-DGGML_OPENMP=OFF', '-DGGML_AVX2=ON', '-DGGML_FMA=ON', '-DGGML_F16C=ON',
                '-DWHISPER_BUILD_TESTS=OFF', '-DWHISPER_BUILD_SERVER=OFF', '-DWHISPER_SDL2=OFF', '-DWHISPER_CURL=OFF',
                '-DBUILD_SHARED_LIBS=OFF', '-DGPU_TARGETS=gfx1031', '-DAMDGPU_TARGETS=gfx1031', '-DCMAKE_HIP_ARCHITECTURES=gfx1031',
                f'-DCMAKE_HIP_COMPILER_ROCM_ROOT={rocm}', f'-DCMAKE_PREFIX_PATH={rocm}',
                f'-DCMAKE_HIP_COMPILER={rocm}/lib/llvm/bin/clang++.exe'], check=True)
subprocess.run(['cmake', '--build', lib / 'build', '--target', 'whisper-cli', '-j',
                os.environ.get('CMAKE_BUILD_PARALLEL_LEVEL') or '5'], check=True)
shutil.copy2(lib / 'build/bin/whisper-cli.exe', bin_dir)
shutil.copy2(lib / 'LICENSE', bin_dir / 'LICENSE.whisper')

# Keep this ABI and the per-library hashes in listen.py in sync.
with archive('whisper-vulkan',
             'https://api.nuget.org/v3-flatcontainer/whisper.net.runtime.vulkan/1.9.6/whisper.net.runtime.vulkan.1.9.6.nupkg',
             'd2fcb589269d1a70ae164f1402adba977aad3504579dfb50fe993674527be11e') as bundle:
    folder = bin_dir / 'whisper-vulkan'
    folder.mkdir(exist_ok=True)
    for name in ('whisper', 'ggml-base-whisper', 'ggml-whisper', 'ggml-cpu-whisper', 'ggml-vulkan-whisper'):
        (folder / (name + '.dll')).write_bytes(bundle.read('build/win-x64/' + name + '.dll'))
shutil.copy2(root / 'vendor/model-licenses/whisper-net-MIT.txt', bin_dir / 'LICENSE.whisper-net')
