"""Desktop client entry point.

Run from the repository root so ``import shared`` resolves::

    python -m client.main
"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from client.ui import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Watch Together")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
