"""Filesystem-only engine. No writes during comparison; explicit, stale-checked plans.

Linux dir_fd + O_NOFOLLOW traversal prevents writes through symlink ancestors.
This is a single-user tool, not a security boundary against a hostile local process.
"""
from __future__ import annotations

from contextlib import contextmanager, ExitStack
from dataclasses import dataclass, field
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import shutil
import threading
import tempfile
import time
import uuid


class SafetyError(RuntimeError):
    pass


class RecoveryFolderError(SafetyError):
    """Recovery storage failed before any synchronization action was started."""
    def __init__(self, path, detail):
        self.path = str(path)
        self.detail = str(detail)
        super().__init__(f"Recovery folder: {self.path}\n{self.detail}")


class RecoverySpaceError(SafetyError):
    """The recovery folder lacks room for the recovery copies; nothing was changed yet."""
    def __init__(self, path, required):
        self.path = str(path)
        self.required = required
        super().__init__(f"Insufficient free space: {self.path} (need at least {required} bytes plus reserve)")


class Cancelled(SafetyError):
    pass


def checkpoint(cancel):
    if cancel and cancel.is_set():
        raise Cancelled("cancelled")


def signature(st):
    mode = st.st_mode
    if os.name == "nt" and stat.S_ISREG(mode):
        # Windows path-based stat infers execute bits from the extension.
        mode &= ~0o111
    return (st.st_dev, st.st_ino, mode, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


@dataclass(frozen=True)
class Entry:
    kind: str
    sig: tuple
    digest: str = ""
    link: str = ""

    @property
    def size(self):
        return self.sig[3]


# Recorded instead of aborting the scan when access is denied. It carries no metadata, since
# that may be unavailable too, and is never compared, copied, removed or traversed.
UNREADABLE = Entry("unreadable", (0,) * 6)
# Rows with these statuses only ever allow "leave unchanged", also for everything below them.
BLOCKED = ("unsupported", "unreadable", "blocked", "type_conflict")
STAGED_NAME = re.compile(r"\.syncshallot-[0-9a-f]{32}\.tmp")


def is_leftover(path, entry):
    """A staged copy that an interrupted run (crash, power failure) could not clean up."""
    return entry is not None and entry.kind == "file" and STAGED_NAME.fullmatch(path.rpartition("/")[2]) is not None


def entry_changed(expected, current):
    # Unreadable entries are never touched, so there is no state worth comparing.
    return expected.kind != "unreadable" and current.sig != expected.sig


@dataclass(frozen=True)
class FileProgress:
    """Read-only progress information; byte counts are Python ints, including large media."""
    phase: str
    path: str
    processed: int = 0
    total: int = 0


@dataclass
class Row:
    path: str
    status: str
    left: Entry | None
    right: Entry | None
    action: str = "skip"


@dataclass
class Plan:
    left: Path
    right: Path
    mode: str
    thorough: bool
    roots: tuple
    entries: tuple[dict, dict]
    rows: list[Row]
    excludes: tuple[str, ...] = ()
    run_id: str = field(default_factory=lambda: time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8])


if os.name == "nt":
    from . import fs_windows as disk
else:
    from . import fs_posix as disk

root_fd = disk.directory
install_new = disk.install_new


@contextmanager
def parent_fd(root, relative):
    path = Path(relative)
    if not path.parts or path.anchor or ".." in path.parts:
        raise SafetyError("Invalid relative path")
    with ExitStack() as stack:
        current = stack.enter_context(root_fd(root))
        for part in path.parts[:-1]:
            current = stack.enter_context(disk.directory(part, current))
        yield current, path.name


def inspect(root, rel):
    try:
        with parent_fd(root, rel) as (fd, name):
            return disk.entry_stat(fd, name)
    except FileNotFoundError:
        return None


def hash_fd(fd, cancel=None, progress=None):
    digest = hashlib.sha256()
    processed = 0
    while True:
        checkpoint(cancel)
        block = os.read(fd, 1024 * 1024)
        if not block:
            return digest.hexdigest()
        digest.update(block)
        processed += len(block)
        if progress:
            progress(processed)


