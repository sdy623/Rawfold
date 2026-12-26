#pragma once
// Private staging beside the destination. Never expose an incomplete .JPG.
// Only named temporary members in this private directory may be cleaned up.
#include <random>
#ifndef _WIN32
#include <cerrno>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#endif

namespace proof {
inline std::string hex(const Hash &value) {
  constexpr char digits[]="0123456789abcdef";
  std::string out;
  for (auto b:value) {out+=digits[b>>4];out+=digits[b&15];}
  return out;
}

struct Stage {
  fs::path dir;
  explicit Stage(const fs::path &target) {
    std::random_device gen;
    for (int i=0;i<16;i++) {
      auto name=".cr2c-"+std::to_string(gen())+"-"+std::to_string(gen());
      auto p=fs::absolute(target).parent_path()/name;
#ifdef _WIN32
      if (CreateDirectoryW(p.c_str(),nullptr)) {dir=p;return;}
      if (GetLastError()!=ERROR_ALREADY_EXISTS) break;
#else
      if (mkdir(p.c_str(),0700)==0) {dir=p;return;}
      if (errno!=EEXIST) break;
#endif
    }
    throw std::runtime_error("Cannot create private verification folder");
  }
  Stage(const Stage&)=delete;
  Stage& operator=(const Stage&)=delete;
  fs::path archive() const {return dir/"candidate.part";}
  fs::path restored() const {return dir/"recovered.tmp";}
  ~Stage() {
    std::error_code error;
#ifdef _WIN32
    for(auto &p:{restored(),archive(),rawarc::sidePath(restored(),1),rawarc::sidePath(restored(),2)}) {
      DWORD attr=GetFileAttributesW(p.c_str());
      if(attr!=INVALID_FILE_ATTRIBUTES && (attr&FILE_ATTRIBUTE_READONLY) &&
         !(attr&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)))
        SetFileAttributesW(p.c_str(),attr&~FILE_ATTRIBUTE_READONLY);
    }
#endif
    fs::remove(rawarc::sidePath(restored(),1),error);
    fs::remove(rawarc::sidePath(restored(),2),error);
    fs::remove(restored(),error);
    fs::remove(archive(),error);
    fs::remove(dir,error);
    if (error) std::cerr<<"Warning: check temporary verification folder "<<dir<<"\n";
  }
  void unpack() const {
    // Fixed arguments and a trusted copy of this running program, not PATH,
    // a shell or a decoder picked by the input. No original-file argument.
#ifdef _WIN32
    wchar_t exe[32768];
    auto n=GetModuleFileNameW(nullptr,exe,32768);
    check(n && n<32768,"Cannot locate decoder");
    wchar_t args[]=L"cr2c-lab.exe unpack candidate.part recovered.tmp";
    STARTUPINFOW si{};si.cb=sizeof(si);
    PROCESS_INFORMATION pi{};
    check(CreateProcessW(exe,args,nullptr,nullptr,FALSE,CREATE_NO_WINDOW,nullptr,
                         dir.c_str(),&si,&pi)!=0,"Cannot start independent decoder");
    CloseHandle(pi.hThread);
    DWORD exitCode=1;
    bool ok=WaitForSingleObject(pi.hProcess,INFINITE)==WAIT_OBJECT_0 &&
            GetExitCodeProcess(pi.hProcess,&exitCode) && exitCode==0;
    CloseHandle(pi.hProcess);
#else
    auto path=dir.c_str();
    pid_t pid=fork();
    check(pid>=0,"Cannot start independent decoder");
    if (pid==0) {
      close(STDOUT_FILENO);
      if (chdir(path)==0)
        execl("/proc/self/exe","cr2c-lab","unpack","candidate.part","recovered.tmp",(char*)nullptr);
      _exit(127);
    }
    int status=0;pid_t result;
    do {result=waitpid(pid,&status,0);} while (result<0 && errno==EINTR);
    bool ok=result==pid && WIFEXITED(status) && WEXITSTATUS(status)==0;
#endif
    check(ok,"Independent restore failed; check space or archive integrity");
  }
  void publish(const fs::path &target) const {
#ifdef _WIN32
    // No REPLACE_EXISTING flag, even if another process won the race.
    bool ok=MoveFileExW(archive().c_str(),target.c_str(),MOVEFILE_WRITE_THROUGH)!=0;
#else
    bool ok=link(archive().c_str(),target.c_str())==0;
#endif
    check(ok,"Cannot publish verified file; destination exists or is not writable");
  }
};

