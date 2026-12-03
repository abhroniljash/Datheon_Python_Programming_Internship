"""Automated File Organizer & Cleanup Utility.

Scans a target directory (or directory tree) using ``os.scandir()``,
categorizes files by extension into dynamically created subfolders
(``Documents``, ``Images``, ``Videos``, ``Archives``, ``Code``), and
safely relocates them using ``shutil.move()`` with collision resolution
and permission error handling.
"""

from __future__ import annotations

import argparse
import logging
import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

EXTENSION_MAP: Dict[str, str] = {
    # Documents
    ".pdf": "Documents",
    ".doc": "Documents",
    ".docx": "Documents",
    ".txt": "Documents",
    ".rtf": "Documents",
    ".odt": "Documents",
    ".xls": "Documents",
    ".xlsx": "Documents",
    ".csv": "Documents",
    ".ppt": "Documents",
    ".pptx": "Documents",
    ".md": "Documents",
    ".epub": "Documents",
    # Images
    ".jpg": "Images",
    ".jpeg": "Images",
    ".png": "Images",
    ".gif": "Images",
    ".bmp": "Images",
    ".svg": "Images",
    ".webp": "Images",
    ".ico": "Images",
    ".tif": "Images",
    ".tiff": "Images",
    ".heic": "Images",
    # Videos
    ".mp4": "Videos",
    ".mkv": "Videos",
    ".avi": "Videos",
    ".mov": "Videos",
    ".wmv": "Videos",
    ".flv": "Videos",
    ".webm": "Videos",
    ".m4v": "Videos",
    ".mpeg": "Videos",
    ".mpg": "Videos",
    # Archives
    ".zip": "Archives",
    ".rar": "Archives",
    ".7z": "Archives",
    ".tar": "Archives",
    ".gz": "Archives",
    ".bz2": "Archives",
    ".xz": "Archives",
    ".tgz": "Archives",
    ".iso": "Archives",
    # Code
    ".py": "Code",
    ".js": "Code",
    ".ts": "Code",
    ".jsx": "Code",
    ".tsx": "Code",
    ".html": "Code",
    ".css": "Code",
    ".scss": "Code",
    ".json": "Code",
    ".xml": "Code",
    ".yaml": "Code",
    ".yml": "Code",
    ".java": "Code",
    ".c": "Code",
    ".cpp": "Code",
    ".h": "Code",
    ".hpp": "Code",
    ".cs": "Code",
    ".go": "Code",
    ".rs": "Code",
    ".php": "Code",
    ".rb": "Code",
    ".sh": "Code",
    ".ps1": "Code",
    ".sql": "Code",
}

CATEGORY_FOLDERS: Set[str] = set(EXTENSION_MAP.values()) | {"Others"}
IGNORED_DIR_NAMES: Set[str] = {".git", ".hg", ".svn", "__pycache__", ".venv", "venv", "node_modules"}
DEFAULT_EXCLUDED_FILES: Set[Path] = {Path(__file__).resolve()}
MAX_COLLISION_ATTEMPTS = 10_000


@dataclass
class OrganizationSummary:
    """Tracks metrics and outcomes for a file organization run."""

    target_dir: Path
    dry_run: bool = False
    recursive: bool = False
    total_scanned: int = 0
    total_relocated: int = 0
    collisions_resolved: int = 0
    skipped: int = 0
    errors: int = 0
    empty_dirs_removed: int = 0
    category_counts: Dict[str, int] = field(default_factory=dict)
    error_messages: List[str] = field(default_factory=list)

    def record_relocation(self, category: str, had_collision: bool) -> None:
        self.total_relocated += 1
        self.category_counts[category] = self.category_counts.get(category, 0) + 1
        if had_collision:
            self.collisions_resolved += 1

    def record_error(self, message: str) -> None:
        self.errors += 1
        self.error_messages.append(message)


