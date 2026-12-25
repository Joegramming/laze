"""Find the license of everything PyInstaller bundled. laze.spec calls this; a missing one stops the build."""
import json
import platform
import sys
import sysconfig
from importlib.metadata import distribution, packages_distributions
from pathlib import Path

ROOT = Path(__file__).parent.parent
PACKAGES = Path(sysconfig.get_path("purelib"))
PYTHON = Path(sys.base_prefix)
# Covered by licenses/python-<version>, Tk's license or Python's own. Anything else needs its license added.
KNOWN_DLLS = {"python3.dll", "python314.dll", "libcrypto-3.dll", "libssl-3.dll", "libffi-8.dll", "zlib1.dll",
              "tcl86t.dll", "tk86t.dll", "vcruntime140.dll", "vcruntime140_1.dll"}
LICENSE_NAMES = ("license", "licence", "copying", "notice")


def bundled_packages(sources: list[str]) -> set[str]:
    """The installed packages these files came from."""
    owners = packages_distributions()
    names = set()
    for source in map(Path, sources):
        if source.is_relative_to(PACKAGES):
            folder = source.relative_to(PACKAGES).parts[0]
            if folder.endswith(".dist-info"):  # notes about a package, not code
                continue
            top = folder.split(".")[0]
            if top not in owners:
                sys.exit(f"No package owns {source}, so its license is unknown.")
            names.update(owners[top])
        elif source.suffix.lower() == ".dll" and source.name.lower() not in KNOWN_DLLS:
            sys.exit(f"{source} is new in the build. Add its license to licenses, then its name to KNOWN_DLLS.")
    return names


def python_licenses(name: str) -> list[tuple[str, str]]:
    package = distribution(name)
    files = [file for file in package.files or []
             if ".dist-info" in file.parts[0] and file.name.lower().startswith(LICENSE_NAMES)]
    if not files:
        sys.exit(f"{name} has no license file. Add one to licenses.")
    # Keep the path: aiohttp has a second license, for a library inside it.
    return [(str(package.locate_file(file)), str(Path("licenses", name, *file.parts[1:-1]))) for file in files]


def page_licenses() -> list[tuple[str, str]]:
    """React and what it needs, plus Vite, which adds a little of its own code to the page."""
    lock = json.loads((ROOT / "web" / "package-lock.json").read_text(encoding="utf-8"))
    folders = [folder for folder, package in lock["packages"].items() if folder and not package.get("dev")]
    found = []
    for folder in [*folders, "node_modules/vite"]:
        files = [file for file in (ROOT / "web" / folder).glob("*") if file.name.lower().startswith(LICENSE_NAMES)]
        if not files:
            sys.exit(f"{folder} has no license file. Run npm --prefix web ci, or add one to licenses.")
        found += [(str(file), f"licenses/{folder.removeprefix('node_modules/')}") for file in files]
    return found


def collect(sources: list[str]) -> list[tuple[str, str]]:
    """(file, folder in the app) for each license. sources: every file PyInstaller bundled."""
    extra = ROOT / "licenses" / f"python-{platform.python_version()}"
    if not extra.is_dir():
        sys.exit(f"{extra} is missing. Libraries inside Python change with its version: see licenses/README.md.")
    found = [(str(ROOT / "LICENSE"), "licenses/laze"),
             (str(ROOT / "web/src/fonts/OFL.txt"), "licenses/familjen-grotesk"),
             (str(PYTHON / "LICENSE.txt"), "licenses/python"),
             (str(PYTHON / "tcl/tk8.6/license.terms"), "licenses/tk")]
    found += [(str(file), "licenses/python") for file in extra.iterdir()]
    # PyInstaller's own starter code is in Laze.exe, whatever else is bundled.
    for name in sorted(bundled_packages(sources) | {"pyinstaller"}):
        found += python_licenses(name)
    return found + page_licenses()
