import io
import zipfile

from django.core.files.uploadedfile import SimpleUploadedFile


def make_docx(*paragraphs: str) -> bytes:
    """A minimal valid DOCX (a zip with `word/document.xml`)."""
    body = "".join(f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text in paragraphs)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", xml)
    return buffer.getvalue()


def upload(name: str, content: bytes, content_type: str = "application/octet-stream") -> dict:
    return {"file": SimpleUploadedFile(name, content, content_type=content_type)}
