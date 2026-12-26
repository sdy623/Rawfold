#pragma once
// Inside rawarc. Opaque bytes, never parse or reserialize XML; no XML I/O.
// The only permissible secondary targets derive from the *caller's* target.
inline fs::path sidePath(fs::path p,U form) {
  check(form==1 || form==2);
  if(form==1)p.replace_extension(".xmp");else p+=".xmp";
  return p;
}
constexpr U XMP_LIMIT=16u<<20;
struct Companion {
  U form=0;
  std::string name;
  ByteVec raw;
  Stamp stamp;
  bool matches(const Companion&other)const{
    return name==other.name && form==other.form && stamp.equivalent(other.stamp) && raw==other.raw;
  }
};
using Sides=std::vector<Companion>;
inline Sides collect(const fs::path&source) {
  Sides result;
#ifdef _WIN32
  for(U form:{1,2}){
    auto p=sidePath(source,form);
    WIN32_FIND_DATAW data{};
    HANDLE h=FindFirstFileW(p.c_str(),&data);
    if(h==INVALID_HANDLE_VALUE){
      check(GetLastError()==ERROR_FILE_NOT_FOUND,"XMP inaccessible");
      continue;
    }
    FindClose(h);
    check(!data.nFileSizeHigh && data.nFileSizeLow<=XMP_LIMIT,"XMP exceeds 16 MiB");
    Companion file;
    file.form=form;file.name=filename(fs::path(data.cFileName));
    file.stamp=capture(p);file.raw=readfile(p,true);
    check(file.raw.size()<=XMP_LIMIT);
    result.push_back(std::move(file));
  }
#endif
  return result;
}
inline void confirmSides(const fs::path&source,const Sides&s,bool recovered){
  auto now=collect(source);
  check(s.size()==now.size(),"XMP added or missing");
  for(size_t i=0;i<s.size();i++){
    if(recovered)now[i].name=s[i].name; // restored stem deliberately differs
    check(s[i].matches(now[i]) && sha(s[i].raw,s[i].raw.size())==sha(now[i].raw,now[i].raw.size()),
          "XMP bytes, name or file information changed");
  }
}
inline U sealSides(ByteVec&body,const Sides&s) {
  size_t start=body.size();
  put(body,U(s.size()));
  for(auto&f:s){
    check(f.name.size()<=1024 && !f.name.empty());
    put(body,f.form);put(body,f.stamp.attrs);
    for(Tick t:{f.stamp.created,f.stamp.modified,f.stamp.accessed}){put(body,U(t));put(body,U(t>>32));}
    auto encoded=f.raw.empty()?ByteVec{}:deflateBytes(f.raw);
    put(body,U(f.raw.size()));put(body,U(encoded.size()));put(body,U(f.name.size()));
    digest(body,sha(f.raw,f.raw.size()));
    body.insert(body.end(),f.name.begin(),f.name.end());add(body,encoded);
  }
  put(body,U(body.size()+4-start));
  return U(body.size()-start);
}
inline Sides openSides(ByteVec&body){
  check(body.size()>=8);size_t len=rd(body,body.size()-4);
  check(len>=8 && len<body.size() && len<=(34u<<20));
  size_t p=body.size()-len,stop=body.size()-4;
  auto next=[&](){check(p+4<=stop);p+=4;return rd(body,p-4);};
  auto ticks=[&](){Tick t=next();t|=Tick(next())<<32;check(t>0 && t<(Tick(1)<<63));return t;};
  U n=next();check(n<=2);
  Sides result;U last=0;
  for(U i=0;i<n;i++){
    Companion f;f.form=next();f.stamp.attrs=next();
    check(f.form>last && f.form<=2 && !(f.stamp.attrs&~ATTR));last=f.form;
    f.stamp.created=ticks();f.stamp.modified=ticks();f.stamp.accessed=ticks();
    U size=next(),bytes=next(),name=next();
    check(size<=XMP_LIMIT && (!size)==(!bytes) && name>0 && name<=1024 && p+32+name+bytes<=stop);
    size_t hash=p;p+=32;f.name.assign(body.begin()+p,body.begin()+p+name);
    check(f.name.find_first_of("/\\:")==std::string::npos && f.name.find('\0')==std::string::npos);
    p+=name;
    if(size)f.raw=inflateBytes(body,p,bytes,size);
    validate(body,hash,sha(f.raw,f.raw.size()),"XMP checksum mismatch");
    p+=bytes;result.push_back(std::move(f));
  }
  check(p==stop);body.resize(body.size()-len);
  return result;
}
