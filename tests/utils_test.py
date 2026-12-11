import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from src.my_logger import utils


class TestAdjustUpdateList:
    def test_raises_when_no_inputs_are_provided(self):
        with pytest.raises(
            ValueError,
            match="Please provide either a JSON file with updates or the parameters",
        ):
            utils.adjust_update_list()

    def test_loads_single_update_dict_from_json(self, tmp_path: Path):
        json_file = tmp_path / "updates.json"
        payload = {"id": "abc", "bug_fix_status": "OPEN"}
        json_file.write_text(json.dumps(payload), encoding="utf-8")

        result = utils.adjust_update_list(json_file=json_file)

        assert len(result) == 1
        assert isinstance(result[0], utils.JSONUpdate)
        assert result[0].id == "abc"
        assert result[0].bug_fix_status == "OPEN"

    def test_loads_json_list_and_appends_explicit_update(self, tmp_path: Path):
        json_file = tmp_path / "updates.json"
        payload = [{"id": "abc"}, {"id": "def", "obs": "from file"}]
        json_file.write_text(json.dumps(payload), encoding="utf-8")

        result = utils.adjust_update_list(
            json_file=json_file,
            id="ghi",
            bug_fix_commit_hash="123abc",
            bug_fix_info="fixed",
            bug_fix_datetime_isoformat="2024-01-01T00:00:00",
            bug_fix_status="CLOSED",
            obs="manual",
        )

        assert [item.id for item in result] == ["abc", "def", "ghi"]
        assert result[-1].bug_fix_commit_hash == "123abc"
        assert result[-1].bug_fix_info == "fixed"
        assert result[-1].bug_fix_datetime_isoformat == "2024-01-01T00:00:00"
        assert result[-1].bug_fix_status == "CLOSED"
        assert result[-1].obs == "manual"

    def test_raises_for_invalid_explicit_datetime(self):
        with pytest.raises(ValueError, match="Invalid date format"):
            utils.adjust_update_list(
                id="abc", bug_fix_datetime_isoformat="not-an-iso-date"
            )


class TestEnvironmentHelpers:
    def test_pytest_running_false_without_env_var(self):
        with patch.dict("os.environ", {}, clear=True):
            assert utils.pytest_running() is False

    def test_pytest_running_true_with_env_var(self):
        with patch.dict("os.environ", {"PYTEST_CURRENT_TEST": "utils"}, clear=True):
            assert utils.pytest_running() is True

    def test_return_default_folder_uses_appdata(self, tmp_path: Path):
        with patch.dict("os.environ", {"APPDATA": str(tmp_path)}, clear=True):
            folder = tmp_path / "my_logger"
            assert utils.return_default_folder() == folder
            assert folder.exists()

    def test_return_default_folder_falls_back_to_home(self, tmp_path: Path):
        with patch.dict("os.environ", {}, clear=True):
            with patch("src.my_logger.utils.Path.home", return_value=tmp_path):
                folder = tmp_path / ".local/share" / "my_logger"
                assert utils.return_default_folder() == folder
                assert folder.exists()


class TestFileHelpers:
    def test_assert_extension_returns_path(self):
        result = utils.assert_extension("report.json", ".json")

        assert result == Path("report.json")

    def test_assert_extension_raises_for_wrong_suffix(self):
        with pytest.raises(AssertionError, match="File must have .json extension"):
            utils.assert_extension("report.txt", ".json")

    def test_write_json_writes_dict(self, tmp_path: Path):
        file_path = tmp_path / "data.json"
        payload = {"a": 1, "b": [1, 2]}

        utils.write_json(payload, file_path)

        assert json.loads(file_path.read_text(encoding="utf-8")) == payload


class TestJSONUpdate:
    def test_defaults(self):
        obj = utils.JSONUpdate(id="abc")
        assert obj.id == "abc"
        assert obj.bug_fix_commit_hash is None
        assert obj.bug_fix_info is None
        assert obj.bug_fix_datetime_isoformat is None
        assert obj.bug_fix_status is None
        assert obj.obs is None

    def test_full(self):
        obj = utils.JSONUpdate(
            id="abc",
            bug_fix_commit_hash="sha123",
            bug_fix_info="fixed it",
            bug_fix_datetime_isoformat="2024-01-01T00:00:00",
            bug_fix_status="OPEN",
            obs="some obs",
        )
        assert obj.bug_fix_commit_hash == "sha123"
        assert obj.bug_fix_info == "fixed it"
        assert obj.bug_fix_datetime_isoformat == "2024-01-01T00:00:00"
        assert obj.bug_fix_status == "OPEN"
        assert obj.obs == "some obs"

    def test_model_dump_order(self):
        obj = utils.JSONUpdate(
            id="x",
            bug_fix_commit_hash="h",
            bug_fix_info="i",
            bug_fix_datetime_isoformat="2024-01-01T00:00:00",
        )
        values = list(obj.model_dump().values())
        assert values == ["h", "i", "2024-01-01T00:00:00", None, None, "x"]

    def test_explicit_none_datetime_is_allowed(self):
        obj = utils.JSONUpdate(id="abc", bug_fix_datetime_isoformat=None)

        assert obj.bug_fix_datetime_isoformat is None

    def test_invalid_datetime_raises(self):
        with pytest.raises(ValueError, match="Invalid date format"):
            utils.JSONUpdate(id="abc", bug_fix_datetime_isoformat="bad-date")


