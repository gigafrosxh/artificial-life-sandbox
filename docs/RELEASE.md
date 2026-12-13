Version 0.2 adds a guided odor-conditioning lab with separate baseline, training and unrewarded tests, trial CSV export, and individual memory. It includes a native Rust kernel with AVX2 support, a redesigned German dashboard and a fix for loading FlyWire Parquet on Windows. Version 0.2.1 also compresses WebGL modules for faster, more reliable dashboard startup.

- **Windows x64** · Extract the ZIP and open **ArtificialLifeSandbox.exe**.
- **macOS Apple Silicon / Intel** · Extract the matching tar.gz and run **ArtificialLifeSandbox** from Terminal (the executable is unsigned and unnotarized).

Keep the executable and its accompanying files together. Open the dashboard and select **Install FlyWire data** on first launch. That downloads approximately 130 MiB from the pinned upstream repositories. Data terms and modeling limitations are described in the included **SCIENCE.md**. The installation can run offline after setup.
