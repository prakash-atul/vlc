"""Folder scanning and relative<->absolute path resolution.

The wire protocol only ever carries a *relative* path (e.g.
``"Marvel/IronMan.mp4"``). Each client resolves that path inside its own root
folder, so the two users may keep their libraries at completely different
locations (``D:\\Movies`` vs ``E:\\Videos``).
"""

from __future__ import annotations

from pathlib import Path

from shared.constants import VIDEO_EXTENSIONS

from client.models import VideoItem


class FolderService:
    """Scans a root folder and resolves relative media paths within it."""

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root)

    @property
    def root(self) -> Path:
        return self._root

    def scan(self) -> list[VideoItem]:
        """Return every video under the root as sorted relative-path items."""
        if not self._root.is_dir():
            return []
        items: list[VideoItem] = []
        for path in self._root.rglob("*"):
            if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS:
                rel = path.relative_to(self._root).as_posix()
                items.append(VideoItem(relative_path=rel))
        items.sort(key=lambda v: v.relative_path.lower())
        return items

    def resolve(self, relative_path: str) -> Path | None:
        """Map a relative path to an absolute one inside the root.

        Returns ``None`` if the file does not exist locally, or if the path
        attempts to escape the root (defensive against ``..`` traversal).
        """
        candidate = (self._root / relative_path).resolve()
        try:
            candidate.relative_to(self._root.resolve())
        except ValueError:
            return None  # path escaped the root
        return candidate if candidate.is_file() else None
