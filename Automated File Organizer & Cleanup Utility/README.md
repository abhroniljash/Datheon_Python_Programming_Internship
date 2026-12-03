# Automated File Organizer & Cleanup Utility

An autonomous Python 3 utility (`organizer.py`) built with `os`, `shutil`, `pathlib`, and `logging` to organize cluttered directories into category subfolders (`Documents`, `Images`, `Videos`, `Archives`, `Code`, and optionally `Others`).

## Features

- **Fast Directory Scanning:** Traverses files (and optionally subdirectories) using `os.scandir()`.
- **Dynamic Category Creation:** Creates category folders (`Documents`, `Images`, `Videos`, `Archives`, `Code`) on demand only when matching files exist.
- **Collision Resolution:** Automatically renames conflicting files (`filename (1).ext`, `filename (2).ext`, ...) and retries safely if `FileExistsError` occurs during `shutil.move()`.
- **Resilient Error Handling:** Catches `PermissionError` and `OSError` when scanning, creating folders, moving files, or removing empty directories, logging each issue without aborting the run.
- **Dry-Run & Recursive Cleanup:** Supports `--dry-run` previews, `--recursive` directory-tree traversal, and `--cleanup-empty` removal of empty subdirectories.
- **Execution Logging & Summary:** Streams timestamped logs (plus optional `--log-file`) and prints a formatted summary of relocated files by category.

## Usage

```bash
# Organize the current directory (top-level only)
python organizer.py

# Organize a specific directory
python organizer.py "C:\Users\YourName\Downloads"

# Preview recursive organization without modifying files
python organizer.py "C:\Users\YourName\Downloads" --recursive --dry-run

# Recursively organize, move unmapped files to Others, clean empty dirs, and save logs
python organizer.py "C:\Users\YourName\Downloads" -r --include-others --cleanup-empty --log-file organizer.log
```

## Running Tests

```bash
python -m unittest -v test_organizer.py
```
