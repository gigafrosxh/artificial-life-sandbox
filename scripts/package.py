"""Freeze and smoke-test the native one-folder distribution before archiving."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from alife import __version__
from build_native import main as build_native


def main(platform):
    tag = "v" + __version__
    if os.getenv("VERSION_TAG", tag) != tag:
        raise SystemExit("Package version and Git tag differ.")
    name = "ArtificialLifeSandbox"
    os.chdir(ROOT)
    kernel = build_native(ROOT / "build" / "kernel")
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir",
        "--name", name,
        "--add-data", "alife/web:alife/web",
        "--add-binary", f"{kernel}:alife",
        "--collect-all", "mujoco", "--collect-all", "pyarrow",
        "--exclude-module", "glfw", "--exclude-module", "OpenGL",
        "--exclude-module", "scipy", "--exclude-module", "pandas",
        "--recursive-copy-metadata", "mujoco", "--recursive-copy-metadata", "pyarrow",
        "--copy-metadata", "numpy", "launcher.py",
    ], check=True)
    dist = ROOT / "dist" / name
    executable = dist / (name + ".exe" if os.name == "nt" else name)
    subprocess.run([executable, "--self-test"], check=True, cwd=dist)
    if source := os.getenv("ALIFE_TEST_DATA"):
        subprocess.run([executable, "--check-data", "--data-dir", str(Path(source).resolve())], check=True, cwd=dist)
    shutil.copy(ROOT / "README.md", dist)
    shutil.copy(ROOT / "LICENSE", dist)
    shutil.copy(ROOT / "docs" / "SCIENCE.md", dist)
    shutil.copy(ROOT / "docs" / "SHIU-MIT.txt", dist)
    release = ROOT / "release"
    release.mkdir(exist_ok=True)
    target = str(release / f"{name}-{tag}-{platform}")
    shutil.make_archive(target, "zip" if os.name == "nt" else "gztar", root_dir=dist.parent, base_dir=name)


if __name__ == "__main__":
    main(sys.argv[1])
