// Original implementation, CR2C v2. No camera SDK required.
#ifdef _WIN32
#define NOMINMAX
#include <windows.h>
// Windows types must precede CNG declarations.
#include <bcrypt.h>
#else
#include <openssl/sha.h>
#endif
#include "codec.hpp"
#include "eos.hpp"
#include "jxl.hpp"
#ifdef _WIN32
#undef near
#undef far
#endif
#include "neural.hpp"
#include "rgb.hpp"
#include "camera_jpeg.hpp"
#include "planes.hpp"
#include "guide.hpp"
#include "fir.hpp"
#include "progressive.hpp"
#include "fraction.hpp"
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <memory>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <string>
#if defined(__x86_64__)
#include <cpuid.h>
#endif
namespace fs = std::filesystem;
constexpr size_t MAXSIZE = 96u * 1024 * 1024;
using Hash = std::array<uint8_t, 32>;
Hash sha(const ByteVec &b, size_t n) {
  check(n <= b.size());
  Hash h;
#ifdef _WIN32
  BCRYPT_ALG_HANDLE alg = nullptr;
  BCRYPT_HASH_HANDLE ctx = nullptr;
  bool ok = BCryptOpenAlgorithmProvider(&alg, BCRYPT_SHA256_ALGORITHM, nullptr, 0) == 0 &&
            BCryptCreateHash(alg, &ctx, nullptr, 0, nullptr, 0, 0) == 0 &&
            BCryptHashData(ctx, const_cast<PUCHAR>(b.data()), ULONG(n), 0) == 0 &&
            BCryptFinishHash(ctx, h.data(), 32, 0) == 0;
  if (ctx)
    BCryptDestroyHash(ctx);
  if (alg)
    BCryptCloseAlgorithmProvider(alg, 0);
  check(ok, "Windows SHA-256 unavailable");
#else
  check(SHA256(b.data(), n, h.data()) != nullptr, "SHA-256 unavailable");
#endif
  return h;
}
void digest(ByteVec &b, const Hash &h) { b.insert(b.end(), h.begin(), h.end()); }
void validate(const ByteVec &b, size_t p, const Hash &h, const char *msg) {
  check(p + 32 <= b.size() && std::equal(h.begin(), h.end(), b.begin() + p), msg);
}
struct Ifd {
  const ByteVec &b;
  U pos, count;
  Ifd(const ByteVec &data, U p) : b(data), pos(p), count(rd(b, p, 2)) {
    check(pos + 2 + 12 * count + 4 <= b.size());
  }
  U find(U k) const {
    for (U i = 0; i < count; i++) {
      U p = pos + 2 + 12 * i;
      if (rd(b, p, 2) == k)
        return p;
    }
    return 0;
  }
  U number(U k, U def = 0) const {
    U p = find(k);
    if (!p)
      return def;
    U t = rd(b, p + 2, 2);
    check((t == 3 || t == 4) && rd(b, p + 4) == 1, "Invalid TIFF scalar");
    return rd(b, p + 8, t == 3 ? 2 : 4);
  }
  std::string str(U k) const {
    U p = find(k);
    if (!p)
      return "";
    U n = rd(b, p + 4), q = rd(b, p + 8);
    check(n > 4 && n < 256 && size_t(q) + n <= b.size() && rd(b, p + 2, 2) == 2);
    return std::string((const char *)&b[q], n - (b[q + n - 1] == 0));
  }
  U next() const { return rd(b, pos + 2 + count * 12); }
};
ByteVec app1(const Ifd &f) {
  // The preview carries only display metadata. The CR2 EXIF is separately
  // retained in its entirety, including the original Canon MakerNote.
  U rot = f.number(274, 1);
  check(rot >= 1 && rot <= 8);
  auto date = f.str(306);
  if (date.size() != 19)
    date = "0000:00:00 00:00:00";
  auto model = f.str(272);
  auto exp = Ifd(f.b, f.number(34665));
  auto iso = exp.number(34855);
  ByteVec t = {'I', 'I', 42, 0, 8, 0, 0, 0};
  put(t, 6, 2);
  auto tag = [&](int id, int type, U count, U value) {
    put(t, id, 2);
    put(t, type, 2);
    put(t, count);
    put(t, value);
  };
  U text = 8 + 2 + 12 * 6 + 4 + 2 + 2 * 12 + 4;
  tag(271, 2, 6, text);
  tag(272, 2, model.size() + 1, text + 6);
  tag(274, 3, 1, rot);
  tag(305, 2, 8, text + 6 + model.size() + 1);
  tag(306, 2, 20, text + 6 + model.size() + 9);
  tag(34665, 4, 1, 8 + 2 + 12 * 6 + 4);
  put(t, 0);
  put(t, 2, 2);
  tag(34855, 3, 1, iso);
  tag(36867, 2, 20, text + 6 + model.size() + 9);
  put(t, 0);
  for (const std::string &s : std::array<std::string, 4>{"Canon", model, "CR2C v1", date}) {
    t.insert(t.end(), s.begin(), s.end());
    t.push_back(0);
  }
  U len = t.size() + 8;
  ByteVec a = {255, 225, uint8_t(len >> 8), uint8_t(len), 'E', 'x', 'i', 'f', 0, 0};
  add(a, t);
  return a;
}
void tiffDelta(ByteVec &b, U off, U len, bool inverse) {
  // Reversible horizontal differencing of 16-bit RGB preview. Little endian.
  if (!len)
    return;
  check(size_t(off) + len <= b.size() && len % 6 == 0 && len >= 6);
  auto change = [&](U i) {
    U v = rd(b, i, 2), prev = rd(b, i - 6, 2);
    U z = inverse ? v + prev : v - prev;
    b[i] = z;
    b[i + 1] = z >> 8;
  };
  if (inverse) {
    for (U i = off + 6; i < off + len; i += 2)
      change(i);
  } else {
    for (U i = off + len; i > off + 6;) {
      i -= 2;
      change(i);
    }
  }
}
const ByteVec magic = {'C', 'R', '2', 'C', 13, 10, 26, 10};
constexpr U FOOT = 8 + 13 * 4 + 64;
constexpr U LAB4 = 0x80000004u;
U experiment(const std::string &cmd) {
  if(cmd=="pack-raster" || cmd=="pack-freq") return 2;
  if(cmd=="pack-fit" || cmd=="pack-iso") return 8;
  if(cmd=="pack-rgb") return 9;
  if(cmd=="pack-compact") return 10;
  if(cmd=="pack-huff") return 11;
  if(cmd=="pack-rapid") return 12;
  if(cmd=="pack-count") return 13;
  if(cmd=="pack-count-range") return 14;
  if(cmd=="pack-nn-range") return 15;
  if(cmd=="pack-small") return 16;
  if(cmd=="pack-plane") return 17;
  if(cmd=="pack-green") return 18;
  if(cmd=="pack-color") return 19;
  if(cmd=="pack-rct") return 20;
  if(cmd=="pack-context") return 21;
  if(cmd=="pack-low") return 22;
  if(cmd=="pack-jrgb") return 23;
  if(cmd=="pack-guide") return 24;
  if(cmd=="pack-guide-fast") return 25;
  if(cmd=="pack-prism") return 26;
  if(cmd=="pack-chroma") return 27;
  if(cmd=="pack-spectral") return 28;
  if(cmd=="pack-archive") return 29;
  if(cmd=="pack-max" || cmd=="pack-refine" || cmd=="pack-refine-base") return 30;
  if(cmd=="pack-balanced") return 31;
  if(cmd=="pack-swift") return 32;
  return 0;
}
bool flzSensor(U mode){return mode==7 || mode==9 || mode==11 || mode==24 || (mode>=26 && mode<=31) || (mode>=13 && mode<=16);}
bool guided(U mode){return mode==24 || mode==25 || mode==32;}
bool progressive(U mode){return mode>=28 && mode<=30;}
bool linearSensor(U mode) {
  return mode==2 || mode==8 || mode==10 || mode==12 || mode==23 || mode==25 || mode==32;
}
bool planeSensor(U mode){return mode>=17 && mode<=22;}
bool filtered(U mode){return mode>=26 && mode<=31;}
const char *cpuProfile() {
#if defined(__x86_64__)
  U a,b,c,d,low,high;
  if(__get_cpuid(1,&a,&b,&c,&d) && (c&(1u<<27)) && (c&(1u<<28))) {
    __asm__ volatile("xgetbv" : "=a"(low),"=d"(high) : "c"(0));
    if((low&6)==6 && __get_cpuid_count(7,0,&a,&b,&c,&d) && (b&(1u<<5))) {
      if((low&0xe6)==0xe6 && (b&(1u<<16)) && (c&(1u<<11)))return "vnni";
      return "avx2";
    }
  }
#endif
  return "portable";
}
struct Info {
  U ver, mode, orig, app, jpos, jlen, rpos, rlen, tpos, tlen, pad, shell, packed;
  U originalJpeg() const { return orig-rlen-shell; }
  void write(ByteVec &b) const {
    for (U v : {ver, mode, orig, app, jpos, jlen, rpos, rlen, tpos, tlen, pad, shell, packed})
      put(b, v);
  }
};
Info info(const ByteVec &b) {
  check(b.size() > FOOT, "Not a CR2C archive");
  size_t p = b.size() - FOOT;
  check(std::equal(magic.begin(), magic.end(), b.begin() + p),
        "CR2C footer missing (ordinary or rewritten JPEG)");
  validate(b, b.size() - 32, sha(b, b.size() - 32), "Archive SHA-256 mismatch");
  auto get = [&]() {
    p += 4;
    return rd(b, p + 4);
  };
  Info h{get(), get(), get(), get(), get(), get(), get(), get(), get(), get(), get(), get(), get()};
  check(((h.ver == 1 && h.mode <= 1) || (h.ver == 2 && h.mode >= 2 && h.mode <= 6) ||
         (h.ver == 0x80000003u && h.mode == 7) || (h.ver==LAB4 && h.mode>=8 && h.mode<=32)) &&
        h.orig <= MAXSIZE && h.app <= 65537 && h.jlen >= 4 && h.pad < 128);
  check(size_t(h.app) + h.jlen + h.packed + FOOT <= b.size() &&
        size_t(h.shell) + h.jlen + h.rlen <= h.orig);
  check((h.mode>=11 || h.originalJpeg()==h.jlen) &&
        h.jpos <= h.shell && h.rpos >= size_t(h.jpos) + h.originalJpeg() &&
        size_t(h.rpos) + h.rlen <= h.orig);
  check(h.mode ? h.rlen > 0 : !h.rlen);
  return h;
}
ByteVec restore(const ByteVec &b) {
  Info h = info(b);
  size_t p = h.app + h.jlen;
  ByteVec jpeg;
  append(jpeg,b,0,2);
  append(jpeg,b,h.app+2,h.jlen-2);
  if(h.mode>=11) {
    U n=rd(b,p);
    check(n<=65538 && size_t(n)+4<=h.packed);
    if(n) {
      ByteVec side;append(side,b,p+4,n);
      jpeg=progressive(h.mode) && camera::be(jpeg,136)==0xffc2 ?
             spectral::invert(jpeg,side,h.mode>=29) : camera::invert(jpeg,side);
    }
    check(jpeg.size()==h.originalJpeg(),"JPEG reconstruction length");
    h.packed-=4+n;p+=4+n;
  }
  h.jlen=h.originalJpeg();
  size_t params=h.mode>=9?24:0;
  U hole=0;
  if(h.mode>=30) {
    params=size_t(rd(b,p))+4;
    check(h.tlen==6*rgb::N && size_t(h.tpos)+h.tlen<=h.shell);
    hole=h.tlen;
  }
  check(h.packed>params);
  auto shell = inflateBytes(b, p+params, h.packed-params, h.shell-hole);
  if(hole)shell.insert(shell.begin()+h.tpos,hole,0);
  size_t model=p;
  p += h.packed;
  if(!params) tiffDelta(shell, h.tpos, h.tlen, true);
  ByteVec raw;
  if (h.ver >= 2) {
    size_t end = b.size() - FOOT;
    check(p + 16 < end);
    U header = rd(b, p), ns = rd(b, p + 4), sw = rd(b, p + 8), last = rd(b, p + 12);
    p += 16;
    check(header <= h.rpos - h.jlen && header >= 90);
    eos::Scan scan(shell, h.rpos - h.jlen - header, ns, sw, last);
    check(scan.header == header);
    Pixels data;
    std::optional<guide::Image> image;
    std::optional<guide::Guide> guide;
    std::optional<guide::Filter> filter;
    if(h.mode>=23) {
      neural::validate(scan.w,scan.h);
      image.emplace(jpeg,h.mode==23 || h.mode==27);
      if(filtered(h.mode))filter.emplace(*image,h.mode==27).read(b,p,end);
      if(guided(h.mode)) guide.emplace(*image).read(b,p,end);
    }
    if(planeSensor(h.mode)) {
      neural::validate(scan.w,scan.h);
      data=planes::decode(b,p,end,h.mode);
    } else if (flzSensor(h.mode))
      data = neural::decode(b,p,end,scan.w,scan.h,h.mode);
    else if (linearSensor(h.mode))
      data = canon::decode(b, p, end, scan.w, scan.h,h.mode==8);
    else {
      int layout = h.mode - 3;
      auto decoded = xl::decompress(b.data() + p, end - p, layout ? scan.w / 2 : scan.w,
                                    layout ? scan.h * 2 : scan.h);
      data = xl::layout(decoded, scan.w, scan.h, layout, true);
    }
    if(guide)guide->apply(data,true);
    if(filter)filter->apply(data,true);
    if(hole)fraction::undo(shell,h.tpos,b,model+4,model+params,data);
    else if(params) rgb::undo(shell,h.tpos,h.tlen,b,model,h.mode==23 ? image->sums() : rgb::aggregate(data,scan.w,scan.h));
    raw = scan.repack(data, h.pad);
  } else if (h.mode)
    raw = canon::repack(canon::decode(b, p, b.size() - FOOT), h.pad);
  else
    check(p == b.size() - FOOT);
  check(raw.size() == h.rlen, "Reconstructed scan length mismatch");
  ByteVec out;
  out.reserve(h.orig);
  append(out, shell, 0, h.jpos);
  add(out,jpeg);
  U stop = h.rpos - h.jlen;
  append(out, shell, h.jpos, stop - h.jpos);
  add(out, raw);
  append(out, shell, stop, shell.size() - stop);
  check(out.size() == h.orig);
  validate(b, b.size() - 64, sha(out, out.size()), "Restored CR2 SHA-256 mismatch");
  return out;
}
ByteVec pack(const ByteVec &b, std::string cmd, bool archive = false) {
  check(b.size() >= 16 && rd(b, 0) == 0x002a4949 && rd(b, 8) == 0x00025243,
        "Expected little-endian Canon CR2 v2");
  Ifd f(b, rd(b, 4)), t(b, Ifd(b, f.next()).next()), r(b, rd(b, 12));
  const auto model = f.str(272);
  check(model.rfind("Canon EOS ", 0) == 0, "Expected Canon EOS CR2");
  // The joint RGB/guide models assume the 5D III geometry. Use the existing
  // dimension-aware mode 2 for other EOS cameras. Never change research pack*
  // semantics or retry a corrupt file as an opaque generic RAW.
  if(archive && model != "Canon EOS 5D Mark III") {
    if(cmd=="pack-refine" || cmd=="pack-max")cmd="pack-freq";
    else if(cmd=="pack-balanced" || cmd=="pack-swift" || cmd=="pack-nn")cmd="pack-raster";
  }
  const bool jxl = cmd != "pack";
  U seg = r.find(0xc640);
  check(seg && rd(b, seg + 2, 2) == 3 && rd(b, seg + 4) == 3, "Unsupported slice metadata");
  U off = rd(b, seg + 8);
  check(size_t(off) + 6 <= b.size());
  U ns = rd(b, off, 2), sw = rd(b, off + 2, 2), last = rd(b, off + 4, 2);
  U j = f.number(273), jl = f.number(279), q = r.number(273), s = r.number(279);
  check(j >= 16 && jl >= 4 && size_t(j) + jl <= q && size_t(q) + s <= b.size() && s >= 94,
        "Unexpected strip layout");
  check(rd(b, j, 2) == 0xd8ff && rd(b, q, 2) == 0xd8ff, "Missing JPEG");
  while (jl >= 4 && rd(b, j + jl - 2, 2) != 0xd9ff)
    --jl;
  check(jl >= 4, "Missing preview EOI");
  ByteVec app = app1(f);
  ByteVec out;
  out.reserve(b.size());
  bool legacy = f.str(272) == "Canon EOS 5D Mark III" && !jxl && s > 100 &&
                std::equal(std::begin(canon::hdr), std::end(canon::hdr), b.begin() + q);
  bool opaque = rd(b, q + 4, 2) == 0x4400 && b[q + 76] == 15;
  U mode = opaque                 ? 0
           : experiment(cmd)       ? experiment(cmd)
           : cmd == "pack-nn"     ? 7
           : legacy               ? 1
           : !jxl                 ? 2
           : cmd == "pack-mosaic" ? 3
           : cmd == "pack-delta"  ? 5
           : cmd == "pack-lift"   ? 6
                                  : 4;
  ByteVec side,jpeg;
  append(jpeg,b,j,jl);
  ByteVec original;
  if(progressive(mode)) original=jpeg;
  if(mode>=11) {
    try { jpeg=progressive(mode) ? spectral::optimize(jpeg,side,mode>=29) : camera::optimize(jpeg,side); }
    catch(const std::runtime_error &e) {
      std::cerr<<"Keeping original preview: "<<e.what()<<"\n";
      side.clear();
    }
  }
  append(out,jpeg,0,2); add(out,app); append(out,jpeg,2,jpeg.size()-2);
  std::unique_ptr<eos::Scan> scan;
  if (mode >= 2)
    scan = std::make_unique<eos::Scan>(b, q, ns, sw, last);
  U header = scan ? scan->header : legacy ? sizeof(canon::hdr) : 0;
  check(s > header + 2 && rd(b, q + s - 2, 2) == 0xd9ff, "Unrecognized JPEG scan boundary");
  U pos = q + header, n = opaque ? 0 : s - header - 2, pad = 0;
  U tp = t.number(273), tl = t.number(279);
  check(tp >= j + jl && size_t(tp) + tl <= q && tl % 6 == 0, "Unexpected RGB preview");
  ByteVec shell;
  append(shell, b, 0, j);
  append(shell, b, j + jl, pos - j - jl);
  append(shell, b, pos + n, b.size() - pos - n);
  std::future<ByteVec> task;
  ByteVec meta;
  if(mode<9) {
    tiffDelta(shell, tp - jl, tl, false);
    task=std::async(std::launch::async, deflateBytes, std::cref(shell));
  }
  ByteVec compressed;
  if (scan) {
    auto pix = scan->unpack(b, pos, pos + n, pad);
    std::optional<guide::Image> image;
    if(mode>=23)image.emplace(progressive(mode)?original:jpeg,mode==23 || mode==27);
    if(mode>=9) {
      check(t.number(256)==rgb::W && t.number(257)==rgb::H,"Unexpected RGB strip");
      if(mode>=30) {
        neural::validate(scan->w,scan->h);
        meta=fraction::encode(shell,tp-jl,tl,pix,cmd=="pack-refine");
      } else task=std::async(std::launch::async,rgb::encode,std::ref(shell),tp-jl,tl,
                             mode==23 ? image->sums() : rgb::aggregate(pix,scan->w,scan->h));
    }
    for (U val : {header, ns, sw, last})
      put(compressed, val);
    if(guided(mode)) {
      guide::Guide correction(*image);
      correction.train(pix,compressed);correction.apply(pix,false);
    }
    if(filtered(mode)) {
      guide::Filter filter(*image,mode==27);
      if(cmd=="pack-refine" || cmd=="pack-refine-base")
        filter.refine(pix,compressed,Ifd(b,f.number(34665)).number(34855));
      else filter.train(pix,compressed);
      filter.apply(pix,false);
    }
    if(planeSensor(mode))
      add(compressed,planes::encode(pix,mode));
    else if (flzSensor(mode))
      add(compressed,neural::encode(pix,scan->w,scan->h,mode));
    else if (linearSensor(mode)) {
      canon::Noise noise;
      if(mode==8) {
        U iso=cmd=="pack-iso" ? Ifd(b,f.number(34665)).number(34855) : 0;
        noise.estimate(pix,scan->w,scan->h,iso);
        std::cout<<"noise iso="<<iso<<" slopeQ12/floorQ4";
        for(auto [s,floor]:noise.fit) std::cout<<" "<<s<<"/"<<floor;
        std::cout<<"\n";
      }
      add(compressed, canon::encode(pix, scan->w, scan->h,mode==8?&noise:nullptr,cmd=="pack-freq" || mode>=10));
    }
    else {
      int layout = mode - 3, effort = cmd == "pack-jxl9" ? 9 : 7;
      auto planar = xl::layout(pix, scan->w, scan->h, layout, false);
      add(compressed, xl::compress(planar, layout ? scan->w / 2 : scan->w,
                                   layout ? scan->h * 2 : scan->h, effort));
    }
  } else if (legacy) {
    Pixels pixels = canon::unpack(b, pos, pos + n, pad);
    compressed = canon::encode(pixels);
  } else
    std::cerr << "Note: opaque scan mode (mRAW/sRAW or unknown scan). No sensor recoding.\n";
  if(task.valid())meta=task.get();
  if(mode>=11) {put(out,side.size());add(out,side);}
  add(out, meta);
  add(out, compressed);
  add(out, magic);
  Info h{U(mode>=8 ? LAB4 : mode == 7 ? 0x80000003u : mode >= 2 ? 2 : 1),
         mode,
         U(b.size()),
         U(app.size()),
         j,
         U(jpeg.size()),
         pos,
         n,
         tp - jl,
         tl,
         pad,
         U(shell.size()),
         U(meta.size()+(mode>=11?side.size()+4:0))};
  h.write(out);
  digest(out, sha(b, b.size()));
  digest(out, sha(out, out.size()));
  check(out.size() <= MAXSIZE, "Archive too large");
  // The chosen candidate is independently decoded from disk in proof::commit.
  return out;
}
ByteVec readfile(const fs::path &p,bool allowEmpty=false) {
  std::ifstream f(p, std::ios::ate | std::ios::binary);
  check(bool(f), "Cannot open input");
  auto n = f.tellg();
  if(allowEmpty && n==0)return {};
  check(n > 0 && n <= std::streamoff(MAXSIZE), "Empty or larger than 96 MiB");
  ByteVec b(static_cast<size_t>(n));
  f.seekg(0);
  check(bool(f.read((char *)b.data(), n)), "Read failed");
  return b;
}
void writefile(const fs::path &p, const ByteVec &b) {
#ifdef _WIN32
  HANDLE f =
      CreateFileW(p.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
  check(f != INVALID_HANDLE_VALUE, "Cannot create file (already exists or permission denied)");
  DWORD n = 0;
  bool ok =
      WriteFile(f, b.data(), DWORD(b.size()), &n, nullptr) && n == b.size() && FlushFileBuffers(f);
  ok = CloseHandle(f) && ok;
#else
  FILE *f = fopen(p.c_str(), "wbx");
  check(f, "Cannot create file (already exists or permission denied)");
  bool ok = fwrite(b.data(), 1, b.size(), f) == b.size();
  ok = fclose(f) == 0 && ok;
#endif
  check(ok, "Write failed; partial output is NOT valid");
  check(readfile(p,true) == b, "Disk readback mismatch; do not use output");
}
#include <cmath>
#include "fuji_coding.hpp"
#include "camera08.hpp"
#include "cr3.hpp"
#include "rawarc.hpp"
#include "proof.hpp"
// A mistaken explicit extension would send a gallery to the wrong decoder.
// Unlabelled staging files are allowed. The input type never depends on this.
static void previewExtension(const fs::path& dest,bool heic) {
  auto ext=dest.extension().u8string();
  for(auto& c:ext)if(c>=u8'a' && c<=u8'z')c-=32;
  if(heic)check(ext!=u8".JPG" && ext!=u8".JPEG","HEIC preview: use .HEIC output");
  else check(ext!=u8".HEIC" && ext!=u8".HEIF","JPEG preview: use .JPG output");
}
int run(const std::vector<fs::path> &args) {
  if(args.size()==2 && args[1]=="--capabilities") {
    std::cout<<"cr2c-lab4 "<<cpuProfile()<<"\n";return 0;
  }
  if(args.size()==2 && args[1]=="--archive-version") {
    std::cout<<"RARC2\n";return 0;
  }
  check(args.size() == 3 || args.size() == 4,
        "Usage: cr2c archive|archive-max|archive-balanced|archive-fast|pack|pack-swift|pack-balanced|pack-max|pack-refine|pack-nn|pack-best|pack-jxl|pack-jxl9|unpack|verify|preview INPUT [OUTPUT]");
  auto cmd = args[1].string();
  const bool vault=cmd=="archive" || cmd.starts_with("archive-");
  if(vault) {
    if(cmd=="archive")cmd="pack-refine";
    else if(cmd=="archive-fast")cmd="pack";
    else cmd="pack"+cmd.substr(7);
    check(cmd=="pack" || cmd=="pack-nn" || cmd=="pack-refine" || cmd=="pack-balanced" ||
          cmd=="pack-max" || cmd=="pack-swift","Unknown archive profile");
  }
  const bool packing = experiment(cmd) || cmd == "pack-nn" || cmd == "pack" || cmd == "pack-best" || cmd == "pack-jxl" ||
                       cmd == "pack-jxl9" || cmd == "pack-mosaic" || cmd == "pack-lift" ||
                       cmd == "pack-delta";
  auto path = args[2];
  rawarc::Entry entry;
  bool generic=false;
  if(vault) {
    entry.name=rawarc::filename(path);
    generic=rawarc::type(entry.name)!="CR2";
    entry.stamp=rawarc::capture(path);
    entry.sides=rawarc::collect(path);
  }
  if((cmd=="embedded" && args.size()==3) || (cmd=="embedded-heic" && args.size()==4)) {
    auto src=readfile(path);
    auto ext=rawarc::type(rawarc::filename(path));
    if(ext=="CR3") {
      if(auto hdr=cr3preview::extract(src)) {
        if(cmd=="embedded-heic") {
          previewExtension(args[3],true);
          check(!fs::exists(args[3]),"Output already exists; refusing to overwrite");
          writefile(args[3],hdr->prefix);
        } else std::cout<<"0 "<<hdr->prefix.size()<<" "<<hdr->width<<" "<<hdr->height<<" HEIC\n";
        return 0;
      }
    }
    check(cmd=="embedded","No supported HEIC preview");
    auto pic=rawarc::largest(src,ext);
    std::cout<<pic.pos<<" "<<pic.size<<" "<<pic.width<<" "<<pic.height<<"\n";return 0;
  }
  fs::path dest = path;
  if(generic)dest+=".RAWARC.JPG";
  else if (packing)
    dest.replace_extension(".CR2C.JPG");
  else if (cmd == "unpack" || cmd == "preview") {
    dest.replace_extension();
    dest.replace_extension(cmd == "unpack" ? ".restored.CR2" : ".preview.JPG");
  } else if(cmd=="jpeg-jxl" || cmd=="jpeg-restore" || cmd=="sensor-le16") {
    check(args.size()==4,"Explicit output required for research commands");
  } else
    check(cmd == "verify" && args.size() == 3,
          "Unknown command or arguments. Run without arguments for usage.");
  if (args.size() == 4)
    dest = args[3];
  auto begin = std::chrono::steady_clock::now();
  auto b = readfile(path);
  auto inputSize=b.size();
  const bool wrapped=(cmd=="preview" || cmd=="unpack" || cmd=="verify") && rawarc::wrapped(b);
  if(wrapped) {
    entry.open(b);
    if(cmd=="preview" && args.size()==3 && cr3preview::isHeic(b))dest.replace_extension(".HEIC");
    if(cmd=="unpack" && args.size()==3) {
      dest=path;dest.replace_extension();dest.replace_extension();
      if(entry.kind && dest.has_extension()) {
        auto ext=dest.extension().u8string();
        auto orig=fs::path(std::u8string(entry.name.begin(),entry.name.end())).extension().u8string();
        if(ext==orig)dest.replace_extension();
      }
      dest+=".restored."+rawarc::type(entry.name);
    }
  }
  if(cmd!="verify" && (!generic || args.size()==4))
    check(!fs::exists(dest),"Output already exists; refusing to overwrite");
  ByteVec out;
  if(generic) {
    out=entry.generic(b,cmd=="pack-refine" || cmd=="pack-max",cmd=="pack-max");
    if(args.size()==3 && cr3preview::isHeic(out))dest.replace_extension(".HEIC");
    if(args.size()==4)previewExtension(dest,cr3preview::isHeic(out));
    check(!fs::exists(dest),"Output already exists; refusing to overwrite");
  }
  else if(wrapped) {
    if(cmd=="preview")append(out,b,0,entry.prefix);
    else {
      out=entry.expand(b);
      check(out.size()==entry.original && sha(out,out.size())==entry.source,
            "Restored RAW SHA-256 mismatch");
    }
  } else if(cmd=="sensor-le16") {
    check(rd(b,0)==0x002a4949 && rd(b,8)==0x00025243);
    Ifd raw(b,rd(b,12));U tag=raw.find(0xc640);
    check(tag && rd(b,tag+4)==3);
    U off=rd(b,tag+8),q=raw.number(273),size=raw.number(279),pad=0;
    check(size>=100 && size_t(q)+size<=b.size() && size_t(off)+6<=b.size());
    eos::Scan scan(b,q,rd(b,off,2),rd(b,off+2,2),rd(b,off+4,2));
    neural::validate(scan.w,scan.h);
    auto pixels=scan.unpack(b,q+scan.header,q+size-2,pad);
    out.reserve(2*pixels.size());
    for(auto v:pixels)put(out,v,2);
  } else if(cmd=="jpeg-jxl" || cmd=="jpeg-restore") out=xl::jpeg(b,cmd=="jpeg-restore");
  else if (cmd == "pack-best") {
    out = pack(b, "pack");
    if (rd(out, out.size() - FOOT + 12) != 0) {
      auto challenger = pack(b, "pack-jxl");
      if (challenger.size() < out.size())
        out.swap(challenger);
    }
  } else if (packing)
    out = pack(b, cmd, vault);
  else if (cmd == "preview") {
    auto h = info(b);
    append(out, b, 0, h.jlen + h.app);
  } else
    out = restore(b);
  if(cmd=="preview" && args.size()==4)previewExtension(dest,cr3preview::isHeic(out));
  if (packing) {
    if(vault) {
      if(!generic) {auto h=info(out);entry.prefix=h.jlen+h.app;}
      entry.seal(out,b);
    }
    proof::commit(path,dest,b,out,vault?&entry:nullptr);
  } else if (wrapped && cmd=="unpack") {
    proof::restoreSet(dest,out,entry);
  } else if (cmd != "verify")
    writefile(dest,out);
  double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - begin).count();
  std::cout << "OK " << args[1].string() << " input=" << inputSize << " output=" << out.size()
            << " seconds=" << std::fixed << std::setprecision(4) << sec;
  if (packing || cmd == "verify") {
    const auto &archive = packing ? out : b;
    size_t tail=vault?rawarc::FIXED+entry.name.size()+entry.extension:0;
    U mode = entry.kind?0:rd(archive,archive.size()-tail-FOOT+12);
    std::cout << " mode=" << mode << " codec=" << (entry.kind==3 ? camera08::label(rd(archive,entry.prefix)) : entry.kind==1 ? "RAW-zlib" : entry.kind==2 ? "RAW-store" :
        neural::range(mode) ? "FLZ-range" :
        flzSensor(mode) ? (neural::networks(mode) ? "FLZ-NN+rANS" : "FLZ-count+rANS") :
        mode>=8 ? "lab-rANS" : mode >= 3 ? "JXL" : mode ? "rANS" : "opaque");
  }
  if (packing)
    std::cout << " saved=" << std::setprecision(2) << 100.0 * (1. - double(out.size()) / b.size())
              << "% byte-verified";
  std::cout << "\n";
  return 0;
}
#ifdef _WIN32
int wmain(int argc, wchar_t **argv)
#else
int main(int argc, char **argv)
#endif
{
  try {
    return run({argv, argv + argc});
  } catch (const std::exception &e) {
    std::cerr << "Error: " << e.what() << "\n";
    return 1;
  }
}
