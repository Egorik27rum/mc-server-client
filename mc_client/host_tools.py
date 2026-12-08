"""Run Java and OpenSSH from the host when packaged as Flatpak."""

from pathlib import Path


def host_command(*args, directory=None):
    if not Path("/.flatpak-info").is_file():
        return list(args)
    command = ["flatpak-spawn", "--host"]
    if directory is not None:
        command.append(f"--directory={directory}")
    return command + list(args)
