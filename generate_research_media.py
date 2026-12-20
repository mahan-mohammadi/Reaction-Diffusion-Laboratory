"""Generate actual research-tool screenshots under an available desktop display.
Linux headless: xvfb-run -a -s '-screen 0 1600x1000x24' python generate_research_media.py
"""
from pathlib import Path
import time
import tkinter as tk
from PIL import Image, ImageGrab, ImageDraw
from lab import App, DEFAULT, Experiment
from research import Backend, SweepWindow, VolumeWindow, Volume, orbit_image

OUT=Path(__file__).parent/'docs/media';OUT.mkdir(parents=True,exist_ok=True)
def wait(root,predicate,timeout=60):
    start=time.monotonic()
    while not predicate():
        root.update();time.sleep(.02)
        if time.monotonic()-start>timeout:raise TimeoutError('GUI timed out')
    root.update();time.sleep(.1);root.update()
def screenshot(win,name):
    win.lift();win.update();time.sleep(.15);win.update();x=win.winfo_rootx();y=win.winfo_rooty();ImageGrab.grab(bbox=(x,y,x+win.winfo_width(),y+win.winfo_height())).save(OUT/name)
def main():
    root=tk.Tk();app=App(root);root.geometry('1280x820+20+20');app.running=False;app.runbtn.config(text='Resume');root.update()
    # Real patterns, not placeholder graphics.
    configs=[(.0545,.062,'Ocean'),(.0367,.0649,'Ember'),(.029,.057,'Viridis-like'),(.035,.065,'Ocean')];app.exps=[]
    for f,k,palette in configs:
        e=Experiment({**DEFAULT,'size':128,'initial':'Random spots','steps':100,'feed':f,'kill':k,'palette':palette})
        for _ in range(25):e.advance(app.fn)
        app.exps.append(e)
    app.rebuild();root.update();time.sleep(.1);root.update();screenshot(root,'desktop-v02.png')
    sweep=SweepWindow(app);sweep.win.geometry('1000x800+30+30');sweep.vars['F samples'].set('7');sweep.vars['K samples'].set('7');sweep.vars['Grid'].set('64');sweep.vars['Iterations'].set('1500');sweep.start();wait(root,lambda:len(sweep.cells)==49 and not sweep.worker.is_alive());screenshot(sweep.win,'phase-diagram.png');sweep.diagram(72).save(OUT/'phase-grid.png');sweep.close()
    vol=VolumeWindow(app);vol.win.geometry('1100x800+40+40');vol.vars['Volume size'].set('56');vol.vars['Maximum steps'].set('300');vol.vars['Steps per update'].set('20');vol.start();wait(root,lambda:not vol.worker.is_alive() and getattr(vol,'iterations',0)==300);vol.mode.set('Orbit surface');vol.orbit_vars['Threshold'].set(.075);vol.redraw();screenshot(vol.win,'volume-explorer.png');vol.close();app.close()
    # A rotating voxel surface GIF, using one actual native-solver volume.
    b=Backend('CPU');v=Volume({**DEFAULT,'initial':'Random spots','feed':.029,'kill':.057},56);v.advance(b,300);b.close();frames=[]
    for yaw in range(0,360,15):
        frame=Image.fromarray(orbit_image(v.v,yaw,25,.075,160)).resize((320,320),Image.Resampling.NEAREST);frames.append(frame.quantize(colors=128))
    frames[0].save(OUT/'volume-orbit.gif',save_all=True,append_images=frames[1:],duration=100,loop=0)
if __name__=='__main__':main()
