import json
import os
import re
import traceback
from datetime import datetime
from importlib.metadata import EntryPoint
from pathlib import Path

from pydantic import BaseModel, field_validator


def adjust_update_list(
    json_file: Path = None,
    id: str = None,
    bug_fix_commit_hash: str = None,
    bug_fix_info: str = None,
    bug_fix_datetime_isoformat: str = None,
    bug_fix_status: str = None,
    obs: str = None,
):
    json_updates: list[JSONUpdate] = []
    if json_file is not None and json_file.exists():
        with open(json_file, "r", encoding="utf-8") as f:
            updates = json.load(f)
        if isinstance(updates, dict):
            updates = [updates]
        json_updates += [JSONUpdate(**update) for update in updates]
    if id is not None:
        if bug_fix_datetime_isoformat is not None:
            try:
                datetime.fromisoformat(bug_fix_datetime_isoformat)
            except ValueError:
                raise ValueError(
                    "Invalid date format for bug_fix_datetime_isoformat. Please provide"
                    " a valid ISO format date."
                )
        json_updates += [
            JSONUpdate(
                id=id,
                bug_fix_commit_hash=bug_fix_commit_hash,
                bug_fix_info=bug_fix_info,
                bug_fix_datetime_isoformat=bug_fix_datetime_isoformat,
                bug_fix_status=bug_fix_status,
                obs=obs,
            )
        ]
    if not json_updates:
        raise ValueError(
            "Please provide either a JSON file with updates or the parameters for a "
            "single update."
        )
    return json_updates


def pytest_running() -> bool:
    if "PYTEST_CURRENT_TEST" in os.environ:
        return True
    return False


def assert_extension(file_path: str, expected_extension: str) -> Path:
    """Assert that the file has the expected extension.

    Args:
        file_path (str): The path to the file.
        expected_extension (str): The expected file extension (e.g., ".json").

    Raises:
        AssertionError: If the file does not have the expected extension.

    Returns:
        Path: The Path object representing the file.
    """
    path = Path(file_path)
    assert path.suffix == expected_extension, (
        f"File must have {expected_extension} extension."
    )
    return path


def write_json(data: dict | list, path: Path):
    """Write a dictionary or list to a JSON file.

    Args:
        data (dict | list): The data to write to the JSON file.
        path (Path): The path to the JSON file.
    """
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)


class JSONUpdate(BaseModel):
    bug_fix_commit_hash: str | None = None
    bug_fix_info: str | None = None
    bug_fix_datetime_isoformat: str | None = None
    bug_fix_status: str | None = None
    obs: str | None = None
    id: str

    @field_validator("bug_fix_datetime_isoformat")
    @classmethod
    def validate_datetime(cls, v):
        if v is None:
            return v
        try:
            datetime.fromisoformat(v)
        except ValueError:
            raise ValueError(
                "Invalid date format for bug_fix_datetime_isoformat. Please provide"
                " a valid ISO format date."
            )
        return v


def add_where_to_filter(query: str) -> str:
    """Add a WHERE clause to the SQL query if it doesn't already have one.

    Args:
        query (str): The original SQL query.

    Returns:
        str: The modified SQL query with a WHERE clause if it was not already present.
    """
    if "WHERE" not in query:
        query += " WHERE"
    else:
        query += " AND"
    return query


def add_only_unsolved_filter(query: str) -> str:
    """Add a filter to the SQL query to select only unsolved logs.

    Args:
        query (str): The original SQL query.

    Returns:
        str: The modified SQL query with the unsolved logs filter added.
    """
    query = add_where_to_filter(query)
    query += " bug_fix_status IS NOT 'CLOSED'"
    return query


def extract_line_number_from_message_traceback(
    message: str, traceback_obj: traceback.extract_tb
) -> int | None:
    """Extract the line number from a traceback message.

    Args:
        message (str): The traceback message.
        traceback_obj (traceback.extract_tb): The traceback object.

    Returns:
        int | None: The line number if found, otherwise None.
    """
    stack = traceback.extract_tb(traceback_obj)
    if stack:
        last_frame = stack[-1]  # The last item is the point of origin
        return last_frame.lineno
    pattern = r'File "(.*?)", line (\d+), in (.*)'
    matches = re.findall(pattern, str(message))
    return int(matches[-1][1]) if matches else None


def extract_traceback_frame_info(
    traceback_obj: traceback.extract_tb,
) -> dict[str, str | int | None]:
    """Extract the last frame information from a traceback.

    Args:
        traceback_obj (traceback.extract_tb): The traceback object.

    Returns:
        dict[str, str | int | None]: A dictionary with the file path, line number,
        and function name from the last traceback frame. Returns ``None`` values if
        the traceback is empty.
    """
    stack = traceback.extract_tb(traceback_obj)
    if not stack:
        return {"file_path": None, "line": None, "function": None}

    last_frame = stack[-1]
    return {
        "file_path": last_frame.filename,
        "line": last_frame.lineno,
        "function": last_frame.name,
    }


def extract_traceback_origin_from_message(message: str) -> dict[str, str | int | None]:
    """Extract the last traceback frame directly from a rendered message string.

    Args:
        message (str): The rendered traceback message.

    Returns:
        dict[str, str | int | None]: A dictionary with the file path, line number,
        and function name from the last frame found in the message.
    """
    pattern = r'File "(.*?)", line (\d+), in (.*)'
    matches = re.findall(pattern, str(message))
    if not matches:
        return {"file_path": None, "line": None, "function": None}

    file_path, line, function = matches[-1]
    return {
        "file_path": file_path,
        "line": int(line),
        "function": function,
    }


