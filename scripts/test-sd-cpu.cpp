// Run with scripts/test-sd-cpu.py in the SD build environment.
#include "model/vae/vae_tiling.hpp"
#include "core/cpu/int8_gemm.h"
#include "utf8proc.h"
#include <cassert>
#include <chrono>
#include <random>
#include <regex>
#include "cases.hpp"

static std::mt19937 rng(1729);

template<class A, class B>
void compare(const char* name, A before, B after) {
    std::vector<double> elapsed[2];
    for (int pass = 0; pass <= 9; ++pass) {
        for (int i = 0; i < 2; ++i) {
            int side = (pass + i) % 2;
            auto start = std::chrono::steady_clock::now();
            if (side) after(); else before();
            auto end = std::chrono::steady_clock::now();
            if (pass) elapsed[side].push_back(std::chrono::duration<double, std::milli>(end - start).count());
        }
    }
    for (auto& t : elapsed) std::sort(t.begin(), t.end());
    printf("%s median ms %.3f -> %.3f\n", name, elapsed[0][4], elapsed[1][4]);
}

static void gemm(int m, int n, int k, bool packed, bool bench = false) {
    std::vector<int8_t> x(m*k), w(n*k);
    std::vector<float> scale(m, .125f), bias(n, .5f), ws(n, .25f), ref(m*n), out(m*n);
    for (auto& v : x) v = int8_t(rng());
    for (auto& v : w) v = int8_t(rng());
    std::fill_n(x.begin(), k, -128);
    std::fill_n(w.begin(), k, -128);
    auto scalar = [&] {
        for (int row = 0; row < m; ++row) {
            for (int col = 0; col < n; ++col) {
                int sum = 0;
                for (int i = 0; i < k; ++i) {
                    int j = col*k+i;
                    int weight = packed ? (((uint8_t(w[j/2]) >> ((j%2)*4)) & 15) ^ 8) - 8 : w[j];
                    sum += x[row*k+i] * weight;
                }
                ref[row*n+col] = sum * scale[row] * ws[col] + bias[col];
            }
        }
    };
    auto avx = [&] {
        int parts = bench ? 1 : 3;
        for (int i = 0; i < parts; ++i)
            sd_cpu::i8_gemm({x.data(),scale.data(),w.data(),ws.data(),bias.data(),packed,m,n,k,out.data()},i,parts);
    };
    if (bench) compare(packed ? "W4" : "INT8", scalar, avx);
    else { scalar(); avx(); }
    assert(out == ref);
}

int main() {
    using namespace sd::ops;
    for (auto s : {"DAYBREAK", "BREAKFAST", "мирBREAK", "BREAKмир", "БBREAKЯ", "A_B", "ABBA"}) {
        auto tokens = parse_prompt_attention(s);
        assert(tokens.size() == 1 && tokens[0].first == s && tokens[0].second == 1.f);
    }
    auto tokens = parse_prompt_attention("(лес:1.25) BREAK туман");
    assert(tokens.size() == 4 && tokens[0].second == 1.25f && tokens[2].second == -1.f);
    for (int k : {2, 14, 32, 66, 1024}) {
        gemm(19, 73, k, true);
        gemm(19, 73, k+1, false);
    }
    for (int group : {0, 4, 16, 64, 256}) {
        std::vector<float> x(512);
        for (auto& v : x) v = float(int(rng()%257)-128);
        std::vector<int8_t> q(x.size());
        float scale = 0;
        sd_cpu::i8_quantize_row(x.data(), x.size(), group, q.data(), &scale);
        sd_ggml_rotate_convrot(x.data(), x.size(), group);
        float max = 0;
        for (float v : x) max = std::max(max, std::abs(v));
        assert(scale == max/127.f);
        for (size_t i=0; i<x.size(); ++i) assert(q[i] == std::lrintf(x[i]*(1.f/scale)));
    }
    gemm(64, 512, 1024, false, true);
    gemm(64, 512, 1024, true, true);
    sd::Tensor<float> frame({832,480,3});
    for (int i=0; i<frame.numel(); ++i) frame.data()[i] = float(rng()%256)/255;
    float error = 0;
    for (auto mode : {InterpolateMode::Bilinear, InterpolateMode::Bicubic, InterpolateMode::Lanczos}) {
        for (bool aa : {true, false}) {
            for (int width : {31, 1280}) {
                std::vector<int64_t> shape{width, width == 31 ? 17 : 720, 3};
                sd::Tensor<float> ref, result;
                auto old = [&]{ ref = reference_resize(frame, shape, mode, aa); };
                auto next = [&]{ result = interpolate_2d_filter(frame, shape, mode, aa); };
                if (aa && width == 1280 && mode == InterpolateMode::Lanczos) compare("Lanczos", old, next);
                else { old(); next(); }
                assert(result.shape() == ref.shape());
                for (int i=0; i<result.numel(); ++i) {
                    float e = std::abs(ref.data()[i]-result.data()[i]);
                    assert(e <= 1e-6f);
                    error = std::max(error,e);
                }
            }
        }
    }
    printf("max absolute resize difference %.9g\n", error);
    sd::Tensor<float> clip({64,36,97,3});
    for (int i=0; i<clip.numel(); ++i) clip.data()[i] = float(i);
    VAETemporalTilePlan plan;
    for (int i=0; i<97; i+=4) plan.tiles.push_back({i/4,i,std::min(97,i+4)});
    auto copy = [](const auto& data, const auto&){ return data; };
    auto video = process_vae_temporal_tiles(clip,plan,copy);
    assert(video.shape() == clip.shape() && std::equal(clip.data(),clip.data()+clip.numel(),video.data()));
    assert(process_vae_temporal_tiles(clip,{},copy).empty());
    auto fail = [](const auto& data, const auto& tile){ return tile.index == 1 ? sd::Tensor<float>() : data; };
    assert(process_vae_temporal_tiles(clip,plan,fail).empty());
    puts("OK");
}
