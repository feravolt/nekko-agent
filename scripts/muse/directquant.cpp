#include <cstdint>
#include <cstring>
#include <algorithm>
#include <thread>
#include <cmath>
#include <atomic>
#include <immintrin.h>
#include "ggml.h"

// Each independent batch contains a single type and one shared vector of
// per-column weights. The full solve and ordering live in quant_bf16.py.
extern "C" __declspec(dllexport) int pack_rows(
    int q, int n, int k, int threads,
    const float * input, uint8_t * out, float * decoded, const float * importance,
    float refine) {
    if (n < 1 || k < 256 || k%256 || threads < 1 || threads > 5) return 0;
    if (q!=8 && q!=10 && q!=11 && q!=13 && q!=14 && q!=16 && q!=17 && q!=18 && q!=21 && q!=22 && q!=42) return 0;
    const ggml_type type=ggml_type(q);
    ggml_quantize_init(type);
    const auto * tt=ggml_get_type_traits(type);
    if (!tt || !tt->to_float) return 0;
    const size_t stride=ggml_row_size(type,k), sub=ggml_row_size(type,256);
    std::atomic<bool> ok(true);
    auto worker=[&](int id) {
        int a=n*id/threads, b=n*(id+1)/threads;
        if (a>=b) return;
        if (ggml_quantize_chunk(type,input+size_t(a)*k,out+size_t(a)*stride,0,b-a,k,importance)!=(b-a)*stride) {
            ok.store(false);
            return;
        }
        for (int i=a;i<b;i++) {
            uint8_t * bytes=out+size_t(i)*stride;
            float * row=decoded+size_t(i)*k;
            tt->to_float(bytes,row,k);
            if (refine<=0 || q==8 || q==10 || q==42) continue;
            // For fixed codes, the weighted least-squares multiplier is <w,r>/<r,r>.
            // Recompute using actual decoded half scales and clamp to avoid scale spikes.
            for (int j=0;j<k;j+=256) {
                const float* w=input+size_t(i)*k+j;
                __m256 wx=_mm256_setzero_ps(), xx=_mm256_setzero_ps();
                for(int z=0;z<256;z+=8){
                    __m256 r=_mm256_loadu_ps(row+j+z);
                    __m256 t=_mm256_mul_ps(r,_mm256_loadu_ps(importance+j+z));
                    wx=_mm256_fmadd_ps(t,_mm256_loadu_ps(w+z),wx);
                    xx=_mm256_fmadd_ps(t,r,xx);
                }
                alignas(32) float numer[8],denom[8];
                _mm256_store_ps(numer,wx); _mm256_store_ps(denom,xx);
                double f=0,g=0;
                for (int z=0;z<8;z++) { f+=numer[z]; g+=denom[z]; }
                if (!(g>1e-25 && f>0)) continue;
                const float scale=1.0f+refine*std::clamp(float(f/g)-1.f,-0.125f,0.125f);
                auto * p=bytes+size_t(j/256)*sub+((q==11 || q==14) ? sub-2 : 0);
                uint16_t half;
                std::memcpy(&half,p,2);
                const auto old=_cvtsh_ss(half);
                half=_cvtss_sh(old*scale,_MM_FROUND_TO_NEAREST_INT|_MM_FROUND_NO_EXC);
                if (std::isfinite(_cvtsh_ss(half))) std::memcpy(p,&half,2);
            }
            tt->to_float(bytes,row,k);
        }
    };
    std::thread helpers[4];
    for (int i=1;i<threads;i++) helpers[i-1]=std::thread(worker,i);
    worker(0);
    for (int i=1;i<threads;i++) helpers[i-1].join();
    return ok.load()?int(stride):0;
}

#include "glimmer_host_dequant.hpp"
// Independent readback using the runtime's own decoder rather than GGML.
extern "C" __declspec(dllexport) int atomic_decode(
    int q, int n, int k, int stride, const uint8_t * bytes, float * dest) {
    if (n<=0 || k<=0 || stride<=0) return 0;
    for(int i=0;i<n;i++){
        if (!strata::glimmer::dequant_row(q,bytes+size_t(i)*stride,dest+size_t(i)*k,k)) return 0;
    }
    return 1;
}