// Write, flush, reread and apply metadata to *all* members before the
// first move. Publish RAW last. On a race, roll back only via the original
// file handles. This is not a crash-atomic filesystem transaction.
inline void restoreSet(const fs::path&dest,const ByteVec&raw,const rawarc::Entry&entry){
  struct Part {
    fs::path path;
    const ByteVec&bytes;
    rawarc::Stamp stamp;
    Stage stage;
#ifdef _WIN32
    std::unique_ptr<rawarc::MovedFile> file;
#endif
    bool moved=false;
    Part(fs::path p,const ByteVec&b,rawarc::Stamp s):path(p),bytes(b),stamp(s),stage(p){}
  };
  std::vector<std::unique_ptr<Part>> group;
  for(auto &x:entry.sides)group.emplace_back(std::make_unique<Part>(rawarc::sidePath(dest,x.form),x.raw,x.stamp));
  group.emplace_back(std::make_unique<Part>(dest,raw,entry.stamp));
  for(auto &part:group) {
    check(!fs::exists(part->path),"RAW or XMP destination exists");
    writefile(part->stage.archive(),part->bytes);
    rawarc::apply(part->stage.archive(),part->stamp);
#ifdef _WIN32
    part->file=std::make_unique<rawarc::MovedFile>(part->stage.archive());
#endif
  }
  try{
    for(auto &part:group){
      part->stage.publish(part->path);part->moved=true;
#ifdef _WIN32
      part->file->finish(part->stamp);
      check(part->stamp.equivalent(rawarc::capture(part->path)),"File times changed during restore");
#endif
    }
  }catch(...){
#ifdef _WIN32
    for(auto &part:group)if(part->moved)part->file->discard();
#endif
    throw;
  }
#ifdef _WIN32
  std::cout<<"RESTORED file_times=PASS attributes=PASS xmp="<<entry.sides.size()<<"\n";
#endif
}

inline void commit(const fs::path &src,const fs::path &dest,const ByteVec &input,const ByteVec &archive,
                   const rawarc::Entry *entry=nullptr) {
  auto stamp=entry?&entry->stamp:nullptr;
  Stage stage(dest);
  writefile(stage.archive(),archive);
  std::cout<<"STAGE restore"<<std::endl;
  stage.unpack();
  std::cout<<"STAGE compare"<<std::endl;
  if(stamp)check(stamp->equivalent(rawarc::capture(stage.restored())),
                 "Restored file times or attributes differ");
  if(entry)rawarc::confirmSides(stage.restored(),entry->sides,true);
  auto restored=readfile(stage.restored());
  const Hash original=sha(input,input.size()), recovered=sha(restored,restored.size());
  check(restored==input && recovered==original,"Restored bytes or SHA-256 differ; output refused");
  check(readfile(stage.archive())==archive,"Archive changed during verification");
  const Hash stored=sha(archive,archive.size());
  check(readfile(src)==input,"Original changed during verification");
  if(stamp)check(stamp->equivalent(rawarc::capture(src)),"Original changed during verification");
  if(entry)rawarc::confirmSides(src,entry->sides,false);
  stage.publish(dest);
  if(stamp)std::cout<<"FILESYSTEM created="<<stamp->created<<" modified="<<stamp->modified
                    <<" accessed="<<stamp->accessed<<" attributes="<<stamp->attrs<<" xmp="<<entry->sides.size()<<" checked=PASS"<<std::endl;
  std::cout<<"PROOF source_B="<<input.size()<<" restored_B="<<restored.size()
           <<" source_sha256="<<hex(original)<<" restored_sha256="<<hex(recovered)
           <<" archive_sha256="<<hex(stored)<<" cmp=PASS"<<std::endl;
}
} // namespace proof
