#include <algorithm>
#include <cmath>
#include <vector>
extern "C" {
#if defined(_WIN32)
__declspec(dllexport)
#endif
void evolve(float* u,float* v,int w,int h,float du,float dv,float f,float k,float dt,int steps,int bc){
 std::vector<float> a(w*h),b(w*h); float *p=u,*q=v,*r=a.data(),*s=b.data();
 auto idx=[&](int x,int n){if(bc==0)return (x+n)%n; if(bc==1)return std::clamp(x,0,n-1); return x;};
 for(int t=0;t<steps;t++){
 for(int y=0;y<h;y++)for(int x=0;x<w;x++){
 int i=y*w+x; if(bc==2&&(x==0||y==0||x==w-1||y==h-1)){r[i]=1;s[i]=0;continue;}
 int l=idx(x-1,w),rr=idx(x+1,w),up=idx(y-1,h),dn=idx(y+1,h);
 float U=p[i],V=q[i],uvv=U*V*V;
 float lu=p[y*w+l]+p[y*w+rr]+p[up*w+x]+p[dn*w+x]-4*U;
 float lv=q[y*w+l]+q[y*w+rr]+q[up*w+x]+q[dn*w+x]-4*V;
 r[i]=U+dt*(du*lu-uvv+f*(1-U)); s[i]=V+dt*(dv*lv+uvv-(f+k)*V);
 }std::swap(p,r);std::swap(q,s);
 }if(p!=u){std::copy(p,p+w*h,u);std::copy(q,q+w*h,v);}
}
}
