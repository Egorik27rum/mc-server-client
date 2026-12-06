"""Qt Widgets client for a Minecraft server managed over OpenSSH."""

import argparse
import sys

from mc_client.settings import load_host


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", nargs="?", help="SSH host alias or user@host")
    preview = parser.add_mutually_exclusive_group()
    preview.add_argument("--demo", action="store_true", help="show local sample files and logs")
    preview.add_argument("--demo-conflict", action="store_true", help="preview a file conflict")
    args = parser.parse_args()

    from PySide6.QtWidgets import QApplication
    from mc_client.qt_window import MainWindow

    app = QApplication(sys.argv[:1])
    window = MainWindow(args.host or load_host(), demo=args.demo or args.demo_conflict,
                        conflict=args.demo_conflict)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
