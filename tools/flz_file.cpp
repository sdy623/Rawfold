// Windows test adapter for the unmodified single-file FLZ 2.2 API.
// The upstream .flza front end requires POSIX mmap, not needed here.
#include "flz/flz.hpp"
#include <filesystem>
#include <fstream>
#include <cstdio>

int wmain(int argc, wchar_t** argv) try {
  if (argc != 4) return 2;
  std::wstring mode(argv[1]);
  if (mode!=L"flz" && mode!=L"flzx" && mode!=L"flzy" && mode!=L"flzr" && mode!=L"unpack") return 2;
  std::ifstream in(std::filesystem::path(argv[2]), std::ios::binary|std::ios::ate);
  if (!in || in.tellg()<=0 || in.tellg()>(96<<20)) return 3;
  std::vector<uint8_t> data(static_cast<size_t>(in.tellg()));
  in.seekg(0);
  if (!in.read(reinterpret_cast<char*>(data.data()),data.size())) return 3;
  flz::CompressOptions opt;
  opt.context_model = mode==L"flzx";
  opt.byte_codes = mode==L"flzy";
  opt.token_cells = mode==L"flz";
  opt.xz_speed = opt.raw_speed = mode==L"flzr";
  auto out = mode==L"unpack" ? flz::decompress(data) : flz::compress(data,opt);
  auto file = _wfopen(argv[3],L"wbx");
  if (!file) return 4;
  auto n = fwrite(out.data(),1,out.size(),file);
  return fclose(file) || n!=out.size();
} catch(const std::exception& e) {
  fprintf(stderr,"%s\n",e.what());
  return 1;
}
