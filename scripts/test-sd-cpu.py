"""Build deterministic CPU checks with the same clang/Haswell toolchain as SD."""
from pathlib import Path
from subprocess import check_output, run
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
sd = root / 'vendor/stable-diffusion.cpp'
base = (root / 'patches/stable-diffusion.cpp/base-commit').read_text().strip()


def section(src, start, stop):
    i = src.index(start)
    return src[i:src.index(stop, i)]


with TemporaryDirectory() as tmp:
    work = Path(tmp)
    # Compile the pinned resize loop in the same translation unit as the backport.
    tensor = check_output(['git', 'show', base + ':src/core/tensor.hpp'], cwd=sd, text=True)
    resize = section(tensor, 'inline Tensor<T> interpolate_2d_filter(', 'inline int64_t normalize_slice_bound')
    parser = section((sd/'src/core/util.cpp').read_text(encoding='utf-8'),
                     'std::vector<std::pair<std::string, float>> parse_prompt_attention(', 'static size_t get_utf8_char_len')
    rotation = section((sd/'src/core/ggml_extensions.cpp').read_text(encoding='utf-8'),
                       'void sd_ggml_rotate_convrot(', '#ifndef SD_USE_UPSTREAM_GGML')
    (work/'cases.hpp').write_text('namespace sd::ops { template <typename T>\n' +
        resize.replace('interpolate_2d_filter(', 'reference_resize(') + '}\n' + parser + rotation, encoding='utf-8')
    opts = ['-O3', '-march=haswell', '-mtune=haswell', '-DUTF8PROC_STATIC']
    run(['clang', *opts, '-c', sd/'thirdparty/utf8proc/utf8proc.c', '-o', 'unicode.obj'], check=True, cwd=work)
    includes = ['-I'+str(sd/p) for p in ('include', 'src', 'ggml/include', 'thirdparty/utf8proc')]
    run(['clang++', *opts, '-std=c++17', *includes, '-I.', root/'scripts/test-sd-cpu.cpp',
         sd/'src/core/cpu/int8_gemm.cpp', sd/'src/core/parallel.cpp', 'unicode.obj',
         '-o', 'check.exe'], check=True, cwd=work)
    run([work/'check.exe'], check=True, cwd=work)
