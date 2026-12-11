import os
from pathlib import Path
from unittest.mock import patch

import pytest

from src.my_logger.db import db as db_module
from src.my_logger.utils import JSONUpdate


@pytest.fixture
def my_db(tmp_path: Path) -> db_module.MyDB:
    path = tmp_path / "logs.db"
    return db_module.MyDB(path)


def get_dict(
    project_name: str = "TestProject",
    bug_fix_status: str | None = None,
    bug_fix_commit_hash: str | None = None,
    bug_fix_info: str | None = None,
    bug_fix_datetime_isoformat: str | None = None,
) -> dict:
    return {
        "project_name": project_name,
        "project_version": "1.0.0",
        "file_path": "path.py",
        "line": 1,
        "function": "func",
        "line_code": "code",
        "elapsed": None,
        "exception_type": "Error",
        "exception_value": "msg",
        "message": "test message",
        "module": "module",
        "name": "name",
        "time": 1000,
        "bug_fix_status": bug_fix_status,
        "bug_fix_commit_hash": bug_fix_commit_hash,
        "bug_fix_info": bug_fix_info,
        "bug_fix_datetime_isoformat": bug_fix_datetime_isoformat,
        "level_icon": None,
        "level_name": None,
        "level_no": None,
        "obs": None,
        "process_id": None,
        "process_name": None,
        "thread_id": None,
        "thread_name": None,
    }


def my_db_insert_log(
    my_db: db_module.MyDB,
    project_name: str,
    bug_fix_status: str,
    bug_fix_commit_hash: str | None = None,
    bug_fix_info: str | None = None,
    bug_fix_datetime_isoformat: str | None = None,
) -> int:
    prior = my_db.custom_select("SELECT COUNT(*) as count FROM logs")[0]["count"]
    my_db.insert_into_db(
        get_dict(
            project_name,
            bug_fix_status,
            bug_fix_commit_hash,
            bug_fix_info,
            bug_fix_datetime_isoformat,
        )
    )
    assert (
        my_db.custom_select("SELECT COUNT(*) as count FROM logs")[0]["count"]
        == prior + 1
    )


class TestDBInit:
    def test_db_init_with_path(self, tmp_path: Path):
        db_path = tmp_path / "test_logs.db"
        db = db_module.MyDB(db_path)

        assert db.db_path == db_path
        assert db.db_path.exists()

    def test_db_init_without_path(self, tmp_path: Path, monkeypatch):
        monkeypatch.setenv("APPDATA", str(tmp_path))

        db = db_module.MyDB()

        assert (
            db.db_path
            == Path(os.environ.get("APPDATA") or Path.home() / ".local/share")
            / "my_logger/logs.db"
        )
        assert db.db_path.exists()


class TestInsertIntoDB:
    def test_success(self, tmp_path: Path):
        db_path = tmp_path / "test.db"
        db = db_module.MyDB(db_path)

        test_data = {
            "project_name": "test_project",
            "file_path": "/test/path.py",
            "line": 42,
            "message": "test message",
        }

        result = db.insert_into_db(test_data)

        assert isinstance(result, int)
        assert result > 0

    def test_returns_incremented_id(self, tmp_path: Path):
        db_path = tmp_path / "test.db"
        db = db_module.MyDB(db_path)

        test_data = {"message": "test1"}
        id1 = db.insert_into_db(test_data)

        test_data = {"message": "test2"}
        id2 = db.insert_into_db(test_data)

        assert id2 == id1 + 1

    def test_invalid_dict_to_db(self, tmp_path: Path, capsys):
        db_path = tmp_path / "test.db"
        db = db_module.MyDB(db_path)

        assert db.insert_into_db({"any": 1}) == 1
        captured = capsys.readouterr()
        assert (
            "sqlite3.OperationalError: table logs has no column named any\n\n"
            "sql attempted: INSERT INTO logs (any) VALUES (?)\n"
            "data attempted: {'any': 1}\n"
            "a log will be created to my_logger project\n" in captured.out
        )

    def test_invalid_dict_to_db_recursive(self, tmp_path: Path, capsys):
        db_path = tmp_path / "test.db"
        db = db_module.MyDB(db_path)
        with patch.object(db, "get_conn", side_effect=Exception("another error")):
            assert (
                db._emergency_log(
                    {"any": 1},
                    e=Exception("another error"),
                    old_sql="old_sql",
                    old_db_dict={},
                )
                is None
            )
        captured = capsys.readouterr()
        assert (
            "Critical failure: unable to log to database. another error\n"
            == captured.out
        )

    def test_empty_dict(self, tmp_path: Path, capsys):
        db_path = tmp_path / "test.db"
        db = db_module.MyDB(db_path)

        result = db.insert_into_db({})

        assert result is None
        captured = capsys.readouterr()
        assert "insert_into_db called with invalid db_dict:  {}" in captured.out

    def test_insert_to_db_invalid_data_type(self, tmp_path: Path, capsys):
        db_path = tmp_path / "test.db"
        db = db_module.MyDB(db_path)

        result = db.insert_into_db("invalid data type")

        assert result is None
        captured = capsys.readouterr()
        assert (
            "insert_into_db called with invalid db_dict:  invalid data type"
            in captured.out
        )


