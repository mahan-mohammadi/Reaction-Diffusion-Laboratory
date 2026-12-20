import ctypes as C, pathlib, platform, json, time, sys, tkinter as tk
from tkinter import ttk, filedialog, messagebox
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageTk
import imageio.v2 as imageio
from research import Backend, SweepWindow, VolumeWindow, OfflineWindow
ROOT=pathlib.Path(getattr(sys, "_MEIPASS", pathlib.Path(__file__).resolve().parent))
LIB=ROOT/({'Windows':'engine.dll','Darwin':'engine.dylib'}.get(platform.system(),'engine.so'))
DEFAULT=dict(du=.16,dv=.08,feed=.035,kill=.062,dt=1.,steps=8,size=256,seed=42,initial='Central square',boundary='Periodic',palette='Ocean')
PRESETS={'Coral':(.0545,.062),'Mitosis':(.0367,.0649),'Worms':(.078,.061),'Spots':(.035,.065),'Maze':(.029,.057),'Default':(.035,.062)}
INITIAL=['Central square','Random spots','Ring','Noise','Stripe','Blank']; BOUND=['Periodic','No flux','Fixed reservoir']; PALETTES=['Ocean','Ember','Viridis-like','Grayscale']
COLORS={'Ocean':[(7,13,27),(24,75,120),(36,205,190),(240,255,225)],'Ember':[(15,8,25),(124,25,70),(242,99,36),(255,241,165)],'Viridis-like':[(68,1,84),(49,104,142),(53,183,121),(253,231,37)],'Grayscale':[(0,0,0),(255,255,255)]}
def engine():
 lib=C.CDLL(str(LIB)); fn=lib.evolve; ptr=np.ctypeslib.ndpointer(dtype=np.float32,ndim=2,flags='C_CONTIGUOUS'); fn.argtypes=[ptr,ptr,C.c_int,C.c_int]+[C.c_float]*5+[C.c_int,C.c_int];fn.restype=None;return fn

def validate(p, max_size=1024):
 for key in ['du','dv','feed','kill','dt']:
  p[key]=float(p[key]); assert np.isfinite(p[key]) and p[key]>=0,key
 for key in ['size','seed','steps']: p[key]=int(p[key])
 assert 64<=p['size']<=max_size and 1<=p['steps']<=100 and 0<=p['seed']<2**32,f'Grid 64–{max_size}, steps 1–100, seed nonnegative 32-bit'
 assert 0<p['dt']<=1 and max(p['du'],p['dv'])*p['dt']<=.25,'Require 0 < dt ≤ 1 and D × dt ≤ 0.25'
 assert p['feed']<=.2 and p['kill']<=.2,'Feed/kill must be ≤ 0.2'
 assert p['initial'] in INITIAL and p['boundary'] in BOUND and p['palette'] in PALETTES,'Unknown option'
 return p
class Experiment:
 def __init__(self,p,max_size=1024): self.p=validate(dict(p),max_size); self.reset()
 def reset(self):
  p=self.p;n=p['size']; rng=np.random.default_rng(p['seed']);self.u=np.ones((n,n),np.float32);self.v=np.zeros_like(self.u);y,x=np.ogrid[:n,:n]; c=n//2; r=max(3,n//12); kind=p['initial']; mask=np.zeros((n,n),bool)
  if kind=='Central square': mask=(abs(x-c)<r)&(abs(y-c)<r)
  elif kind=='Ring': mask=abs(np.sqrt((x-c)**2+(y-c)**2)-n/4)<max(2,n/40)
  elif kind=='Stripe': mask=np.broadcast_to(abs(x-c)<r,(n,n))
  elif kind=='Random spots':
   for _ in range(18):
    a,b=rng.integers(0,n,2);mask|=(x-a)**2+(y-b)**2<(r/2)**2
  elif kind=='Noise': mask=rng.random((n,n))<.25
  self.u[mask]=.5+rng.uniform(-.02,.02,mask.sum()); self.v[mask]=.25+rng.uniform(-.02,.02,mask.sum());self.t=0.;self.iterations=0
 def advance(self,fn):
  p=self.p;n=p['size'];fn(self.u,self.v,n,n,p['du'],p['dv'],p['feed'],p['kill'],p['dt'],p['steps'],BOUND.index(p['boundary']));self.t+=p['dt']*p['steps'];self.iterations+=p['steps']
 def rgb(self):
  z=np.clip(np.nan_to_num(self.v)*2.5,0,1); colors=np.array(COLORS[self.p['palette']]); lut=np.stack([np.interp(np.arange(256),np.linspace(0,255,len(colors)),colors[:,i]) for i in range(3)],axis=1).astype('uint8');return lut[(z*255).astype('uint8')]
