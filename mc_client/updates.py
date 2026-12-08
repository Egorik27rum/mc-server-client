"""Check the official stable Windows release and verify its installer."""

import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

REPOSITORY = "Egorik27rum/mc-server-client"
ASSET = "MinecraftServerClient-Setup-x64.exe"
API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"


def version_tuple(text):
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", text)
    if not match:
        raise ValueError(f"Недопустимая версия: {text}")
    return tuple(map(int, match.groups()))


def installed_client():
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return None
    import winreg

    try:
        key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\MinecraftServerClientQt_is1"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as entry:
            directory = Path(winreg.QueryValueEx(entry, "Inno Setup: App Path")[0]).resolve()
            version = winreg.QueryValueEx(entry, "DisplayVersion")[0]
        if directory == Path(sys.executable).resolve().parent:
            return directory, version
    except OSError:
        pass
    return None


def latest_release(current):
    with urlopen(Request(API, headers={"Accept": "application/vnd.github+json"}), timeout=15) as response:
        release = json.load(response)
    tag = release["tag_name"]
    if release["draft"] or release["prerelease"] or version_tuple(tag) <= version_tuple(current):
        return None
    url = f"https://github.com/{REPOSITORY}/releases/download/{tag}/{ASSET}"
    for asset in release["assets"]:
        if asset["name"] == ASSET and asset["browser_download_url"] == url:
            digest = asset.get("digest") or ""
            if re.fullmatch(r"sha256:[0-9a-f]{64}", digest) and 0 < asset["size"] <= 256 * 1024 ** 2:
                return tag, url, digest[7:], asset["size"]
    raise ValueError("В выпуске нет официального Setup с контрольной суммой.")


def clear_downloads():
    directory = Path(tempfile.gettempdir()) / "MinecraftServerClientUpdates"
    for path in directory.glob("MinecraftServerClient-Update-*.exe"):
        try:
            path.unlink()
        except OSError:
            pass


def download_setup(url, expected, size):
    digest = hashlib.sha256()
    directory = Path(tempfile.gettempdir()) / "MinecraftServerClientUpdates"
    directory.mkdir(exist_ok=True)
    path = None
    try:
        with urlopen(url, timeout=30) as source, tempfile.NamedTemporaryFile(
                prefix="MinecraftServerClient-Update-", suffix=".exe", dir=directory, delete=False) as target:
            path = Path(target.name)
            remaining = size
            while chunk := source.read(128 * 1024):
                remaining -= len(chunk)
                if remaining < 0:
                    raise ValueError("Неверный размер установщика.")
                digest.update(chunk)
                target.write(chunk)
        if remaining or digest.hexdigest() != expected:
            raise ValueError("Контрольная сумма установщика не совпала.")
        return path
    except BaseException:
        if path is not None:
            path.unlink(missing_ok=True)
        raise
