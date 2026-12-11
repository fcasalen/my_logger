import argparse
from datetime import datetime
from pathlib import Path

from .. import utils
from .db import MyDB


def get_status(my_db: MyDB, export_json_path: Path, only_unsolved: bool = False):
    """Get log counts per project from the database and export the stats to a JSON file.

    Args:
        my_db (MyDB): Instance of the MyDB class.
        export_json_path (Path): Path to the JSON file where the stats will be exported.
        only_unsolved (bool): Whether to count only unsolved logs. Defaults to False.
    """
    query = "SELECT project_name, COUNT(*) as count FROM logs"
    if only_unsolved:
        query = utils.add_only_unsolved_filter(query)
    query += " GROUP BY project_name"
    utils.write_json(my_db.custom_select(query), export_json_path)


def update_bug_fix_data_and_obs(
    my_db: MyDB,
    json_file: str = None,
    id: str = None,
    bug_fix_commit_hash: str = None,
    bug_fix_info: str = None,
    bug_fix_datetime_isoformat: str = None,
    bug_fix_status: str = None,
    obs: str = None,
):
    """Updates the corresponding log entry in the database with the provided
    bug fix data and observations.

    You can provide either a JSON file with the update information (for single
    or multiple updates) or directly pass the parameters for a single update.

    Args:
        db_path (Path): Path to the SQLite database file.
        json_file (str, optional): JSON file with the update information, with a list
            of dictionaries containing the same fields as utils.JSONUpdate. Check the
            utils.JSONUpdate model for more details on the fields. Defaults to None.
        id (str, optional): Log entry ID to update. Required if json_file is not
            provided.
        bug_fix_commit_hash (str, optional): Commit hash or message to link to the log
            entry. Defaults to None.
        bug_fix_info (str, optional): Information about how the bug was solved. Mainly
            used if the commit is not available and for future evaluations about bug
            fixes. Defaults to None.
        bug_fix_datetime_isoformat (str, optional): Date when the bug was fixed, in
            isoformat. Defaults to None, and if not provided, it will use the current
            date and time.
        bug_fix_status (str, optional): Status of the bug fix (acceptable values:
            "OPEN", "IN_PROGRESS", "CLOSED"). Defaults to None.
        obs (str, optional): Additional observations about the bug. Defaults to None.
    """
    json_updates = utils.adjust_update_list(
        json_file=Path(json_file) if json_file else None,
        id=id,
        bug_fix_commit_hash=bug_fix_commit_hash,
        bug_fix_info=bug_fix_info,
        bug_fix_datetime_isoformat=bug_fix_datetime_isoformat,
        bug_fix_status=bug_fix_status,
        obs=obs,
    )
    my_db.update_obs_bug_by_id(json_updates)
    print("Log updated!")


def get_logs(
    my_db: MyDB,
    export_json_path: str,
    projects_names: list[str] = None,
    ids: list[str] = None,
    whole_db: bool = False,
    only_unsolved: bool = False,
    columns: list[str] = None,
):
    """Gets logs from the database according to the provided filters and exports them to
    a JSON file.

    Args:
        my_db (MyDB): The database instance to interact with.
        export_json_path (str): The path to the JSON file where logs will be exported.
        projects_names (list[str], optional): List of project names to filter logs.
            Defaults to None.
        ids (list[str], optional): List of log entry IDs to filter logs. Defaults to
            None.
        whole_db (bool, optional): Whether to export the whole database without filters.
            Defaults to False.
        only_unsolved (bool, optional): Whether to export only unsolved logs. Defaults
            to False.
        columns (list[str], optional): Specific columns to export. Defaults to None (all
            columns).
    """
    logs = my_db.get_logs(
        projects_names=projects_names,
        ids=ids,
        whole_db=whole_db,
        only_unsolved=only_unsolved,
        columns=columns,
    )
    utils.write_json(logs, export_json_path)


