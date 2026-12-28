"""
Makes one small copy of one picture, for the Files page (thumbs.py starts it; it's never imported).

    python -I thumbworker.py <longest side in pixels>   < picture   > small WebP

Picture files are a classic way to attack a program: a broken one can make the code that reads it misbehave. So that
code never runs inside LabKeel. It runs here, in a process of its own that lasts for one picture and first gives up
everything it doesn't need: it stops being root, can't use the network, can't start anything or write files, and may only
use so much memory and time. All it's handed is the open picture. If one goes wrong, that picture has no thumbnail.
"""
import ctypes
import io
import os
import resource
import sys

# Everything needed is loaded before the privileges go: afterwards LabKeel's own files may not be readable.
# (Mpo: photos with a second picture inside, which some cameras make. Tiff: only to read which way up a photo is.)
from PIL import (BmpImagePlugin, GifImagePlugin, Image, ImageOps, JpegImagePlugin, MpoImagePlugin,  # noqa: F401
                 PngImagePlugin, TiffImagePlugin, WebPImagePlugin)  # noqa: F401

FORMATS = ("JPEG", "PNG", "GIF", "WEBP", "BMP")  # the only kinds ever opened
MAX_PIXELS = 120_000_000    # a 108-megapixel phone photo still works
MEMORY = 768 * 1024 * 1024
SECONDS = 15
NOBODY = 65534


def give_up_privileges():
    if os.geteuid() == 0:
        try:
            os.unshare(os.CLONE_NEWNET)  # an empty network of its own (needs root; refused in some containers)
        except OSError:
            pass
        os.setgroups([])
        os.setresgid(NOBODY, NOBODY, NOBODY)
        os.setresuid(NOBODY, NOBODY, NOBODY)  # from here on, not root, and no way back
    ctypes.CDLL(None).prctl(38, 1, 0, 0, 0)  # PR_SET_NO_NEW_PRIVS
    for what, limit in ((resource.RLIMIT_AS, MEMORY), (resource.RLIMIT_CPU, SECONDS), (resource.RLIMIT_FSIZE, 0),
                        (resource.RLIMIT_NPROC, 0), (resource.RLIMIT_CORE, 0)):
        resource.setrlimit(what, (limit, limit))


def small_copy(source, side):
    im = Image.open(source, formats=FORMATS)
    if im.width * im.height > MAX_PIXELS:
        raise ValueError("too many pixels")
    im.draft("RGB", (side, side))  # a JPEG can be read at a fraction of its size: far quicker
    if im.mode != "RGB":
        im = im.convert("RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB")
    im.thumbnail((side, side), Image.Resampling.LANCZOS)
    im = ImageOps.exif_transpose(im)
    clean = Image.new(im.mode, im.size)
    clean.paste(im)  # the pixels alone: no camera, place or other details come along
    out = io.BytesIO()
    clean.save(out, "WEBP", quality=80, method=2)
    return out.getvalue()


if __name__ == "__main__":
    side = int(sys.argv[1])
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    give_up_privileges()
    try:
        data = small_copy(sys.stdin.buffer, side)
    except Exception:  # not a picture after all, damaged, or too big
        sys.exit(3)
    sys.stdout.buffer.write(data)