class TestQueryHelpers:
    def test_add_where_to_filter_without_existing_where(self):
        assert (
            utils.add_where_to_filter("SELECT * FROM logs")
            == "SELECT * FROM logs WHERE"
        )

    def test_add_where_to_filter_with_existing_where(self):
        assert utils.add_where_to_filter("SELECT * FROM logs WHERE id = 1") == (
            "SELECT * FROM logs WHERE id = 1 AND"
        )

    def test_add_only_unsolved_filter_without_where(self):
        assert utils.add_only_unsolved_filter("SELECT * FROM logs") == (
            "SELECT * FROM logs WHERE bug_fix_status IS NOT 'CLOSED'"
        )

    def test_add_only_unsolved_filter_with_where(self):
        assert utils.add_only_unsolved_filter(
            "SELECT * FROM logs WHERE project = 'x'"
        ) == (
            "SELECT * FROM logs WHERE project = 'x' AND bug_fix_status IS NOT 'CLOSED'"
        )


def test_extract_line_number_from_message_traceback_with_stack():
    try:
        1 / 0
    except ZeroDivisionError:
        tb = sys.exc_info()[2]
        result = utils.extract_line_number_from_message_traceback("", tb)
        assert isinstance(result, int)
        assert result > 0


class TestExtractLineNumberFallback:
    def test_extracts_line_number_from_message_when_stack_is_empty(self):
        message = 'File "main.py", line 42, in run'

        with patch("src.my_logger.utils.traceback.extract_tb", return_value=[]):
            result = utils.extract_line_number_from_message_traceback(message, None)

        assert result == 42

    def test_returns_none_when_message_has_no_match_and_stack_is_empty(self):
        with patch("src.my_logger.utils.traceback.extract_tb", return_value=[]):
            result = utils.extract_line_number_from_message_traceback(
                "no traceback", None
            )

        assert result is None


class TestExtractTracebackOriginFromMessage:
    def test_returns_none_values_when_message_has_no_traceback_frames(self):
        result = utils.extract_traceback_origin_from_message("no traceback here")

        assert result == {"file_path": None, "line": None, "function": None}


class TestEvaluateDbPathSaver:
    def test_saves_and_returns_db_path(self, tmp_path: Path):
        db_file = tmp_path / "nested" / "logs.db"

        with patch("src.my_logger.utils.return_default_folder", return_value=tmp_path):
            result = utils.evaluate_db_path_saver(str(db_file))

        assert result == db_file
        assert db_file.parent.exists()
        assert (tmp_path / "db_path.txt").read_text(encoding="utf-8") == str(db_file)

    def test_reads_saved_db_path_when_argument_is_empty(self, tmp_path: Path):
        db_file = tmp_path / "logs.db"
        db_file.write_text("", encoding="utf-8")
        (tmp_path / "db_path.txt").write_text(str(db_file), encoding="utf-8")

        with patch("src.my_logger.utils.return_default_folder", return_value=tmp_path):
            result = utils.evaluate_db_path_saver("")

        assert result == db_file

    def test_falls_back_to_default_db_path_on_first_run(self, tmp_path: Path):
        with patch("src.my_logger.utils.return_default_folder", return_value=tmp_path):
            result = utils.evaluate_db_path_saver("")

        assert result == tmp_path / "logs.db"
        assert (tmp_path / "db_path.txt").read_text(encoding="utf-8") == str(
            tmp_path / "logs.db"
        )

    def test_raises_when_db_path_points_to_directory(self, tmp_path: Path):
        db_dir = tmp_path / "logs.db"
        db_dir.mkdir()

        with patch("src.my_logger.utils.return_default_folder", return_value=tmp_path):
            with pytest.raises(
                IsADirectoryError, match="Database path points to a directory"
            ):
                utils.evaluate_db_path_saver(str(db_dir))
