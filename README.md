# Morphogenesis — Gray–Scott laboratory

Native C++17 finite-difference solver with a Python/Tk desktop interface. Python handles the UI, initial conditions, rendering and export; the time integration runs entirely in C++.

## Gallery

Actual desktop screenshot (Linux, four experiments paused in comparison mode):

![Morphogenesis desktop](docs/media/desktop.png)

### Pattern formation over time

The GIF below is generated from the native solver, using four independent configurations with the same seed and initial condition. Each frame advances 320 numerical iterations; playback is accelerated, not wall-clock recording.

![Reaction diffusion evolution](docs/media/evolution.gif)

### Final comparison

![Four final concentration fields](docs/media/comparison.png)

| Coral | Mitosis |
| --- | --- |
| ![Coral](docs/media/coral.png) | ![Mitosis](docs/media/mitosis.png) |
| Maze | Spots |
| ![Maze](docs/media/maze.png) | ![Spots](docs/media/spots.png) |

Regenerate the solver-generated images and animation with `python build.py` followed by `python generate_media.py`.

## Download and packages

GitHub Actions builds portable desktop packages for the following targets:

| Platform | Architecture | Package |
| --- | --- | --- |
| Windows | x86-64 | ZIP (extract and run Morphogenesis.exe) |
| Linux | x86-64 | tar.gz (extract and run Morphogenesis) |
| macOS | Intel x86-64 | DMG containing Morphogenesis.app |
| macOS | Apple Silicon arm64 | DMG containing Morphogenesis.app |

The packages bundle Python, Tk, the native solver, and FFmpeg via PyInstaller. No separate Python or compiler installation is needed on supported machines. Linux packages are built on Ubuntu 22.04 and require a compatible glibc and desktop environment. macOS packages are not Developer ID signed/notarized; Windows packages are not code signed. OS security prompts may occur. These are portable packages, not system installers.

For branch builds, open the repository's **Actions** tab, select the build run, and download the matching artifact. For releases, push a version tag:

```bash
git tag v0.1.0
git push origin v0.1.0
```

The workflow publishes the packages to GitHub Releases after all matrix jobs succeed. It also runs on pull requests and can be dispatched manually. To build a package locally on your current OS:

```bash
python -m pip install -r requirements-build.txt
python package.py
```

Output is written to `packages/`. Run this on each target OS; PyInstaller is not a cross-compiler.

## Start
Install Python 3.10+ and a C++17 compiler (g++ on Linux; Xcode command line tools on macOS, with CXX=clang++ if needed; MinGW-w64 g++ on Windows). On Linux install your distribution's python3-tk package if Tk is absent. On Windows make sure g++ is on PATH. From this directory:

```
python -m pip install -r requirements.txt
python build.py
python lab.py
```

Use `python3` if your system calls Python that. The compiler builds a local shared library, not a standalone executable. Run `python -m unittest -v test_engine` after building to verify the solver. FFmpeg is provided by imageio-ffmpeg on supported platforms.

## Controls
- Start/pause all simulations, or advance each by its configured steps per update.
- Edit fields, then press Apply parameters live. Changing grid size, seed or initial condition resets the selected experiment; other changes preserve its state. Presets update feed and kill values.
- Clone duplicates the current fields and simulation state. Select a clone, change parameters and compare. Reset all gives a fresh comparison from the configured seeds. Maximum four concurrent experiments; each uses a native solver worker. For a fair comparison use the same dt, steps, initial condition, seed and grid size.
- Paint a perturbation by clicking/dragging inside a view. Select via dropdown without painting.
- Save/load JSON parameter sets for all experiments. Loading starts fresh; it does not restore concentration fields or elapsed time.
- Export PNG or record the comparison as MP4. Recording targets 20 fps; slow computers can produce time-compressed playback. Clone/remove/load stops recording. Changing grid size while recording rescales output to the original recording dimensions.
- Grid sizes 64–1024. The CPU and display speed determine actual real-time performance.

## Model
Explicit Euler, five-point Laplacian, unit spatial spacing:

    dU/dt = Du lap(U) - U V² + F(1-U)
    dV/dt = Dv lap(V) + U V² - (F+K)V

Periodic wraps edges. No flux repeats edge samples. Fixed reservoir holds U=1, V=0 at boundary cells after each step. The UI checks dt <= 1 and max(Du,Dv)*dt <= 0.25, a diffusion stability restriction, not a guarantee of nonlinear stability. Reduce dt if concentrations become unstable. The color map displays V, scaled from 0 to 0.4. No clamping is applied to the solver itself.

## Verification
Engine compiled and passed equilibrium, boundary, deterministic parallel and initial-condition tests in Linux. The desktop UI was launched and captured in a virtual Linux display. The packaging workflow and frozen executables have not been run on GitHub Actions or verified on Windows/macOS.
