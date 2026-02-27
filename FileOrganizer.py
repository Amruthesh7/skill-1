"""
Intelligent File Organizer & Data Processing Automation System
=============================================================

Enhanced version of the original FileOrganizer script.

Features
--------
- Asks user for a target directory at runtime and validates it.
- Classifies files into configurable categories.
- Automatically creates destination folders per category.
- Safely moves files and renames on conflict using a timestamp suffix.
- Logs all actions and errors to a log file.
- Generates a Pandas-based CSV report (report.csv).
- Prints a concise console summary at the end.

This script is designed to be:
- Python 3 compatible
- Modular and readable
- Easy to extend with new categories or behaviours
"""

from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import sys

import pandas as pd


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Mapping from category name to list of file extensions (lowercase, with dot)
FILE_CATEGORIES: Dict[str, List[str]] = {
    "Images": [".jpg", ".jpeg", ".png", ".gif", ".bmp"],
    "Documents": [".pdf", ".docx", ".txt", ".pptx"],
    "Spreadsheets": [".csv", ".xlsx"],
    "Videos": [".mp4", ".mkv", ".avi"],
    "Audio": [".mp3", ".wav"],
    "Archives": [".zip", ".rar", ".tar"],
    "Code": [".py", ".java", ".js"],
}

OTHERS_CATEGORY = "Others"
REPORT_FILE_NAME = "report.csv"
LOG_FILE_NAME = "file_organizer.log"


@dataclass
class FileRecord:
    """Structure representing a single processed file for reporting."""

    file_name: str
    category: str
    original_path: str
    new_path: str
    file_size_kb: float
    date_modified: str


# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

