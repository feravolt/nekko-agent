// Compare full tiles and tails, including the dispatch boundaries, to GGML on real packed weights.
// The input is a private sample of 128 blocks per type. Never export the sample.
#include "hip/glimmer_rdna2_i8.cuh"
#include "hip/glimmer_hip_prompt_attn_rdna2.cuh"
#include "ggml.h"
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <random>
#include <stdexcept>
#include <vector>
using namespace strata::glimmer::rdna2::prompt;

static void check(hipError_t status) {
    if (status != hipSuccess) throw std::runtime_error(hipGetErrorString(status));
}
int compare(int argc, char** argv, int T) {
    if (argc != 2) return 2;
    std::ifstream f(argv[1], std::ios::binary);
    f.exceptions(std::ios::failbit | std::ios::badbit);
    constexpr int K = 256, N = 128;
    std::vector<Q81Block> a(T * K / 32);
    std::vector<float> out(N * T);
    uint32_t seed = 41;
    for (auto& b : a) {
        b.ds = __floats2half2_rn(0.125f, 0.0f);
        for (auto& x : b.qs) {
            seed = seed * 1664525u + 1013904223u;
            x = int(seed >> 24) - 128;
        }
    }
    void *dx, *dw;
    float *dy;
    check(hipMalloc(&dx, a.size()*sizeof(a[0])));
    check(hipMalloc(&dw, N * 272));
    check(hipMalloc(&dy, out.size()*sizeof(float)));
    check(hipMemcpy(dx, a.data(), a.size()*sizeof(a[0]), hipMemcpyHostToDevice));
    int failures = 0;
    for (int q : {MUSE_PROMPT_TYPES}) {
        const int bs = q == 42 ? 72 : ggml_type_size(static_cast<ggml_type>(q)) *
                                      (K / ggml_blck_size(static_cast<ggml_type>(q)));
        std::vector<uint8_t> packed(N * bs);
        f.read(reinterpret_cast<char*>(packed.data()), packed.size());
        std::vector<float> weights(N*K);
        if (q == 42) {
            for (int j=0; j<N*K; ++j) {
                auto p = &packed[j/64 * 18];
                ggml_fp16_t d;
                std::memcpy(&d, p, 2);
                weights[j] = ggml_fp16_to_fp32(d) * (int((p[2+j%64/4] >> (2*(j%4))) & 3) - 1);
            }
        } else {
            const auto* type = ggml_get_type_traits(static_cast<ggml_type>(q));
            if (!type || !type->to_float) return 3;
            type->to_float(packed.data(), weights.data(), N*K);
        }
        check(hipMemcpy(dw, packed.data(), packed.size(), hipMemcpyHostToDevice));
        check(hipMemset(dy, 0xff, out.size()*sizeof(float)));
        launch(q, dw, dx, dy, K, N, T, nullptr);
        check(hipGetLastError());
        check(hipMemcpy(out.data(), dy, out.size()*sizeof(float), hipMemcpyDeviceToHost));
        double maxErr = 0;
        int bad = 0;
        for (int t=0; t<T; ++t) for (int n=0; n<N; ++n) {
            double sum=0, absolute=0;
            for (int k=0; k<K; ++k) {
                const double v = weights[n*K+k] * 0.125 * a[(t*K+k)/32].qs[k%32];
                sum += v;
                absolute += std::abs(v);
            }
            const double err = std::abs(out[t*N+n]-sum)/std::max(absolute, 1e-14);
            maxErr=std::max(maxErr,err);
            if (!(err < 0.00001)) ++bad;
        }
        std::printf("q=%d pairs=%d failed=%d max_normalized_error=%.3g\n",q,N*T,bad,maxErr);
        failures+=bad;
    }
    check(hipFree(dy));
    check(hipFree(dw));
    check(hipFree(dx));
    return failures ? 1 : 0;
}

