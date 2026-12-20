"""Research tools: native time integration, Python orchestration and presentation."""
import ctypes as C
import csv
import pathlib
import queue
import threading
import tempfile
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import numpy as np
from PIL import Image, ImageTk, ImageDraw
import imageio.v2 as imageio
from gpu import OpenCL

class Backend:
    def __init__(self, mode='CPU'):
        # Import lazily to avoid circular imports when launched as lab.py.
        from lab import engine, LIB
        self.cpu=engine(); self.gpu=None; self.mode=mode; self.description='CPU'; self.warning=''
        self.lib=C.CDLL(str(LIB)); self.vol=self.lib.evolve3d
        ptr=np.ctypeslib.ndpointer(dtype=np.float32,ndim=3,flags='C_CONTIGUOUS')
        self.vol.argtypes=[ptr,ptr,C.c_int,C.c_int,C.c_int]+[C.c_float]*5+[C.c_int,C.c_int];self.vol.restype=None
        self.lock=threading.Lock()
        if mode!='CPU':
            try:self.gpu=OpenCL();self.description='OpenCL: '+self.gpu.name
            except Exception as exc:
                if mode=='OpenCL':raise
                self.warning=str(exc);self.description='CPU fallback: '+self.warning
    def __call__(self,u,v,w,h,*args):self.advance(u,v,w,h,1,*args)
    def advance(self,u,v,w,h,d,*args):
        if self.gpu is not None:
            with self.lock:
                if self.gpu is not None:
                    try:self.gpu.evolve(u,v,w,h,d,*args);return
                    except Exception as exc:
                        if self.mode=='OpenCL':raise
                        self.gpu.close();self.gpu=None;self.description='CPU fallback: '+str(exc)
        if d==1:self.cpu(u,v,w,h,*args)
        else:self.vol(u,v,w,h,d,*args)
    def close(self):
        with self.lock:
            if self.gpu:self.gpu.close();self.gpu=None

class Volume:
    def __init__(self,p,n):
        from lab import validate, INITIAL
        self.p=validate(dict(p));p=self.p;self.n=int(n)
        if not 16<=self.n<=160:raise ValueError('Volume size must be 16–160')
        if max(p['du'],p['dv'])*p['dt']>1/6:raise ValueError('3D requires max(Du,Dv) × dt ≤ 1/6')
        n=self.n; rng=np.random.default_rng(p['seed']);self.u=np.ones((n,n,n),np.float32);self.v=np.zeros_like(self.u)
        z,y,x=np.ogrid[:n,:n,:n];c=n//2;r=max(2,n//10);dist=(x-c)**2+(y-c)**2+(z-c)**2;kind=p['initial']
        if kind=='Central square':mask=(abs(x-c)<r)&(abs(y-c)<r)&(abs(z-c)<r)
        elif kind=='Ring':mask=abs(np.sqrt(dist)-n/4)<max(1,n/30)
        elif kind=='Stripe':mask=np.broadcast_to(abs(x-c)<r,(n,n,n))
        elif kind=='Noise':mask=rng.random((n,n,n))<.25
        elif kind=='Random spots':
            mask=np.zeros((n,n,n),bool)
            for _ in range(18):
                a,b,e=rng.integers(0,n,3);mask|=(x-a)**2+(y-b)**2+(z-e)**2<r*r
        else:mask=np.zeros((n,n,n),bool)
        self.u[mask]=.5+rng.uniform(-.02,.02,mask.sum());self.v[mask]=.25+rng.uniform(-.02,.02,mask.sum());self.iterations=0
    def advance(self,backend,steps):
        from lab import BOUND
        p=self.p;n=self.n;backend.advance(self.u,self.v,n,n,n,p['du'],p['dv'],p['feed'],p['kill'],p['dt'],steps,BOUND.index(p['boundary']));self.iterations+=steps
    def image(self,axis=0,index=0,projection=False):
        from lab import COLORS
        field=self.v.max(axis=axis) if projection else np.take(self.v,index,axis=axis)
        return colorize(field,COLORS[self.p['palette']])

