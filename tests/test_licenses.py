import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import licenses  # noqa: E402


def test_finds_a_packages_own_license_and_the_ones_inside_it():
    names = licenses.bundled_packages([str(licenses.PACKAGES / "aiohttp" / "web.py")])
    assert names == {"aiohttp"}
    assert len(licenses.python_licenses("aiohttp")) == 2  # its own, and llhttp's


@pytest.mark.parametrize("source", ["C:/somewhere/new.dll", licenses.PACKAGES / "unknown" / "file.py"])
def test_anything_unknown_stops_the_build(source):
    with pytest.raises(SystemExit):
        licenses.bundled_packages([str(source)])


def test_a_package_without_a_license_stops_the_build(monkeypatch):
    class Bare:
        files = []

    monkeypatch.setattr(licenses, "distribution", lambda _: Bare)
    with pytest.raises(SystemExit):
        licenses.python_licenses("bare")
