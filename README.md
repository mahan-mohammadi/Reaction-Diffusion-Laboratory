# Morphogenesis — Reaction–Diffusion Laboratory v0.2.0

Native C++17 finite-difference solver with a Python/Tk desktop interface. Python handles the UI, initial conditions, rendering and export; time integration runs in native C++ or OpenCL compute kernels.

## Gallery

Actual v0.2.0 desktop screenshot (Linux, four experiments paused in comparison mode):

![Morphogenesis desktop](docs/media/desktop-v02.png)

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
| macOS | Intel x86-64 | DMG when available + ZIP containing Morphogenesis.app |
| macOS | Apple Silicon arm64 | DMG when available + ZIP containing Morphogenesis.app |

The packages bundle Python, Tk, the native solver, and FFmpeg via PyInstaller. No separate Python or compiler installation is needed on supported machines. Linux packages are built on Ubuntu 22.04 and require a compatible glibc and desktop environment. macOS packages are not Developer ID signed/notarized; Windows packages are not code signed. OS security prompts may occur. These are portable packages, not system installers.

For branch builds, open the repository's **Actions** tab, select the build run, and download the matching artifact. For releases, push a version tag:

```bash
git tag v0.2.0
git push origin v0.2.0
```

The workflow publishes the packages to GitHub Releases after all matrix jobs succeed. It also runs on pull requests and can be dispatched manually. To build a package locally on your current OS:

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-build.txt
python package.py
```

Output is written to `packages/`. Run this on each target OS; PyInstaller is not a cross-compiler.

## Start
Install Python 3.10+ and a C++17 compiler (g++ on Linux; Xcode command line tools on macOS, with CXX=clang++ if needed; MinGW-w64 g++ on Windows). On Linux install your distribution's python3-tk package if Tk is absent. On Windows make sure g++ is on PATH. From this directory:

```
python -m venv .venv
# Activate the virtual environment as shown above.
python -m pip install -r requirements.txt
python build.py
python lab.py
```

Use `python3` if your system calls Python that. The compiler builds a local shared library, not a standalone executable. Run `python -m unittest -v test_engine test_research` after building to verify the solver. FFmpeg is provided by imageio-ffmpeg on supported platforms.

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

## Research tools (v0.2)

### Compute backend

Choose **CPU**, **Auto** or **OpenCL** in the top toolbar. CPU is the default and works without GPU drivers. Auto attempts a GPU and visibly falls back to CPU if unavailable or a compute batch fails. OpenCL is strict: errors are reported rather than silently falling back. Both the 2D and 3D solvers, sweeps and offline renderer use the selected backend. Each background tool opens its own backend when started. A GPU context serializes its batches to protect shared command queue state; the original CPU experiments still run in parallel. GPU buffers are transferred once per batch, not once per iteration; small grids may be faster on CPU. No CUDA or OpenGL compute backend is included.

OpenCL uses the system's OpenCL loader and an installed GPU vendor runtime; no GPU SDK or Python GPU package is required. Linux users may need their distribution's OpenCL ICD loader and the appropriate Intel/AMD/NVIDIA runtime. Windows users need a compatible GPU driver with OpenCL support. macOS OpenCL is deprecated and availability depends on the system. The application remains usable on machines without OpenCL. GPU drivers are not bundled in releases. No GPU speedup is guaranteed.

### Feed/kill sweeps and interactive phase diagrams

![Actual interactive phase diagram](docs/media/phase-diagram.png)

Open **Sweep / phase diagram**. Set minimum/maximum F and K, samples on each axis (2–30), grid size (64–512), and iterations (1–100,000 per cell). Each cell starts independently with the selected experiment's other parameters and the same random seed. The scan runs in a background worker; you can cancel it. Switch between pattern thumbnails, mean V, standard deviation of V and the fraction of cells with V > 0.1. Click a completed cell to apply only its F/K to the active live experiment, preserving its current field; reset the experiment if you want to reproduce the sweep from its initial condition. Export CSV numerical measurements, a PNG diagram and JSON run metadata. K increases upward and F increases to the right. These finite-time empirical maps are not analytical bifurcation diagrams; the result depends on seed, time, domain size and numerical parameters. Metrics are not automatic pattern classifications. Sweeps are sequential, with native computation per cell.

![Solver-generated phase atlas](docs/media/phase-grid.png)

### Three-dimensional reaction–diffusion

![Actual 3D volume explorer](docs/media/volume-explorer.png)

![Orbit animation of actual computed 3D field](docs/media/volume-orbit.gif)

Open **3D volume**. The selected experiment's diffusion, feed, kill, seed, boundary, palette and initial condition are copied at start. The simulation evolves a true cubic U/V voxel field (16³–160³), using a six-neighbor Laplacian and explicit Euler, not a stack of independent 2D simulations. The 3D diffusion limit is max(Du,Dv) × dt ≤ 1/6. Initial conditions are generalized to cubes, spheres, shells, slabs, noise or blank. Pause/resume or stop; inspect X/Y/Z slices, maximum-intensity projections or an orbitable shaded threshold surface with adjustable yaw, pitch and threshold. The orbit view is a nearest-voxel first-hit preview, not a smooth mesh or a full volume ray tracer. Export the displayed view as PNG, or save the U/V voxel arrays, parameters and iteration count as compressed NPZ. Large grids or frequent orbit updates can be slow. The volume tool has its own state; 2D comparison mode is unchanged.

### High-resolution offline MP4

Open **Offline video**. Choose an independent simulation grid up to 4096², even output dimensions up to 7680×4320, frame count, FPS and iterations per frame. The first frame starts from the active experiment's saved parameters and seed, not its current concentration field. Each subsequent frame advances exactly the requested number of iterations, independent of UI refresh and encoding speed. The square simulation is bicubically resampled and letterboxed to the requested output aspect ratio; larger output resolution alone does not increase simulation detail. The renderer writes H.264 MP4 through bundled FFmpeg, with cancellation and a temporary output file that is removed on failure or cancellation. Existing output is replaced only upon successful completion. 4K/8K encoding depends on available RAM, disk space and the encoder. Offline export is currently 2D and single-experiment; live comparison recording remains available.

### Regenerate research media

Run `python generate_research_media.py` after compiling. On headless Linux use `xvfb-run -a -s '-screen 0 1600x1000x24' python generate_research_media.py`. The screenshots come from the running Tk application; the GIF orbits a native-solver volume, rather than showing wall-clock evolution. Existing 2D animation and gallery can be regenerated with `python generate_media.py`.

## Verification

Run `python build.py` and `python -m unittest -v test_engine test_research`. This revision passed 14 tests on Linux and skipped the GPU parity test because no OpenCL platform was present. The kernel passed OpenCL C 1.2 syntax checking with Clang. Actual GPU execution, cross-platform builds, frozen applications and full 8K rendering have not been verified. A small MP4 was encoded and decoded to check dimensions, frame count and FPS. The actual GUI sweep and 3D tools were exercised in a virtual Linux display for the screenshots. The existing Windows static-runtime DLL fix and macOS DMG retry/ZIP fallback are retained. GitHub Actions runs the expanded tests before packaging all four desktop targets.
