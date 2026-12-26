"""Encrypted, bounded-memory staging of an untrusted vault backup."""

from __future__ import annotations

import ctypes
import os
import secrets
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from ctypes import c_char_p, c_double, c_int, c_int64, c_void_p
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Protocol

from sqlcipher3 import _sqlite3
from sqlcipher3 import dbapi2 as sqlcipher

from .backup_input import BackupBackendUnavailable, InvalidBackup

CHUNK_SIZE = 1024 * 1024
_OK = 0
_ERROR = 1
_READONLY = 8
_IOERR_READ = 266
_IOERR_SHORT_READ = 522
_CANTOPEN = 14
_NOTFOUND = 12
_DONE = 101
_MAIN_DB = 0x100
_OPEN_READONLY = 1
_OPEN_READWRITE = 2
_CALLBACK = ctypes.CFUNCTYPE(
    c_int, c_void_p, c_int, ctypes.POINTER(c_char_p), ctypes.POINTER(c_char_p)
)
# A failed SQLite close must not leave native pointers referencing freed callbacks.
_unclosed_vfs: list[_StagedVfs] = []


class _Vfs(ctypes.Structure):
    _fields_ = [
        ("version", c_int),
        ("file_size", c_int),
        ("max_pathname", c_int),
        ("next", c_void_p),
        ("name", c_char_p),
        ("app_data", c_void_p),
        ("open", c_void_p),
        ("delete", c_void_p),
        ("access", c_void_p),
        ("full_pathname", c_void_p),
        ("dl_open", c_void_p),
        ("dl_error", c_void_p),
        ("dl_sym", c_void_p),
        ("dl_close", c_void_p),
        ("randomness", c_void_p),
        ("sleep", c_void_p),
        ("current_time", c_void_p),
        ("last_error", c_void_p),
        ("current_time_int64", c_void_p),
        ("set_system_call", c_void_p),
        ("get_system_call", c_void_p),
        ("next_system_call", c_void_p),
    ]


class _IoMethods(ctypes.Structure):
    _fields_ = [
        ("version", c_int),
        ("close", c_void_p),
        ("read", c_void_p),
        ("write", c_void_p),
        ("truncate", c_void_p),
        ("sync", c_void_p),
        ("file_size", c_void_p),
        ("lock", c_void_p),
        ("unlock", c_void_p),
        ("check_reserved_lock", c_void_p),
        ("file_control", c_void_p),
        ("sector_size", c_void_p),
        ("device_characteristics", c_void_p),
        ("shm_map", c_void_p),
        ("shm_lock", c_void_p),
        ("shm_barrier", c_void_p),
        ("shm_unmap", c_void_p),
        ("fetch", c_void_p),
        ("unfetch", c_void_p),
    ]


