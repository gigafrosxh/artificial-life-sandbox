"""Build the portable, dependency-free release kernel with rustc."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = {"win32": "lif.dll", "darwin": "liblif.dylib"}.get(sys.platform, "liblif.so")


def main(directory=ROOT / "alife"):
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / NAME
    with tempfile.TemporaryDirectory() as work:
        candidate = Path(work) / NAME
        subprocess.run(["rustc", "--crate-type=cdylib", "--edition=2021", "-C", "opt-level=3",
                        "-C", "panic=abort", str(ROOT / "native" / "lif.rs"), "-o", str(candidate)],
                       cwd=work, check=True)
        shutil.copyfile(candidate, output)
    return output


if __name__ == "__main__":
    print(main())
