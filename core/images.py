"""Load scene images (sorted by name) and cover-resize to target frame size."""
import os
import cv2

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def load_images(images_dir: str) -> list[str]:
    files = [f for f in os.listdir(images_dir) if os.path.splitext(f)[1].lower() in IMAGE_EXTS]
    files.sort()
    if not files:
        raise ValueError(f"No images found in {images_dir}")
    return [os.path.join(images_dir, f) for f in files]


def cover_resize(img, W, H):
    h, w = img.shape[:2]
    s = max(W / w, H / h)
    img = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    y, x = (img.shape[0] - H) // 2, (img.shape[1] - W) // 2
    return img[y:y + H, x:x + W]


def load_and_resize(path, W, H):
    img = cv2.imread(path)
    if img is None:
        raise ValueError(f"Failed to read image: {path}")
    return cover_resize(img, W, H)
