"""The development copy (dev.sh, docker-compose.dev.yml) stays clear of a real LabKeel on the same machine."""
import re
from pathlib import Path

import composefile

ROOT = Path(__file__).resolve().parent.parent
DEV = (ROOT / "docker-compose.dev.yml").read_text()
REAL = (ROOT / "docker-compose.example.yml").read_text()


def test_its_name_port_and_folders_are_its_own():
    assert re.search(r"^name: labkeel-dev\b", DEV, re.M)                        # else Compose would replace the real one
    assert "container_name: labkeel-dev" in DEV and "container_name: labkeel\n" in REAL
    assert "LABKEEL_PORT=8788" in DEV and "LABKEEL_APPS_DIR=/srv/labkeel-dev/apps" in DEV
    assert "cp docker-compose.dev.yml dev/docker-compose.yml" in (ROOT / "dev.sh").read_text()   # so ./data is dev/data


def test_everything_that_changes_the_machine_starts_off():
    for name, _, _ in composefile.LISTED:
        assert f"- {name}=0" in DEV, name


def test_what_it_saves_is_kept_off_github():
    for name in (".gitignore", ".dockerignore"):
        p = ROOT / name
        if p.exists():                                                         # hidden files can go missing in an upload
            assert re.search(r"^dev/?$", p.read_text(), re.M), name