def configure_logging(verbose: bool = False, log_file: Optional[Path] = None) -> logging.Logger:
    """Create and configure the logger for console and optional file output."""
    logger = logging.getLogger("file_organizer")
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    for existing in logger.handlers:
        existing.close()
    logger.handlers.clear()
    logger.propagate = False

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG if verbose else logging.INFO)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def resolve_collision(
    dest_path: Path,
    start_index: int = 1,
    reserved_paths: Optional[Set[Path]] = None,
) -> tuple[Path, bool]:
    """Return a non-colliding destination path by appending `` (n)`` if needed."""
    reserved = reserved_paths or set()
    if not dest_path.exists() and dest_path not in reserved:
        return dest_path, False

    stem = dest_path.stem
    suffix = dest_path.suffix
    parent = dest_path.parent

    for counter in range(start_index, start_index + MAX_COLLISION_ATTEMPTS):
        candidate = parent / f"{stem} ({counter}){suffix}"
        if not candidate.exists() and candidate not in reserved:
            return candidate, True

    raise FileExistsError(f"Could not resolve naming collision for '{dest_path.name}' after {MAX_COLLISION_ATTEMPTS} attempts.")


def get_category(
    file_path: Path,
    extension_map: Dict[str, str],
    include_others: bool = False,
) -> Optional[str]:
    """Determine the target category folder for a file based on its extension."""
    ext = file_path.suffix.lower()
    if ext in extension_map:
        return extension_map[ext]
    if include_others:
        return "Others"
    return None


def _iter_files_with_scandir(
    root_dir: Path,
    recursive: bool,
    category_names: Set[str],
    logger: logging.Logger,
    summary: OrganizationSummary,
    _is_root: bool = True,
) -> Iterable[Path]:
    """Yield file paths in ``root_dir`` using ``os.scandir()`` safely."""
    try:
        with os.scandir(root_dir) as entries:
            entry_list = list(entries)
    except PermissionError as exc:
        msg = f"Permission denied scanning directory '{root_dir}': {exc}"
        logger.error(msg)
        summary.record_error(msg)
        return
    except OSError as exc:
        msg = f"OS error scanning directory '{root_dir}': {exc}"
        logger.error(msg)
        summary.record_error(msg)
        return

    for entry in entry_list:
        entry_path = Path(entry.path)
        try:
            if entry.is_symlink():
                logger.debug("Skipping symbolic link: %s", entry_path)
                summary.total_scanned += 1
                summary.skipped += 1
                continue

            if entry.is_file(follow_symlinks=False):
                yield entry_path
            elif entry.is_dir(follow_symlinks=False) and recursive:
                if entry.name in IGNORED_DIR_NAMES or entry.name.startswith("."):
                    logger.debug("Skipping ignored directory: %s", entry_path)
                    continue
                if _is_root and entry.name in category_names:
                    logger.debug("Skipping existing category directory: %s", entry_path)
                    continue
                yield from _iter_files_with_scandir(
                    entry_path,
                    recursive=True,
                    category_names=category_names,
                    logger=logger,
                    summary=summary,
                    _is_root=False,
                )
        except PermissionError as exc:
            msg = f"Permission denied inspecting '{entry_path}': {exc}"
            logger.error(msg)
            summary.record_error(msg)
        except OSError as exc:
            msg = f"OS error inspecting '{entry_path}': {exc}"
            logger.error(msg)
            summary.record_error(msg)


def _cleanup_empty_dirs(
    root_dir: Path,
    category_names: Set[str],
    dry_run: bool,
    logger: logging.Logger,
    summary: OrganizationSummary,
) -> None:
    """Remove empty non-category subdirectories inside ``root_dir`` bottom-up."""
    def _walk_and_clean(current_dir: Path, is_root: bool) -> None:
        try:
            with os.scandir(current_dir) as entries:
                subdirs = [
                    Path(e.path)
                    for e in entries
                    if e.is_dir(follow_symlinks=False)
                    and e.name not in IGNORED_DIR_NAMES
                    and not e.name.startswith(".")
                    and not (is_root and e.name in category_names)
                ]
        except (PermissionError, OSError) as exc:
            msg = f"Could not inspect directory '{current_dir}' during cleanup: {exc}"
            logger.error(msg)
            summary.record_error(msg)
            return

        for subdir in subdirs:
            _walk_and_clean(subdir, is_root=False)
            try:
                with os.scandir(subdir) as check_entries:
                    is_empty = next(check_entries, None) is None
                if is_empty:
                    if dry_run:
                        logger.info("[DRY-RUN] Would remove empty directory: %s", subdir)
                    else:
                        subdir.rmdir()
                        logger.info("Removed empty directory: %s", subdir)
                    summary.empty_dirs_removed += 1
            except PermissionError as exc:
                msg = f"Permission denied removing directory '{subdir}': {exc}"
                logger.error(msg)
                summary.record_error(msg)
            except OSError as exc:
                msg = f"Could not remove directory '{subdir}': {exc}"
                logger.error(msg)
                summary.record_error(msg)

    _walk_and_clean(root_dir, is_root=True)


