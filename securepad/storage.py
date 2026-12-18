"""On-disk note store: one encrypted file per note. Only ciphertext ever touches disk."""

from __future__ import annotations

import os
import re
import secrets
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import crypto

EXTENSION = ".spad"
_ID_RE = re.compile(r"^[0-9a-f]{16}$")


class NotesDirError(Exception):
    """The notes folder cannot be created or written to."""

    def __init__(self, path: Path, reason: str = ""):
        self.path = path
        super().__init__(f"Cannot write to notes folder {path}" + (f": {reason}" if reason else ""))


def default_notes_dir() -> Path:
    """Where notes live.

    1. SECUREPAD_DIR, if set.
    2. Packaged app (PyInstaller): a `notes` folder next to the executable,
       so the whole app is portable and writes nothing elsewhere.
    3. Running from source: ~/.securepad/notes.
    """
    env = os.environ.get("SECUREPAD_DIR")
    if env:
        return Path(env)
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "notes"
    return Path.home() / ".securepad" / "notes"


@dataclass
class NoteInfo:
    note_id: str
    title: str
    mtime: float


class NoteStore:
    def __init__(self, directory: Path | str | None = None):
        self.dir = Path(directory) if directory else default_notes_dir()
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise NotesDirError(self.dir, exc.strerror or str(exc)) from exc
        try:
            # Remove group/other access; never *add* permissions, so a
            # deliberately read-only folder stays read-only.
            mode = self.dir.stat().st_mode & 0o777
            if mode & 0o077:
                os.chmod(self.dir, mode & 0o700)
        except OSError:
            pass  # e.g. on Windows; ACLs apply instead
        self._check_writable()

    def _check_writable(self) -> None:
        # Fail now, with a clear message, rather than on the first save.
        try:
            fd, probe = tempfile.mkstemp(dir=self.dir, prefix=".write-test-")
            os.close(fd)
            os.unlink(probe)
        except OSError as exc:
            raise NotesDirError(self.dir, exc.strerror or str(exc)) from exc

    @staticmethod
    def new_id() -> str:
        # File names are random, so they reveal nothing about the title.
        return secrets.token_hex(8)

    def _path(self, note_id: str) -> Path:
        if not _ID_RE.match(note_id):
            raise ValueError("Invalid note id")
        return self.dir / f"{note_id}{EXTENSION}"

    def list_notes(self) -> list[NoteInfo]:
        notes = []
        for path in self.dir.glob(f"*{EXTENSION}"):
            note_id = path.stem
            if not _ID_RE.match(note_id):
                continue
            try:
                title = crypto.read_title(path.read_bytes())
            except (OSError, crypto.FormatError):
                title = f"<unreadable file {path.name}>"
            notes.append(NoteInfo(note_id, title, path.stat().st_mtime))
        notes.sort(key=lambda n: n.mtime, reverse=True)
        return notes

    def load(self, note_id: str) -> bytes:
        return self._path(note_id).read_bytes()

    def save(self, note_id: str, blob: bytes) -> None:
        """Atomic write: the temporary file only ever holds the encrypted blob."""
        target = self._path(note_id)
        fd, tmp = tempfile.mkstemp(dir=self.dir, prefix=".tmp-", suffix=EXTENSION)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(blob)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, target)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def delete(self, note_id: str) -> None:
        self._path(note_id).unlink(missing_ok=True)
