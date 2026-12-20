import ctypes
import os
import pathlib
import platform
import subprocess

root = pathlib.Path(__file__).resolve().parent
system = platform.system()
name = {'Windows': 'engine.dll', 'Darwin': 'engine.dylib'}.get(system, 'engine.so')
output = root / name
compiler = os.environ.get('CXX', 'g++')
flags = ['-O3', '-std=c++17', '-shared']
if system == 'Windows':
    flags += ['-static', '-static-libgcc', '-static-libstdc++']
else:
    flags += ['-fPIC']
cmd = [compiler, *flags, str(root / 'engine.cpp'), '-o', str(output)]
if output.exists():
    output.unlink()
print('Building:', subprocess.list2cmdline(cmd), flush=True)
subprocess.check_call(cmd)
if not output.is_file():
    raise RuntimeError(f'Compiler did not produce {output}')
lib = ctypes.CDLL(str(output))
getattr(lib, 'evolve')
print(f'Native library loaded and evolve exported: {output}', flush=True)
