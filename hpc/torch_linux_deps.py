"""The packages torch needs on Linux only, for the marked list in pyproject.toml.

torch's Linux wheel takes NVIDIA's CUDA libraries and triton from PyPI, while its
Windows wheel carries its own. uv reads one wheel's dependencies for every platform,
so it cannot see the Linux ones: pyproject.toml lists them, marked Linux x86_64.

This script asks uv what torch (the pin and index in pyproject.toml) needs on Linux
and on Windows, and prints the difference as the lines for pyproject.toml. It says
whether the list there matches; after a torch upgrade, paste the printed lines in
place of the old ones and run `uv lock`.

    uv run python hpc/torch_linux_deps.py
"""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = "sys_platform == 'linux' and platform_machine == 'x86_64'"
PLATFORMS = {"linux": "x86_64-manylinux_2_28", "windows": "x86_64-pc-windows-msvc"}


def resolve(requirement: str, index: str, platform: str) -> dict[str, str]:
    """Every package `requirement` needs on `platform`, name -> version."""
    found = subprocess.run(
        ["uv", "pip", "compile", "-", "--python-version", "3.12",
         "--python-platform", platform, "--index-url", index,
         "--extra-index-url", "https://pypi.org/simple",
         "--index-strategy", "unsafe-best-match", "--no-header", "--no-annotate",
         "--quiet"],
        input=requirement, capture_output=True, text=True, check=True,
    )  # fmt: skip
    pins = (line.split("==") for line in found.stdout.splitlines() if "==" in line)
    return {name.strip(): version.strip() for name, version in pins}


def main() -> int:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    torch = next(
        d for d in project["project"]["dependencies"] if d.startswith("torch==")
    )
    index = next(
        i["url"] for i in project["tool"]["uv"]["index"] if i["name"] == "pytorch-cu126"
    )
    # The index's last part (cu126) is the wheel's local version: torch==2.6.0+cu126
    requirement = f"{torch}+{index.rstrip('/').rsplit('/', 1)[-1]}"

    linux = resolve(requirement, index, PLATFORMS["linux"])
    windows = resolve(requirement, index, PLATFORMS["windows"])
    needed = {name: linux[name] for name in sorted(linux) if name not in windows}

    listed = {}
    for line in project["project"]["dependencies"]:
        if "sys_platform == 'linux'" in line:
            name, version = re.match(r"([^=;\s]+)==([^;\s]+)", line).groups()
            listed[name] = version

    print(f"{requirement}: on Linux only")
    for name, version in needed.items():
        print(f'    "{name}=={version}; {MARKER}",')

    if listed == needed:
        print("pyproject.toml lists exactly these.")
        return 0

    print(
        "pyproject.toml differs: paste the lines above in place of its list, then `uv lock`."
    )
    for name in sorted(needed.keys() | listed.keys()):
        if needed.get(name) != listed.get(name):
            print(
                f"  {name}: pyproject {listed.get(name, '-')}, torch needs {needed.get(name, '-')}"
            )
    return 1


if __name__ == "__main__":
    sys.exit(main())