class EncryptedBackupStage:
    """Keep arbitrary upload bytes in a private, independently encrypted database."""

    def __init__(self, parent: Path) -> None:
        self._temporary = TemporaryDirectory(prefix=".trackatlas-upload-", dir=parent)
        self._database = None
        self._buffer = bytearray()
        self.size = 0
        self._chunks = 0
        self._finished = False
        self._cached_index = -1
        self._cached_chunk = b""
        try:
            path = Path(self._temporary.name) / "staging.db"
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
            database = sqlcipher.connect(path, check_same_thread=False)
            self._database = database
            database.set_key(secrets.token_hex(32))
            if (
                database.execute("PRAGMA cipher_status").fetchone() != ("1",)
                or database.execute("PRAGMA cipher_use_hmac").fetchone() != ("1",)
                or database.execute("PRAGMA cipher_plaintext_header_size").fetchone()
                != ("0",)
            ):
                raise BackupBackendUnavailable
            database.execute("PRAGMA temp_store = MEMORY")
            if database.execute("PRAGMA temp_store").fetchone() != (2,):
                raise BackupBackendUnavailable
            database.execute("PRAGMA journal_mode = DELETE")
            database.execute("CREATE TABLE chunks (id INTEGER PRIMARY KEY, data BLOB)")
            database.commit()
        except sqlcipher.DatabaseError as error:
            self.close()
            raise OSError("Encrypted backup staging could not be created") from error
        except BaseException:
            self.close()
            raise

    def write(self, data: bytes) -> None:
        """Append bytes; plaintext upload contents remain inside SQLCipher."""
        if self._finished:
            raise ValueError("Staging is already finalized")
        self._buffer.extend(data)
        self.size += len(data)
        while len(self._buffer) >= CHUNK_SIZE:
            self._save_chunk(bytes(self._buffer[:CHUNK_SIZE]))
            del self._buffer[:CHUNK_SIZE]

    def _save_chunk(self, data: bytes) -> None:
        assert self._database is not None
        try:
            self._database.execute(
                "INSERT INTO chunks VALUES (?, ?)", (self._chunks, data)
            )
            self._chunks += 1
            if self._chunks % 16 == 0:
                self._database.commit()
        except sqlcipher.DatabaseError as error:
            raise OSError("Encrypted backup staging write failed") from error

    def finish(self) -> None:
        """Commit the last chunk before opening the upload read-only."""
        if self._buffer:
            self._save_chunk(bytes(self._buffer))
            self._buffer.clear()
        assert self._database is not None
        try:
            self._database.commit()
        except sqlcipher.DatabaseError as error:
            raise OSError("Encrypted backup staging commit failed") from error
        if not self.size:
            raise InvalidBackup
        self._finished = True

    def read_at(self, offset: int, length: int) -> bytes:
        """Read a bounded range from a finalized, encrypted staging file."""
        if offset < 0 or length < 0:
            raise ValueError("Invalid staging range")
        if not self._finished or self._database is None:
            raise ValueError("Staging is not ready for reading")
        remaining = min(length, max(0, self.size - offset))
        result = bytearray()
        while remaining:
            index, within = divmod(offset, CHUNK_SIZE)
            if self._cached_index != index:
                row = self._database.execute(
                    "SELECT data FROM chunks WHERE id = ?", (index,)
                ).fetchone()
                if row is None:
                    raise OSError("Encrypted backup staging chunk is missing")
                self._cached_index = index
                self._cached_chunk = row[0]
            count = min(remaining, len(self._cached_chunk) - within)
            if count <= 0:
                raise OSError("Encrypted backup staging chunk is incomplete")
            result.extend(self._cached_chunk[within : within + count])
            offset += count
            remaining -= count
        return bytes(result)

    def close(self) -> None:
        """Discard the ephemeral key and remove the encrypted staging files."""
        try:
            if self._database is not None:
                self._database.close()
                self._database = None
        finally:
            self._cached_chunk = b""
            self._cached_index = -1
            self._finished = False
            self._temporary.cleanup()

    def copy_validated(
        self,
        destination: Path,
        passphrase: str,
        progress: Callable[[str, int, int], None] | None = None,
    ) -> None:
        """Validate the staged SQLCipher database and copy it to encrypted storage."""
        assert self._database is not None
        with _StagedVfs(self) as source:
            source.copy_validated(destination, passphrase, progress)


class _StagedReader(Protocol):
    size: int

    def read_at(self, offset: int, length: int) -> bytes: ...


class StagedBackupSlice:
    """A bounded view of a finalized encrypted backup stage."""

    def __init__(self, stage: EncryptedBackupStage, offset: int, size: int) -> None:
        if offset < 0 or size <= 0 or offset + size > stage.size:
            raise InvalidBackup
        self._stage = stage
        self._offset = offset
        self.size = size

    def read_at(self, offset: int, length: int) -> bytes:
        if offset < 0 or length < 0:
            raise ValueError("Invalid staging range")
        return self._stage.read_at(
            self._offset + min(offset, self.size),
            min(length, max(0, self.size - offset)),
        )

    def copy_validated(
        self,
        destination: Path,
        credential: str,
        progress: Callable[[str, int, int], None] | None = None,
        *,
        key_slot: bool = False,
    ) -> None:
        """Authenticate this slice before writing a fresh encrypted database."""
        with _StagedVfs(self) as source:
            source.copy_validated(destination, credential, progress, key_slot=key_slot)


