from io import BytesIO

import pytest
from PIL import Image

from app.utils.images import ImageTooLargeError, InvalidImageError, sanitize_image
from tests.helpers import make_image, make_jpeg_with_exif

PNG_ONLY = frozenset({"PNG"})
PNG_OR_JPEG = frozenset({"PNG", "JPEG"})
LIMIT = 1_000_000


def test_png_is_accepted():
    clean = sanitize_image(make_image("PNG"), allowed_formats=PNG_ONLY, max_pixels=LIMIT)
    assert (clean.content_type, clean.extension) == ("image/png", "png")
    assert Image.open(BytesIO(clean.data)).format == "PNG"


def test_jpeg_is_accepted_when_allowed():
    clean = sanitize_image(make_image("JPEG"), allowed_formats=PNG_OR_JPEG, max_pixels=LIMIT)
    assert (clean.content_type, clean.extension) == ("image/jpeg", "jpg")


def test_format_outside_the_allowlist_is_rejected():
    with pytest.raises(InvalidImageError):
        sanitize_image(make_image("JPEG"), allowed_formats=PNG_ONLY, max_pixels=LIMIT)
    with pytest.raises(InvalidImageError):
        sanitize_image(make_image("GIF"), allowed_formats=PNG_OR_JPEG, max_pixels=LIMIT)


@pytest.mark.parametrize(
    "garbage",
    [b"", b"not an image at all", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"],
)
def test_content_that_is_not_an_image_is_rejected(garbage):
    with pytest.raises(InvalidImageError):
        sanitize_image(garbage, allowed_formats=PNG_OR_JPEG, max_pixels=LIMIT)


def test_truncated_image_is_rejected():
    data = make_image("PNG", size=(200, 200))
    with pytest.raises(InvalidImageError):
        sanitize_image(data[: len(data) // 2], allowed_formats=PNG_ONLY, max_pixels=LIMIT)


def test_too_many_pixels_is_rejected_before_decoding():
    with pytest.raises(ImageTooLargeError):
        sanitize_image(make_image("PNG", size=(100, 100)), allowed_formats=PNG_ONLY, max_pixels=5000)


def test_exif_metadata_is_removed():
    source = make_jpeg_with_exif()
    # Contrôle du test : la source contient bien la métadonnée.
    assert Image.open(BytesIO(source)).getexif().get(0x010F) == "SecretCameraMaker"

    clean = sanitize_image(source, allowed_formats=PNG_OR_JPEG, max_pixels=LIMIT)
    assert Image.open(BytesIO(clean.data)).getexif().get(0x010F) is None