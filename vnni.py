import shutil,sys
from pathlib import Path
p=Path(sys.argv[1]);out=Path(sys.argv[2])
kind=sys.argv[3] if len(sys.argv)>3 else 'vnni'
if kind not in ('avx2','vnni'):raise ValueError(kind)
shutil.copytree(p/'src',out/'src',dirs_exist_ok=True)
h=out/'src/pixel_network.hpp'
s=h.read_text().replace('#pragma once','#pragma once\n#include <immintrin.h>')
if kind=='avx2':
    i=s.index('#else',s.index('inline void sums('))+len('#else')
    # Widen before multiply: maddubs would saturate sums of adjacent pairs.
    s=s[:i]+'''
    if constexpr (L::kOut % 8 == 0) {
        __m256i acc[L::kOut/8];
        for(int j=0;j<L::kOut/8;j++)
            acc[j]=_mm256_loadu_si256((const __m256i*)(l.bias.data()+8*j));
        for(int i=0;i<L::kIn;i+=2) {
            int a=hidden?int(uint8_t(in[i])):int(in[i]);
            int b=hidden?int(uint8_t(in[i+1])):int(in[i+1]);
            auto pair=_mm256_set1_epi32(int(uint16_t(a)) | (uint32_t(b)<<16));
            auto base=l.weights.data()+i*L::kOut;
            for(int j=0;j<L::kOut/8;j++) {
                auto u=_mm_loadl_epi64((const __m128i*)(base+8*j));
                auto v=_mm_loadl_epi64((const __m128i*)(base+L::kOut+8*j));
                auto w=_mm256_cvtepi8_epi16(_mm_unpacklo_epi8(u,v));
                acc[j]=_mm256_add_epi32(acc[j],_mm256_madd_epi16(w,pair));
            }
        }
        for(int j=0;j<L::kOut/8;j++)
            _mm256_storeu_si256((__m256i*)(out+8*j),acc[j]);
        return;
    }
''' + s[i:]
    h.write_text(s)
    sys.exit(0)
s=s.replace('        l.bias[static_cast<std::size_t>(o)] = bias[o];','        l.bias[static_cast<std::size_t>(o)] = bias[o] - (shifted_inputs ? 0 : 128 * sum);')
s=s.replace('const int at = i * L::kOut + o;', 'const int at = ((i / 4) * L::kOut + o) * 4 + i % 4;')
i=s.index('#else',s.index('inline void sums('));j=s.index('#endif',i)
s=s[:i]+'''#else
    // 4 unsigned inputs times 4 signed weights per lane.
    // Use the adjusted bias to rebase the signed inputs of layer 1.
    constexpr int B = (L::kOut+15)/16;
    constexpr unsigned mask = L::kOut < 16 ? (1u << (L::kOut % 16))-1u : 65535u;
    static_assert(L::kOut < 16 || L::kOut % 16 == 0);
    __m512i acc[B];
    for(int j=0;j<B;j++)acc[j]=_mm512_maskz_loadu_epi32(mask,l.bias.data()+16*j);
    for(int i=0;i<L::kIn;i+=4){
        int x;
        std::memcpy(&x,in+i,4);
        auto xs=_mm512_set1_epi32(hidden ? x : x ^ int(0x80808080u));
        for(int j=0;j<B;j++) {
            auto w=_mm512_maskz_loadu_epi32(mask,l.weights.data()+i*L::kOut+64*j);
            acc[j]=_mm512_dpbusd_epi32(acc[j],xs,w);
        }
    }
    for(int j=0;j<B;j++)_mm512_mask_storeu_epi32(out+16*j,mask,acc[j]);
''' +s[j:]
h.write_text(s)
