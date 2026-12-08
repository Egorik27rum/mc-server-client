"""Use the workspace's file operations against the selected local server folder."""

from contextlib import nullcontext
import os
from pathlib import Path
from types import SimpleNamespace

from .sftp_files import ServerFiles


class LocalFiles(ServerFiles):
    transport = "Файлы"

    def __init__(self, directory):
        root = Path(directory).resolve(strict=True)
        self.root = root
        self.name = root.name
        super().__init__(SimpleNamespace(host=str(root), directory=root.as_posix()))

    def open_files(self, **options):
        return nullcontext(LocalFilesystem(self.root))


class LocalFilesystem:
    def __init__(self, root):
        self.root = root

    def path(self, value):
        path = Path(value)
        if not path.resolve().is_relative_to(self.root):
            raise ValueError("Путь выходит за пределы каталога сервера.")
        return path

    def lstat(self, path):
        return self.path(path).lstat()

    def listdir_iter(self, path, *, read_aheads):
        for entry in self.path(path).iterdir():
            if entry.is_symlink() or entry.is_junction():
                continue
            attrs = entry.lstat()
            yield SimpleNamespace(filename=entry.name, st_mode=attrs.st_mode)

    def open(self, path, mode):
        return self.path(path).open("xb" if mode == "wx" else mode)

    def chmod(self, path, mode):
        self.path(path).chmod(mode)

    def mkdir(self, path):
        self.path(path).mkdir()

    def remove(self, path):
        self.path(path).unlink()

    def rename(self, source, destination):
        source, destination = self.path(source), self.path(destination)
        os.link(source, destination)
        source.unlink()

    def posix_rename(self, source, destination):
        self.path(source).replace(self.path(destination))