def _move_file_safely(
    source_path: Path,
    dest_dir: Path,
    dry_run: bool,
    logger: logging.Logger,
    reserved_paths: Optional[Set[Path]] = None,
) -> tuple[bool, bool, Optional[Path], Optional[str]]:
    """Move ``source_path`` into ``dest_dir``, handling collisions and OS errors.

    Returns ``(moved, had_collision, final_dest, error_message)``.
    """
    initial_dest = dest_dir / source_path.name
    try:
        target_dest, had_collision = resolve_collision(initial_dest, reserved_paths=reserved_paths)
    except FileExistsError as exc:
        return False, False, None, str(exc)

    if dry_run:
        if reserved_paths is not None:
            reserved_paths.add(target_dest)
        return True, had_collision, target_dest, None

    try:
        if not dest_dir.exists():
            try:
                dest_dir.mkdir(parents=True, exist_ok=True)
            except FileExistsError:
                pass
    except PermissionError as exc:
        return False, False, None, f"Permission denied creating folder '{dest_dir}': {exc}"
    except OSError as exc:
        return False, False, None, f"Failed creating folder '{dest_dir}': {exc}"

    local_reserved = set(reserved_paths) if reserved_paths is not None else set()
    attempt_index = 1
    while attempt_index <= MAX_COLLISION_ATTEMPTS:
        try:
            shutil.move(str(source_path), str(target_dest))
            return True, had_collision, target_dest, None
        except FileExistsError:
            had_collision = True
            local_reserved.add(target_dest)
            try:
                target_dest, _ = resolve_collision(
                    initial_dest,
                    start_index=attempt_index,
                    reserved_paths=local_reserved,
                )
            except FileExistsError as exc:
                return False, had_collision, None, str(exc)
            attempt_index += 1
        except PermissionError as exc:
            return False, had_collision, None, f"Permission denied moving '{source_path}': {exc}"
        except OSError as exc:
            return False, had_collision, None, f"Failed moving '{source_path}': {exc}"

    return False, had_collision, None, f"Exceeded collision retries moving '{source_path}'."


def organize_directory(
    target_dir: Path | str,
    *,
    extension_map: Optional[Dict[str, str]] = None,
    recursive: bool = False,
    dry_run: bool = False,
    include_others: bool = False,
    cleanup_empty: bool = False,
    excluded_files: Optional[Set[Path]] = None,
    logger: Optional[logging.Logger] = None,
) -> OrganizationSummary:
    """Organize files in ``target_dir`` into category subfolders."""
    active_logger = logger or logging.getLogger("file_organizer")
    active_map = extension_map if extension_map is not None else EXTENSION_MAP
    resolved_target = Path(target_dir).expanduser().resolve()

    if not resolved_target.exists():
        raise FileNotFoundError(f"Target directory does not exist: '{resolved_target}'")
    if not resolved_target.is_dir():
        raise NotADirectoryError(f"Target path is not a directory: '{resolved_target}'")

    excluded = {p.resolve() for p in DEFAULT_EXCLUDED_FILES}
    if excluded_files:
        excluded.update(p.resolve() for p in excluded_files)

    category_names = set(active_map.values()) | ({"Others"} if include_others else set())
    summary = OrganizationSummary(
        target_dir=resolved_target,
        dry_run=dry_run,
        recursive=recursive,
    )

    active_logger.info(
        "Starting organization of '%s' (recursive=%s, dry_run=%s, include_others=%s)",
        resolved_target,
        recursive,
        dry_run,
        include_others,
    )

    files_to_process = list(
        _iter_files_with_scandir(
            resolved_target,
            recursive=recursive,
            category_names=category_names,
            logger=active_logger,
            summary=summary,
        )
    )

    reserved_paths: Set[Path] = set()
    for file_path in files_to_process:
        summary.total_scanned += 1
        resolved_file = file_path.resolve()

        if resolved_file in excluded or file_path.name.startswith("."):
            active_logger.debug("Skipping excluded or hidden file: %s", file_path)
            summary.skipped += 1
            continue

        category = get_category(file_path, active_map, include_others=include_others)
        if category is None:
            active_logger.debug("Skipping unmapped extension '%s': %s", file_path.suffix, file_path)
            summary.skipped += 1
            continue

        dest_dir = resolved_target / category
        moved, had_collision, final_dest, err_msg = _move_file_safely(
            file_path,
            dest_dir,
            dry_run=dry_run,
            logger=active_logger,
            reserved_paths=reserved_paths if dry_run else None,
        )

        if moved and final_dest is not None:
            summary.record_relocation(category, had_collision)
            prefix = "[DRY-RUN] Would move" if dry_run else "Moved"
            collision_note = " (renamed to avoid collision)" if had_collision else ""
            active_logger.info(
                "%s '%s' -> '%s'%s",
                prefix,
                file_path.relative_to(resolved_target),
                final_dest.relative_to(resolved_target),
                collision_note,
            )
        elif err_msg:
            active_logger.error(err_msg)
            summary.record_error(err_msg)

    if cleanup_empty and recursive:
        _cleanup_empty_dirs(
            resolved_target,
            category_names=category_names,
            dry_run=dry_run,
            logger=active_logger,
            summary=summary,
        )

    return summary


