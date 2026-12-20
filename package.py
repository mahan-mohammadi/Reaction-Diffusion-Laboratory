"""Build an OS-native portable distribution. Run on each target OS."""
import os, platform, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
system = platform.system()
arch = {'AMD64':'x86_64','aarch64':'arm64'}.get(platform.machine(),platform.machine())
name = 'Morphogenesis'
lib = {'Windows':'engine.dll','Darwin':'engine.dylib','Linux':'engine.so'}[system]
subprocess.check_call([sys.executable,'build.py'])
subprocess.check_call([sys.executable,'-m','unittest','-v','test_engine'])
cmd = [sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onedir','--windowed','--name',name,'--add-binary',f'{lib}:.','--collect-all','imageio_ffmpeg','--hidden-import','imageio.plugins.ffmpeg','lab.py']
subprocess.check_call(cmd)
out = ROOT/'packages'; out.mkdir(exist_ok=True)
stem = f'{name}-{system.lower()}-{arch}'
if system == 'Darwin':
    subprocess.check_call(['hdiutil','create','-ov','-format','UDZO','-volname',name,'-srcfolder',str(ROOT/'dist'/f'{name}.app'),str(out/f'{stem}.dmg')])
elif system == 'Windows':
    shutil.make_archive(str(out/stem),'zip',ROOT/'dist',name)
else:
    shutil.make_archive(str(out/stem),'gztar',ROOT/'dist',name)
print('Package:',stem)
