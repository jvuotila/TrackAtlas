"""Errors raised while validating untrusted backup input."""


class InvalidBackup(ValueError):
    """The uploaded data could not be authenticated as an encrypted database."""


class BackupBackendUnavailable(RuntimeError):
    """This SQLCipher build lacks a required backup validation interface."""
