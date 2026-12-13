"""Create and extract bounded, traversal-safe source snapshots for admitted repositories."""
from __future__ import annotations

import argparse
import os
import tarfile
from pathlib import Path, PurePosixPath

MAX_FILES = 200_000
MAX_BYTES = 1_000_000_000


def _safe_name(name: str) -> PurePosixPath:
    value = PurePosixPath(name)
    if value.is_absolute() or not value.parts or any(part in {'', '.', '..'} for part in value.parts):
        raise ValueError('unsafe snapshot path')
    return value


def _safe_link(member: PurePosixPath, link: str) -> None:
    target = PurePosixPath(link)
    if target.is_absolute():
        raise ValueError('absolute snapshot symlink')
    resolved: list[str] = list(member.parent.parts)
    for part in target.parts:
        if part in {'', '.'}:
            continue
        if part == '..':
            if not resolved:
                raise ValueError('snapshot symlink escapes source root')
            resolved.pop()
        else:
            resolved.append(part)


def _members(archive: tarfile.TarFile) -> list[tarfile.TarInfo]:
    members = archive.getmembers()
    if len(members) > MAX_FILES:
        raise ValueError('snapshot file count exceeds limit')
    total = 0
    symlinks: set[PurePosixPath] = set()
    for member in members:
        name = _safe_name(member.name)
        if any(PurePosixPath(*name.parts[:index]) in symlinks
               for index in range(1, len(name.parts))):
            raise ValueError('snapshot entry traverses a symlink')
        if member.isdev() or member.isfifo() or member.islnk():
            raise ValueError('snapshot contains an unsupported special file')
        if member.issym():
            _safe_link(name, member.linkname)
            symlinks.add(name)
        elif not (member.isfile() or member.isdir()):
            raise ValueError('snapshot contains an unsupported entry')
        total += max(0, member.size)
        if total > MAX_BYTES:
            raise ValueError('snapshot bytes exceed limit')
    return members


def create(source: Path, output: Path) -> None:
    source = source.resolve()
    if not source.is_dir():
        raise ValueError('source snapshot root is unavailable')
    count = 0
    total = 0
    with tarfile.open(output, 'w:gz', format=tarfile.PAX_FORMAT) as archive:
        for root, directories, files in os.walk(source, topdown=True, followlinks=False):
            directories.sort()
            files.sort()
            base = Path(root)
            entries = [base / name for name in directories + files]
            for path in entries:
                relative = path.relative_to(source).as_posix()
                _safe_name(relative)
                if path.is_symlink():
                    _safe_link(PurePosixPath(relative), os.readlink(path))
                elif path.is_file():
                    total += path.stat().st_size
                count += 1
                if count > MAX_FILES or total > MAX_BYTES:
                    raise ValueError('source snapshot exceeds bounded inventory')
                archive.add(path, arcname=relative, recursive=False)
    with tarfile.open(output, 'r:gz') as archive:
        _members(archive)


def extract(snapshot: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(snapshot, 'r:gz') as archive:
        members = _members(archive)
        archive.extractall(destination, members=members, filter='data')


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('operation', choices=('create', 'extract'))
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    (create if args.operation == 'create' else extract)(args.source, args.destination)


if __name__ == '__main__':
    main()
