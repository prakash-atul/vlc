"""Video list item model."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class VideoItem:
    """A playable video discovered under the user's root folder.

    ``relative_path`` uses POSIX separators and is what travels on the wire so
    each client can resolve it inside its own root. ``display_name`` is what the
    UI shows in the list.
    """

    relative_path: str

    @property
    def display_name(self) -> str:
        return self.relative_path.rsplit("/", 1)[-1]
