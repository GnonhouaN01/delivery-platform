from io import BytesIO

from PIL import Image


def make_image(image_format: str, size=(40, 20), mode="RGB", **save_kwargs) -> bytes:
    buffer = BytesIO()
    Image.new(mode, size, "white").save(buffer, format=image_format, **save_kwargs)
    return buffer.getvalue()


def make_jpeg_with_exif(make: str = "SecretCameraMaker") -> bytes:
    exif = Image.Exif()
    exif[0x010F] = make  # balise "Make" : fabricant de l'appareil
    return make_image("JPEG", exif=exif)