def return_default_folder() -> Path:
    """Return the default folder path for storing logs. It checks
    the APPDATA environment variable on Windows or defaults to a
    ".local/share/my_logger" directory in the user's home directory
    on other platforms.

    Returns:
        Path: The default folder path for storing logs.
    """
    folder = (
        Path(os.environ.get("APPDATA") or Path.home() / ".local/share") / "my_logger"
    )
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def evaluate_db_path_saver(db_path: str = None) -> Path:
    """Evaluate the database path saver.

    If a db_path is provided, it saves it to a file for future use and returns it.
    If not, it reads the saved path from the file. When no path has been saved yet,
    it falls back to the default ``logs.db`` path in the shared MyLogger folder.
    Missing parent directories are created automatically.

    Args:
        db_path (str): The path to the database file.

    Returns:
        Path: The evaluated database path.
    """
    path = return_default_folder() / "db_path.txt"
    if path.exists() is False:
        path.touch()
    if db_path:
        evaluated_db_path = Path(db_path)
    else:
        with open(path, "r", encoding="utf-8") as f:
            saved_path = f.read().strip()
        evaluated_db_path = (
            Path(saved_path) if saved_path else return_default_folder() / "logs.db"
        )
        if saved_path == "":
            with open(path, "w", encoding="utf-8") as f:
                f.write(str(evaluated_db_path))
    if evaluated_db_path.exists() and evaluated_db_path.is_dir():
        raise IsADirectoryError(
            f"Database path points to a directory: {str(evaluated_db_path)}"
        )
    evaluated_db_path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(str(evaluated_db_path))
    return evaluated_db_path


def select_entry_point(module_name: str, entry_points: list[EntryPoint]) -> EntryPoint:
    """Print possible entry_points and asks the user to select one. If only one
    entry_point is available, it returns it directly.

    Args:
        module_name (str): The name of the module to run (e.g. 'project_1' or
            'project_1.main').
        entry_points (list[EntryPoint]): A list of entry_points the user should
            select from.

    Raises:
        ValueError: If no entry_points exist.

    Returns:
        EntryPoint: entry_point chosen by the user
    """
    if not entry_points:
        raise ValueError(f"Distribution '{module_name}' has no entry points to run.")
    if len(entry_points) == 1:
        return entry_points[0]
    print(f"Entry points found for distribution '{module_name}'. Select one to run:")
    for idx, entry_point in enumerate(entry_points):
        print(f"{idx} - {entry_point.name} (value: {entry_point.value})")
    selected_idx = None
    while True:
        try:
            selected_idx = int(input("Enter the number of the entry point to run: "))
        except ValueError:
            print("Invalid input. Please enter a number.")
            continue
        if 0 <= selected_idx < len(entry_points):
            return entry_points[selected_idx]
        else:
            print("Invalid entry point number selected.")


def filter_exception_info(record: dict) -> dict[str, str | int | None]:
    """Filter the exception information from a log record dictionary.

    Args:
        record (dict): The log record dictionary containing various log information.

    Returns:
        dict[str, str | int | None]: A dictionary containing the adjusted exception
            information.
    """
    return {
        k: v
        for k, v in record.items()
        if k
        in [
            "elapsed",
            "exception",
            "file",
            "function",
            "level",
            "message",
            "module",
            "name",
            "process",
            "thread",
            "time",
        ]
    }


def create_db_dict_from_log_info(info: dict) -> dict[str, str | int | None]:
    """Create a database dictionary from log information.

    Args:
        info (dict): A dictionary containing log information.

    Returns:
        dict[str, str | int | None]: A dictionary formatted for database
            insertion, with keys adjusted for compatibility and values
            converted to appropriate types.
    """
    db_dict = {}
    for k, v in info.items():
        if k == "exception":
            db_dict["exception_type"] = str(v.type.__name__)
            db_dict["exception_value"] = str(v.value)
        elif k == "file":
            db_dict["file_path"] = str(v.path)
        elif k == "level":
            db_dict[f"{k}_name"] = v.name
            db_dict[f"{k}_no"] = v.no
            db_dict[f"{k}_icon"] = v.icon
        elif k in ["process", "thread"]:
            db_dict[f"{k}_id"] = v.id
            db_dict[f"{k}_name"] = v.name
        elif k == "elapsed":
            db_dict[k] = v.total_seconds()
        elif k == "time":
            db_dict[k] = v.timestamp()
        else:
            db_dict[k] = v
    return db_dict


def combine_log_info_with_traceback_and_message(
    db_dict: dict, traceback_info: dict, message_info: dict
) -> dict[str, str | int | None]:
    """Combine log information with traceback and message information to
    create a comprehensive database dictionary.

    Args:
        db_dict (dict): A dictionary containing log information.
        traceback_info (dict): A dictionary containing traceback information.
        message_info (dict): A dictionary containing message information.

    Returns:
        dict[str, str | int | None]: A combined dictionary containing log,
            traceback, and message information.
    """
    if traceback_info["line"] is not None:
        db_dict["line"] = traceback_info["line"]
    elif message_info["line"] is not None:
        db_dict["line"] = message_info["line"]
    if traceback_info["function"] is not None:
        db_dict["function"] = traceback_info["function"]
    elif message_info["function"] is not None:
        db_dict["function"] = message_info["function"]
    if traceback_info["file_path"] is not None:
        db_dict["file_path"] = traceback_info["file_path"]
    elif message_info["file_path"] is not None:
        db_dict["file_path"] = message_info["file_path"]
    return db_dict
