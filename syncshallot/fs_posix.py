"""Descriptor-relative filesystem operations used on Linux."""
from contextlib import contextmanager
import ctypes
import os
import stat


@contextmanager
def directory(path, parent=None):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def entry_stat(parent, name):
    return os.stat(name, dir_fd=parent, follow_symlinks=False)


def open_read(parent, name):
    return os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)


def create_staged(parent, name):
    return os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)


def set_metadata(fd, parent, name, sig):
    os.fchmod(fd, stat.S_IMODE(sig[2]) & 0o777)
    os.utime(fd, ns=(sig[4], sig[4]))


def install_new(parent, temp, name):
    """Atomic no-clobber rename, including on FAT/exFAT."""
    libc = ctypes.CDLL(None, use_errno=True)
    rename = getattr(libc, "renameat2", None)
    if rename is None:
        from .engine import SafetyError
        raise SafetyError("Atomic no-replace rename is unavailable on this Linux system")
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(parent, os.fsencode(temp), parent, os.fsencode(name), 1) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), name)


def replace(parent, temp, name):
    os.replace(temp, name, src_dir_fd=parent, dst_dir_fd=parent)


def unlink(parent, name):
    os.unlink(name, dir_fd=parent)


remove_staged = unlink


def mkdir(parent, name, mode):
    os.mkdir(name, mode, dir_fd=parent)


def rmdir(parent, name):
    os.rmdir(name, dir_fd=parent)


def readlink(parent, name):
    return os.readlink(name, dir_fd=parent)


def directory_stat(fd):
    return os.fstat(fd)


def sync_directory(fd):
    os.fsync(fd)
