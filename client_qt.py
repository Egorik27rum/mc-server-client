"""Qt Widgets client for a Minecraft server managed over OpenSSH."""

import argparse
import sys
from pathlib import Path

from mc_client.settings import load_host
from mc_client.updates import clear_downloads, installed_client


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", nargs="?", help="SSH host alias or user@host")
    preview = parser.add_mutually_exclusive_group()
    preview.add_argument("--demo", action="store_true", help="show local sample files and logs")
    preview.add_argument("--demo-conflict", action="store_true", help="preview a file conflict")
    args = parser.parse_args()

    if sys.platform == "win32":
        from ctypes import windll

        windll.shell32.SetCurrentProcessExplicitAppUserModelID("Egorik27rum.MinecraftServerClient")

    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from mc_client.qt_window import MainWindow

    app = QApplication(sys.argv[:1])
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "mc_client" / "assets" / "app.ico")))
    window = MainWindow(args.host or load_host(), demo=args.demo or args.demo_conflict,
                        conflict=args.demo_conflict)
    if installed_client():
        from PySide6.QtCore import QTimer

        QTimer.singleShot(10000, clear_downloads)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
