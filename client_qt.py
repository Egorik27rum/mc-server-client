"""Qt Widgets client for a Minecraft server managed over OpenSSH."""

import argparse
import sys
from pathlib import Path

from mc_client.settings import load_host, settings_path
from mc_client.updates import clear_downloads, installed_client


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", nargs="?", help="SSH host alias or user@host")
    parser.add_argument("--setup", action="store_true", help="configure a server")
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
    from mc_client.profile import load_profile
    from mc_client.qt_setup import Setup

    demo = args.demo or args.demo_conflict
    profile = None if args.host or demo else load_profile()
    if not demo and (args.setup or (not args.host and profile is None and not settings_path().is_file())):
        backdrop = MainWindow(None)
        backdrop.show()
        setup = Setup(backdrop, profile=profile)
        accepted = setup.exec()
        backdrop.close()
        if not accepted:
            return 0
        profile = setup.profile

    window = MainWindow(args.host if args.host and not args.setup else
                        (profile.host if profile else load_host()), demo=demo,
                        conflict=args.demo_conflict, profile=profile)
    if installed_client():
        from PySide6.QtCore import QTimer

        QTimer.singleShot(10000, clear_downloads)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