// A Q6_K encoder optimized for the actual decoded, FP16-rounded scale.
// No source quantized weights or model-specific codebook enters the search.
namespace {
inline float sum8(__m256 v) {
    __m128 y=_mm_add_ps(_mm256_castps256_ps128(v),_mm256_extractf128_ps(v,1));
    y=_mm_add_ps(y,_mm_movehl_ps(y,y));
    return _mm_cvtss_f32(_mm_add_ss(y,_mm_shuffle_ps(y,y,_MM_SHUFFLE(1,1,1,1))));
}
inline __m256 code(__m256 x,__m256 inv) {
    __m256 y=_mm256_round_ps(_mm256_mul_ps(x,inv),_MM_FROUND_TO_NEAREST_INT|_MM_FROUND_NO_EXC);
    return _mm256_max_ps(_mm256_set1_ps(-32.f),_mm256_min_ps(y,_mm256_set1_ps(31.f)));
}
inline float eval16(__m256 a,__m256 b,float d){
    __m256 inv=_mm256_set1_ps(1.f/d),sc=_mm256_set1_ps(d);
    __m256 ea=_mm256_fnmadd_ps(code(a,inv),sc,a);
    __m256 eb=_mm256_fnmadd_ps(code(b,inv),sc,b);
    return sum8(_mm256_fmadd_ps(ea,ea,_mm256_mul_ps(eb,eb)));
}
inline bool q6_group(const float *x,uint8_t *y) {
    float local[16],base=0;
    for(int j=0;j<16;j++){
        float pos=0,neg=0;
        for(int k=0;k<16;k++) {
            const auto val=x[16*j+k];
            pos=std::max(pos,val);neg=std::max(neg,-val);
        }
        const float lo=std::max(pos/32.f,neg/31.f);
        const float hi=std::max(neg/32.f,pos/31.f);
        local[j]=lo<=hi ? -lo : hi;
        base=std::max(base,std::abs(local[j]));
    }
    if(!std::isfinite(base))return false;
    if(base<1e-12f){std::memset(y,0,210);return true;}
    float best=1e30f;
    uint16_t chosen=0,last=0;
    int8_t scales[16]={};
    for(float factor : {.997f,1.014f,1.038f,1.065f,1.091f}){
        uint16_t h=_cvtss_sh(base*(factor/127.f),_MM_FROUND_TO_NEAREST_INT|_MM_FROUND_NO_EXC);
        h=std::max<uint16_t>(h,1);
        if(h==last)continue;
        last=h;
        float d=_cvtsh_ss(h),loss=0;
        int8_t trial[16]={};
        for(int j=0;j<16 && loss<best;j++){
            if(local[j]==0)continue;
            const __m256 a=_mm256_loadu_ps(x+16*j),b=_mm256_loadu_ps(x+16*j+8);
            int sgn=local[j]>0 ? 1 : -1;
            int maximum=sgn==1?127:128;
            float exact=std::abs(local[j])/d;
            int begin=std::max(1,std::min(maximum,int(exact)-1));
            int end=std::min(maximum,begin+12);
            float minerr=1e30f;
            int winner=0;
            for(int s=begin;s<=end;s++){
                float error=eval16(a,b,d*float(s*sgn));
                if(error<minerr){minerr=error;winner=s*sgn;}
            }
            loss+=minerr;
            trial[j]=int8_t(winner);
        }
        if(loss<best){
            best=loss; chosen=h;
            std::memcpy(scales,trial,16);
        }
    }
    if(!chosen)return false;
    float main=_cvtsh_ss(chosen);
    uint8_t L[256]={};
    for(int j=0;j<16;j++){
        float d=main*scales[j];
        auto inv=_mm256_set1_ps(d!=0 ? 1.f/d : 0.f);
        for(int k=0;k<16;k+=8) {
            alignas(32) int tmp[8];
            const auto v=code(_mm256_loadu_ps(x+16*j+k),inv);
            _mm256_store_si256(reinterpret_cast<__m256i*>(tmp),_mm256_cvttps_epi32(v));
            for(int u=0;u<8;u++)L[16*j+k+u]=uint8_t(tmp[u]+32);
        }
    }
    for(int h=0;h<2;h++)for(int j=0;j<32;j++){
        const uint8_t *p=L+128*h+j;
        y[h*64+j]=uint8_t((p[0]&15)|(p[64]<<4));
        y[h*64+j+32]=uint8_t((p[32]&15)|(p[96]<<4));
        y[128+h*32+j]=uint8_t((p[0]>>4)|((p[32]>>4)<<2)|((p[64]>>4)<<4)|((p[96]>>4)<<6));
    }
    std::memcpy(y+192,scales,16);
    std::memcpy(y+208,&chosen,2);
    return true;
}
}
extern "C" __declspec(dllexport) int q6_fit(
    int n,int k,const float* w,uint8_t* output) {
    if(n<=0 || k<=0 || k%256!=0)return 0;
    const size_t count=size_t(n)*(k/256);
    for(size_t i=0;i<count;i++) if(!q6_group(w+256*i,output+210*i))return 0;
    return 1;
}
