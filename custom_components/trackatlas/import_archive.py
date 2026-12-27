"""Bounded in-memory extraction for activity import previews."""

import stat
from base64 import b64encode
from io import BytesIO
from pathlib import PurePosixPath
from typing import Literal, NotRequired, TypedDict
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile
from zlib import error as ZlibError

from .gpx import MAX_GPX_BYTES, GPXError, GPXLimitError

MAX_IMPORT_FILES = 500
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
_ACTIVITY_EXTENSIONS = {".gpx", ".tcx", ".fit"}


class ArchiveEntry(TypedDict):
    name: str
    data: NotRequired[str]
    error: NotRequired[str]


class ArchivePreview(TypedDict):
    format: Literal["zip"]
    file_count: int
    files: list[ArchiveEntry]


class InvalidArchive(GPXError):
    """The supplied ZIP cannot be read or contains no files."""


def preview_archive(content: bytes) -> ArchivePreview:
    """Expose each safe member separately, without creating filesystem paths."""
    if len(content) > MAX_ARCHIVE_BYTES:
        raise GPXLimitError
    try:
        with ZipFile(BytesIO(content)) as archive:
            members = [entry for entry in archive.infolist() if not entry.is_dir()]
            result: ArchivePreview = {
                "format": "zip",
                "file_count": len(members),
                "files": [],
            }
            if not members:
                raise InvalidArchive
            # Return the count even for an oversized selection, without inflating it.
            if len(members) > MAX_IMPORT_FILES:
                return result
            total_bytes = 0
            for member in members:
                source_path = PurePosixPath(member.filename)
                name = source_path.name
                row: ArchiveEntry = {"name": name[:255] or "ZIP"}
                result["files"].append(row)
                if (
                    source_path.is_absolute()
                    or ".." in source_path.parts
                    or "\\" in member.filename
                    or "\x00" in member.orig_filename
                    or not name.strip()
                    or len(name) > 255
                    or not name.isprintable()
                    or stat.S_ISLNK(member.external_attr >> 16)
                    or member.flag_bits & 1
                    or member.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
                ):
                    row["error"] = "invalidArchive"
                elif source_path.suffix.casefold() not in _ACTIVITY_EXTENSIONS:
                    row["error"] = "invalid_gpx"
                elif not 0 < member.file_size <= MAX_GPX_BYTES:
                    row["error"] = (
                        "import_too_large" if member.file_size else "invalid_gpx"
                    )
                else:
                    # Count declared sizes before decompression, including bad members.
                    total_bytes += member.file_size
                    if total_bytes > MAX_ARCHIVE_BYTES:
                        raise GPXLimitError
                    try:
                        with archive.open(member) as extracted:
                            contents = extracted.read(member.file_size + 1)
                        if len(contents) != member.file_size:
                            raise BadZipFile
                    except BadZipFile, EOFError, OSError, RuntimeError, ZlibError:
                        row["error"] = "invalidArchive"
                    else:
                        row["data"] = b64encode(contents).decode("ascii")
            return result
    except (BadZipFile, EOFError, OSError, ValueError, UnicodeError) as error:
        raise InvalidArchive from error