class App:
 def __init__(self,root):
  self.root=root;root.title('Morphogenesis / Reaction–Diffusion Laboratory');root.geometry('1280x820');root.minsize(850,600);self.fn=Backend('CPU');self.tools=[];self.backend_var=tk.StringVar(value='CPU');self.pool=ThreadPoolExecutor(max_workers=4);self.exps=[];self.cards=[];self.active=0;self.running=True;self.writer=None;self.record_path=None;self.record_size=None;self.next_frame=0;self.busy=None;self.closing=False
  style=ttk.Style();style.theme_use('clam');style.configure('TButton',padding=5);style.configure('TLabel',padding=2)
  outer=ttk.Frame(root,padding=10);outer.pack(fill='both',expand=True);bar=ttk.Frame(outer);bar.pack(fill='x');ttk.Label(bar,text='MORPHOGENESIS  /  GRAY–SCOTT LAB',font=('TkDefaultFont',16,'bold')).pack(side='left');self.runbtn=ttk.Button(bar,text='Pause',command=self.toggle);self.runbtn.pack(side='right');ttk.Button(bar,text='Single step',command=self.single).pack(side='right');
  tools=ttk.Frame(outer);tools.pack(fill='x',pady=4);ttk.Label(tools,text='Compute backend:').pack(side='left');backend_box=ttk.Combobox(tools,textvariable=self.backend_var,values=['CPU','Auto','OpenCL'],state='readonly',width=11);backend_box.pack(side='left');backend_box.bind('<<ComboboxSelected>>',lambda _:self.change_backend());ttk.Button(tools,text='Sweep / phase diagram',command=lambda:SweepWindow(self)).pack(side='left');ttk.Button(tools,text='3D volume',command=lambda:VolumeWindow(self)).pack(side='left');ttk.Button(tools,text='Offline video',command=lambda:OfflineWindow(self)).pack(side='left');
  body=ttk.Frame(outer);body.pack(fill='both',expand=True,pady=8);left=ttk.Frame(body,width=270);left.pack(side='left',fill='y',padx=(0,12));self.views=ttk.Frame(body);self.views.pack(side='left',fill='both',expand=True);self.vars={}
  ttk.Label(left,text='ACTIVE EXPERIMENT',font=('TkDefaultFont',11,'bold')).pack(anchor='w');self.selection=ttk.Combobox(left,state='readonly');self.selection.pack(fill='x');self.selection.bind('<<ComboboxSelected>>',lambda _:self.select(self.selection.current()))
  line=ttk.Frame(left);line.pack(fill='x');ttk.Button(line,text='+ Clone',command=self.clone).pack(side='left',expand=True,fill='x');ttk.Button(line,text='Remove',command=self.remove).pack(side='left',expand=True,fill='x')
  preset=ttk.Combobox(left,values=list(PRESETS),state='readonly');preset.set('Choose preset');preset.pack(fill='x',pady=5);preset.bind('<<ComboboxSelected>>',lambda _:self.preset(preset.get()))
  for key,label in [('du','Diffusion U'),('dv','Diffusion V'),('feed','Feed F'),('kill','Kill K'),('dt','Time step'),('steps','Steps / update'),('size','Grid size'),('seed','Random seed'),('initial','Initial condition'),('boundary','Boundary'),('palette','Color map')]:
   row=ttk.Frame(left);row.pack(fill='x',pady=2);ttk.Label(row,text=label,width=17).pack(side='left');var=tk.StringVar();self.vars[key]=var;opts={'initial':INITIAL,'boundary':BOUND,'palette':PALETTES}.get(key);widget=ttk.Combobox(row,textvariable=var,values=opts,state='readonly',width=16) if opts else ttk.Entry(row,textvariable=var,width=17);widget.pack(side='right',fill='x',expand=True)
  for label,cb in [('Apply parameters live',self.apply),('Reset selected',self.reset),('Reset all experiments',self.reset_all),('Save parameter set / comparison',self.save),('Load parameter set / comparison',self.load),('Export PNG comparison',self.photo),('Start / stop MP4 recording',self.video)]:ttk.Button(left,text=label,command=cb).pack(fill='x',pady=2)
  ttk.Label(left,text='Click or drag a view to seed V.\nClick a view to select it.\nUp to 4 simultaneous experiments.',wraplength=260).pack(anchor='w',pady=6);self.status=ttk.Label(outer,text='Ready');self.status.pack(fill='x');self.exps=[Experiment(DEFAULT)];self.rebuild();self.select(0);root.protocol('WM_DELETE_WINDOW',self.close);root.after(20,self.tick)
 def change_backend(self):
  try:
   self.guard();new=Backend(self.backend_var.get());self.fn.close();self.fn=new
  except Exception as err:
   self.backend_var.set(self.fn.mode);messagebox.showerror("Backend unavailable",str(err))
 def guard(self):
  if self.busy is not None:
   futures=self.busy;self.busy=None;error=None
   for f in futures:
    try:f.result()
    except Exception as exc:error=exc
   if error:raise error
 def select(self,i):
  self.active=i;self.selection.current(i)
  for k,v in self.exps[i].p.items():
   if k in self.vars:self.vars[k].set(str(v))
 def rebuild(self):
  for c in self.views.winfo_children():c.destroy()
  self.cards=[];n=len(self.exps);cols=1 if n==1 else 2
  for i in range(n):
   frame=ttk.Frame(self.views,padding=5,relief='ridge');frame.grid(row=i//cols,column=i%cols,sticky='nsew',padx=3,pady=3);self.views.columnconfigure(i%cols,weight=1);self.views.rowconfigure(i//cols,weight=1);label=ttk.Label(frame);label.pack(fill='x');canvas=tk.Canvas(frame,bg='#080e1a',highlightthickness=0);canvas.pack(fill='both',expand=True);canvas.bind('<Button-1>',lambda e,i=i:self.paint(e,i));canvas.bind('<B1-Motion>',lambda e,i=i:self.paint(e,i));self.cards.append([label,canvas,None,None]);
  for i in range(2):self.views.columnconfigure(i,weight=int(i<cols));self.views.rowconfigure(i,weight=int(i<(n+cols-1)//cols))
  self.selection['values']=[f'Experiment {i+1}' for i in range(n)];self.select(min(self.active,n-1))
 def read(self):return validate({k:v.get() for k,v in self.vars.items()})
 def apply(self):
  try:
   p=self.read();self.guard();e=self.exps[self.active];reset=any(p[k]!=e.p[k] for k in ('size','seed','initial'));e.p=p
   if reset:e.reset()
  except Exception as err:messagebox.showerror('Invalid parameters',str(err) or 'Check numeric ranges')
 def preset(self,name):
  f,k=PRESETS[name];self.vars['feed'].set(str(f));self.vars['kill'].set(str(k));self.apply()
 def clone(self):
  if len(self.exps)>=4:return
  self.guard();self.stop_video();e=self.exps[self.active];new=Experiment(e.p);new.u=e.u.copy();new.v=e.v.copy();new.t=e.t;new.iterations=e.iterations;self.exps.append(new);self.active=len(self.exps)-1;self.rebuild()
 def remove(self):
  if len(self.exps)==1:return
  self.guard();self.stop_video();self.exps.pop(self.active);self.rebuild()
 def reset(self):self.guard();self.exps[self.active].reset()
 def reset_all(self):
  self.guard()
  for e in self.exps:e.reset()
 def toggle(self):self.running=not self.running;self.runbtn.config(text='Pause' if self.running else 'Resume')
 def single(self):
  self.guard();self.running=False;self.runbtn.config(text='Resume');self.busy=[self.pool.submit(e.advance,self.fn) for e in self.exps]
 def paint(self,event,i):
  self.guard();self.select(i) if i!=self.active else None;geom=self.cards[i][3]
  if not geom:return
  ox,oy,side=geom;e=self.exps[i];n=e.p['size'];x=int((event.x-ox)*n/side);y=int((event.y-oy)*n/side)
  if not (0<=x<n and 0<=y<n):return
  r=max(2,n//40);a=slice(max(0,y-r),min(n,y+r));b=slice(max(0,x-r),min(n,x+r));e.u[a,b]=.5;e.v[a,b]=.25
 def save(self):
  path=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('JSON','*.json')]);
  if path:
   try:pathlib.Path(path).write_text(json.dumps({'version':1,'experiments':[e.p for e in self.exps]},indent=2))
   except Exception as err:messagebox.showerror('Save failed',str(err))
 def load(self):
  path=filedialog.askopenfilename(filetypes=[('JSON','*.json')]);
  if not path:return
  try:
   data=json.loads(pathlib.Path(path).read_text());ps=data.get('experiments',[data]);assert 1<=len(ps)<=4,'Expected 1–4 experiments';new=[Experiment({**DEFAULT,**p}) for p in ps];self.guard();self.stop_video();self.exps=new;self.active=0;self.rebuild()
  except Exception as err:messagebox.showerror('Load failed',str(err))
 def composite(self):
  from PIL import ImageDraw
  n=len(self.exps);cols=min(n,2);rows=(n+cols-1)//cols;side=max(e.p['size'] for e in self.exps);side=(side+15)//16*16;header=32;im=Image.new('RGB',(cols*side,rows*(side+header)),(8,14,26));d=ImageDraw.Draw(im)
  for i,e in enumerate(self.exps):
   x=i%cols*side;y=i//cols*(side+header);im.paste(Image.fromarray(e.rgb()).resize((side,side),Image.Resampling.NEAREST),(x,y+header));d.text((x+4,y+2),f'#{i+1} F={e.p["feed"]:.4f} K={e.p["kill"]:.4f}',fill='white');d.text((x+4,y+16),f't={e.t:.1f} {e.p["boundary"]}',fill='white')
  return im
 def photo(self):
  path=filedialog.asksaveasfilename(defaultextension='.png',filetypes=[('PNG','*.png')]);
  if path:
   try:self.guard();self.composite().save(path)
   except Exception as err:messagebox.showerror('Export failed',str(err))
 def video(self):
  if self.writer:self.stop_video();return
  path=filedialog.asksaveasfilename(defaultextension='.mp4',filetypes=[('MP4','*.mp4')]);
  if not path:return
  try:self.guard();self.record_size=self.composite().size;self.writer=imageio.get_writer(path,fps=20,codec='libx264',macro_block_size=16);self.record_path=path;self.next_frame=0
  except Exception as err:messagebox.showerror('Recording failed',str(err))
 def stop_video(self):
  if self.writer:
   try:self.writer.close()
   except Exception as err:messagebox.showerror('Recording failed',str(err))
   finally:self.writer=None
 def tick(self):
  if self.closing:return
  try:
   if self.busy is not None and not all(f.done() for f in self.busy):self.root.after(10,self.tick);return
   self.guard()
   for i,e in enumerate(self.exps):
    label,canvas,_,_=self.cards[i];side=max(1,min(canvas.winfo_width(),canvas.winfo_height()));ox=(canvas.winfo_width()-side)//2;oy=(canvas.winfo_height()-side)//2;photo=ImageTk.PhotoImage(Image.fromarray(e.rgb()).resize((side,side),Image.Resampling.NEAREST));canvas.delete('all');canvas.create_image(ox,oy,image=photo,anchor='nw');self.cards[i][2]=photo;self.cards[i][3]=(ox,oy,side);label.config(text=f'{"●" if i==self.active else "○"} #{i+1}  F {e.p["feed"]:.4f}  K {e.p["kill"]:.4f}  |  t={e.t:.0f}')
   now=time.monotonic()
   if self.writer and now>=self.next_frame:
    self.writer.append_data(np.asarray(self.composite().resize(self.record_size)));self.next_frame=now+.05
   self.status.config(text=f'{"Running" if self.running else "Paused"}  |  {len(self.exps)} experiments  |  {self.fn.description}  |  {"Recording MP4" if self.writer else "Not recording"}')
   if self.running:self.busy=[self.pool.submit(e.advance,self.fn) for e in self.exps]
  except Exception as err:self.running=False;self.busy=None;self.stop_video();self.status.config(text=f'Error: {err}');self.runbtn.config(text='Resume')
  self.root.after(30,self.tick)
 def close(self):
  self.closing=True
  for tool in self.tools:
   if not tool.closed:tool.close()
  try:self.guard()
  except Exception:pass
  self.stop_video();self.pool.shutdown();self.fn.close();self.root.destroy()

if __name__=='__main__':
 sys.modules['lab']=sys.modules[__name__]
 root=tk.Tk()
 if not LIB.exists():messagebox.showerror('Engine missing','Run python build.py first');root.destroy()
 else:App(root);root.mainloop()
