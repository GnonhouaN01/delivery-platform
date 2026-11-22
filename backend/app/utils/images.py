from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError


class InvalidImageError(Exception):
    """Contenu illisible, corrompu ou dans un format non autorisé."""


class ImageTooLargeError(Exception):
    """Dimensions (en pixels) au-delà de la limite autorisée."""


@dataclass(frozen=True)
class CleanImage:
    data: bytes
    content_type: str
    extension: str


_OUTPUT = {"PNG": ("image/png", "png"), "JPEG": ("image/jpeg", "jpg")}


def sanitize_image(
    data: bytes, *, allowed_formats: frozenset[str], max_pixels: int
) -> CleanImage:
    """Valide l'image d'après son contenu, puis la ré-encode sans métadonnées.

    - le format est lu dans le fichier lui-même (jamais Content-Type ni extension) ;
    - les dimensions sont contrôlées AVANT le décodage des pixels ;
    - l'image est ré-encodée : EXIF (dont GPS), XMP et profil ICC ne sont pas conservés.
    """
    try:
        with Image.open(BytesIO(data)) as source:
            image_format = source.format
            if image_format not in allowed_formats or image_format not in _OUTPUT:
                raise InvalidImageError("Unsupported image format")
            if getattr(source, "n_frames", 1) != 1:
                raise InvalidImageError("Animated images are not accepted")
            width, height = source.size
            if width < 1 or height < 1 or width * height > max_pixels:
                raise ImageTooLargeError("Image dimensions are too large")

            source.load()  # décode : lève OSError si l'image est tronquée ou corrompue
            image = ImageOps.exif_transpose(source)  # applique l'orientation EXIF

            output = BytesIO()
            if image_format == "JPEG":
                image.save(output, format="JPEG", quality=90, exif=b"", icc_profile=None)
            else:
                image.save(output, format="PNG", icc_profile=None)
    except (InvalidImageError, ImageTooLargeError):
        raise
    except Image.DecompressionBombError as error:
        raise ImageTooLargeError("Image dimensions are too large") from error
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as error:
        raise InvalidImageError("Invalid or corrupted image") from error

    content_type, extension = _OUTPUT[image_format]
    return CleanImage(output.getvalue(), content_type, extension)