def main():
    parser = argparse.ArgumentParser(description="MyLogger CLI - Manage Error Logs")
    parser.add_argument(
        "--db-path",
        type=str,
        default=None,
        help="Path to the SQLite database file. If None, uses the persisted path (it"
        "will persist across commands and over time). If passed, it will update the "
        "persisted path to the new one.",
    )
    subparsers = parser.add_subparsers(dest="command")
    get_status_parser = subparsers.add_parser(
        "status", help="Show log counts per project"
    )
    get_status_parser.add_argument(
        "--export-json-path",
        default=None,
        help="Path to the JSON file where logs will be exported. Defaults to "
        "'exported_logs.json' in the current directory.",
    )
    get_status_parser.add_argument(
        "--only-unsolved",
        action="store_true",
        help="Whether to count only unsolved logs. Defaults to False.",
    )
    get_logs_parser = subparsers.add_parser(
        "get_logs", help="Get logs for a project and or IDs"
    )
    get_logs_parser.add_argument(
        "--export-json-path",
        default=None,
        help="Path to the JSON file where logs will be exported. Defaults to "
        "'exported_logs.json' in the current directory.",
    )
    get_logs_parser.add_argument("--projects_names", default=None, help="Project name")
    get_logs_parser.add_argument(
        "--ids", nargs="*", default=None, help="Specific Log Entry IDs to export"
    )
    get_logs_parser.add_argument(
        "--whole-db",
        action="store_true",
        help="Whether to export the whole database without filters. At least one "
        "filter (projects_names or ids) must be None when using this flag.",
    )
    get_logs_parser.add_argument(
        "--only-unsolved",
        action="store_true",
        help="Whether to export only unsolved logs. Can be used in combination with "
        "other filters.",
    )
    get_logs_parser.add_argument(
        "--columns",
        nargs="*",
        default=None,
        help="Specific columns to export. Defaults to all columns.",
    )
    update_parser = subparsers.add_parser(
        "update",
        help="Link a commit to a log ID. If the bug data is not passed in the json"
        " or the args, it will maintain the current bug fix data.",
    )
    update_parser.add_argument(
        "--json_file",
        default=None,
        help="JSON file with the update information, with a list of dictionaries "
        "containing the same fields as utils.JSONUpdate. Check the utils.JSONUpdate "
        "model for more details on the fields.",
    )
    update_parser.add_argument("--id", required=True, type=int, help="Log Entry ID")
    update_parser.add_argument(
        "--bug_fix_commit_hash", default=None, help="Commit hash/message"
    )
    update_parser.add_argument(
        "--bug_fix_info",
        default=None,
        help="Information about how the bug was solved. Main use if the commit is not "
        "available and to future evaluations about bug fixes.",
    )
    update_parser.add_argument(
        "--bug_fix_datetime_isoformat",
        default=None,
        help="Date when the bug was fixed, in ISO format. Type now if you want to use "
        "the current date and time.",
    )
    update_parser.add_argument(
        "--obs",
        default=None,
        help="Additional observations about the bug.",
    )
    update_parser.add_argument(
        "--bug_fix_status",
        default=None,
        help="Status of the bug fix (acceptable values: 'OPEN', 'IN_PROGRESS', "
        "'CLOSED').",
    )
    args = parser.parse_args()
    db_path = utils.evaluate_db_path_saver(args.db_path)
    my_db = MyDB(db_path=db_path)
    if args.command == "status":
        get_status(
            my_db=my_db,
            only_unsolved=args.only_unsolved,
            export_json_path=utils.assert_extension(
                args.export_json_path or (Path.cwd() / "my_logger_stats.json"),
                expected_extension=".json",
            ),
        )
    elif args.command == "get_logs":
        get_logs(
            my_db=my_db,
            export_json_path=utils.assert_extension(
                args.export_json_path or (Path.cwd() / "my_logger_exported_logs.json"),
                expected_extension=".json",
            ),
            projects_names=args.projects_names,
            ids=args.ids,
            whole_db=args.whole_db,
            only_unsolved=args.only_unsolved,
            columns=args.columns,
        )
    elif args.command == "update":
        update_bug_fix_data_and_obs(
            my_db=my_db,
            json_file=args.json_file,
            id=str(args.id),
            bug_fix_commit_hash=args.bug_fix_commit_hash,
            bug_fix_info=args.bug_fix_info,
            bug_fix_datetime_isoformat=datetime.now().isoformat()
            if args.bug_fix_datetime_isoformat == "now"
            else args.bug_fix_datetime_isoformat,
            bug_fix_status=args.bug_fix_status,
            obs=args.obs,
        )