def colorize(field,colors):
    z=np.clip(np.nan_to_num(field)*2.5,0,1); colors=np.asarray(colors);lut=np.stack([np.interp(np.arange(256),np.linspace(0,255,len(colors)),colors[:,i]) for i in range(3)],axis=1).astype('uint8');return lut[(z*255).astype('uint8')]

def orbit_image(volume, yaw=35., pitch=25., threshold=.12, resolution=144):
    """Orthographic first-hit rendering of a voxel isosurface (nearest sampling)."""
    n=volume.shape[0];c=(n-1)/2;scale=n*1.75
    az,el=np.deg2rad([yaw,pitch]);forward=np.array([np.cos(el)*np.sin(az),np.sin(el),np.cos(el)*np.cos(az)])
    right=np.array([np.cos(az),0,-np.sin(az)]);up=np.cross(forward,right)
    t=np.linspace(-scale/2,scale/2,resolution,dtype=np.float32);xx,yy=np.meshgrid(t,-t)
    origin=np.stack([c+right[j]*xx+up[j]*yy for j in range(3)])
    hit=np.zeros((resolution,resolution),bool);depth=np.zeros_like(xx);pos=np.zeros((3,resolution,resolution),np.int32)
    for distance in np.linspace(-scale/2,scale/2,int(scale*1.25)):
        coords=np.rint(origin+distance*forward[:,None,None]).astype(np.int32)
        valid=(~hit)&np.all((coords>=0)&(coords<n),axis=0)
        if not valid.any():continue
        x,y,z=coords[:,valid];rows,cols=np.nonzero(valid);selected=volume[z,y,x]>=threshold
        rows,cols=rows[selected],cols[selected]
        if len(rows):
            hit[rows,cols]=True;depth[rows,cols]=distance;pos[:,rows,cols]=coords[:,rows,cols]
        if hit.all():break
    im=np.empty((resolution,resolution,3),np.uint8);im[:]=(8,14,26)
    if hit.any():
        x,y,z=pos[:,hit];clip=lambda a:np.clip(a,0,n-1)
        gradient=np.stack([volume[z,y,clip(x+1)]-volume[z,y,clip(x-1)],volume[z,clip(y+1),x]-volume[z,clip(y-1),x],volume[clip(z+1),y,x]-volume[clip(z-1),y,x]],axis=1)
        normal=-gradient/np.maximum(np.linalg.norm(gradient,axis=1,keepdims=True),1e-8)
        light=-forward*.8+up*.5-right*.3;light/=np.linalg.norm(light)
        shade=.35+.65*np.maximum(normal@light,0);shade*=.85+.15*(.5-depth[hit]/scale)
        im[hit]=(np.array([85,225,199])*shade[:,None]).clip(0,255).astype(np.uint8)
    return im

def run_sweep(p,backend,fs,ks,n,steps,cancel,emit):
    from lab import Experiment
    for row,k in enumerate(ks):
        for col,f in enumerate(fs):
            if cancel.is_set():return
            e=Experiment({**p,'size':n,'feed':float(f),'kill':float(k)})
            for start in range(0,steps,100):
                if cancel.is_set():return
                e.p['steps']=min(100,steps-start);e.advance(backend)
            if not np.isfinite(e.v).all():raise RuntimeError(f'Nonfinite field at F={f}, K={k}; reduce dt')
            emit(('cell',row,col,float(f),float(k),float(e.v.mean()),float(e.v.std()),float((e.v>.1).mean()),np.array(Image.fromarray(e.rgb()).resize((96,96),Image.Resampling.BOX))))

