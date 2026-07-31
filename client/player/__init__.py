"""Embedded VLC playback engine wrapper.

Named ``player`` (not ``vlc``) so the package does not shadow the ``python-vlc``
module, which is imported as ``import vlc``.
"""

from .controller import VlcController, VlcUnavailableError

__all__ = ["VlcController", "VlcUnavailableError"]