class TestGetLogs:
    def test_null_params(self, my_db: db_module.MyDB, capsys):
        assert my_db.get_logs() == []

        captured = capsys.readouterr()
        assert captured.out == (
            "Please provide at least one filter (project_names or ids) or set "
            "whole_db to True.\n"
        )

    def test_by_project_name(self, my_db: db_module.MyDB):
        my_db_insert_log(my_db, "ProjectA", bug_fix_status="OPEN")
        my_db_insert_log(my_db, "ProjectB", bug_fix_status="CLOSED")

        logs_a = my_db.get_logs(projects_names=["ProjectA"])
        logs_b = my_db.get_logs(projects_names=["ProjectB"])

        assert logs_a == [
            get_dict(project_name="ProjectA", bug_fix_status="OPEN") | {"id": 1}
        ]
        assert logs_b == [
            get_dict(project_name="ProjectB", bug_fix_status="CLOSED") | {"id": 2}
        ]

    def test_by_ids(self, my_db: db_module.MyDB):
        my_db_insert_log(my_db, "ProjectA", bug_fix_status="OPEN")
        my_db_insert_log(my_db, "ProjectB", bug_fix_status="CLOSED")

        logs = my_db.get_logs(ids=[1, 2])

        assert logs == [
            get_dict(project_name="ProjectA", bug_fix_status="OPEN") | {"id": 1},
            get_dict(project_name="ProjectB", bug_fix_status="CLOSED") | {"id": 2},
        ]

    def test_whole_db(self, my_db: db_module.MyDB):
        my_db_insert_log(my_db, "ProjectA", bug_fix_status="OPEN")
        my_db_insert_log(my_db, "ProjectB", bug_fix_status="CLOSED")

        logs = my_db.get_logs(whole_db=True)

        assert logs == [
            get_dict(project_name="ProjectA", bug_fix_status="OPEN") | {"id": 1},
            get_dict(project_name="ProjectB", bug_fix_status="CLOSED") | {"id": 2},
        ]

    def test_only_unsolved(self, my_db: db_module.MyDB):
        my_db_insert_log(my_db, "ProjectA", bug_fix_status="OPEN")
        my_db_insert_log(my_db, "ProjectA", bug_fix_status="CLOSED")

        logs = my_db.get_logs(projects_names=["ProjectA"], only_unsolved=True)

        assert logs == [
            get_dict(project_name="ProjectA", bug_fix_status="OPEN") | {"id": 1}
        ]


class TestCustomSelect:
    def test_custom_select(self, my_db: db_module.MyDB):
        my_db_insert_log(my_db, "ProjectA", bug_fix_status="OPEN")
        my_db_insert_log(my_db, "ProjectB", bug_fix_status="CLOSED")

        logs = my_db.custom_select(
            "SELECT project_name, bug_fix_status FROM logs WHERE id = ?", (1,)
        )

        assert logs == [{"project_name": "ProjectA", "bug_fix_status": "OPEN"}]


class TestUpdateObsBugById:
    def test_ok(self, my_db: db_module.MyDB):
        my_db_insert_log(my_db, "ProjectA", bug_fix_status="OPEN")
        logs = my_db.get_logs(projects_names=["ProjectA"])
        assert logs == [
            get_dict(project_name="ProjectA", bug_fix_status="OPEN") | {"id": 1}
        ]
        my_db.update_obs_bug_by_id(
            json_updates=[
                JSONUpdate(
                    id="1",
                    bug_fix_commit_hash="abc123",
                    bug_fix_info="Fixed the bug",
                    bug_fix_datetime_isoformat="2024-06-01T12:00:00",
                )
            ]
        )
        new_logs = my_db.get_logs(projects_names=["ProjectA"])
        assert new_logs == [
            get_dict(
                project_name="ProjectA",
                bug_fix_commit_hash="abc123",
                bug_fix_info="Fixed the bug",
                bug_fix_datetime_isoformat="2024-06-01T12:00:00",
                bug_fix_status="OPEN",
            )
            | {"id": 1}
        ]
        assert new_logs != logs

    def test_no_existing_log(self, my_db: db_module.MyDB, capsys):
        my_db_insert_log(my_db, "ProjectA", bug_fix_status="OPEN")
        logs = my_db.get_logs(projects_names=["ProjectA"])
        assert logs == [
            get_dict(project_name="ProjectA", bug_fix_status="OPEN") | {"id": 1}
        ]
        my_db.update_obs_bug_by_id(
            json_updates=[
                JSONUpdate(
                    id="2",
                    bug_fix_commit_hash="abc123",
                    bug_fix_info="Fixed the bug",
                    bug_fix_datetime_isoformat="2024-06-01T12:00:00",
                )
            ]
        )
        new_logs = my_db.get_logs(projects_names=["ProjectA"])
        assert new_logs == [
            get_dict(project_name="ProjectA", bug_fix_status="OPEN") | {"id": 1}
        ]
        assert new_logs == logs
        captured = capsys.readouterr()
        assert (
            captured.out
            == "No log entry found with ID 2. Skipping update for this ID.\nNo valid "
            "updates to process.\n"
        )

    def test_only_status(self, my_db: db_module.MyDB, capsys):
        my_db_insert_log(my_db, "ProjectA", bug_fix_status="OPEN")
        logs = my_db.get_logs(projects_names=["ProjectA"])
        assert logs == [
            get_dict(project_name="ProjectA", bug_fix_status="OPEN") | {"id": 1}
        ]
        my_db.update_obs_bug_by_id(
            json_updates=[JSONUpdate(id="1", bug_fix_status="CLOSED")]
        )
        new_logs = my_db.get_logs(projects_names=["ProjectA"])
        assert new_logs == [
            get_dict(project_name="ProjectA", bug_fix_status="CLOSED") | {"id": 1}
        ]
        assert new_logs != logs
