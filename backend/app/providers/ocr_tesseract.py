"""Tesseract OCR provider (requires the Tesseract binary + `pytesseract`). Degrades gracefully if missing."""
from __future__ import annotations

import io
import shutil


def preprocess_image(image_bytes: bytes, *, for_vision: bool = False, max_dim: int = 1600) -> tuple[bytes, str]:
    """Clean up noisy phone photos (EXIF rotation, low-light/glare contrast, soft focus).

    Returns (processed_bytes, mime_type). Degrades gracefully to original bytes if Pillow is unavailable
    or decoding fails.
    """
    try:
        from PIL import Image, ImageFilter, ImageOps

        with Image.open(io.BytesIO(image_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            if max(img.size) > max_dim:
                ratio = max_dim / max(img.size)
                img = img.resize((int(img.width * ratio), int(img.height * ratio)), Image.Resampling.LANCZOS)
            elif not for_vision and max(img.size) < max_dim:
                # Upscale small screenshots; Tesseract accuracy drops sharply below ~200 DPI equivalents.
                ratio = max_dim / max(img.size)
                img = img.resize((int(img.width * ratio), int(img.height * ratio)), Image.Resampling.LANCZOS)

            if for_vision:
                rgb = img.convert("RGB")
                rgb = ImageOps.autocontrast(rgb, cutoff=1)
                rgb = rgb.filter(ImageFilter.UnsharpMask(radius=1.0, percent=110, threshold=3))
                buf = io.BytesIO()
                rgb.save(buf, format="JPEG", quality=88, optimize=True)
                return buf.getvalue(), "image/jpeg"

            gray = img.convert("L")
            gray = ImageOps.autocontrast(gray, cutoff=1)
            gray = gray.filter(ImageFilter.UnsharpMask(radius=1.2, percent=130, threshold=3))
            buf = io.BytesIO()
            gray.save(buf, format="PNG")
            return buf.getvalue(), "image/png"
    except Exception:  # noqa: BLE001
        return image_bytes, "image/jpeg"


class TesseractOCR:
    name = "tesseract"

    def available(self) -> bool:
        if shutil.which("tesseract") is None:
            return False
        try:
            import pytesseract  # noqa: F401
        except ImportError:
            return False
        return True

    def image_to_text(self, image_bytes: bytes) -> str:
        if not self.available():
            return ""
        import pytesseract
        from PIL import Image

        processed, _ = preprocess_image(image_bytes, for_vision=False)
        with Image.open(io.BytesIO(processed)) as img:
            return pytesseract.image_to_string(img, lang="eng", config="--psm 6").strip()


class NoOCR:
    name = "none"

    def available(self) -> bool:
        return False

    def image_to_text(self, image_bytes: bytes) -> str:
        return ""