def setup_logging(log_path: Path) -> None:
    """Configure logging to both file and console."""
    log_path.parent.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(log_path, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


# ---------------------------------------------------------------------------
# Core functionality
# ---------------------------------------------------------------------------

def get_target_directory_from_user() -> Path:
    """
    Prompt user for a directory path and validate its existence.

    Returns
    -------
    Path
        Validated target directory as a Path object.
    """
    while True:
        user_input = input("Enter the folder path to organize: ").strip('"').strip()

        if not user_input:
            print("Path cannot be empty. Please try again.")
            continue

        target = Path(user_input).expanduser()
        if not target.exists():
            print(f"Error: The path '{target}' does not exist. Please try again.")
            continue

        if not target.is_dir():
            print(f"Error: The path '{target}' is not a directory. Please try again.")
            continue

        return target


def classify_file(path: Path) -> str:
    """
    Determine the category of a file based on its extension.

    Parameters
    ----------
    path : Path
        File path to classify.

    Returns
    -------
    str
        Category name.
    """
    ext = path.suffix.lower()
    for category, extensions in FILE_CATEGORIES.items():
        if ext in extensions:
            return category
    return OTHERS_CATEGORY


def ensure_category_folder(base_dir: Path, category: str) -> Path:
    """
    Ensure that the folder for a given category exists under base_dir.

    Parameters
    ----------
    base_dir : Path
        Directory where category folders are created.
    category : str
        Category name.

    Returns
    -------
    Path
        Path to the category folder.
    """
    dest_dir = base_dir / category
    dest_dir.mkdir(exist_ok=True)
    return dest_dir


def generate_unique_destination(dest_dir: Path, file_name: str) -> Path:
    """
    Generate a unique destination path inside dest_dir.

    If a file with the same name already exists, append a timestamp suffix
    before the extension.

    Parameters
    ----------
    dest_dir : Path
        Destination directory.
    file_name : str
        Original file name.

    Returns
    -------
    Path
        Unique destination path.
    """
    candidate = dest_dir / file_name
    if not candidate.exists():
        return candidate

    stem = candidate.stem
    suffix = candidate.suffix
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    new_name = f"{stem}_{timestamp}{suffix}"
    return dest_dir / new_name


def move_file_safely(src: Path, dest_dir: Path) -> Tuple[Optional[Path], Optional[str]]:
    """
    Move a file to the destination directory, handling name conflicts.

    Parameters
    ----------
    src : Path
        Source file path.
    dest_dir : Path
        Destination directory.

    Returns
    -------
    (Path | None, str | None)
        Tuple of (new_path, error_message). On success, error_message is None.
    """
    try:
        dest_path = generate_unique_destination(dest_dir, src.name)
        shutil.move(str(src), str(dest_path))
        logging.info("Moved '%s' -> '%s'", src, dest_path)
        return dest_path, None
    except Exception as exc:  # noqa: BLE001
        logging.error("Failed to move '%s' -> '%s': %s", src, dest_dir, exc)
        return None, str(exc)


def collect_file_metadata(src: Path, category: str, new_path: Optional[Path]) -> FileRecord:
    """
    Create a FileRecord entry for the given file.

    Parameters
    ----------
    src : Path
        Original file path.
    category : str
        Category assigned to the file.
    new_path : Path | None
        New path after move (or None if move failed).

    Returns
    -------
    FileRecord
        Metadata record suitable for reporting.
    """
    try:
        stat = src.stat()
        file_size_kb = round(stat.st_size / 1024.0, 2)
        modified_time = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    except FileNotFoundError:
        # If the file has already been moved, get stats from new_path.
        if new_path and new_path.exists():
            stat = new_path.stat()
            file_size_kb = round(stat.st_size / 1024.0, 2)
            modified_time = datetime.fromtimestamp(stat.st_mtime).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
        else:
            file_size_kb = 0.0
            modified_time = ""

    return FileRecord(
        file_name=src.name,
        category=category,
        original_path=str(src),
        new_path=str(new_path) if new_path else "",
        file_size_kb=file_size_kb,
        date_modified=modified_time,
    )


def generate_report(records: List[FileRecord], report_path: Path) -> None:
    """
    Generate a CSV report from collected file records using pandas.

    Parameters
    ----------
    records : list[FileRecord]
        Collected records for each processed file.
    report_path : Path
        Target path for the CSV report.
    """
    if not records:
        logging.info("No files processed, skipping report generation.")
        return

    data = [
        {
            "File Name": r.file_name,
            "Category": r.category,
            "Original Path": r.original_path,
            "New Path": r.new_path,
            "File Size (KB)": r.file_size_kb,
            "Date Modified": r.date_modified,
        }
        for r in records
    ]

    df = pd.DataFrame(data)
    df.to_csv(report_path, index=False, encoding="utf-8")
    logging.info("Report generated at '%s'", report_path)


def print_console_summary(records: List[FileRecord]) -> None:
    """
    Print a summary of the organization process to the console.

    Parameters
    ----------
    records : list[FileRecord]
        Processed file records.
    """
    total_files = len(records)
    total_size_kb = sum(r.file_size_kb for r in records)

    # Files per category
    per_category: Dict[str, int] = {}
    for r in records:
        per_category[r.category] = per_category.get(r.category, 0) + 1

    print("\n=== File Organization Summary ===")
    print(f"Total files processed: {total_files}")
    print("Files per category:")
    for category, count in sorted(per_category.items()):
        print(f"  - {category}: {count}")
    print(f"Total size organized: {round(total_size_kb, 2)} KB")


def organize_directory(target_dir: Path) -> None:
    """
    Organize the files in the given directory according to configured categories.

    Parameters
    ----------
    target_dir : Path
        Directory to organize.
    """
    logging.info("Starting organization for directory: %s", target_dir)
    records: List[FileRecord] = []

    for entry in os.scandir(target_dir):
        path = Path(entry.path)

        # Skip directories (we only organize top-level files for safety)
        if path.is_dir():
            continue

        category = classify_file(path)
        dest_dir = ensure_category_folder(target_dir, category)

        new_path, error = move_file_safely(path, dest_dir)
        record = collect_file_metadata(path, category, new_path)
        records.append(record)

        if error:
            logging.error("Error processing '%s': %s", path, error)

    # Generate report and console summary
    report_path = target_dir / REPORT_FILE_NAME
    generate_report(records, report_path)
    print_console_summary(records)
    logging.info("Organization complete.")


def main() -> None:
    """Main entry point for the script."""
    # Use the current working directory for logs/report by default.
    cwd = Path.cwd()
    log_path = cwd / LOG_FILE_NAME
    setup_logging(log_path)

    logging.info("Intelligent File Organizer started.")

    try:
        # If a directory path is provided as a command-line argument, use it;
        # otherwise, fall back to interactive input.
        if len(sys.argv) > 1:
            candidate = Path(sys.argv[1]).expanduser()
            if not candidate.exists():
                print(f"Error: The path '{candidate}' does not exist.")
                logging.error("Provided path does not exist: %s", candidate)
                return
            if not candidate.is_dir():
                print(f"Error: The path '{candidate}' is not a directory.")
                logging.error("Provided path is not a directory: %s", candidate)
                return
            target_dir = candidate
        else:
            target_dir = get_target_directory_from_user()

        organize_directory(target_dir)
    except KeyboardInterrupt:
        print("\nOperation cancelled by user.")
        logging.warning("Operation cancelled by user via KeyboardInterrupt.")
    except Exception as exc:  # noqa: BLE001
        print(f"An unexpected error occurred: {exc}")
        logging.exception("Unexpected error: %s", exc)
    finally:
        logging.info("Intelligent File Organizer finished.")


if __name__ == "__main__":
    main()
