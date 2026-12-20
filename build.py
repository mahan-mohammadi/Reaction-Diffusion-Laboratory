import pathlib,platform,subprocess,os
root=pathlib.Path(__file__).resolve().parent
system=platform.system(); name={'Windows':'engine.dll','Darwin':'engine.dylib'}.get(system,'engine.so')
cmd=[os.environ.get('CXX','g++'),'-O3','-std=c++17','-shared',str(root/'engine.cpp'),'-o',str(root/name)]
if system!='Windows': cmd.insert(1,'-fPIC')
else: cmd[1:1]=['-static-libgcc','-static-libstdc++']
subprocess.check_call(cmd)
