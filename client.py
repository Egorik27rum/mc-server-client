"""Tkinter client for a Minecraft server managed over OpenSSH."""

import argparse

from mc_client.settings import load_host
from mc_client.ssh import send_action, ssh_args


__all__ = ["send_action", "ssh_args", "main"]


def main():
    import tkinter as tk

    from mc_client.app import App

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", nargs="?", help="SSH host alias or user@host")
    args = parser.parse_args()
    root = tk.Tk()
    App(root, args.host or load_host())
    root.mainloop()


if __name__ == "__main__":
    main()
