"""Install Minecraft 1.21.1 using the official NeoForge installer."""

import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import urlopen
from xml.etree import ElementTree

from .host_tools import host_command

MAVEN = "https://maven.neoforged.net/releases/net/neoforged/neoforge"
VERSION = re.compile(r"21\.1\.\d+")


# Bundled OpenSSL may use the build host's default path.
LINUX_CA_BUNDLES = (
    Path("/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem"),  # Fedora and Freedesktop SDK
    Path("/etc/ssl/certs/ca-certificates.crt"),                 # Debian and Ubuntu
    Path("/etc/ssl/cert.pem"),                                # Arch
    Path("/etc/pki/tls/certs/ca-bundle.crt"),                  # Older Fedora and RHEL
)


def open_maven(path, timeout):
    bundle = None
    if sys.platform == "linux" and not any(os.environ.get(key) for key in ("SSL_CERT_FILE", "SSL_CERT_DIR")):
        bundle = next((path for path in LINUX_CA_BUNDLES if path.is_file()), None)
    context = ssl.create_default_context(cafile=bundle)
    try:
        return urlopen(f"{MAVEN}/{path}", timeout=timeout, context=context)
    except URLError as error:
        if isinstance(error.reason, ssl.SSLCertVerificationError):
            raise RuntimeError(
                f"Не удалось подтвердить сертификат maven.neoforged.net.\n{error.reason.verify_message}"
            ) from error
        raise


def versions():
    with open_maven("maven-metadata.xml", timeout=20) as response:
        metadata = ElementTree.fromstring(response.read())
    return sorted(
        (node.text for node in metadata.findall("./versioning/versions/version")
         if node.text and VERSION.fullmatch(node.text)),
        key=lambda version: int(version.rsplit(".", 1)[1]), reverse=True,
    )


def java21():
    java = "java" if Path("/.flatpak-info").is_file() else shutil.which("java")
    if not java:
        raise RuntimeError("Установите Java 21 и добавьте java в PATH.")
    probe = subprocess.run(host_command(java, "-version"), capture_output=True, timeout=10)
    if probe.returncode or not re.search(rb'version "21(?:[."+\-])', probe.stderr + probe.stdout):
        raise RuntimeError("Для Minecraft 1.21.1 нужна Java 21 в PATH.")
    return java


def install(directory, version):
    if not VERSION.fullmatch(version):
        raise ValueError("Выберите выпуск NeoForge 21.1 для Minecraft 1.21.1.")
    java = java21()
    root = Path(directory).resolve(strict=True)
    if any(root.iterdir()):
        raise ValueError("Для новой установки выберите пустой каталог.")
    with TemporaryDirectory(prefix=".neoforge-", dir=root) as temporary:
        staging = Path(temporary)
        jar = staging / "installer.jar"
        with open_maven(f"{version}/neoforge-{version}-installer.jar", timeout=30) as source:
            with jar.open("wb") as target:
                shutil.copyfileobj(source, target)
        result = subprocess.run(
            host_command(java, f"-Djava.io.tmpdir={staging}", "-jar", str(jar),
                         "--installServer", directory=staging),
            cwd=staging, capture_output=True, timeout=900,
        )
        args = staging / "libraries/net/neoforged/neoforge" / version
        if result.returncode or not all((args / name).is_file() for name in ("win_args.txt", "unix_args.txt")):
            detail = (result.stdout + result.stderr).decode(errors="replace")[-2000:]
            raise RuntimeError(f"Ошибка установки NeoForge.\n{detail}")
        if set(root.iterdir()) != {staging}:
            raise RuntimeError("Содержимое выбранного каталога изменилось во время установки.")
        (staging / "eula.txt").write_text("eula=true\n", encoding="ascii")
        jar.unlink()
        for item in staging.iterdir():
            item.rename(root / item.name)


def java_arguments(root):
    name = "win_args.txt" if os.name == "nt" else "unix_args.txt"
    candidates = list(root.glob(f"libraries/net/neoforged/neoforge/21.1.*/{name}"))
    if len(candidates) != 1 or not (root / "user_jvm_args.txt").is_file():
        raise RuntimeError("Не найдены параметры запуска установленного NeoForge.")
    return ["@user_jvm_args.txt", "@" + candidates[0].relative_to(root).as_posix(), "nogui"]