class _StagedVfs:
    """Read an encrypted staging database through SQLite's public VFS interface."""

    def __init__(self, stage: _StagedReader) -> None:
        self.stage = stage
        self._callbacks: list[object] = []
        self._read_error: BaseException | None = None
        self._close_failed = False
        self._name = f"trackatlas-{secrets.token_hex(16)}".encode("ascii")
        self._filename = b"/" + self._name
        try:
            self._library = ctypes.CDLL(_sqlite3.__file__)
            self._configure_library()
        except AttributeError, OSError:
            raise BackupBackendUnavailable from None
        self._methods = _IoMethods()
        self._methods.version = 1
        self._vfs = _Vfs()
        self._vfs.version = 1
        self._vfs.file_size = ctypes.sizeof(c_void_p)
        self._vfs.max_pathname = 512
        self._vfs.name = self._name
        self._install_callbacks()

    def _configure_library(self) -> None:
        library = self._library
        library.sqlite3_vfs_register.argtypes = [ctypes.POINTER(_Vfs), c_int]
        library.sqlite3_vfs_register.restype = c_int
        library.sqlite3_vfs_unregister.argtypes = [ctypes.POINTER(_Vfs)]
        library.sqlite3_vfs_unregister.restype = c_int
        library.sqlite3_open_v2.argtypes = [
            c_char_p,
            ctypes.POINTER(c_void_p),
            c_int,
            c_char_p,
        ]
        library.sqlite3_open_v2.restype = c_int
        library.sqlite3_close.argtypes = [c_void_p]
        library.sqlite3_close.restype = c_int
        library.sqlite3_key.argtypes = [c_void_p, c_void_p, c_int]
        library.sqlite3_key.restype = c_int
        library.sqlite3_exec.argtypes = [
            c_void_p,
            c_char_p,
            _CALLBACK,
            c_void_p,
            ctypes.POINTER(c_void_p),
        ]
        library.sqlite3_exec.restype = c_int
        library.sqlite3_backup_init.argtypes = [c_void_p, c_char_p, c_void_p, c_char_p]
        library.sqlite3_backup_init.restype = c_void_p
        library.sqlite3_backup_step.argtypes = [c_void_p, c_int]
        library.sqlite3_backup_step.restype = c_int
        library.sqlite3_backup_remaining.argtypes = [c_void_p]
        library.sqlite3_backup_remaining.restype = c_int
        library.sqlite3_backup_pagecount.argtypes = [c_void_p]
        library.sqlite3_backup_pagecount.restype = c_int
        library.sqlite3_backup_finish.argtypes = [c_void_p]
        library.sqlite3_backup_finish.restype = c_int

    def _callback(
        self, result: Any, args: tuple[Any, ...], function: Callable[..., Any]
    ) -> int:
        callback = ctypes.CFUNCTYPE(result, *args)(function)
        self._callbacks.append(callback)
        address = ctypes.cast(callback, c_void_p).value
        assert address is not None
        return address

    def _install_callbacks(self) -> None:
        def bind(
            target: object,
            name: str,
            result: Any,
            args: tuple[Any, ...],
            fn: Callable[..., Any],
        ) -> None:
            def guarded(*values: Any) -> Any:
                try:
                    return fn(*values)
                except BaseException as error:
                    self._read_error = error
                    if result is None or result is c_void_p:
                        return None
                    if name in (
                        "randomness",
                        "sleep",
                        "sector_size",
                        "device_characteristics",
                        "last_error",
                    ):
                        return 0
                    return _IOERR_READ

            setattr(target, name, self._callback(result, args, guarded))

        bind(self._methods, "close", c_int, (c_void_p,), lambda f: _OK)
        bind(
            self._methods,
            "read",
            c_int,
            (c_void_p, c_void_p, c_int, c_int64),
            self._read,
        )
        bind(
            self._methods,
            "write",
            c_int,
            (c_void_p, c_void_p, c_int, c_int64),
            lambda *a: _READONLY,
        )
        bind(
            self._methods, "truncate", c_int, (c_void_p, c_int64), lambda *a: _READONLY
        )
        bind(self._methods, "sync", c_int, (c_void_p, c_int), lambda *a: _OK)
        bind(
            self._methods,
            "file_size",
            c_int,
            (c_void_p, ctypes.POINTER(c_int64)),
            self._file_size,
        )
        for name in ("lock", "unlock"):
            bind(self._methods, name, c_int, (c_void_p, c_int), lambda *a: _OK)
        bind(
            self._methods,
            "check_reserved_lock",
            c_int,
            (c_void_p, ctypes.POINTER(c_int)),
            self._not_reserved,
        )
        bind(
            self._methods,
            "file_control",
            c_int,
            (c_void_p, c_int, c_void_p),
            lambda *a: _NOTFOUND,
        )
        bind(self._methods, "sector_size", c_int, (c_void_p,), lambda *a: 4096)
        bind(self._methods, "device_characteristics", c_int, (c_void_p,), lambda *a: 0)
        bind(
            self._vfs,
            "open",
            c_int,
            (c_void_p, c_char_p, c_void_p, c_int, ctypes.POINTER(c_int)),
            self._open,
        )
        bind(
            self._vfs,
            "delete",
            c_int,
            (c_void_p, c_char_p, c_int),
            lambda *a: _READONLY,
        )
        bind(
            self._vfs,
            "access",
            c_int,
            (c_void_p, c_char_p, c_int, ctypes.POINTER(c_int)),
            self._access,
        )
        bind(
            self._vfs,
            "full_pathname",
            c_int,
            (c_void_p, c_char_p, c_int, c_void_p),
            self._full_pathname,
        )
        bind(self._vfs, "dl_open", c_void_p, (c_void_p, c_char_p), lambda *a: None)
        bind(self._vfs, "dl_error", None, (c_void_p, c_int, c_void_p), lambda *a: None)
        bind(
            self._vfs,
            "dl_sym",
            c_void_p,
            (c_void_p, c_void_p, c_char_p),
            lambda *a: None,
        )
        bind(self._vfs, "dl_close", None, (c_void_p, c_void_p), lambda *a: None)
        bind(
            self._vfs,
            "randomness",
            c_int,
            (c_void_p, c_int, c_void_p),
            self._randomness,
        )
        bind(self._vfs, "sleep", c_int, (c_void_p, c_int), self._sleep)
        bind(
            self._vfs,
            "current_time",
            c_int,
            (c_void_p, ctypes.POINTER(c_double)),
            self._current_time,
        )
        bind(self._vfs, "last_error", c_int, (c_void_p, c_int, c_void_p), lambda *a: 0)

    def _open(self, vfs: object, name: bytes, file: int, flags: int, out: Any) -> int:
        if name != self._filename or not flags & _MAIN_DB or not flags & _OPEN_READONLY:
            return _CANTOPEN
        ctypes.cast(file, ctypes.POINTER(c_void_p))[0] = ctypes.addressof(self._methods)
        if out:
            out[0] = _OPEN_READONLY
        return _OK

    def _read(self, file: object, output: int, amount: int, offset: int) -> int:
        try:
            if amount < 0 or offset < 0:
                return _IOERR_READ
            ctypes.memset(output, 0, amount)
            data = self.stage.read_at(offset, amount)
            ctypes.memmove(output, data, len(data))
            return _OK if len(data) == amount else _IOERR_SHORT_READ
        except Exception as error:
            self._read_error = error
            return _IOERR_READ

    def _file_size(self, file: object, out: Any) -> int:
        out[0] = self.stage.size
        return _OK

    @staticmethod
    def _not_reserved(file: object, out: Any) -> int:
        out[0] = 0
        return _OK

    def _access(self, vfs: object, name: bytes, flags: int, out: Any) -> int:
        out[0] = int(name == self._filename)
        return _OK

    def _full_pathname(self, vfs: object, name: bytes, size: int, output: int) -> int:
        if name not in (self._name, self._filename) or size <= len(self._filename):
            return _CANTOPEN
        ctypes.memmove(output, self._filename + b"\0", len(self._filename) + 1)
        return _OK

    @staticmethod
    def _randomness(vfs: object, count: int, output: int) -> int:
        ctypes.memmove(output, os.urandom(count), count)
        return count

    @staticmethod
    def _sleep(vfs: object, microseconds: int) -> int:
        time.sleep(microseconds / 1_000_000)
        return microseconds

    @staticmethod
    def _current_time(vfs: object, output: Any) -> int:
        output[0] = time.time() / 86400 + 2440587.5
        return _OK

    def __enter__(self) -> _StagedVfs:
        if self._library.sqlite3_vfs_register(ctypes.byref(self._vfs), 0) != _OK:
            raise BackupBackendUnavailable
        return self

    def __exit__(self, *args: object) -> None:
        if self._close_failed:
            _unclosed_vfs.append(self)
            return
        if self._library.sqlite3_vfs_unregister(ctypes.byref(self._vfs)) != _OK:
            _unclosed_vfs.append(self)
            raise BackupBackendUnavailable

    @contextmanager
    def _connection(
        self, path: bytes, passphrase: str, flags: int, vfs: bytes | None
    ) -> Iterator[c_void_p]:
        database = c_void_p()
        result = self._library.sqlite3_open_v2(path, ctypes.byref(database), flags, vfs)
        try:
            key = passphrase.encode("utf-8")
            if (
                result != _OK
                or self._library.sqlite3_key(database, key, len(key)) != _OK
            ):
                raise InvalidBackup
            yield database
        finally:
            if database and self._library.sqlite3_close(database) != _OK:
                self._close_failed = True
                raise OSError("Encrypted backup database could not be closed")

    def _query(
        self, database: c_void_p, sql: bytes, expected: list[tuple[bytes | None, ...]]
    ) -> None:
        rows: list[tuple[bytes | None, ...]] = []

        def collect(context: object, count: int, values: Any, names: object) -> int:
            try:
                rows.append(tuple(values[index] for index in range(count)))
                return int(len(rows) > len(expected))
            except BaseException as error:
                self._read_error = error
                return 1

        result = self._library.sqlite3_exec(
            database, sql, _CALLBACK(collect), None, None
        )
        if self._read_error is not None:
            raise OSError("Encrypted backup staging read failed") from self._read_error
        if result != _OK or rows != expected:
            raise InvalidBackup

    def copy_validated(
        self,
        destination: Path,
        passphrase: str,
        progress: Callable[[str, int, int], None] | None = None,
        *,
        key_slot: bool = False,
    ) -> None:
        """Authenticate every page before copying into a fresh encrypted database."""
        with self._connection(
            self._filename, passphrase, _OPEN_READONLY, self._name
        ) as source:
            self._query(source, b"PRAGMA cipher_status", [(b"1",)])
            self._query(source, b"PRAGMA cipher_use_hmac", [(b"1",)])
            self._query(source, b"PRAGMA cipher_plaintext_header_size", [(b"0",)])
            self._query(source, b"PRAGMA temp_store = MEMORY", [])
            self._query(source, b"PRAGMA temp_store", [(b"2",)])
            if progress is not None:
                progress("restore_checking", 0, 2)
            self._query(source, b"PRAGMA cipher_integrity_check", [])
            if progress is not None:
                progress("restore_checking", 1, 2)
            self._query(source, b"PRAGMA quick_check", [(b"ok",)])
            if progress is not None:
                progress("restore_checking", 2, 2)
            self._query(
                source,
                b"SELECT count(*) FROM sqlite_schema "
                + (
                    b"WHERE type = 'table' AND name = 'key_slot'"
                    if key_slot
                    else b"WHERE type = 'table' AND name = 'vault'"
                ),
                [(b"1",)],
            )
            self._query(
                source,
                (
                    "SELECT (SELECT page_count FROM pragma_page_count) * "
                    f"(SELECT page_size FROM pragma_page_size) = {self.stage.size}"
                ).encode("ascii"),
                [(b"1",)],
            )
            descriptor = os.open(
                destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600
            )
            os.close(descriptor)
            with self._connection(
                os.fsencode(destination), passphrase, _OPEN_READWRITE, None
            ) as target:
                self._query(target, b"PRAGMA cipher_status", [(b"1",)])
                operation = self._library.sqlite3_backup_init(
                    target, b"main", source, b"main"
                )
                if not operation:
                    raise OSError("Encrypted backup copy could not start")
                try:
                    if progress is None:
                        result = self._library.sqlite3_backup_step(operation, -1)
                    else:
                        progress("restore_copying", 0, 0)
                        while True:
                            result = self._library.sqlite3_backup_step(operation, 128)
                            total = self._library.sqlite3_backup_pagecount(operation)
                            remaining = self._library.sqlite3_backup_remaining(
                                operation
                            )
                            if (
                                self._read_error is None
                                and result in (_OK, _DONE)
                                and total > 0
                            ):
                                progress("restore_copying", total - remaining, total)
                            if self._read_error is not None or result != _OK:
                                break
                finally:
                    finished = self._library.sqlite3_backup_finish(operation)
                if self._read_error is not None:
                    raise OSError(
                        "Encrypted backup staging read failed"
                    ) from self._read_error
                if result != _DONE or finished != _OK:
                    raise OSError("Encrypted backup copy failed")