def render_video(p,backend,path,n,width,height,frames,fps,stride,cancel,emit):
    from lab import Experiment
    e=Experiment({**p,'size':n},max_size=4096);path=pathlib.Path(path)
    with tempfile.NamedTemporaryFile(prefix=path.stem+'.',suffix='.partial.mp4',dir=path.parent,delete=False) as handle:tmp=pathlib.Path(handle.name)
    try:
        with imageio.get_writer(str(tmp),fps=fps,codec='libx264',macro_block_size=1,pixelformat='yuv420p',quality=8) as writer:
            for i in range(frames):
                if cancel.is_set():return
                if i:
                    for start in range(0,stride,100):
                        if cancel.is_set():return
                        e.p['steps']=min(100,stride-start);e.advance(backend)
                if not np.isfinite(e.v).all():raise RuntimeError('Nonfinite field; reduce dt')
                side=min(width,height);im=Image.new('RGB',(width,height),(0,0,0));im.paste(Image.fromarray(e.rgb()).resize((side,side),Image.Resampling.BICUBIC),((width-side)//2,(height-side)//2));writer.append_data(np.asarray(im));emit(('progress',f'Frame {i+1}/{frames} · {backend.description}'))
        if not cancel.is_set():tmp.replace(path);emit(('progress',f'Saved {path}'))
    finally:tmp.unlink(missing_ok=True)

class ToolWindow:
    def __init__(self,app,title):
        self.app=app;self.win=tk.Toplevel(app.root);self.win.title(title);self.win.geometry('900x700');self.cancel=threading.Event();self.events=queue.Queue();self.worker=None;self.closed=False;self.vars={};self.top=ttk.Frame(self.win,padding=8);self.top.pack(fill='x');self.status=ttk.Label(self.win,text='Ready',wraplength=850);self.status.pack(side='bottom',fill='x');self.win.protocol('WM_DELETE_WINDOW',self.close);self.win.after(50,self.poll);app.tools.append(self)
    def fields(self,items):
        for i,(key,value) in enumerate(items):
            row=i//3;col=(i%3)*2;ttk.Label(self.top,text=key).grid(row=row,column=col,sticky='e',padx=3,pady=3);v=tk.StringVar(value=str(value));self.vars[key]=v;ttk.Entry(self.top,textvariable=v,width=12).grid(row=row,column=col+1,sticky='w')
    def val(self,k,cast,lo,hi):
        value=cast(self.vars[k].get())
        if not lo<=value<=hi:raise ValueError(f'{k}: expected {lo}–{hi}')
        return value
    def launch(self,job):
        if self.worker and self.worker.is_alive():return
        self.cancel.clear();self.status.config(text='Working…');mode=self.app.backend_var.get()
        def work():
            b=None
            try:b=Backend(mode);job(b);self.events.put(('done', 'Cancelled' if self.cancel.is_set() else 'Complete · '+b.description))
            except Exception as exc:self.events.put(('error',str(exc)))
            finally:
                if b:b.close()
        self.worker=threading.Thread(target=work,daemon=False);self.worker.start()
    def poll(self):
        if self.closed:return
        try:
            for _ in range(30):
                msg=self.events.get_nowait();self.handle(msg)
        except queue.Empty:pass
        self.win.after(50,self.poll)
    def handle(self,msg):
        if msg[0]=='error':self.status.config(text=msg[1]);messagebox.showerror('Research tool',msg[1],parent=self.win)
        else:self.status.config(text=msg[1])
    def close(self):
        self.cancel.set();self.closed=True;self.win.destroy()
    def params(self):return dict(self.app.exps[self.app.active].p)
    def safe(self,fn):
        try:fn()
        except Exception as exc:messagebox.showerror('Invalid settings',str(exc),parent=self.win)

class SweepWindow(ToolWindow):
    def __init__(self,app):
        super().__init__(app,'Feed / kill sweep and interactive phase diagram');self.fields([('F min',.02),('F max',.08),('K min',.045),('K max',.075),('F samples',9),('K samples',9),('Grid',96),('Iterations',2000)])
        bar=ttk.Frame(self.win);bar.pack(fill='x');ttk.Button(bar,text='Run sweep',command=lambda:self.safe(self.start)).pack(side='left');ttk.Button(bar,text='Cancel',command=self.cancel.set).pack(side='left');ttk.Button(bar,text='Save CSV + PNG',command=lambda:self.safe(self.export)).pack(side='left');self.metric=tk.StringVar(value='Patterns');box=ttk.Combobox(bar,textvariable=self.metric,values=['Patterns','Mean V','Std V','Active fraction'],state='readonly',width=16);box.pack(side='left');box.bind('<<ComboboxSelected>>',lambda _:self.redraw());ttk.Label(bar,text='Click cell to load F/K into active experiment').pack(side='left')
        self.canvas=tk.Canvas(self.win,bg='#111827');self.canvas.pack(fill='both',expand=True);self.canvas.bind('<Configure>',lambda _:self.redraw());self.canvas.bind('<Button-1>',self.pick);self.cells={};self.fs=[];self.ks=[];self.photo=None
    def start(self):
        if self.worker and self.worker.is_alive():return
        f0=self.val('F min',float,0,.2);f1=self.val('F max',float,f0,.2);k0=self.val('K min',float,0,.2);k1=self.val('K max',float,k0,.2);nf=self.val('F samples',int,2,30);nk=self.val('K samples',int,2,30);n=self.val('Grid',int,64,512);steps=self.val('Iterations',int,1,100000);self.fs=np.linspace(f0,f1,nf);self.ks=np.linspace(k0,k1,nk);self.cells={};self.sweep_params=self.params();self.sweep_params.update(size=n);self.sweep_steps=steps;self.redraw();p=self.sweep_params.copy();fs=self.fs.copy();ks=self.ks.copy();self.launch(lambda b:run_sweep(p,b,fs,ks,n,steps,self.cancel,self.events.put))
    def handle(self,msg):
        if msg[0]!='cell':return super().handle(msg)
        _,r,c,*data=msg;self.cells[r,c]=data;self.status.config(text=f'{len(self.cells)}/{len(self.fs)*len(self.ks)} cells');self.redraw()
    def diagram(self,side=60):
        nf,nk=len(self.fs),len(self.ks);im=Image.new('RGB',(nf*side+76,nk*side+62),'#111827');d=ImageDraw.Draw(im);metric=self.metric.get();idx={'Mean V':2,'Std V':3,'Active fraction':4}.get(metric);mx=max((v[idx] for v in self.cells.values()),default=1) if idx is not None else 1;mx=max(mx,1e-12)
        for (r,c),v in self.cells.items():
            x=60+c*side;y=15+(nk-1-r)*side
            if idx is None:im.paste(Image.fromarray(v[5]).resize((side-1,side-1)),(x,y))
            else:
                t=max(0,min(1,v[idx]/mx));d.rectangle((x,y,x+side-2,y+side-2),fill=(int(30+210*t),int(35+130*t),int(90+100*(1-t))))
                if side>=44:d.text((x+3,y+3),f'{v[idx]:.3f}',fill='white')
        for c,f in enumerate(self.fs):
            if side>=40 or c%max(1,40//side)==0:d.text((60+c*side,18+nk*side),f'{f:.3f}',fill='white')
        for r,k in enumerate(self.ks):
            if side>=15 or r%2==0:d.text((4,15+(nk-1-r)*side),f'{k:.3f}',fill='white')
        d.text((4,0),'K ↑',fill='white');d.text((60,36+nk*side),'Feed F →'+(f'   {metric}: 0–{mx:.4g}' if idx is not None else ''),fill='white');return im
    def redraw(self):
        if len(self.fs)==0:return
        self.side=max(8,min((self.canvas.winfo_width()-76)//len(self.fs),(self.canvas.winfo_height()-62)//len(self.ks)));self.photo=ImageTk.PhotoImage(self.diagram(self.side));self.canvas.delete('all');self.canvas.create_image(0,0,image=self.photo,anchor='nw')
    def pick(self,e):
        if len(self.fs)==0 or e.x<60 or e.y<15:return
        c=(e.x-60)//self.side;r=len(self.ks)-1-(e.y-15)//self.side
        if (r,c) not in self.cells:return
        f,k,*_=self.cells[r,c];self.app.guard();self.app.exps[self.app.active].p.update(feed=f,kill=k);self.app.vars['feed'].set(str(f));self.app.vars['kill'].set(str(k));self.status.config(text=f'Applied F={f:.5f}, K={k:.5f} to active experiment (current field preserved)')
    def export(self):
        if not self.cells:raise ValueError('No sweep results yet')
        path=filedialog.asksaveasfilename(parent=self.win,defaultextension='.csv',filetypes=[('CSV','*.csv')]);
        if not path:return
        path=pathlib.Path(path);self.diagram().save(path.with_suffix('.png'))
        with path.open('w',newline='') as file:
            writer=csv.writer(file);writer.writerow(['feed','kill','mean_v','std_v','active_fraction']);writer.writerows(v[:5] for _,v in sorted(self.cells.items()))
        import json
        path.with_suffix('.json').write_text(json.dumps({'parameters':self.sweep_params,'iterations':self.sweep_steps,'feed_values':self.fs.tolist(),'kill_values':self.ks.tolist(),'completed_cells':len(self.cells)},indent=2))

class OfflineWindow(ToolWindow):
    def __init__(self,app):
        super().__init__(app,'Offline high-resolution MP4 rendering');self.fields([('Simulation grid',512),('Output width',1920),('Output height',1080),('Frames',300),('FPS',30),('Steps per frame',20)])
        ttk.Label(self.win,text='Renders from the selected experiment parameters and seed, independent of live simulation.\nSquare field is fitted inside the video canvas; no stretching. First frame is the initial state.').pack(pady=12);ttk.Button(self.win,text='Render MP4…',command=lambda:self.safe(self.start)).pack();ttk.Button(self.win,text='Cancel',command=self.cancel.set).pack()
    def start(self):
        if self.worker and self.worker.is_alive():return
        n=self.val('Simulation grid',int,64,4096);w=self.val('Output width',int,64,7680);h=self.val('Output height',int,64,4320);frames=self.val('Frames',int,1,100000);fps=self.val('FPS',int,1,120);stride=self.val('Steps per frame',int,1,100000)
        if w%2 or h%2:raise ValueError('Video dimensions must be even')
        path=filedialog.asksaveasfilename(parent=self.win,defaultextension='.mp4',filetypes=[('MP4','*.mp4')]);p=self.params()
        if path:self.launch(lambda b:render_video(p,b,path,n,w,h,frames,fps,stride,self.cancel,self.events.put))

class VolumeWindow(ToolWindow):
    def __init__(self,app):
        super().__init__(app,'3D reaction–diffusion / volume explorer');self.fields([('Volume size',64),('Steps per update',4),('Maximum steps',2000)]);bar=ttk.Frame(self.win);bar.pack(fill='x');ttk.Button(bar,text='Start / reset',command=lambda:self.safe(self.start)).pack(side='left');ttk.Button(bar,text='Pause / resume',command=self.pause).pack(side='left');ttk.Button(bar,text='Stop',command=self.cancel.set).pack(side='left');ttk.Button(bar,text='Save slice PNG',command=lambda:self.safe(self.save)).pack(side='left');ttk.Button(bar,text='Save volume NPZ',command=lambda:self.safe(self.save_volume)).pack(side='left');self.axis=tk.StringVar(value='Z');box=ttk.Combobox(bar,textvariable=self.axis,values=['Z','Y','X'],state='readonly',width=4);box.pack(side='left');box.bind('<<ComboboxSelected>>',lambda _:self.redraw());self.mode=tk.StringVar(value='Slice');view=ttk.Combobox(bar,textvariable=self.mode,values=['Slice','Maximum projection','Orbit surface'],state='readonly',width=19);view.pack(side='left');view.bind('<<ComboboxSelected>>',lambda _:self.redraw());orbit=ttk.Frame(self.win);orbit.pack(fill='x');self.orbit_vars={};
        for name,value,lo,hi in [('Yaw',35,-180,180),('Pitch',25,-85,85),('Threshold',.12,.01,.5)]:
            ttk.Label(orbit,text=name).pack(side='left');var=tk.DoubleVar(value=value);self.orbit_vars[name]=var;ttk.Scale(orbit,from_=lo,to=hi,variable=var,command=lambda _:self.redraw()).pack(side='left',fill='x',expand=True)
        self.slice=ttk.Scale(self.win,from_=0,to=63,command=lambda _:self.redraw());self.slice.set(32);self.slice.pack(fill='x');self.canvas=tk.Canvas(self.win,bg='#111827');self.canvas.pack(fill='both',expand=True);self.canvas.bind('<Configure>',lambda _:self.redraw());self.volume=None;self.photo=None;self.paused=threading.Event()
    def pause(self):
        if self.paused.is_set():self.paused.clear()
        else:self.paused.set()
    def start(self):
        if self.worker and self.worker.is_alive():return
        n=self.val('Volume size',int,16,160);stride=self.val('Steps per update',int,1,100);total=self.val('Maximum steps',int,1,1000000);p=self.params();vol=Volume(p,n);self.volume=vol.v.copy();self.u=vol.u.copy();self.volume_p=p;self.iterations=0;self.slice.config(to=n-1);self.slice.set(n//2);self.paused.clear();self.redraw()
        def work(b):
            for start in range(0,total,stride):
                while self.paused.is_set():
                    if self.cancel.wait(.05):return
                if self.cancel.is_set():return
                vol.advance(b,min(stride,total-start))
                if not np.isfinite(vol.v).all():raise RuntimeError('Nonfinite 3D field; reduce dt')
                # Drop intermediate snapshots if the display cannot keep up.
                if self.events.qsize()<2:self.events.put(('volume',vol.u.copy(),vol.v.copy(),vol.iterations))
            self.events.put(('volume',vol.u.copy(),vol.v.copy(),vol.iterations))
        self.launch(work)
    def handle(self,msg):
        if msg[0]!='volume':return super().handle(msg)
        _,self.u,self.volume,self.iterations=msg;self.status.config(text=f'Iteration {self.iterations}');self.redraw()
    def image(self):
        from lab import COLORS
        if self.mode.get()=='Orbit surface':return Image.fromarray(orbit_image(self.volume,self.orbit_vars['Yaw'].get(),self.orbit_vars['Pitch'].get(),self.orbit_vars['Threshold'].get()))
        axis=['Z','Y','X'].index(self.axis.get());field=self.volume.max(axis=axis) if self.mode.get()=='Maximum projection' else np.take(self.volume,min(self.volume.shape[axis]-1,int(self.slice.get())),axis=axis);return Image.fromarray(colorize(field,COLORS[self.volume_p['palette']]))
    def redraw(self):
        if getattr(self,'volume',None) is None:return
        side=max(1,min(self.canvas.winfo_width(),self.canvas.winfo_height()));self.photo=ImageTk.PhotoImage(self.image().resize((side,side),Image.Resampling.NEAREST));self.canvas.delete('all');self.canvas.create_image(self.canvas.winfo_width()//2,self.canvas.winfo_height()//2,image=self.photo)
    def save(self):
        if self.volume is None:return
        path=filedialog.asksaveasfilename(parent=self.win,defaultextension='.png');
        if path:self.image().save(path)
    def save_volume(self):
        if self.volume is None:return
        import json
        path=filedialog.asksaveasfilename(parent=self.win,defaultextension='.npz');
        if path:np.savez_compressed(path,u=self.u,v=self.volume,iterations=self.iterations,parameters=json.dumps(self.volume_p))
