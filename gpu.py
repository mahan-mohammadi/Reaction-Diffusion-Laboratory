"""OpenCL compute kernels through the system loader; no Python numerical solver."""
import ctypes as C
import ctypes.util
import platform
import threading

KERNEL = r'''
int edge(int x,int n,int bc){return bc==0?(x+n)%n:clamp(x,0,n-1);}
int at(int x,int y,int z,int w,int h){return (z*h+y)*w+x;}
__kernel void evolve(__global const float* p,__global const float* q,
 __global float* r,__global float* s,int w,int h,int d,float du,float dv,float f,float k,float dt,int bc){
 int i=get_global_id(0),x=i%w,y=(i/w)%h,z=i/(w*h);
 if(bc==2&&(x==0||y==0||x==w-1||y==h-1||(d>1&&(z==0||z==d-1)))){r[i]=1;s[i]=0;return;}
 int ns[6]={at(edge(x-1,w,bc),y,z,w,h),at(edge(x+1,w,bc),y,z,w,h),at(x,edge(y-1,h,bc),z,w,h),at(x,edge(y+1,h,bc),z,w,h),at(x,y,edge(z-1,d,bc),w,h),at(x,y,edge(z+1,d,bc),w,h)};
 float U=p[i],V=q[i],lu=0,lv=0;int count=d>1?6:4;
 for(int j=0;j<count;j++){lu+=p[ns[j]];lv+=q[ns[j]];}lu-=count*U;lv-=count*V;
 float uvv=U*V*V;r[i]=U+dt*(du*lu-uvv+f*(1-U));s[i]=V+dt*(dv*lv+uvv-(f+k)*V);
}'''
P=C.c_void_p; I=C.c_int; U=C.c_uint; Z=C.c_size_t; L=C.c_uint64
class OpenCLUnavailable(RuntimeError):
 pass

class OpenCL:
 def __init__(self):
  self.lock=threading.Lock();self.resources=[]
  system=platform.system();path={'Windows':'OpenCL.dll','Darwin':'/System/Library/Frameworks/OpenCL.framework/OpenCL'}.get(system,ctypes.util.find_library('OpenCL') or 'libOpenCL.so.1')
  try:self.lib=(C.WinDLL if system=='Windows' else C.CDLL)(path)
  except OSError as exc:raise OpenCLUnavailable(str(exc)) from exc
  def bind(name,ret,*args):
   fn=getattr(self.lib,'cl'+name);fn.restype=ret;fn.argtypes=args;setattr(self,name,fn)
  bind('GetPlatformIDs',I,U,C.POINTER(P),C.POINTER(U));bind('GetDeviceIDs',I,P,L,U,C.POINTER(P),C.POINTER(U))
  bind('CreateContext',P,P,U,C.POINTER(P),P,P,C.POINTER(I));bind('CreateCommandQueue',P,P,P,L,C.POINTER(I))
  bind('CreateProgramWithSource',P,P,U,C.POINTER(C.c_char_p),C.POINTER(Z),C.POINTER(I));bind('BuildProgram',I,P,U,C.POINTER(P),C.c_char_p,P,P)
  bind('GetProgramBuildInfo',I,P,P,U,Z,P,C.POINTER(Z));bind('GetDeviceInfo',I,P,U,Z,P,C.POINTER(Z));bind('CreateKernel',P,P,C.c_char_p,C.POINTER(I))
  bind('CreateBuffer',P,P,L,Z,P,C.POINTER(I));bind('SetKernelArg',I,P,U,Z,P)
  bind('EnqueueNDRangeKernel',I,P,P,U,P,C.POINTER(Z),P,U,P,P);bind('EnqueueReadBuffer',I,P,P,U,Z,Z,P,U,P,P);bind('Finish',I,P)
  for n in ('MemObject','Kernel','Program','CommandQueue','Context'):bind('Release'+n,I,P)
  count=U();code=self.GetPlatformIDs(0,None,C.byref(count))
  if code==-1001 or (code==0 and not count.value):raise OpenCLUnavailable('No OpenCL platform found')
  self.check(code);platforms=(P*count.value)();self.check(self.GetPlatformIDs(count,platforms,None));device=P()
  for plat in platforms:
   if self.GetDeviceIDs(plat,4,1,C.byref(device),None)==0:break
  else:raise OpenCLUnavailable('No OpenCL GPU device found')
  self.device=device;buf=C.create_string_buffer(512);self.check(self.GetDeviceInfo(device,0x102B,len(buf),buf,None));self.name=buf.value.decode(errors='replace')
  err=I()
  def own(obj,kind):self.check(err.value);self.resources.append((kind,obj));return obj
  try:
   self.ctx=own(self.CreateContext(None,1,C.byref(device),None,None,C.byref(err)),'Context')
   self.queue=own(self.CreateCommandQueue(self.ctx,device,0,C.byref(err)),'CommandQueue')
   source=C.c_char_p(KERNEL.encode());self.program=own(self.CreateProgramWithSource(self.ctx,1,C.byref(source),None,C.byref(err)),'Program')
   code=self.BuildProgram(self.program,1,C.byref(device),None,None,None)
   if code:
    n=Z();self.GetProgramBuildInfo(self.program,device,0x1183,0,None,C.byref(n));log=C.create_string_buffer(max(1,n.value));self.GetProgramBuildInfo(self.program,device,0x1183,len(log),log,None);raise RuntimeError(log.value.decode(errors='replace'))
   self.kernel=own(self.CreateKernel(self.program,b'evolve',C.byref(err)),'Kernel')
  except Exception:self.close();raise
 @staticmethod
 def check(code):
  if code!=0:raise RuntimeError(f'OpenCL error {code}')
 def close(self):
  for kind,obj in reversed(self.resources):getattr(self,'Release'+kind)(obj)
  self.resources.clear()
 def evolve(self,u,v,w,h,d,du,dv,f,k,dt,steps,bc):
  with self.lock:
   buffers=[];err=I();size=u.nbytes
   try:
    for arr in (u,v,None,None):
     ptr=self.CreateBuffer(self.ctx,1|(32 if arr is not None else 0),size,arr.ctypes.data if arr is not None else None,C.byref(err));self.check(err.value);buffers.append(ptr)
    a,b,c,e=buffers
    for _ in range(steps):
     args=[P(a),P(b),P(c),P(e),I(w),I(h),I(d),C.c_float(du),C.c_float(dv),C.c_float(f),C.c_float(k),C.c_float(dt),I(bc)]
     for i,arg in enumerate(args):self.check(self.SetKernelArg(self.kernel,i,C.sizeof(arg),C.byref(arg)))
     total=Z(w*h*d);self.check(self.EnqueueNDRangeKernel(self.queue,self.kernel,1,None,C.byref(total),None,0,None,None));a,b,c,e=c,e,a,b
    # Read into copies so a failed GPU batch leaves the original state unchanged.
    uu=u.copy();vv=v.copy()
    for ptr,arr in ((a,uu),(b,vv)):self.check(self.EnqueueReadBuffer(self.queue,ptr,1,0,size,arr.ctypes.data,0,None,None))
    u[:]=uu;v[:]=vv
   finally:
    self.Finish(self.queue)
    for ptr in buffers:self.ReleaseMemObject(ptr)
