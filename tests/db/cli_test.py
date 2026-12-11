import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.my_logger import MyDB
from src.my_logger.db.cli import get_logs, get_status, main, update_bug_fix_data_and_obs
from src.my_logger.utils import JSONUpdate


class TestGetStatus:
    def test_ok(self, tmp_path: Path):
        my_db = MagicMock(spec=MyDB)
        export_json_path = tmp_path / "stats.json"
        assert not export_json_path.exists()
        expected_logs = [
            {"project_name": "ProjectA", "count": 2},
            {"project_name": "ProjectB", "count": 1},
        ]
        my_db.custom_select.return_value = expected_logs
        with patch(
            "src.my_logger.db.cli.utils.add_only_unsolved_filter",
            return_value="mock_select",
        ) as mock_add_only_unsolved_filter:
            get_status(my_db, export_json_path=export_json_path, only_unsolved=True)
        assert export_json_path.exists()
        assert json.loads(export_json_path.read_text(encoding="utf-8")) == expected_logs
        mock_add_only_unsolved_filter.assert_called_once_with(
            "SELECT project_name, COUNT(*) as count FROM logs"
        )
        my_db.custom_select.assert_called_once_with(
            mock_add_only_unsolved_filter.return_value + " GROUP BY project_name"
        )


class TestGetLogs:
    def test_ok(self, tmp_path: Path):
        my_db = MagicMock(spec=MyDB)
        export_json_path = tmp_path / "stats.json"
        assert not export_json_path.exists()
        expected_logs = [
            {"project_name": "ProjectA", "data": 2},
            {"project_name": "ProjectB", "data": 1},
        ]
        my_db.get_logs.return_value = expected_logs
        get_logs(my_db, export_json_path=export_json_path, only_unsolved=True)
        assert export_json_path.exists()
        assert json.loads(export_json_path.read_text(encoding="utf-8")) == expected_logs
        my_db.get_logs.assert_called_once_with(
            projects_names=None,
            ids=None,
            whole_db=False,
            only_unsolved=True,
            columns=None,
        )


class TestUpdateBugFixDataAndObs:
    def test_ok(self, tmp_path: Path):
        my_db = MagicMock(spec=MyDB)
        update = [
            JSONUpdate(
                **{
                    "id": "1",
                    "bug_fix_commit_hash": "abc123",
                    "bug_fix_info": "Fixed the bug",
                    "bug_fix_datetime_isoformat": "2024-06-01T12:00:00",
                    "bug_fix_status": "OPEN",
                    "obs": None,
                }
            )
        ]
        json_file = tmp_path / "update.json"
        json_file.write_text(
            json.dumps([u.model_dump() for u in update]), encoding="utf-8"
        )
        update_bug_fix_data_and_obs(my_db, json_file=str(json_file))
        my_db.update_obs_bug_by_id.assert_called_once_with(update)


class TestMain:
    def test_status(self):
        with (
            patch("sys.argv", ["cli", "status"]),
            patch("src.my_logger.db.cli.get_status") as mock_get_status,
            patch("src.my_logger.db.cli.MyDB") as mock_my_db,
            patch(
                "src.my_logger.db.cli.utils.evaluate_db_path_saver"
            ) as mock_evaluate_db_path_saver,
        ):
            main()
        mock_evaluate_db_path_saver.assert_called_once_with(None)
        mock_my_db.assert_called_once_with(
            db_path=mock_evaluate_db_path_saver.return_value
        )
        mock_get_status.assert_called_once_with(
            my_db=mock_get_status.call_args.kwargs["my_db"],
            only_unsolved=False,
            export_json_path=Path.cwd() / "my_logger_stats.json",
        )

    def test_get_logs(self):
        with (
            patch("sys.argv", ["cli", "get_logs"]),
            patch("src.my_logger.db.cli.get_logs") as mock_get_logs,
            patch("src.my_logger.db.cli.MyDB") as mock_my_db,
            patch(
                "src.my_logger.db.cli.utils.evaluate_db_path_saver"
            ) as mock_evaluate_db_path_saver,
        ):
            main()
        mock_evaluate_db_path_saver.assert_called_once_with(None)
        mock_my_db.assert_called_once_with(
            db_path=mock_evaluate_db_path_saver.return_value
        )
        mock_get_logs.assert_called_once_with(
            my_db=mock_get_logs.call_args.kwargs["my_db"],
            export_json_path=Path.cwd() / "my_logger_exported_logs.json",
            projects_names=None,
            ids=None,
            whole_db=False,
            only_unsolved=False,
            columns=None,
        )

    def test_update(self):
        with (
            patch("sys.argv", ["cli", "update", "--id", "1"]),
            patch("src.my_logger.db.cli.update_bug_fix_data_and_obs") as mock_update,
            patch("src.my_logger.db.cli.MyDB") as mock_my_db,
            patch(
                "src.my_logger.db.cli.utils.evaluate_db_path_saver"
            ) as mock_evaluate_db_path_saver,
        ):
            main()
        mock_evaluate_db_path_saver.assert_called_once_with(None)
        mock_my_db.assert_called_once_with(
            db_path=mock_evaluate_db_path_saver.return_value
        )
        mock_update.assert_called_once_with(
            my_db=mock_update.call_args.kwargs["my_db"],
            json_file=None,
            id="1",
            bug_fix_commit_hash=None,
            bug_fix_info=None,
            bug_fix_datetime_isoformat=None,
            bug_fix_status=None,
            obs=None,
        )
