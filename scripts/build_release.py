"""Build the installer, dist/laze-<version>-setup.exe, and the zip, dist/laze-<version>.zip.

Both have the phone page already built, so users don't need Node.js.
Needs requirements-build.txt and Inno Setup 7.
Run from anywhere: .venv\\Scripts\\python scripts\\build_release.py
"""
import hashlib
import os
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from agent import __version__  # noqa: E402


def run(command: str) -> str:
    return subprocess.run(command, cwd=ROOT, check=True, stdout=subprocess.PIPE, text=True, shell=True).stdout


def inno_setup() -> Path:
    for folder in (os.environ["LOCALAPPDATA"] + "\\Programs", os.environ["ProgramFiles"]):
        compiler = Path(folder, "Inno Setup 7", "ISCC.exe")
        if compiler.exists():
            return compiler
    sys.exit("Install Inno Setup 7 first: winget install JRSoftware.InnoSetup.7")


def main() -> None:
    compiler = inno_setup()
    if run("git status --porcelain"):
        sys.exit("Commit your changes first: the release must match a commit.")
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
    run(f'"{sys.executable}" -m PyInstaller --noconfirm --log-level WARN laze.spec')
    for tries_left in (4, 3, 2, 1, 0):
        try:
            run(f'"{compiler}" /Qp /DVersion={__version__} installer.iss')
            break
        except subprocess.CalledProcessError:  # often antivirus still reading the new file
            if not tries_left:
                raise
    for file in (target.with_name(f"{folder}-setup.exe"), target):
        print(file, "SHA-256", hashlib.sha256(file.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
