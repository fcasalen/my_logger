import linecache
import sqlite3
import traceback
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .. import utils

sqlite3.register_adapter(datetime, lambda val: val.isoformat())


class MyDB:
    def __init__(self, db_path: Path = None):
        """
        Initialize the MyDB instance.

        Args:
            db_path (Path, optional): Path to the SQLite database file. If None,
                it will use APPDATA or a default path in the user's home directory.
                Defaults to None.
        """
        self.db_path = (
            db_path
            if db_path is not None
            else utils.return_default_folder() / "logs.db"
        )
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.get_conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_name TEXT NOT NULL,
                    project_version TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    line INTEGER NOT NULL,
                    function TEXT NOT NULL,
                    line_code TEXT NOT NULL,
                    exception_type TEXT NOT NULL,
                    exception_value TEXT NOT NULL,
                    level_name TEXT,
                    level_no INTEGER,
                    level_icon TEXT,
                    process_id INTEGER,
                    process_name TEXT,
                    thread_id INTEGER,
                    thread_name TEXT,
                    message TEXT NOT NULL,
                    module TEXT NOT NULL,
                    name TEXT NOT NULL,
                    time INTEGER NOT NULL,
                    elapsed FLOAT,
                    obs TEXT DEFAULT NULL,
                    bug_fix_status TEXT NOT NULL CHECK (bug_fix_status IN ('OPEN',
                         'IN_PROGRESS', 'CLOSED')) DEFAULT 'OPEN',
                    bug_fix_info TEXT DEFAULT NULL,
                    bug_fix_commit_hash TEXT DEFAULT NULL,
                    bug_fix_datetime_isoformat TEXT DEFAULT NULL
                );
            """)

    @contextmanager
    def get_conn(self):
        """Context manager to get a connection to the SQLite database. It ensures
        that the connection is properly closed after use, and it also handles
        transactions by committing if everything goes well or rolling back if an
        exception occurs.

        Yields:
            sqlite3.Connection: A connection to the SQLite database.
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _emergency_log(
        self, error_msg: str, e: Exception, old_sql: str, old_db_dict: dict
    ) -> int | None:
        """Log an emergency message when the main logging fails. This is a fallback
        mechanism to ensure that critical logging failures are still recorded in the
        database.

        Args:
            error_msg (str): The error message describing the failure.
            e (Exception): The exception that was raised.
            old_sql (str): The SQL query that failed.
            old_db_dict (dict): The data that was being inserted when the failure
                occurred.

        Returns:
            int | None: The ID of the newly created emergency log entry, or None if
                logging fails.
        """
        line = utils.extract_line_number_from_message_traceback(error_msg, None)
        db_dict = {
            "project_name": "my_logger",
            "project_version": "unknown",
            "file_path": __file__,
            "line": line,
            "function": "insert_into_db",
            "line_code": "",
            "exception_type": type(e).__name__,
            "exception_value": str(e),
            "message": f"Failed to insert log: {error_msg}",
            "module": __name__,
            "name": "my_logger",
            "time": datetime.now().timestamp(),
        }
        columns = ", ".join(db_dict.keys())
        placeholders = ", ".join(["?"] * len(db_dict))
        sql = f"INSERT INTO logs ({columns}) VALUES ({placeholders})"
        try:
            with self.get_conn() as conn:
                cursor = conn.cursor()
                cursor.execute(sql, list(db_dict.values()))
                generated_id = cursor.lastrowid
                id = generated_id
            print(f"Database error: {error_msg}")
            print(f"sql attempted: {old_sql}")
            print(f"data attempted: {old_db_dict}")
            print("a log will be created to my_logger project")
            return id
        except Exception as e_critical:
            print(f"Critical failure: unable to log to database. {e_critical}")
            return None

    def insert_into_db(self, db_dict: dict) -> int:
        """Insert a log entry into the database. It takes a dictionary containing the
        log information, constructs an SQL query, and executes it to store the log in
        the database. If the insertion fails, it calls the `_emergency_log` method to
        log the failure.

        Args:
            db_dict (dict): A dictionary containing the log information to be inserted
                into the database. The keys should correspond to the column names in
                the logs table, and the values should be the data to be stored.

        Returns:
            int: The ID of the newly created log entry, or None if the insertion fails.
        """
        if not isinstance(db_dict, dict) or len(db_dict) == 0:
            print("insert_into_db called with invalid db_dict: ", db_dict)
            return None
        columns = ", ".join(db_dict.keys())
        placeholders = ", ".join(["?"] * len(db_dict))
        sql = f"INSERT INTO logs ({columns}) VALUES ({placeholders})"
        try:
            with self.get_conn() as conn:
                cursor = conn.cursor()
                cursor.execute(sql, list(db_dict.values()))
                generated_id = cursor.lastrowid
                return generated_id
        except Exception as e:
            return self._emergency_log(traceback.format_exc(), e, sql, db_dict)

    def sqlite_sink(self, message):
        """Custom sink function for loguru that processes log messages and inserts
        them into the SQLite database. It extracts relevant information from the log
        message, formats it into a dictionary, and then calls `insert_into_db` to store
        it in the database. If any error occurs during this process, it uses the
        `_emergency_log` method to log the failure.

        Args:
            message: The log message from loguru.

        """
        db_dict = {}
        record = message.record
        traceback_info = {"file_path": None, "line": None, "function": None}
        exception = record.get("exception")
        if exception:
            traceback_info = utils.extract_traceback_frame_info(exception.traceback)
        message_info = utils.extract_traceback_origin_from_message(message)
        info = utils.filter_exception_info(record)
        db_dict = utils.create_db_dict_from_log_info(info)
        db_dict = utils.combine_log_info_with_traceback_and_message(
            db_dict=db_dict, traceback_info=traceback_info, message_info=message_info
        )
        extra = record.get("extra", {})
        db_dict.update(extra)
        line_no = db_dict.get("line", record.get("line"))
        db_dict["line_code"] = linecache.getline(db_dict["file_path"], line_no).strip()
        db_dict["message"] = message
        print_msg: str = record.get("extra", {}).get("print_msg")
        db_dict.pop("print_msg", None)
        id = self.insert_into_db(db_dict)
        if print_msg:
            print(
                print_msg.format(
                    log_id=str(id), command_line='"my_logger_db -h" for more info'
                )
            )

    def get_logs(
        self,
        projects_names: list[str] = None,
        ids: list[str] = None,
        whole_db: bool = False,
        only_unsolved: bool = False,
        columns: list[str] = None,
    ) -> list[dict | None]:
        """Get logs for a project or ids.

        If `projects_names` is provided, exports logs for the given project names.

        If `ids` is provided, exports logs for the given log entry IDs. If both
        `projects_names` and `ids` are provided, it exports logs that match both
        filters.

        If `whole_db` is True and projects_names and ids are None, exports the whole
        database without filters.

        At least one of the filters must be provided or `whole_db` must be True.

        Args:
            db_path (Path): Path to the SQLite database file.
            projects_names (list[str]): List of project names to filter logs. Defaults
                to None.
            ids (list[str]): List of log entry IDs to filter logs. Defaults to None.
            whole_db (bool): Whether to export the whole database without
                filters. Defaults to False.
            only_unsolved (bool): Whether to export only unsolved logs. Defaults to
                False.
            columns (list[str]): Specific columns to export. Defaults to None (all
                columns).

        Returns:
            list[dict | None]: List of logs as dictionaries or None if no logs
                found or if criteria not met.
        """
        if projects_names is None and ids is None and not whole_db:
            print(
                "Please provide at least one filter (project_names or ids) or set "
                "whole_db to True."
            )
            return []
        sql_stmt = (
            "SELECT * FROM logs"
            if columns is None
            else f"SELECT {', '.join(columns)} FROM logs"
        )
        params = ()
        if projects_names is not None:
            sql_stmt = utils.add_where_to_filter(sql_stmt)
            sql_stmt += " project_name in ({})".format(
                ",".join("?" * len(projects_names))
            )
            params = tuple(projects_names)
        if ids is not None:
            sql_stmt = utils.add_where_to_filter(sql_stmt)
            sql_stmt += " id IN ({})".format(",".join("?" * len(ids)))
            params = params + tuple(ids)
        if only_unsolved:
            sql_stmt = utils.add_only_unsolved_filter(sql_stmt)
        return self.custom_select(sql_stmt, params)

    def custom_select(
        self, custom_query: str, params: tuple = None
    ) -> list[dict | None]:
        """Execute a custom SELECT SQL query against the database and return the results
        as a list of dictionaries.

        Args:
            custom_query (str): The custom SQL SELECT query to be executed. It must
                start with "SELECT" and can include any valid SQL syntax for selecting
                data from the logs table.
            params (tuple, optional): A tuple of parameters to be used in the SQL query.
                This is useful for parameterized queries to prevent SQL injection.
                Defaults to None.

        Returns:
            list[dict | None]: A list of dictionaries representing the rows returned by
                the query, or an empty list if no rows are found. Each dictionary's keys
                correspond to the column names in the logs table.
        """
        assert custom_query.strip().lower().startswith("select"), (
            "Only SELECT queries are allowed in custom_select."
        )
        if params is None:
            params = ()
        with self.get_conn() as conn:
            cursor = conn.execute(custom_query, params)
            logs = cursor.fetchall()
            return [dict(log) for log in logs]

    def update_obs_bug_by_id(self, json_updates: list[utils.JSONUpdate]):
        """Updates the observations and bug fix information for log entries in the
        database based on their IDs. It can handle multiple updates at once, and it
        ensures that only the provided fields are updated while keeping existing
        information intact for any fields that are not included in the update.

        Args:
            db_path (Path): Path to the SQLite database file.
            json_updates (list[utils.JSONUpdate]): A list of JSONUpdate objects
                containing the update information for each log entry.
                Each JSONUpdate should include the ID of the log entry to update.
                Check the JSONUpdate model for more details on the fields that
                can be updated.
        """
        ids = [update.id for update in json_updates]
        logs = self.get_logs(ids=ids, columns=utils.JSONUpdate.model_fields.keys())
        logs = {str(log["id"]): log for log in logs} if logs else {}
        final_updates: list[utils.JSONUpdate] = []
        for update in json_updates:
            if update.id not in logs:
                print(
                    f"No log entry found with ID {update.id}. Skipping update for this "
                    "ID."
                )
                continue
            log = logs[update.id]
            if update.bug_fix_commit_hash is None:
                update.bug_fix_commit_hash = log["bug_fix_commit_hash"]
            if update.bug_fix_info is None:
                update.bug_fix_info = log["bug_fix_info"]
            if update.bug_fix_datetime_isoformat is None:
                update.bug_fix_datetime_isoformat = log["bug_fix_datetime_isoformat"]
            if update.obs is None:
                update.obs = log["obs"]
            if update.bug_fix_status is None:
                update.bug_fix_status = log["bug_fix_status"]
            final_updates.append(update)
        if not final_updates:
            print("No valid updates to process.")
            return
        columns_to_set = ", ".join(
            f"{k} = :{k}" for k in utils.JSONUpdate.model_fields.keys() if k != "id"
        )
        query = f"UPDATE logs SET {columns_to_set} WHERE id = :id"
        with self.get_conn() as conn:
            conn.executemany(query, [update.model_dump() for update in final_updates])
