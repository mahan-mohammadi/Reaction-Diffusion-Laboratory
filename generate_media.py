"""Regenerate README media from the real C++ solver; no display required."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from lab import Experiment, DEFAULT, engine

OUT = Path(__file__).parent / 'docs/media'
OUT.mkdir(parents=True, exist_ok=True)
fn = engine()
configs = [('Coral', .0545, .062, 'Ocean'), ('Mitosis', .0367, .0649, 'Ember'), ('Maze', .029, .057, 'Viridis-like'), ('Spots', .035, .065, 'Ocean')]
exps = [Experiment(dict(DEFAULT, size=192, initial='Random spots', steps=80, feed=f, kill=k, palette=p)) for _,f,k,p in configs]
def panel():
    im = Image.new('RGB',(800, 852),'#0c1421'); d=ImageDraw.Draw(im)
    d.text((16,12),'MORPHOGENESIS / GRAY-SCOTT COMPARISON',fill='white',font=ImageFont.load_default(size=20))
    for i,(e,(name,f,k,p)) in enumerate(zip(exps,configs)):
        x=16+(i%2)*392; y=48+(i//2)*400
        d.text((x,y),f'{name}   F={f:.4f}  K={k:.4f}',fill='#b9dbe4',font=ImageFont.load_default(size=16))
        im.paste(Image.fromarray(e.rgb()).resize((376,376),Image.Resampling.NEAREST),(x,y+20))
    return im
frames=[]
for j in range(81):
    if j%4==0: frames.append(panel().resize((480,511),Image.Resampling.BILINEAR).quantize(colors=128,method=Image.Quantize.FASTOCTREE))
    if j<80:
        for e in exps: e.advance(fn)
panel().save(OUT/'comparison.png')
frames[0].save(OUT/'evolution.gif',save_all=True,append_images=frames[1:],duration=110,loop=0,optimize=False)
for e,(name,*_) in zip(exps,configs): Image.fromarray(e.rgb()).resize((576,576),Image.Resampling.NEAREST).save(OUT/f'{name.lower()}.png')
