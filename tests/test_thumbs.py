"""Small copies of pictures (thumbs.py, thumbworker.py), pinned folders, and Undo after deleting."""
import io
import os
import struct
import sys
import zlib

import pytest
from PIL import Image

import main
import thumbs
from conftest import BROWSE, PASSWORD, sign_in

T = "/api/files/thumb"


@pytest.fixture(autouse=True)
def clean(browse):
    thumbs._bad.clear()
    for f in (main.DATA_DIR / "thumbs").glob("*"):
        f.unlink()
    (main.DATA_DIR / "pins.json").unlink(missing_ok=True)


def picture(name, fmt, size=(800, 600), colour=(200, 30, 30), mode="RGB", **kw):
    p = BROWSE / "media" / name
    Image.new(mode, size, colour).save(p, fmt, **kw)
    return f"media/{name}"


def opened(r):
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "image/webp"
    return Image.open(io.BytesIO(r.content))


@pytest.mark.parametrize("name,fmt", [("a.jpg", "JPEG"), ("a.png", "PNG"), ("a.gif", "GIF"), ("a.webp", "WEBP"), ("a.bmp", "BMP")])
def test_each_kind_of_picture(client, name, fmt):
    path = picture(name, fmt)
    small = opened(client.get(T, params={"path": path}))
    assert small.size == (320, 240)
    r, g, b = small.convert("RGB").getpixel((100, 100))
    assert r > 170 and g < 60 and b < 60


def test_the_larger_size_and_headers(client):
    path = picture("big.jpg", "JPEG", (4000, 3000))
    r = client.get(T, params={"path": path, "size": "l"})
    assert opened(r).size == (1600, 1200)
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["content-security-policy"] == "sandbox"
    assert r.headers["cache-control"].startswith("private")
    assert client.get(T, params={"path": path, "size": "huge"}).status_code == 400


def test_a_small_picture_isnt_blown_up_and_see_through_stays(client):
    path = picture("dot.png", "PNG", (40, 20), (0, 0, 0, 0), "RGBA")
    im = opened(client.get(T, params={"path": path}))
    assert im.size == (40, 20) and im.convert("RGBA").getpixel((5, 5))[3] == 0


def test_turned_the_right_way_up_with_the_details_left_behind(client):
    exif = Image.Exif()
    exif[0x0112] = 6  # turned on its side
    exif[0x010F] = "SecretCamera"
    path = picture("phone.jpg", "JPEG", (800, 400), exif=exif)
    r = client.get(T, params={"path": path})
    im = opened(r)
    assert im.size == (160, 320) and not im.getexif() and b"SecretCamera" not in r.content


def bomb(w, h):
    """A tiny PNG that says it's enormous."""
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"\0" * 9999)) + chunk(b"IEND", b"")


@pytest.mark.parametrize("name,data", [
    ("empty.jpg", b""), ("text.png", b"<script>alert(1)</script>"), ("cut.jpg", None), ("bomb.png", bomb(60000, 60000)),
    ("long.png", bomb(2 ** 31 - 1, 1)), ("vector.png", b"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 9 9\n"),
])
def test_what_isnt_a_good_picture_has_no_thumbnail(client, name, data, monkeypatch):
    if data is None:
        data = b"\xff\xd8\xff\xe0" + os.urandom(500)
    (BROWSE / "media" / name).write_bytes(data)
    r = client.get(T, params={"path": f"media/{name}"})
    assert r.status_code == 415 and "image" not in r.headers["content-type"]
    # and it isn't tried again each time
    monkeypatch.setattr(thumbs, "_make", lambda *a: pytest.fail("tried again"))
    assert client.get(T, params={"path": f"media/{name}"}).status_code == 415


def test_other_kinds_and_huge_files_are_never_opened(client, monkeypatch):
    monkeypatch.setattr(thumbs, "_make", lambda *a: pytest.fail("opened"))
    (BROWSE / "media" / "x.svg").write_text("<svg/>")
    (BROWSE / "media" / "x.tiff").write_bytes(b"II*\0")
    with open(BROWSE / "media" / "x.jpg", "wb") as f:
        f.truncate(thumbs.MAX_FILE + 1)
    for n in ("x.svg", "x.tiff", "x.jpg", "notes.txt"):
        assert client.get(T, params={"path": f"media/{n}"}).status_code == 415, n


def test_kept_and_reused_until_the_picture_changes(client, monkeypatch):
    path = picture("a.jpg", "JPEG")
    first = client.get(T, params={"path": path}).content
    kept = list((main.DATA_DIR / "thumbs").iterdir())
    assert len(kept) == 1 and kept[0].stat().st_mode & 0o777 == 0o600
    made = []
    real = thumbs._make
    monkeypatch.setattr(thumbs, "_make", lambda *a: made.append(1) or real(*a))
    assert client.get(T, params={"path": path}).content == first and not made
    picture("a.jpg", "JPEG", colour=(0, 0, 250))
    assert client.get(T, params={"path": path}).content != first and made
    # gone or moved out of reach: the kept copy doesn't stand in for it
    (BROWSE / "media" / "a.jpg").unlink()
    assert client.get(T, params={"path": path}).status_code == 404


