"""Local filesystem storage provider."""

from __future__ import annotations

import os
from pathlib import Path

from app.storage.base import StorageProvider


class LocalStorageProvider(StorageProvider):
    """Stores files on the local filesystem."""

    def __init__(self, base_dir: str | Path = "./storage") -> None:
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_safe_path(self, relative_path: str) -> Path:
        """Resolve path and ensure no path traversal outside base_dir."""
        # Strip leading slashes to keep it strictly relative
        clean_rel = relative_path.lstrip("/\\")
        target_path = (self.base_dir / clean_rel).resolve()
        if not str(target_path).startswith(str(self.base_dir)):
            raise ValueError(f"Path traversal detected: {relative_path}")
        return target_path

    async def save(self, file_content: bytes, destination_relpath: str) -> str:
        target_path = self._resolve_safe_path(destination_relpath)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(file_content)
        # Return path relative to base_dir
        return str(target_path.relative_to(self.base_dir))

    async def read(self, relative_path: str) -> bytes:
        target_path = self._resolve_safe_path(relative_path)
        if not target_path.exists() or not target_path.is_file():
            raise FileNotFoundError(f"File not found: {relative_path}")
        return target_path.read_bytes()

    async def delete(self, relative_path: str) -> bool:
        target_path = self._resolve_safe_path(relative_path)
        if target_path.exists() and target_path.is_file():
            target_path.unlink()
            return True
        return False

    async def exists(self, relative_path: str) -> bool:
        target_path = self._resolve_safe_path(relative_path)
        return target_path.exists() and target_path.is_file()

    def get_full_path(self, relative_path: str) -> str:
        return str(self._resolve_safe_path(relative_path))
