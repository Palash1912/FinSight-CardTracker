"""Storage provider interface for storing statement documents."""

from __future__ import annotations

from abc import ABC, abstractmethod


class StorageProvider(ABC):
    """Abstract file storage provider (local disk now, S3 later)."""

    @abstractmethod
    async def save(self, file_content: bytes, destination_relpath: str) -> str:
        """Save file bytes at the destination relative path. Returns the relative path."""
        pass

    @abstractmethod
    async def read(self, relative_path: str) -> bytes:
        """Read file bytes from the given relative path."""
        pass

    @abstractmethod
    async def delete(self, relative_path: str) -> bool:
        """Delete a file at the given relative path. Returns True if deleted."""
        pass

    @abstractmethod
    async def exists(self, relative_path: str) -> bool:
        """Check if file exists at relative path."""
        pass

    @abstractmethod
    def get_full_path(self, relative_path: str) -> str:
        """Get absolute path on the host if supported."""
        pass