def scan(root, thorough, excludes=(), cancel=None, progress=None):
    """Snapshot one tree. An entry that denies access is recorded as unreadable; every other
    error, including an unreadable root, still ends the scan."""
    entries = {}
    def unreadable(rel):
        entries[rel] = UNREADABLE
        if progress:
            progress(rel)
    def walk(fd, items, prefix=""):
        for item in items:
            checkpoint(cancel)
            rel = f"{prefix}/{item.name}" if prefix else item.name
            if any(fnmatch.fnmatchcase(rel, p) or fnmatch.fnmatchcase(item.name, p) for p in excludes):
                continue
            if os.name == "nt" and disk.reserved_name(item.name):
                raise SafetyError(f"Unsupported Windows filename: {rel}")
            try:
                before = disk.entry_stat(fd, item.name) if os.name == "nt" else item.stat(follow_symlinks=False)
            except PermissionError:
                unreadable(rel)
                continue
            mode = before.st_mode
            kind = "dir" if stat.S_ISDIR(mode) else "file" if stat.S_ISREG(mode) else "link" if stat.S_ISLNK(mode) else "special"
            if getattr(before, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                kind = "link" if stat.S_ISLNK(mode) or getattr(before, "st_reparse_tag", 0) == stat.IO_REPARSE_TAG_MOUNT_POINT else "special"
            digest = ""
            link = ""
            if kind == "file" and thorough:
                if progress:
                    progress(FileProgress("scan", rel, 0, before.st_size))
                try:
                    file_fd = disk.open_read(fd, item.name)
                    try:
                        if signature(os.fstat(file_fd)) != signature(before):
                            raise SafetyError(f"Changed during scan: {rel}")
                        digest = hash_fd(file_fd, cancel, (lambda count: progress(FileProgress("scan", rel, count, before.st_size))) if progress else None)
                        if signature(os.fstat(file_fd)) != signature(before):
                            raise SafetyError(f"Changed during scan: {rel}")
                    finally:
                        os.close(file_fd)
                except PermissionError:
                    # No permission, or on Windows another program holds the file locked.
                    unreadable(rel)
                    continue
            if kind == "link":
                link = disk.readlink(fd, item.name)
            if kind == "dir":
                with ExitStack() as stack:
                    try:
                        child_fd = stack.enter_context(disk.directory(item.name, fd))
                        # scandir(fd) never follows symbolic directory links.
                        children = stack.enter_context(os.scandir(child_fd))
                    except PermissionError:
                        unreadable(rel)
                        continue
                    entries[rel] = Entry(kind, signature(before))
                    if progress:
                        progress(rel)
                    if signature(disk.directory_stat(child_fd)) != signature(before):
                        raise SafetyError(f"Changed during scan: {rel}")
                    walk(child_fd, children, rel)
            else:
                entries[rel] = Entry(kind, signature(before), digest, link)
                if progress:
                    progress(rel)
            after = disk.entry_stat(fd, item.name)
            if signature(after) != signature(before):
                raise SafetyError(f"Changed during scan: {rel}")
    with root_fd(root) as fd, os.scandir(fd) as items:
        walk(fd, items)
    return entries


def is_system_root(path):
    if os.name == "nt":
        return path == Path(Path(os.environ["SystemRoot"]).anchor)
    return path == Path("/")


def roots_valid(left, right):
    left, right = Path(left).expanduser().resolve(strict=True), Path(right).expanduser().resolve(strict=True)
    if not left.is_dir() or not right.is_dir():
        raise SafetyError("Both paths must be existing directories")
    if left == right or left in right.parents or right in left.parents:
        raise SafetyError("Choose separate, non-overlapping directories")
    if is_system_root(left) or is_system_root(right):
        raise SafetyError("The filesystem root cannot be synchronized")
    if os.path.samefile(left, right):
        raise SafetyError("Both paths refer to the same directory")
    return left, right


def compare(left, right, mode="left_to_right", thorough=True, excludes=(), cancel=None, progress=None):
    if mode not in ("left_to_right", "right_to_left", "two_way"):
        raise SafetyError("Unknown synchronization mode")
    left, right = roots_valid(left, right)
    roots = (signature(left.stat()), signature(right.stat()))
    a = scan(left, thorough, excludes, cancel, progress)
    b = scan(right, thorough, excludes, cancel, progress)
    if os.name == "nt":
        b = disk.align_names(a, b, right)
    if roots != (signature(left.stat()), signature(right.stat())):
        raise SafetyError("A root directory changed during scan")
    # Also catch common bind-mount aliases of nested directories.
    ids = [{e.sig[:2] for e in entries.values() if e.kind == "dir"} | {root[:2]}
           for entries, root in zip((a, b), roots)]
    if ids[0] & ids[1]:
        raise SafetyError("The directories overlap through a mount alias")
    rows = []
    blocked = set()
    for rel in sorted(a.keys() | b.keys()):
        x, y = a.get(rel), b.get(rel)
        action = "skip"
        if any(p.as_posix() in blocked for p in Path(rel).parents):
            status = "blocked"
        elif any(e and e.kind in ("special", "link") for e in (x, y)):
            status = "unsupported"
            blocked.add(rel)
        elif any(e and e.kind == "unreadable" for e in (x, y)):
            status = "unreadable"
            blocked.add(rel)
        elif is_leftover(rel, x or y):
            # Never proposed for copying; on the destination it can be removed like an extra.
            status = "leftover"
        elif x and y and x.kind != y.kind:
            status = "type_conflict"
            blocked.add(rel)
        elif x and y:
            equal = x.kind == "dir" or (x.size == y.size and (x.digest == y.digest if thorough else abs(x.sig[4] - y.sig[4]) <= 2_000_000_000))
            status = "same" if equal else "different"
            if not equal:
                action = "copy_right" if mode == "left_to_right" else "copy_left" if mode == "right_to_left" else "skip"
        else:
            status = "left_only" if x else "right_only"
            if mode == "two_way" or (x and mode == "left_to_right") or (y and mode == "right_to_left"):
                action = "copy_right" if x else "copy_left"
        rows.append(Row(rel, status, x, y, action))
    return Plan(left, right, mode, thorough, roots, (a, b), rows, tuple(excludes))


def is_extra(plan, row):
    if plan.mode == "two_way" or row.status not in ("left_only", "right_only", "leftover"):
        return False
    source, target = (row.left, row.right) if plan.mode == "left_to_right" else (row.right, row.left)
    return source is None and target is not None


def validate_actions(plan):
    seen = set()
    lookup = {r.path: r for r in plan.rows}
    for row in plan.rows:
        if row.path in seen:
            raise SafetyError("Duplicate operation")
        seen.add(row.path)
        if row.action == "skip":
            continue
        if row.status == "same" or row.status in BLOCKED:
            raise SafetyError(f"Blocked operation: {row.path}")
        if row.action in ("isolate", "delete"):
            if not is_extra(plan, row):
                raise SafetyError("Only destination-only entries can be removed")
            source_entries = plan.entries[0 if plan.mode == "left_to_right" else 1]
            if not any(e.kind == "file" and not is_leftover(path, e) for path, e in source_entries.items()):
                raise SafetyError("Source contains no regular files. Destination cleanup is blocked; check the source and its mount")
            target_root, entry = (plan.right, row.right) if plan.mode == "left_to_right" else (plan.left, row.left)
            if entry.kind == "dir":
                with parent_fd(target_root, row.path) as (fd, name):
                    with disk.directory(name, fd) as child_fd:
                        with os.scandir(child_fd) as children:
                            for child in children:
                                child_path = row.path + "/" + child.name
                                if child_path not in lookup or lookup[child_path].action not in ("isolate", "delete"):
                                    raise SafetyError(f"Directory contains unselected, excluded or unsupported items: {row.path}")
        elif row.action in ("copy_left", "copy_right"):
            if (row.action == "copy_left" and plan.mode == "left_to_right") or (row.action == "copy_right" and plan.mode == "right_to_left"):
                raise SafetyError("The leading directory is protected")
            if row.status == "leftover":
                raise SafetyError(f"An unfinished temporary copy cannot be copied: {row.path}")
            entry = row.right if row.action == "copy_left" else row.left
            if entry is None or entry.kind not in ("file", "dir"):
                raise SafetyError(f"Invalid copy source: {row.path}")
            target_entries = plan.entries[0 if row.action == "copy_left" else 1]
            for parent in Path(row.path).parents:
                key = parent.as_posix()
                if key != "." and key not in target_entries:
                    if key not in lookup or lookup[key].action != row.action:
                        raise SafetyError(f"Enable the parent directory copy first: {key}")
        else:
            raise SafetyError("Unknown action")


def revalidate(plan, cancel=None):
    roots_valid(plan.left, plan.right)
    if plan.roots != (signature(plan.left.stat()), signature(plan.right.stat())):
        raise SafetyError("A root changed or was disconnected. Scan again")
    for root, expected in zip((plan.left, plan.right), plan.entries):
        current = scan(root, False, plan.excludes, cancel)
        if os.name == "nt":
            current = disk.align_names(expected, current, root)
        if current.keys() != expected.keys() or any(entry_changed(expected[p], current[p]) for p in current):
            raise SafetyError("Files changed after comparison. Scan again")


def _expect(root, rel, expected):
    current = inspect(root, rel)
    if (signature(current) if current else None) != (expected.sig if expected else None):
        raise SafetyError(f"Changed since scan: {rel}")


def _root_identity(plan):
    for root, old in zip((plan.left, plan.right), plan.roots):
        st = root.stat()
        if (st.st_dev, st.st_ino) != old[:2]:
            raise SafetyError("A directory was replaced or a drive disconnected")


def _copy(root, destination, rel, source, target, archive, cancel, progress=None):
    _expect(root, rel, source)
    _expect(destination, rel, target)
    with parent_fd(root, rel) as (src_parent, src_name), parent_fd(destination, rel) as (dst_parent, dst_name):
        source_fd = disk.open_read(src_parent, src_name)
        temp = ".syncshallot-" + uuid.uuid4().hex + ".tmp"
        created = False
        try:
            if signature(os.fstat(source_fd)) != source.sig:
                raise SafetyError(f"Changed since scan: {rel}")
            output_fd = disk.create_staged(dst_parent, temp)
            created = True
            digest = hashlib.sha256()
            processed = 0
            if progress:
                progress(FileProgress("copy", rel, 0, source.size))
            try:
                while True:
                    checkpoint(cancel)
                    chunk = os.read(source_fd, 1024 * 1024)
                    if not chunk:
                        break
                    digest.update(chunk)
                    processed += len(chunk)
                    view = memoryview(chunk)
                    while view:
                        view = view[os.write(output_fd, view):]
                    if progress:
                        progress(FileProgress("copy", rel, processed, source.size))
                if os.name != "nt":
                    disk.set_metadata(output_fd, source.sig)
                os.fsync(output_fd)
            finally:
                os.close(output_fd)
            if os.name == "nt":
                # Windows finalizes last-write time when the writer closes.
                disk.set_metadata(dst_parent / temp, source.sig)
            if signature(os.fstat(source_fd)) != source.sig or (source.digest and digest.hexdigest() != source.digest):
                raise SafetyError(f"Source changed during copy: {rel}")
            # Read back the staged copy before changing an existing destination.
            verify_fd = disk.open_read(dst_parent, temp)
            try:
                if progress:
                    progress(FileProgress("verify", rel, 0, source.size))
                if hash_fd(verify_fd, cancel, (lambda count: progress(FileProgress("verify", rel, count, source.size))) if progress else None) != digest.hexdigest():
                    raise SafetyError(f"Copy verification failed: {rel}")
            finally:
                os.close(verify_fd)
            checkpoint(cancel)
            _expect(root, rel, source)
            _expect(destination, rel, target)
            if target:
                if archive.path is not None:
                    archive.backup(destination, rel, target, cancel=cancel, progress=progress)
                    _expect(destination, rel, target)
                disk.replace(dst_parent, temp, dst_name)
            else:
                install_new(dst_parent, temp, dst_name)
            created = False
            disk.sync_directory(dst_parent)
        finally:
            os.close(source_fd)
            if created:
                disk.remove_staged(dst_parent, temp)


def validate_recovery_folder(base, plan):
    """Check the configured recovery location, including a real, disposable write probe."""
    _root_identity(plan)
    return validate_recovery_storage(base, (plan.left, plan.right), plan.roots, plan.entries)


def validate_recovery_storage(base, roots, signatures, snapshots):
    """Shared recovery-path safeguards for synchronization and single-folder deduplication."""
    requested = str(base)
    try:
        if not str(base).strip():
            raise SafetyError("Choose a recovery folder outside both directories")
        base = Path(base).expanduser().absolute()
        requested = str(base)
        resolved = base.resolve()
        for root in roots:
            if resolved == root or root in resolved.parents or resolved in root.parents:
                raise SafetyError("Recovery folder must be outside both selected directories")
        # Refuse symlink ancestors, including the base itself.
        for part in (base, *base.parents):
            if part.is_symlink() or (os.name == "nt" and part.exists() and
                                     part.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                raise SafetyError("Recovery folder must not use symbolic links")
        # Detect a base mounted inside one of the selected directory trees by alias.
        protected = {s[:2] for s in signatures}
        protected |= {e.sig[:2] for entries in snapshots for e in entries.values() if e.kind == "dir"}
        for parent in (base, *base.parents):
            try:
                info = parent.stat()
            except FileNotFoundError:
                continue
            if (info.st_dev, info.st_ino) in protected:
                raise SafetyError("Recovery folder overlaps a selected directory through a mount")
        base.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.TemporaryFile(dir=base, prefix=".syncshallot-check-") as probe:
            probe.write(b"SyncShallot recovery storage check")
            probe.flush()
            os.fsync(probe.fileno())
        return base
    except (OSError, SafetyError) as error:
        raise RecoveryFolderError(requested, error) from error


class NoArchive:
    """Used when recovery copies are switched off: no run directory, journal or copies."""
    path = None

    def record(self, **values):
        pass

    def backup(self, *args, **kwargs):
        raise SafetyError("Recovery copies are switched off")

    def close(self):
        pass


class Archive:
    """Private, unique run directory outside both selected roots; JSONL recovery log."""
    def __init__(self, base, plan):
        base = validate_recovery_folder(base, plan)
        self.path = base / plan.run_id
        self.plan = plan
        self.log = None
        try:
            self.path.mkdir(mode=0o700)
            self.log = open(self.path / "journal.jsonl", "x", encoding="utf-8")
            self.record(event="start", left=str(plan.left), right=str(plan.right), mode=plan.mode)
        except OSError as error:
            if self.log is not None:
                try:
                    self.log.close()
                except OSError:
                    pass
            raise RecoveryFolderError(base, error) from error

    def record(self, **values):
        self.log.write(json.dumps(values, ensure_ascii=True) + "\n")
        self.log.flush()
        os.fsync(self.log.fileno())

    def backup(self, root, rel, entry, category="overwritten", cancel=None, progress=None):
        side = "left" if root == self.plan.left else "right"
        destination = self.path / category / side / rel
        destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.record(event="backup_pending", original=str(root / rel), recovery=str(destination))
        _copy_backup(root, rel, entry, destination, cancel, progress,
                     "isolate" if category == "isolated" else "backup")
        self.record(event="backup_complete", original=str(root / rel), recovery=str(destination))

    def close(self):
        self.log.close()


def _copy_backup(root, rel, entry, destination, cancel=None, progress=None, phase="backup"):
    # A recovery copy is made and verified before the original can be changed.
    _expect(root, rel, entry)
    with parent_fd(root, rel) as (parent, name):
        fd = disk.open_read(parent, name)
        try:
            if signature(os.fstat(fd)) != entry.sig:
                raise SafetyError(f"Changed before backup: {rel}")
            digest = hashlib.sha256()
            processed = 0
            if progress:
                progress(FileProgress(phase, rel, 0, entry.size))
            with open(destination, "xb") as out:
                while block := os.read(fd, 1024 * 1024):
                    checkpoint(cancel)
                    digest.update(block)
                    out.write(block)
                    processed += len(block)
                    if progress:
                        progress(FileProgress(phase, rel, processed, entry.size))
                out.flush()
                os.fsync(out.fileno())
            if signature(os.fstat(fd)) != entry.sig:
                raise SafetyError(f"Changed during backup: {rel}")
            with open(destination, "rb") as verify:
                if progress:
                    progress(FileProgress("verify", rel, 0, entry.size))
                if hash_fd(verify.fileno(), cancel, (lambda count: progress(FileProgress("verify", rel, count, entry.size))) if progress else None) != digest.hexdigest():
                    raise SafetyError(f"Recovery copy verification failed: {rel}")
            os.utime(destination, ns=(entry.sig[4], entry.sig[4]))
            os.chmod(destination, stat.S_IMODE(entry.sig[2]) & 0o777)
        finally:
            os.close(fd)
    _expect(root, rel, entry)


def _space_check(plan, selected, recovery_base):
    """Budget complete staged copies and recovery data on each filesystem before anything is created."""
    required = {}
    locations = {}

    def need(path, size):
        device = path.stat().st_dev
        locations.setdefault(device, path)
        required[device] = required.get(device, 0) + size

    for row in selected:
        if row.action.startswith("copy_"):
            src, dst, target = (row.left, plan.right, row.right) if row.action == "copy_right" else (row.right, plan.left, row.left)
            if src.kind == "file":
                need(dst, src.size)
            if target and target.kind == "file" and recovery_base is not None:
                need(recovery_base, target.size)
        elif row.action == "isolate":
            entry = row.right if plan.mode == "left_to_right" else row.left
            if entry.kind == "file":
                need(recovery_base, entry.size)
    recovery_device = recovery_base.stat().st_dev if recovery_base is not None else None
    for device, size in required.items():
        if shutil.disk_usage(locations[device]).free < size + 1024 * 1024:
            if device == recovery_device:
                raise RecoverySpaceError(recovery_base, size)
            raise SafetyError(f"Insufficient free space: {locations[device]} (need at least {size} bytes plus reserve)")


def execute(plan, recovery_base, cancel=None, progress=None, allow_permanent_delete=False, allow_left_changes=False):
    """Run the selected actions. recovery_base None switches recovery copies off: overwrites are
    then final and isolation is refused. An empty string is still an error, never a silent opt-out."""
    validate_actions(plan)
    if plan.mode != "left_to_right" and not allow_left_changes:
        raise SafetyError("Left-side protection must be explicitly unlocked")
    if any(r.action == "delete" for r in plan.rows) and not allow_permanent_delete:
        raise SafetyError("Permanent deletion needs explicit confirmation")
    selected = [r for r in plan.rows if r.action != "skip"]
    if not selected:
        raise SafetyError("No actions selected")
    if recovery_base is None and any(r.action == "isolate" for r in selected):
        raise SafetyError("Isolation needs a recovery folder")
    if progress:
        progress(0, len(selected), FileProgress("check", ""))
    checkpoint(cancel)
    if recovery_base is not None:
        recovery_base = validate_recovery_folder(recovery_base, plan)
    else:
        _root_identity(plan)
    revalidate(plan, cancel)
    _space_check(plan, selected, recovery_base)
    # Create directories first, files next, removals deepest first.
    copies = [r for r in selected if r.action.startswith("copy_")]
    copies.sort(key=lambda r: (len(Path(r.path).parts), r.path))
    removals = sorted((r for r in selected if r.action in ("isolate", "delete")), key=lambda r: -len(Path(r.path).parts))
    archive = Archive(recovery_base, plan) if recovery_base is not None else NoArchive()
    completed = 0
    try:
        for row in copies + removals:
            checkpoint(cancel)
            _root_identity(plan)
            archive.record(event="operation_pending", path=row.path, action=row.action)
            if row.action.startswith("copy_"):
                src, dst, entry, target = (plan.left, plan.right, row.left, row.right) if row.action == "copy_right" else (plan.right, plan.left, row.right, row.left)
                if entry.kind == "dir":
                    # Existing directory timestamps change as children are copied.
                    if target is None:
                        _expect(src, row.path, entry)
                        with parent_fd(dst, row.path) as (fd, name):
                            disk.mkdir(fd, name, stat.S_IMODE(entry.sig[2]) | 0o700)
                else:
                    _copy(src, dst, row.path, entry, target, archive, cancel,
                          (lambda text: progress(completed, len(selected), text)) if progress else None)
            else:
                dst, entry = (plan.right, row.right) if plan.mode == "left_to_right" else (plan.left, row.left)
                if entry.kind == "dir":
                    current = inspect(dst, row.path)
                    if current is None or (current.st_dev, current.st_ino) != entry.sig[:2] or not stat.S_ISDIR(current.st_mode):
                        raise SafetyError(f"Directory changed: {row.path}")
                    # rmdir refuses to remove unselected, excluded or new children.
                    with parent_fd(dst, row.path) as (fd, name):
                        disk.rmdir(fd, name)
                else:
                    _expect(dst, row.path, entry)
                    if row.action == "isolate":
                        archive.backup(dst, row.path, entry, "isolated", cancel,
                                       (lambda detail: progress(completed, len(selected), detail)) if progress else None)
                    _expect(dst, row.path, entry)
                    with parent_fd(dst, row.path) as (fd, name):
                        disk.unlink(fd, name)
            completed += 1
            archive.record(event="operation_complete", path=row.path, action=row.action)
            if progress:
                progress(completed, len(selected), row.path)
        archive.record(event="finished", completed=completed)
        return {"completed": completed, "recovery": str(archive.path) if archive.path else ""}
    except BaseException as error:
        try:
            archive.record(event="stopped", completed=completed, error=str(error))
        except OSError:
            # A full or disconnected recovery drive must not hide the original error.
            pass
        detail = f"{error}\nCompleted: {completed}/{len(selected)}"
        if archive.path:
            detail += f"\nRecovery: {archive.path}"
        raise SafetyError(detail) from error
    finally:
        try:
            archive.close()
        except OSError:
            # Closing retries a failed flush; every record was already synced or reported.
            pass