// Match a full join, including empty sentinel partitions, at chunk and window edges.
// Cell strides use the allocated split count even when the join can stop earlier.
static int compare_joins() {
    namespace pa = strata::glimmer::hip_pa;
    constexpr int T = 4, kv = 2, heads = kv * pa::G;
    constexpr int slices = T * heads * pa::kMaxSplit;
    constexpr int elems = T * heads * pa::HD;
    std::vector<float> maxima(slices), totals(slices), values(slices * pa::HD);
    std::vector<float> ref(elems), got(elems);
    for (size_t i = 0; i < values.size(); ++i) values[i] = float(int(i % 191) - 95) * 0.0625f;
    float *m, *l, *p, *y;
    int* pos;
    check(hipMalloc(&pos, sizeof(int)));
    check(hipMalloc(&m, slices * sizeof(float)));
    check(hipMalloc(&l, slices * sizeof(float)));
    check(hipMalloc(&p, values.size() * sizeof(float)));
    check(hipMalloc(&y, elems * sizeof(float)));
    check(hipMemcpy(p, values.data(), values.size() * sizeof(float), hipMemcpyHostToDevice));
    int failures = 0, cases = 0;
    // Odd split counts and 31/32/33 live runs exercise both parity tails
    // of the batched loads. Include positions just beyond a run boundary.
    for (int window : {0, 2048}) for (int splits : {4, 17, 31, 32, 33, 64, 131, 256})
    for (int begin : {0, 30, 63, 254, 991, 1023, 1024, 2046, 4095, 8191, 8192, 130040}) {
        ++cases;
        for (int i = 0; i < T * heads * splits; ++i) {
            const int span = begin + i / (heads * splits) + 1;
            const int valid = window && span > window ? window : span;
            const int step = ((valid + splits - 1) / splits + pa::CH - 1) & ~(pa::CH - 1);
            const bool live = ((i / pa::G) % splits) * step < valid;
            maxima[i] = live ? float(i % 29) : -INFINITY;
            totals[i] = live ? 1.0f + float(i % 13) : 0.0f;
        }
        check(hipMemcpy(m, maxima.data(), slices * sizeof(float), hipMemcpyHostToDevice));
        check(hipMemcpy(l, totals.data(), slices * sizeof(float), hipMemcpyHostToDevice));
        for (bool full : {true, false}) {
            const int start = full ? splits * pa::CH - T : begin;
            check(hipMemcpy(pos, &start, sizeof(start), hipMemcpyHostToDevice));
            check(hipMemset(y, 0xff, elems * sizeof(float)));
            pa::k_pa_join<<<dim3(T, heads), 256>>>(p, m, l, y, splits, pos, full ? 0 : window);
            check(hipGetLastError());
            check(hipMemcpy(full ? ref.data() : got.data(), y, elems * sizeof(float), hipMemcpyDeviceToHost));
        }
        for (int i = 0; i < elems; ++i)
            if (!std::isfinite(got[i]) || std::memcmp(&ref[i], &got[i], sizeof(float))) ++failures;
    }
    for (float* ptr : {m, l, p, y}) check(hipFree(ptr));
    check(hipFree(pos));
    std::printf("attention pairs=%d failed=%d\n", cases * elems, failures);
    return failures ? 1 : 0;
}

template<class T> static T* allocate(size_t count) {
    T* ptr = nullptr;
    check(hipMalloc(&ptr, count * sizeof(T)));
    return ptr;
}

