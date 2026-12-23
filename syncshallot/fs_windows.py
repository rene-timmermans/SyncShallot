"""Native Windows I/O for the shared comparison and execution engine."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import msvcrt
import os
from pathlib import Path, PureWindowsPath
import stat

kernel = ctypes.WinDLL("kernel32", use_last_error=True)
create_file = kernel.CreateFileW
create_file.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
create_file.restype = wintypes.HANDLE
close_handle = kernel.CloseHandle
close_handle.argtypes = (wintypes.HANDLE,)
close_handle.restype = wintypes.BOOL
move_file = kernel.MoveFileExW
move_file.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD)
move_file.restype = wintypes.BOOL
OPEN_REPARSE_POINT = 0x00200000
BACKUP_SEMANTICS = 0x02000000
FILE_READ_ATTRIBUTES = 0x80
GENERIC_READ = 0x80000000
WRITE_THROUGH = 8
REPLACE_EXISTING = 1


def open_existing(path, access, flags):
    # Share reads and writes. With no delete sharing the opened name cannot
    # be removed or renamed while we use it to reach its children.
    handle = create_file(str(path), access, 3, None, 3, flags | OPEN_REPARSE_POINT, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    return handle


@contextmanager
def directory(path, parent=None):
    path = Path(path) if parent is None else parent / path
    handle = open_existing(path, 0, BACKUP_SEMANTICS)
    try:
        info = path.lstat()
        if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or not stat.S_ISDIR(info.st_mode):
            raise OSError(f"Cannot traverse this directory: {path}")
        yield path
    finally:
        close_handle(handle)


def reserved_name(name):
    if hasattr(os.path, "isreserved"):
        return os.path.isreserved(name)
    return PureWindowsPath(name).is_reserved() or name.endswith((" ", ".")) or ":" in name


def entry_stat(parent, name):
    # DirEntry.stat() on Windows omits file identity and hardlink counts.
    path = parent / name
    info = path.lstat()
    if stat.S_ISREG(info.st_mode) and not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        # Keep the same change-time semantics for snapshots and open files.
        # CPython 3.13 path stat reports birth time in st_ctime on Windows.
        fd = open_fd(path, FILE_READ_ATTRIBUTES)
        try:
            return os.fstat(fd)
        finally:
            os.close(fd)
    return info


def directory_stat(parent):
    return parent.lstat()


def readlink(parent, name):
    return os.readlink(parent / name)


def open_fd(path, access):
    handle = open_existing(path, access, 0)
    try:
        return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        close_handle(handle)
        raise


def open_read(parent, name):
    return open_fd(parent / name, GENERIC_READ)


def create_staged(parent, name):
    return os.open(parent / name, os.O_BINARY | os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)


def set_metadata(path, sig):
    os.utime(path, ns=(sig[4], sig[4]))
    os.chmod(path, stat.S_IMODE(sig[2]))


def move(parent, temp, name, flags):
    if not move_file(str(parent / temp), str(parent / name), WRITE_THROUGH | flags):
        raise ctypes.WinError(ctypes.get_last_error())


def install_new(parent, temp, name):
    move(parent, temp, name, 0)


@contextmanager
def writable(path):
    """Windows refuses to replace or remove an item with the read-only attribute, which copies
    inherit from their source. Clear it for one operation and restore it if that fails."""
    attributes = path.lstat().st_file_attributes
    if not attributes & stat.FILE_ATTRIBUTE_READONLY or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        yield
        return
    os.chmod(path, stat.S_IWRITE)
    try:
        yield
    except BaseException:
        os.chmod(path, stat.S_IREAD)
        raise


def replace(parent, temp, name):
    with writable(parent / name):
        move(parent, temp, name, REPLACE_EXISTING)


def unlink(parent, name):
    with writable(parent / name):
        (parent / name).unlink()


def remove_staged(parent, name):
    path = parent / name
    # A verified temporary copy may already have the source's read-only bit.
    os.chmod(path, stat.S_IWRITE)
    path.unlink()


def mkdir(parent, name, mode):
    (parent / name).mkdir()


def rmdir(parent, name):
    with writable(parent / name):
        (parent / name).rmdir()


def sync_directory(parent):
    # Directory handles cannot be passed to the CRT commit routine. Staged
    # files and journals are flushed, and renames request write-through.
    pass

def align_names(reference, current, root):
    """Use one spelling per relative path on case-insensitive Windows volumes."""
    from .engine import SafetyError

    preferred = {os.path.normcase(name): name for name in reference}
    if len(preferred) != len(reference) or len({os.path.normcase(n) for n in current}) != len(current):
        raise SafetyError("Ambiguous names differing only in case. Choose separate directories")
    result = {}
    spelling = {}
    for name in sorted(current):
        parent, _, leaf = name.rpartition("/")
        common = preferred.get(os.path.normcase(name))
        if common is None:
            common = f"{spelling[parent]}/{leaf}" if parent else leaf
        if common != name:
            # On case-sensitive directories or shares, never merge distinct files.
            try:
                same = os.path.samestat((root / common).lstat(), (root / name).lstat())
            except FileNotFoundError:
                same = False
            if not same:
                raise SafetyError(f"Incompatible filename case: {common} / {name}")
        spelling[name] = common
        result[common] = current[name]
    return result
