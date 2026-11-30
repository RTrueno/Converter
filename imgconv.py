"""Конвертер изображений на Pillow: JPG, PNG, WEBP, BMP, TIFF, GIF, ICO."""
import os

from docconv import ConversionError
from i18n import T

FORMATS = ["jpg", "png", "webp", "bmp", "tiff", "gif", "ico"]
_READ = {"jpg": "jpg", "jpeg": "jpg", "jfif": "jpg", "png": "png", "webp": "webp",
         "bmp": "bmp", "gif": "gif", "tif": "tiff", "tiff": "tiff", "ico": "ico"}
_PIL = {"jpg": "JPEG", "png": "PNG", "webp": "WEBP", "bmp": "BMP",
        "tiff": "TIFF", "gif": "GIF", "ico": "ICO"}


def detect(path):
    return _READ.get(os.path.splitext(path)[1].lower().lstrip("."))


def dimensions(path):
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:  # noqa: BLE001
        return None


def _has_alpha(im):
    return im.mode in ("RGBA", "LA", "PA", "La", "RGBa") or "transparency" in im.info


def _flatten(im):
    """Прозрачность -> белый фон."""
    from PIL import Image
    rgba = im.convert("RGBA")
    bg = Image.new("RGB", rgba.size, (255, 255, 255))
    bg.paste(rgba, mask=rgba.getchannel("A"))
    return bg


def _prepare(im, target):
    from PIL import Image

    if target in ("jpg", "bmp", "gif"):
        im = _flatten(im) if _has_alpha(im) else im.convert("RGB")
        if target == "gif":
            im = im.convert("P", palette=Image.ADAPTIVE)
        return im
    if target == "webp":
        return im.convert("RGBA" if _has_alpha(im) else "RGB")
    if target == "ico":
        im = im.convert("RGBA")
        if max(im.size) > 256:
            im.thumbnail((256, 256), Image.LANCZOS)
        side = max(im.size)
        canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        canvas.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
        return canvas
    # png, tiff
    if _has_alpha(im):
        return im.convert("RGBA")
    if im.mode in ("1", "L", "P", "I", "I;16", "RGB"):
        return im
    return im.convert("RGB")


def convert(src, dst, target=None):
    from PIL import Image, ImageOps, UnidentifiedImageError

    sfmt = detect(src)
    tfmt = target or detect(dst)
    if sfmt is None:
        raise ConversionError(T("err_src_fmt"))
    if tfmt not in FORMATS:
        raise ConversionError(T("err_dst_fmt"))
    if os.path.normcase(os.path.realpath(src)) == os.path.normcase(os.path.realpath(dst)):
        raise ConversionError(T("err_same"))

    try:
        with Image.open(src) as im:
            im.load()
            im = ImageOps.exif_transpose(im)  # учитываем поворот из EXIF
    except UnidentifiedImageError as e:
        raise ConversionError(T("err_img_read", e=e)) from e
    except Image.DecompressionBombError as e:
        raise ConversionError(T("err_img_big")) from e
    except Exception as e:  # noqa: BLE001
        raise ConversionError(T("err_img_read", e=e)) from e

    try:
        out = _prepare(im, tfmt)
        opts = {"jpg": dict(quality=92, optimize=True),
                "png": dict(optimize=True),
                "webp": dict(quality=90, method=4),
                "ico": dict(sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)
                                   if s <= out.width] if tfmt == "ico" else None),
                }.get(tfmt, {})
        try:
            if tfmt == "tiff":
                out.save(dst, _PIL[tfmt], compression="tiff_lzw")
            else:
                out.save(dst, _PIL[tfmt], **opts)
        except OSError as e:
            if tfmt != "tiff" or isinstance(e, PermissionError):
                raise
            out.save(dst, _PIL[tfmt])  # сборка Pillow без LZW
    except ConversionError:
        raise
    except PermissionError as e:
        raise ConversionError(T("err_perm")) from e
    except Exception as e:  # noqa: BLE001
        raise ConversionError(T("err_write", e=e)) from e
