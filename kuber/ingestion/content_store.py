"""Immutable content-addressed blobs. Identical bytes share one object."""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path


class StorageError(RuntimeError):
    pass


class UnsafePath(StorageError):
    pass


class CorruptionError(StorageError):
    pass


READ_CHUNK = 1024 * 1024


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(READ_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_inside(root: Path, relative: str) -> Path:
    """Resolve a relative path and reject anything that escapes root."""
    if not relative or relative.startswith("/") or "\\" in relative:
        raise UnsafePath(f"refusing path {relative!r}")
    parts = Path(relative).parts
    if any(part in {"", ".", ".."} for part in parts):
        raise UnsafePath(f"refusing path {relative!r}")
    root_resolved = root.resolve()
    candidate = (root_resolved / relative).resolve()
    if not candidate.is_relative_to(root_resolved):
        raise UnsafePath(f"path escapes root: {relative}")
    return candidate


class ContentStore:
    def __init__(self, platform_root: Path) -> None:
        self.root = Path(platform_root)
        self.objects = self.root / "objects"
        self.staging = self.root / "staging"
        self.manifests = self.root / "manifests"
        for directory in (self.objects, self.staging, self.manifests):
            directory.mkdir(parents=True, exist_ok=True)

    def cleanup_incomplete(self) -> int:
        removed = 0
        for path in self.staging.glob("*.partial"):
            if path.is_file():
                path.unlink()
                removed += 1
        return removed

    def object_path(self, digest: str) -> Path:
        self._check_digest(digest)
        return self.objects / digest[:2] / digest

    def put_file(self, source: Path) -> str:
        return self._commit(source, payload=None)

    def put_bytes(self, payload: bytes) -> str:
        return self._commit(None, payload=payload)

    def has(self, digest: str) -> bool:
        return self.object_path(digest).is_file()

    def get(self, digest: str) -> bytes:
        path = self.object_path(digest)
        if not path.is_file():
            raise FileNotFoundError(digest)
        self._verify_file(path, digest)
        return path.read_bytes()

    def verify_stored(self, digest: str) -> None:
        path = self.object_path(digest)
        if not path.is_file():
            raise FileNotFoundError(digest)
        self._verify_file(path, digest)

    def list_digests(self) -> list[str]:
        found = []
        if not self.objects.exists():
            return found
        for path in self.objects.rglob("*"):
            if path.is_file() and len(path.name) == 64:
                found.append(path.name)
        return sorted(found)

    def _commit(self, source: Path | None, payload: bytes | None) -> str:
        descriptor, temporary_name = tempfile.mkstemp(prefix="blob-", suffix=".partial", dir=self.staging)
        temporary = Path(temporary_name)
        digest = hashlib.sha256()
        try:
            with os.fdopen(descriptor, "wb") as handle:
                if payload is not None:
                    digest.update(payload)
                    handle.write(payload)
                else:
                    assert source is not None
                    with source.open("rb") as incoming:
                        for chunk in iter(lambda: incoming.read(READ_CHUNK), b""):
                            digest.update(chunk)
                            handle.write(chunk)
                handle.flush()
                os.fsync(handle.fileno())
            name = digest.hexdigest()
            final = self.object_path(name)
            final.parent.mkdir(parents=True, exist_ok=True)
            if final.exists():
                self._verify_file(final, name)
                return name
            try:
                os.link(temporary, final)
            except FileExistsError:
                self._verify_file(final, name)
            return name
        finally:
            if temporary.exists():
                temporary.unlink()

    def _verify_file(self, path: Path, digest: str) -> None:
        actual = sha256_file(path)
        if actual != digest:
            raise CorruptionError(f"object {digest} is corrupt; bytes hash to {actual}")

    @staticmethod
    def _check_digest(digest: str) -> None:
        if len(digest) != 64 or any(character not in "0123456789abcdef" for character in digest):
            raise StorageError(f"not a sha256 digest: {digest!r}")
