from pathlib import Path

from fastapi.responses import FileResponse


def private_file_response(path: Path, media_type: str) -> FileResponse:
    """Fichier privé : jamais mis en cache, et le navigateur ne devine pas son type."""
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )