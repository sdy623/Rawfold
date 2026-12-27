#pragma once
// A separate entropy model for wavelet-domain CRX. It never sees a rendered
// image. Each packet restarts at a subband boundary; rANS traces are bounded.
namespace cr3 {
struct Counts {
  U ones=1,total=2;
  template<class C> U bit(C& io,U v) {
    const U p=(ones*4096+total/2)/total;
    U b=io.bit(v,p);
    ones+=b;
    if(++total>=1024) {
      U zeros=(total-ones+1)/2;
      ones=(ones+1)/2;
      total=zeros+ones;
    }
    return b;
  }
};
inline U energy(U v) {
  int n=std::max(0,bits(v)-3);
  return std::min(63u,(v>>n)+4*n);
}
inline int side(int v) {return (v>0)-(v<0);}

// The LL approximation is continuous; use a clamped gradient and condition
// on recent prediction errors. Details are centred on zero, with long quiet
// patches interspersed with high activity. Code significance, log magnitude,
// mantissa and polarity separately, adapted to local energy and direction.
template<class C> void coefficients(C& io,std::vector<int32_t>& a,U w,U h,bool ll) {
  Counts length[64][22], mantissa[16][22][3], polarity[9][3];
  std::vector<U> last(w+2);
  for(U y=0;y<h;y++) {
    auto row=a.data()+size_t(y)*w;
    U left=0,corner=0;
    for(U x=0;x<w;x++) {
      int l=x?row[x-1]:0,t=y?(row-w)[x]:0;
      int pred=0;
      if(ll) {
        pred=x && y ? std::clamp(l+t-(row-w)[x-1],std::min(l,t),std::max(l,t)) : (x?l:t);
      }
      const U scale=energy(2*(left+last[x])+corner+last[x+1]);
      int err=C::kEncodes?row[x]-pred:0;
      U value=U(std::abs(err)),n=0;
      while(n<21 && length[scale][n].bit(io,value>=(1u<<n)))++n;
      U mag=0;
      if(n) {
        mag=1;
        for(U j=1;j<n;j++) {
          U b=(value>>(n-1-j))&1;
          if(j<=3)b=mantissa[scale/4][n][j-1].bit(io,b);
          else b=io.bit(b,2048);
          mag=2*mag+b;
        }
        U negative=polarity[4+3*side(l)+side(t)][(n>1)+(n>3)].bit(io,err<0);
        err=negative?-int(mag):int(mag);
      }
      if constexpr(!C::kEncodes) {
        row[x]=pred+err;
        check(row[x]>=-1048576 && row[x]<=1048576);
      }
      corner=last[x];last[x]=left=mag;
    }
  }
}
} // namespace cr3
