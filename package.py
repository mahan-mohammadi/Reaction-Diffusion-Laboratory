"""Build an OS-native portable distribution. Run on each target OS."""
import os, platform, shutil, subprocess, sys, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
system = platform.system()
arch = {'AMD64':'x86_64','aarch64':'arm64'}.get(platform.machine(),platform.machine())
name = 'Morphogenesis'
lib = {'Windows':'engine.dll','Darwin':'engine.dylib','Linux':'engine.so'}[system]
subprocess.check_call([sys.executable,'build.py'])
subprocess.check_call([sys.executable,'-m','unittest','-v','test_engine','test_research'])
cmd = [sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onedir','--windowed','--name',name,'--add-binary',f'{lib}:.','--collect-all','imageio_ffmpeg','--hidden-import','imageio.plugins.ffmpeg','lab.py']
subprocess.check_call(cmd)
out = ROOT/'packages'; out.mkdir(exist_ok=True)
stem = f'{name}-{system.lower()}-{arch}'
if system == 'Darwin':
    app = ROOT / 'dist' / f'{name}.app'
    dmg = out / f'{stem}.dmg'
    archive = out / f'{stem}.zip'
    dmg.unlink(missing_ok=True)
    archive.unlink(missing_ok=True)
    # ditto preserves the bundle's symlinks, permissions and metadata.
    subprocess.check_call(['ditto', '-c', '-k', '--sequesterRsrc',
                           '--keepParent', str(app), str(archive)])
    with tempfile.TemporaryDirectory(prefix='morphogenesis-dmg-') as tmp:
        staging = Path(tmp) / 'staging'
        staging.mkdir()
        subprocess.check_call(['ditto', str(app), str(staging / app.name)])
        (staging / 'Applications').symlink_to('/Applications')
        for attempt in range(1, 4):
            dmg.unlink(missing_ok=True)
            result = subprocess.run(['hdiutil', 'create', '-ov', '-format',
                                     'UDZO', '-volname', name, '-srcfolder',
                                     str(staging), str(dmg)])
            if result.returncode == 0 and dmg.is_file():
                verified = subprocess.run(['hdiutil', 'verify', str(dmg)])
                if verified.returncode == 0:
                    print('Verified DMG:', dmg, flush=True)
                    break
            dmg.unlink(missing_ok=True)
            print(f'DMG attempt {attempt}/3 failed', flush=True)
            if attempt < 3:
                time.sleep(5 * attempt)
        else:
            print('::warning::DMG creation failed; publishing macOS app ZIP instead', flush=True)
    print('macOS ZIP:', archive, flush=True)
elif system == 'Windows':
    shutil.make_archive(str(out/stem),'zip',ROOT/'dist',name)
else:
    shutil.make_archive(str(out/stem),'gztar',ROOT/'dist',name)
print('Package:',stem)
