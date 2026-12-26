"""Upload validation, masks (OpenCV GrabCut), exact paint and compositing."""
import io

import cv2
import numpy as np
from PIL import Image, ImageFilter, ImageOps

from . import config, db


class ImageError(ValueError):
    pass


def open_upload(data: bytes) -> Image.Image:
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise ImageError("Image is larger than 15 MB.")
    try:
        img = Image.open(io.BytesIO(data))
        if img.format not in ("JPEG", "PNG", "WEBP"):
            raise ImageError("Use a JPG, PNG or WebP photo (export HEIC photos as JPG).")
        if img.width * img.height > config.MAX_PIXELS:
            raise ImageError("Image has too many pixels.")
        img = ImageOps.exif_transpose(img).convert("RGB")
    except ImageError:
        raise
    except Exception as exc:
        raise ImageError("This file is not a readable image.") from exc
    if min(img.size) < 256:
        raise ImageError("Photo is too small (minimum 256 px on each side).")
    img.thumbnail((2048, 2048), Image.LANCZOS)
    return img


def save(user_id: str, img: Image.Image, kind: str) -> str:
    """Store as PNG (re-encoding drops EXIF/GPS metadata)."""
    import uuid

    image_id = uuid.uuid4().hex
    filename = f"{image_id}.png"
    img.save(config.images_dir() / filename)
    db.insert(
        "images", id=image_id, user_id=user_id, kind=kind, filename=filename,
        width=img.width, height=img.height,
    )
    return image_id


def record(image_id: str, user_id: str):
    return db.one("SELECT * FROM images WHERE id=? AND user_id=?", (image_id, user_id))


def path_of(row) -> str:
    return str(config.images_dir() / row["filename"])


def load(image_id: str, user_id: str) -> Image.Image:
    row = record(image_id, user_id)
    if not row:
        raise ImageError("Image not found.")
    with Image.open(path_of(row)) as img:
        img.load()
        return img.copy()


def fit_for_model(img: Image.Image, long_side: int) -> Image.Image:
    """Resize keeping aspect ratio, sides rounded to multiples of 8."""
    scale = long_side / max(img.size)
    w, h = (max(64, round(v * scale / 8) * 8) for v in img.size)
    return img.resize((w, h), Image.LANCZOS)


def png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def smart_mask(img: Image.Image, box) -> Image.Image:
    """Refine a rough rectangle (fractions 0..1) into an object mask with GrabCut."""
    w, h = img.size
    x0, y0, x1, y1 = box
    scale = min(1.0, 640 / max(w, h))
    small = np.array(img.resize((int(w * scale), int(h * scale))))[:, :, ::-1].copy()
    sh, sw = small.shape[:2]
    left, top = max(1, int(x0 * sw)), max(1, int(y0 * sh))
    right, bottom = min(sw - 1, int(x1 * sw)), min(sh - 1, int(y1 * sh))
    if right - left < 8 or bottom - top < 8:
        raise ImageError("Selection is too small.")
    mask = np.zeros((sh, sw), np.uint8)
    bg, fg = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.grabCut(small, mask, (left, top, right - left, bottom - top), bg, fg, 5,
                cv2.GC_INIT_WITH_RECT)
    result = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    if result.sum() / 255 < 0.05 * (right - left) * (bottom - top):
        result[:] = 0  # GrabCut found nothing useful: use the rectangle itself
        result[top:bottom, left:right] = 255
    return Image.fromarray(result).resize((w, h), Image.BILINEAR).point(lambda v: 255 if v > 127 else 0)


def load_mask(mask_id: str, user_id: str, size) -> Image.Image:
    mask = load(mask_id, user_id).convert("L").resize(size, Image.BILINEAR)
    mask = mask.point(lambda v: 255 if v > 127 else 0)
    if not mask.getbbox():
        raise ImageError("The selected area is empty.")
    return mask


def grow(mask: Image.Image, pixels: int = 9) -> Image.Image:
    return mask.filter(ImageFilter.MaxFilter(pixels | 1))


def composite(original: Image.Image, generated: Image.Image, mask: Image.Image) -> Image.Image:
    """Keep every pixel outside the selection identical to the original photo."""
    generated = generated.convert("RGB").resize(original.size, Image.LANCZOS)
    radius = max(2, max(original.size) // 400)
    soft = grow(mask.resize(original.size), radius * 4 + 1).filter(ImageFilter.GaussianBlur(radius))
    return Image.composite(generated, original, soft)


def paint(original: Image.Image, mask: Image.Image, hex_color: str) -> Image.Image:
    """Exact recolour in LAB space: new hue, original shadows and texture. No AI."""
    rgb = tuple(int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    lab = cv2.cvtColor(np.array(original), cv2.COLOR_RGB2LAB).astype(np.float32)
    target = cv2.cvtColor(np.uint8([[rgb]]), cv2.COLOR_RGB2LAB)[0, 0].astype(np.float32)
    area = np.array(mask.resize(original.size)) > 127
    mean_l = lab[:, :, 0][area].mean()
    out = lab.copy()
    out[:, :, 0] = np.clip(target[0] + (lab[:, :, 0] - mean_l), 0, 255)
    out[:, :, 1], out[:, :, 2] = target[1], target[2]
    painted = Image.fromarray(cv2.cvtColor(out.astype(np.uint8), cv2.COLOR_LAB2RGB))
    soft = mask.resize(original.size).filter(ImageFilter.GaussianBlur(1.5))
    return Image.composite(painted, original, soft)
