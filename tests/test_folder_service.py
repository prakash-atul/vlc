"""Tests for folder scanning and safe relative-path resolution."""

from __future__ import annotations

from pathlib import Path

from client.services import FolderService


def _make_tree(root: Path) -> None:
    (root / "Marvel").mkdir()
    (root / "Marvel" / "IronMan.mp4").write_bytes(b"x")
    (root / "anime01.mkv").write_bytes(b"x")
    (root / "notes.txt").write_text("ignore me")


def test_scan_returns_sorted_relative_video_paths(tmp_path: Path) -> None:
    _make_tree(tmp_path)
    service = FolderService(tmp_path)

    paths = [v.relative_path for v in service.scan()]

    # Sorted case-insensitively: 'anime…' precedes 'Marvel/…'.
    assert paths == ["anime01.mkv", "Marvel/IronMan.mp4"]


def test_resolve_maps_relative_to_absolute(tmp_path: Path) -> None:
    _make_tree(tmp_path)
    service = FolderService(tmp_path)

    resolved = service.resolve("Marvel/IronMan.mp4")

    assert resolved == (tmp_path / "Marvel" / "IronMan.mp4").resolve()


def test_resolve_missing_file_returns_none(tmp_path: Path) -> None:
    service = FolderService(tmp_path)
    assert service.resolve("Missing/File.mp4") is None


def test_resolve_rejects_path_traversal(tmp_path: Path) -> None:
    (tmp_path / "inside").mkdir()
    service = FolderService(tmp_path / "inside")
    assert service.resolve("../secret.mp4") is None