def format_summary(summary: OrganizationSummary) -> str:
    """Format an ``OrganizationSummary`` into a readable terminal report."""
    mode = "DRY-RUN" if summary.dry_run else "LIVE"
    scope = "Recursive" if summary.recursive else "Top-Level"
    divider = "=" * 54
    lines = [
        "",
        divider,
        f"  FILE ORGANIZATION SUMMARY ({mode} | {scope})",
        divider,
        f"  Target Directory     : {summary.target_dir}",
        f"  Total Files Scanned  : {summary.total_scanned}",
        f"  Total Files Relocated: {summary.total_relocated}",
        f"  Collisions Resolved  : {summary.collisions_resolved}",
        f"  Files Skipped        : {summary.skipped}",
        f"  Errors Encountered   : {summary.errors}",
    ]

    if summary.empty_dirs_removed:
        lines.append(f"  Empty Dirs Removed   : {summary.empty_dirs_removed}")

    if summary.category_counts:
        lines.append("-" * 54)
        lines.append("  Relocated by Category:")
        for category in sorted(summary.category_counts):
            lines.append(f"    - {category:<14} : {summary.category_counts[category]}")

    lines.append(divider)
    return "\n".join(lines)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Organize files in a directory by extension into category subfolders.",
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=".",
        help="Target directory to organize (defaults to current directory).",
    )
    parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help="Recursively scan and organize subdirectories.",
    )
    parser.add_argument(
        "-n",
        "--dry-run",
        action="store_true",
        help="Preview changes without moving any files or creating folders.",
    )
    parser.add_argument(
        "--include-others",
        action="store_true",
        help="Move files with unrecognized extensions into an 'Others' subfolder.",
    )
    parser.add_argument(
        "--cleanup-empty",
        action="store_true",
        help="Remove empty subdirectories after recursive organization.",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=None,
        help="Optional path to write detailed log output.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable debug-level logging.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entry point."""
    args = parse_args(argv)
    logger = configure_logging(verbose=args.verbose, log_file=args.log_file)
    excluded = {args.log_file} if args.log_file is not None else set()

    try:
        summary = organize_directory(
            args.target,
            recursive=args.recursive,
            dry_run=args.dry_run,
            include_others=args.include_others,
            cleanup_empty=args.cleanup_empty,
            excluded_files=excluded,
            logger=logger,
        )
    except (FileNotFoundError, NotADirectoryError) as exc:
        logger.error(str(exc))
        return 1
    finally:
        for handler in list(logger.handlers):
            handler.close()
            logger.removeHandler(handler)

    print(format_summary(summary))
    return 1 if summary.errors > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
