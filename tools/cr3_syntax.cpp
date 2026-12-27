// Standalone, no SDK or RAW samples required. Optionally pass CR3 paths
// after checking them against benchmarks/10/inputs.csv.
#include "cr3_layout.hpp"
#include "cr3_predict.hpp"
#include "cr3_detail.hpp"
#include <fstream>
#include <iostream>
#include <random>

using namespace cr3bits;
using Raster=std::vector<int32_t>;

template<class F> void rejects(F f) {
  try { f(); } catch(const std::runtime_error&) {return;}
  throw std::runtime_error("Expected rejection");
}
template<class IO> void code(IO& io,U w,U h,bool detail,Raster& a) {
  if(detail)cr3detail::transfer(io,a,w,h);
  else progressive(io,w,h,a);
}

int main(int argc,char** argv) {
  std::mt19937 rng(2777);
  std::vector<uint8_t> stream;
  // Flat lines and overshooting run groups, sparse detail bands, extreme
  // signed coefficients, adaptive-k transitions and Rice escapes.
  for(U i=0;i<2500;i++) {
    U w=2+rng()%127,h=1+rng()%67;
    Raster src(w*h);
    bool detail=i&1;
    U range=1u<<(detail ? (i/2)%20 : 14);
    for(auto& v:src)if(rng()%16<(i/2)%16)v=int(rng()%range)-int(range/2);
    Writer out(stream);
    code(out,w,h,detail,src);
    out.finish();
    Reader in(stream.data(),stream.size());
    Raster dst(w*h);
    code(in,w,h,detail,dst);
    require(src==dst && in.bits()==out.bits());
    rejects([&]{
      Reader shortInput(stream.data(),stream.size()-1);
      Raster tmp(w*h);
      code(shortInput,w,h,detail,tmp);
    });
    rejects([&]{
      std::vector<uint8_t> tmp;
      Writer small(tmp,stream.size()-1);
      code(small,w,h,detail,src);
    });
  }
  std::cout<<"2500 synthetic round trips, truncations and write budgets: PASS\n";
  size_t tracks=0,bands=0,details=0,invalid=0;
  for(int j=1;j<argc;j++) {
    std::ifstream f(argv[j],std::ios::binary|std::ios::ate);
    auto size=f.tellg();
    require(size>0 && size<=96u*1024*1024);
    std::vector<uint8_t> file(static_cast<size_t>(size));
    f.seekg(0);f.read(reinterpret_cast<char*>(file.data()),size);
    require(f.good());
    auto layout=cr3layout::parse(file);
    require(!layout.empty());
    for(const auto& t:layout) {
      ++tracks;
      for(auto& b:t.bands) {
        U w=b.width,h=b.height;
        require(b.size && b.partial && !b.rounded && !b.partial_qp &&
          cr3detail::dimensions(w,h,t.levels,b.band,b.tile!=0,(b.tile+1)*t.tile_width<t.width));
        require(size_t(w)*h<=12500000);
        auto p=file.data()+b.offset;
        Raster a(w*h);
        Reader in(p,b.size);
        code(in,w,h,b.band,a);
        Writer out(stream,b.size);
        code(out,w,h,b.band,a);
        out.finish();
        require(in.bits()==out.bits() && stream.size()==b.size);
        require(!std::memcmp(stream.data(),p,b.size-1) &&
                ((stream.back()^p[b.size-1])>>(b.size*8-in.bits()))==0);
        rejects([&]{
          Raster tmp(w*h);
          Reader shortInput(p,b.size-1);
          code(shortInput,w,h,b.band,tmp);
        });
        ++bands;details+=b.band!=0;
      }
      auto bad=[&](size_t pos){
        file.at(pos)^=128;
        require(cr3layout::parse(file).empty());
        file.at(pos)^=128;
        ++invalid;
      };
      for(U i=0;i<12;i++)bad(t.offset+i);
      size_t marker=t.offset+(t.version==0x100?12:20);
      bad(marker);bad(marker+12);bad(marker+16);
      require(cr3layout::parse(std::span(file).first(t.offset+t.size-1)).empty());
    }
  }
  if(argc>1)std::cout<<"files="<<argc-1<<" tracks="<<tracks<<" bands="<<bands
    <<" details="<<details<<" rejected marker mutations="<<invalid<<" PASS\n";
}
