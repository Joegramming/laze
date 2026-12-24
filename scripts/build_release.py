"""Build dist/laze-<version>.zip, with the phone page already built, so users don't need Node.js.

Run from anywhere: .venv\\Scripts\\python scripts\\build_release.py
"""
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from agent import __version__  # noqa: E402


def run(command: str) -> str:
    return subprocess.run(command, cwd=ROOT, check=True, stdout=subprocess.PIPE, text=True, shell=True).stdout


def main() -> None:
    if run("git status --porcelain"):
        sys.exit("Commit your changes first: the zip must match a commit.")
    run("npm --prefix web ci")
    run("npm --prefix web run build")
    folder = f"laze-{__version__}"
    target = ROOT / "dist" / f"{folder}.zip"
    target.parent.mkdir(exist_ok=True)
    # autocrlf off, so the files match GitHub's own zip on any computer.
    run(f'git -c core.autocrlf=false archive --format=zip --prefix={folder}/ -o "{target}" HEAD')
    page = ROOT / "web" / "dist"
    with zipfile.ZipFile(target, "a", zipfile.ZIP_DEFLATED) as release:
        for file in sorted(page.rglob("*")):
            if file.is_file():
                release.write(file, f"{folder}/{file.relative_to(ROOT).as_posix()}")
        # laze.cmd skips Node.js while this matches agent/__init__.py, so a page never runs with another version.
        release.writestr(f"{folder}/web/dist/prebuilt", release.read(f"{folder}/agent/__init__.py"))
    print(target)


if __name__ == "__main__":
    main()