def test_the_same_checks_as_any_file(client, anon, users):
    (main.DATA_DIR / "secret.png").write_bytes(b"x")
    for p in ("../data/secret.png", "media/../../data/secret.png", "/etc/passwd.png"):
        assert client.get(T, params={"path": p}).status_code in (403, 404), p
    os.symlink(main.DATA_DIR / "secret.png", BROWSE / "media" / "link.png")
    assert client.get(T, params={"path": "media/link.png"}).status_code in (403, 404)
    path = picture("a.jpg", "JPEG")
    assert anon.get(T, params={"path": path}).status_code == 401
    users.create("vera", "viewer", "violet harbour crane forty")
    v = sign_in("vera", "violet harbour crane forty")
    assert v.get(T, params={"path": path}).status_code == 403
    assert v.get("/api/files/pins").status_code == 403


def test_old_copies_go(tmp_path):
    for i in range(3):
        (tmp_path / f"{i}.webp").write_bytes(b"x" * 10)
    os.utime(tmp_path / "0.webp", (1, 1))
    thumbs.tidy(tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["1.webp", "2.webp"]


def test_the_oldest_go_when_theres_no_room(tmp_path, monkeypatch):
    now = main.time.time()
    for i in range(4):
        (tmp_path / f"{i}.webp").write_bytes(b"x" * 10)
        os.utime(tmp_path / f"{i}.webp", (now - 100 + i, now - 100 + i))
    monkeypatch.setattr(thumbs, "KEEP_BYTES", 25)
    thumbs.tidy(tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["2.webp", "3.webp"]


def test_a_worker_that_answers_with_something_else_is_ignored(tmp_path, monkeypatch):
    fake = tmp_path / "w.py"
    monkeypatch.setattr(thumbs, "WORKER", fake)
    fd = os.open(__file__, os.O_RDONLY)
    try:
        for out in ("b'<script>'", "b'RIFF0000WEBP' + b'x' * 5_000_000"):
            fake.write_text(f"import sys; sys.stdout.buffer.write({out})")
            assert thumbs._make(fd, 320) is None
    finally:
        os.close(fd)


def test_the_worker_gives_everything_up_first(tmp_path):
    """After give_up_privileges it can't start a program, write a file or become root again."""
    import subprocess
    code = f"""
import sys, os, runpy
sys.path.insert(0, {str(thumbs.WORKER.parent)!r})
import thumbworker
root = os.geteuid() == 0
thumbworker.give_up_privileges()
assert os.geteuid() != 0
def refused(fn):
    try:
        fn()
    except (OSError, ValueError):
        return True
    return False
if root:
    assert refused(lambda: os.setuid(0)) and refused(os.fork) and not os.getgroups()
def write():
    with open({str(tmp_path / 'made')!r}, "w") as f:
        f.write("x")
assert refused(write)
print("held")
"""
    os.chmod(tmp_path, 0o777)
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.stdout == "held\n", r.stderr


# --------------------------------------------------------------------------- pinned folders
def test_pins_belong_to_the_account(client, users):
    assert client.get("/api/files/pins").json() == {"items": []}
    pins = [{"m": "", "path": "media"}, {"m": "abcdefabcdef", "path": "backups/old"}]
    assert client.put("/api/files/pins", json={"items": pins + pins[:1]}).json() == {"items": pins}
    assert client.get("/api/files/pins").json() == {"items": pins}
    users.create("ada", "admin", "violet harbour crane forty")
    ada = sign_in("ada", "violet harbour crane forty")
    assert ada.get("/api/files/pins").json() == {"items": []}
    ada.put("/api/files/pins", json={"items": pins[:1]})
    assert client.get("/api/files/pins").json() == {"items": pins}


@pytest.mark.parametrize("items", [None, "x", [1], [{"m": "", "path": ""}], [{"m": "../x", "path": "a"}], [{"path": "a"}],
                                   [{"m": "", "path": "a\0b"}], [{"m": "", "path": "x" * 5000}], [{"m": "", "path": str(i)} for i in range(31)]])
def test_pins_that_arent_right(client, items):
    assert client.put("/api/files/pins", json={"items": items}).status_code == 400


def test_a_removed_accounts_pins_go(client, users):
    uid = users.create("ada", "admin", "violet harbour crane forty")["id"]
    sign_in("ada", "violet harbour crane forty").put("/api/files/pins", json={"items": [{"m": "", "path": "media"}]})
    assert uid in thumbs._pins()
    assert client.post("/api/users/remove", json={"id": uid, "password": PASSWORD}).status_code == 200
    assert uid not in thumbs._pins()


# --------------------------------------------------------------------------- Undo
def test_undo_puts_back_just_what_was_deleted(client):
    (BROWSE / "media" / "keep.txt").write_text("keep")
    client.post("/api/files/delete", json={"paths": ["media/keep.txt"], "password": PASSWORD})
    r = client.post("/api/files/delete", json={"paths": ["media/notes.txt"], "password": PASSWORD}).json()
    assert r["deleted"] == 1 and len(r["ids"]) == 1
    assert client.post("/api/files/trash/restore", json={"ids": r["ids"]}).status_code == 200
    assert (BROWSE / "media" / "notes.txt").exists() and not (BROWSE / "media" / "keep.txt").exists()