// Match both RDNA2 dispatches against the generic address calculation. A
// linear key or value row has 256 signed bytes and eight half-precision scales.
static void compare_global_attention() {
    namespace pa = strata::glimmer::hip_pa;
    constexpr int context = 131072, chunk = 1024, width = 4096;
    constexpr int stride = 272, slices = 16 * 32 * pa::kMaxSplit;
    std::mt19937 rng(202611u);
    auto k = allocate<char>(context * stride), v = allocate<char>(context * stride);
    std::vector<char> rows(context * stride);
    for (auto dst : {k, v}) {
        for (int row = 0; row < context; ++row) {
            char* base = rows.data() + row * stride;
            for (int i = 0; i < 256; ++i) base[i] = char(int(rng() % 201) - 100);
            for (int i = 0; i < 8; ++i) {
                const uint16_t scale = 0x2000 + rng() % 512;
                std::memcpy(base + 256 + i * 2, &scale, 2);
            }
        }
        check(hipMemcpy(dst, rows.data(), rows.size(), hipMemcpyHostToDevice));
    }
    std::vector<float> data(chunk * width);
    for (float& x : data) x = (int(rng() % 2001) - 1000) * 0.001f;
    auto q = allocate<float>(data.size()), y = allocate<float>(data.size());
    auto p = allocate<float>(slices * pa::HD), m = allocate<float>(slices), l = allocate<float>(slices);
    auto scratch = allocate<char>(pa::scratch_bytes(chunk, 2));
    auto pos = allocate<int>(1);
    check(hipMemcpy(q, data.data(), data.size() * sizeof(float), hipMemcpyHostToDevice));
    int checked = 0;
    for (int start : {0, 31, 2048, 8192, 129991}) for (int n : {1, 2, 5, 16, 17, 33, 127, 128, 512, 1024}) {
        check(hipMemcpy(pos, &start, sizeof(int), hipMemcpyHostToDevice));
        std::vector<float> reference(n * width);
        const size_t size = reference.size() * sizeof(float);
        for (bool fast : {false, true}) {
            check(hipMemset(y, 255, size));
            const bool ok = n <= 16
                ? pa::launch_split(1, q, k, v, y, pos, n, 2, 0, 0, 0.08838835f, scratch,
                                   p, m, l, pa::splits(n, 0), 0, 2, nullptr, fast)
                : pa::launch(1, q, k, v, y, pos, n, 32, 2, 128, 0, 0, 0.08838835f, scratch, nullptr, fast);
            if (!ok) throw std::runtime_error("global attention dispatch");
            check(hipMemcpy(fast ? data.data() : reference.data(), y, size, hipMemcpyDeviceToHost));
        }
        for (float x : reference) if (!std::isfinite(x)) throw std::runtime_error("non-finite attention");
        if (std::memcmp(reference.data(), data.data(), size)) {
            std::fprintf(stderr, "attention mismatch at %d, width %d\n", start, n);
            throw std::runtime_error("global attention mismatch");
        }
        checked += n * width;
    }
    // A moving 2048-cell window in a 4096-cell cache, including all 32
    // possible wrap offsets and the first and last token of a 128K run.
    int ring_checked = 0;
    for (int start : {0, 1, 31, 32, 2016, 2047, 2048, 4095, 4096, 8192, 130880, 131071}) {
        for (int offset = 0; offset < (start == 8192 ? 32 : 1); ++offset) {
            const int position = start + offset;
            check(hipMemcpy(pos, &position, sizeof(int), hipMemcpyHostToDevice));
            std::vector<float> reference(width);
            const size_t size = reference.size() * sizeof(float);
            for (bool fast : {false, true}) {
                check(hipMemset(y, 255, size));
                if (!pa::launch_split(1, q, k, v, y, pos, 1, 2, 2048, 4096, 0.08838835f, scratch,
                                      p, m, l, pa::splits(1, 2048), 0, 2, nullptr, fast))
                    throw std::runtime_error("ring attention dispatch");
                check(hipMemcpy(fast ? data.data() : reference.data(), y, size, hipMemcpyDeviceToHost));
            }
            for (float x : reference) if (!std::isfinite(x)) throw std::runtime_error("non-finite ring attention");
            if (std::memcmp(reference.data(), data.data(), size))
                throw std::runtime_error("ring attention mismatch at " + std::to_string(position));
            ring_checked += width;
        }
    }
    std::printf("ring attention bitwise matches=%d\n", ring_checked);
    for (auto ptr : {q, y, p, m, l}) check(hipFree(ptr));
    for (auto ptr : {k, v, scratch}) check(hipFree(ptr));
    check(hipFree(pos));
    std::printf("global attention bitwise matches=%d\n", checked);
}

int main(int argc, char** argv) {
    if (compare_joins()) return 1;
    compare_global_attention();
    for (const int n : {1, 7, 8, 9, 15, 16, 17, 24, 25, 31, 32, 33, 47, 48, 49, 63, 64, 65, 80, 81, 95, 96, 97, 112, 113, 127, 128, 129, 143, 144, 145, 159, 160, 161, 176, 192, 193, 224, 225, 235, 240, 241, 549}) {
        int failed = compare(argc, argv, n);
        if (failed) return failed;
    }
    return 0;
}
