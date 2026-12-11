import asyncio
import sqlite3
import sys
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest

from src.my_logger import MyLogger, log_run, utils
from src.my_logger.logger import logger as logger_module

assert utils.pytest_running() is False, (
    "Expected _pytest_running to return "
    "False when it's called outside pytest. This is to avoid the idea of setting a var"
    " at init, because it will return False if the logger is instantiated outside "
    "pytest but used inside pytest."
)


class TestLoggerInit:
    def test_init_with_project_without_version(self, tmp_path: Path):
        db_path = tmp_path / "logs.db"
        assert db_path.exists() is False
        logger = MyLogger(db_path=db_path, project_name="TestProject")
        assert logger.project_name == "TestProject"
        assert logger.project_version == "unknown"
        assert db_path.exists() is True

    def test_init_with_project_with_version(self, tmp_path: Path):
        db_path = tmp_path / "logs.db"
        assert db_path.exists() is False
        with patch("src.my_logger.logger.logger.distribution") as mock_distribution:
            mock_distribution.return_value.version = "1.2.3"
            logger = MyLogger(db_path=db_path, project_name="TestProject")
            assert logger.project_name == "TestProject"
            assert logger.project_version == "1.2.3"
            assert db_path.exists() is True


class TestLogException:
    def test_pytest_running(self, tmp_path: Path):
        db_file = tmp_path / f"{uuid4()}_logs.db"
        assert db_file.exists() is False
        my_logger = MyLogger(project_name="TestProject", db_path=db_file, enqueue=False)
        try:
            raise ValueError("Test exception")
        except Exception:
            my_logger.log_exception()
        assert db_file.exists() is True

    def test_creates_log(self, tmp_path: Path, capsys):
        db_file = tmp_path / f"{uuid4()}_logs.db"
        with patch.dict("os.environ", {}, clear=True):
            my_logger = MyLogger(
                project_name="TestProject", db_path=db_file, enqueue=False
            )
            try:
                return 1 / 0
            except Exception:
                my_logger.log_exception()

        with my_logger.my_db.get_conn() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM logs")
            logs = cursor.fetchall()
            assert len(logs) == 1
            assert logs[0]["line"] > 0
            assert logs[0]["function"] == "test_creates_log"
            assert logs[0]["exception_type"] == "ZeroDivisionError"
            assert logs[0]["exception_value"] == "division by zero"
        captured = capsys.readouterr()
        assert (
            captured.out
            == "An exception occurred (id 1). Don't worry, we are looking into it! For"
            ' dev, type "my_logger_db -h" for more info to see more details.\n'
        )

    def test_creates_log_std_msg_no_placeholder(self, tmp_path: Path, capsys):
        logs_folder = tmp_path / "logs"
        custom_std_msg = "An error has occurred. Please contact support."
        with patch.dict("os.environ", {}, clear=True):
            my_logger = MyLogger(
                project_name="TestProject",
                db_path=logs_folder / "logs.db",
                std_msg=custom_std_msg,
                enqueue=False,
            )
            try:
                raise ValueError("Test exception with custom std msg")
            except Exception:
                my_logger.log_exception()

        with my_logger.my_db.get_conn() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM logs")
            count = cursor.fetchone()[0]
            assert count == 1
        captured = capsys.readouterr()
        assert captured.out == "An error has occurred. Please contact support.\n"

    def test_creates_log_std_msg_with_placeholder(self, tmp_path: Path, capsys):
        logs_folder = tmp_path / "logs"
        custom_std_msg = "Error logged at {log_id}. Please check the log file."
        with patch.dict("os.environ", {}, clear=True):
            my_logger = MyLogger(
                project_name="TestProject",
                db_path=logs_folder / "logs.db",
                std_msg=custom_std_msg,
                enqueue=False,
            )
            try:
                raise ValueError("Test exception with custom std msg and placeholder")
            except Exception:
                my_logger.log_exception()

        with my_logger.my_db.get_conn() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM logs")
            count = cursor.fetchone()[0]
            assert count == 1
        captured = capsys.readouterr()
        assert captured.out == "Error logged at 1. Please check the log file.\n"

    def test_custom_msg(self, tmp_path: Path, capsys):
        logs_folder = tmp_path / "logs"
        custom_msg = "Custom error occurred"
        with patch.dict("os.environ", {}, clear=True):
            try:
                my_logger = MyLogger(
                    project_name="TestProject",
                    db_path=logs_folder / "logs.db",
                    enqueue=False,
                )
                raise RuntimeError("Another test exception")
            except Exception:
                my_logger.log_exception(one_time_message=custom_msg)
        with my_logger.my_db.get_conn() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM logs")
            count = cursor.fetchone()[0]
            assert count == 1
        captured = capsys.readouterr()
        assert captured.out == "Custom error occurred\n"

    def test_header_exc(self, tmp_path: Path):
        logs_folder = tmp_path / "logs"
        header = "=== Exception Log Start ==="
        with patch.dict("os.environ", {}, clear=True):
            my_logger = MyLogger(
                project_name="TestProject",
                db_path=logs_folder / "logs.db",
                enqueue=False,
            )
            try:
                raise KeyError("Test exception with header")
            except Exception:
                my_logger.log_exception(header_exc=header)

        with my_logger.my_db.get_conn() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM logs")
            count = cursor.fetchone()[0]
            assert count == 1
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM logs")
            log = cursor.fetchone()
            assert header in log["message"]
            assert "KeyError: 'Test exception with header'" in log["message"]


class TestDecorator:
    def test_sync(self, tmp_path: Path, capsys):
        log_folder = tmp_path
        with patch.dict("os.environ", {}, clear=True):
            my_logger = MyLogger(
                project_name="TestProject",
                db_path=log_folder / "logs.db",
                enqueue=False,
            )

            @my_logger.log_exception_decorator()
            def func_that_raises():
                raise IndexError("Decorator test exception")

            func_that_raises()

        with my_logger.my_db.get_conn() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM logs")
            logs = cursor.fetchall()
            assert len(logs) == 1
            assert logs[0]["exception_type"] == "IndexError"
            assert logs[0]["exception_value"] == "Decorator test exception"
        captured = capsys.readouterr()
        assert (
            captured.out
            == "An exception occurred (id 1). Don't worry, we are looking into it! For"
            ' dev, type "my_logger_db -h" for more info to see more details.\n'
        )

    def test_run_path_logs_originating_function(self, tmp_path: Path, monkeypatch):
        project_root = tmp_path / "oxe"
        project_root.mkdir()
        script_path = project_root / "asd.py"
        script_path.write_text(
            "def explode():\n    return 1 / 0\n\nexplode()\n",
            encoding="utf-8",
        )

        monkeypatch.chdir(tmp_path)

        db_file = tmp_path / "logs.db"
        my_logger = MyLogger(project_name="TestProject", db_path=db_file, enqueue=False)

        with patch.dict("os.environ", {}, clear=True):
            result = logger_module.run_path(my_logger=my_logger, module_name="oxe.asd")

        assert result is None

        with my_logger.my_db.get_conn() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM logs")
            logs = cursor.fetchall()

        assert len(logs) == 1
        assert logs[0]["function"] == "explode"
        assert logs[0]["file_path"].endswith("oxe\\asd.py") or logs[0][
            "file_path"
        ].endswith("oxe/asd.py")

    def test_sync_re_raise(self, tmp_path: Path, capsys):
        log_folder = tmp_path
        with (
            pytest.raises(Exception, match="Decorator test exception"),
            patch.dict("os.environ", {}, clear=True),
        ):
            my_logger = MyLogger(
                project_name="TestProject",
                db_path=log_folder / "logs.db",
                enqueue=False,
            )

            @my_logger.log_exception_decorator(re_raise=True)
            def func_that_raises():
                raise IndexError("Decorator test exception")

            func_that_raises()

        with my_logger.my_db.get_conn() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM logs")
            logs = cursor.fetchall()
            assert len(logs) == 1
            assert logs[0]["exception_type"] == "IndexError"
            assert logs[0]["exception_value"] == "Decorator test exception"
        captured = capsys.readouterr()
        assert (
            captured.out
            == "An exception occurred (id 1). Don't worry, we are looking into it! For"
            ' dev, type "my_logger_db -h" for more info to see more details.\n'
        )

    def test_async(self, tmp_path: Path, capsys):
        log_folder = tmp_path
        with (
            pytest.raises(Exception, match="'Async decorator test exception'"),
            patch.dict("os.environ", {}, clear=True),
        ):
            my_logger = MyLogger(
                project_name="TestProject",
                db_path=log_folder / "logs.db",
                enqueue=False,
            )

            @my_logger.log_exception_decorator(re_raise=True)
            async def async_func_that_raises():
                raise KeyError("Async decorator test exception")

            asyncio.run(async_func_that_raises())

        with my_logger.my_db.get_conn() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM logs")
            logs = cursor.fetchall()
            assert len(logs) == 1
            assert logs[0]["exception_type"] == "KeyError"
            assert logs[0]["exception_value"] == "'Async decorator test exception'"
        captured = capsys.readouterr()
        assert (
            captured.out
            == "An exception occurred (id 1). Don't worry, we are looking into it! For"
            ' dev, type "my_logger_db -h" for more info to see more details.\n'
        )

    def test_with_try_except(self, tmp_path: Path):
        log_folder = tmp_path
        with patch.dict("os.environ", {}, clear=True):
            my_logger = MyLogger(
                project_name="TestProject", db_path=log_folder / "logs.db"
            )

            @my_logger.log_exception_decorator()
            def func_that_raises():
                try:
                    return 1 / 0
                except Exception:
                    return 1_000_000

            result = func_that_raises()

        assert result == 1_000_000

    def test_passing_one_time_message_and_header(self, tmp_path: Path, capsys):
        log_folder = tmp_path
        custom_msg = "One-time custom error message"
        header = "--- Start of Exception Log ---"
        with patch.dict("os.environ", {}, clear=True):
            my_logger = MyLogger(
                project_name="TestProject", db_path=log_folder / "logs.db"
            )

            @my_logger.log_exception_decorator(
                one_time_message=custom_msg, header_exc=header
            )
            def func_that_raises():
                raise ValueError("Test exception for one-time message and header")

            func_that_raises()

        with my_logger.my_db.get_conn() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM logs")
            logs = cursor.fetchall()
            assert len(logs) == 1
            assert logs[0]["exception_type"] == "ValueError"
            assert (
                logs[0]["exception_value"]
                == "Test exception for one-time message and header"
            )
            assert header in logs[0]["message"]
        captured = capsys.readouterr()
        assert captured.out == f"{custom_msg}\n"


class TestLogModuleScriptDist:
    def test_runs_module_first(self, tmp_path: Path):
        db_path = tmp_path / "logs.db"
        module_args = ["--flag", "value"]

        with (
            patch("src.my_logger.logger.logger.runpy.run_module") as mock_run_module,
            patch("src.my_logger.logger.logger.runpy.run_path") as mock_run_path,
            patch.object(sys, "argv", ["pytest"]),
        ):
            log_run(db_path, "demo.module", module_args)
            assert sys.argv == ["demo.module", *module_args]

        mock_run_module.assert_called_once_with("demo.module", run_name="__main__")
        mock_run_path.assert_not_called()

    def test_falls_back_to_run_path_when_module_import_fails(self, tmp_path: Path):
        db_path = tmp_path / "logs.db"

        with (
            patch("src.my_logger.logger.logger.run_module", return_value=False),
            patch(
                "src.my_logger.logger.logger.run_path", return_value=True
            ) as mock_run_path,
            patch.object(sys, "argv", ["pytest"]),
        ):
            log_run(db_path, "demo.module", ["--flag"])

        mock_run_path.assert_called_once()

    def test_raises_for_unknown_target(self, tmp_path: Path):
        db_path = tmp_path / "logs.db"

        with (
            patch(
                "src.my_logger.logger.logger.runpy.run_module",
                side_effect=ModuleNotFoundError,
            ),
            patch(
                "src.my_logger.logger.logger.runpy.run_path",
                side_effect=FileNotFoundError,
            ),
            patch(
                "src.my_logger.logger.logger.distribution",
                side_effect=PackageNotFoundError,
            ),
        ):
            with pytest.raises(
                ValueError,
                match="is not a module, script path, or installed distribution",
            ):
                log_run(db_path, "missing-target", run_entry_point=True)

    def test_raises_when_distribution_has_no_entry_points(self, tmp_path: Path):
        db_path = tmp_path / "logs.db"
        fake_dist = SimpleNamespace(entry_points=[])

        with (
            patch(
                "src.my_logger.logger.logger.runpy.run_module",
                side_effect=ModuleNotFoundError,
            ),
            patch(
                "src.my_logger.logger.logger.runpy.run_path",
                side_effect=FileNotFoundError,
            ),
            patch("src.my_logger.logger.logger.distribution", return_value=fake_dist),
        ):
            with pytest.raises(ValueError, match="has no entry points to run"):
                log_run(db_path, "installed-dist", run_entry_point=True)

    def test_runs_selected_distribution_entry_point(self, tmp_path: Path, capsys):
        db_path = tmp_path / "logs.db"
        entry_point = SimpleNamespace(name="main", value="fake_dist_module:main")
        entry_point_2 = SimpleNamespace(name="main", value="fake_dist_module_2:main")
        fake_dist = SimpleNamespace(entry_points=[entry_point, entry_point_2])
        fake_module = ModuleType("fake_dist_module")
        fake_module.main = lambda: print("entry point ran")

        with (
            patch.object(sys, "argv", ["pytest"]),
            patch(
                "src.my_logger.logger.logger.runpy.run_module",
                side_effect=ModuleNotFoundError,
            ),
            patch(
                "src.my_logger.logger.logger.runpy.run_path",
                side_effect=FileNotFoundError,
            ),
            patch("src.my_logger.logger.logger.distribution", return_value=fake_dist),
            patch("builtins.input", side_effect=["a", "90009", "0"]),
            patch.dict(sys.modules, {"fake_dist_module": fake_module}),
        ):
            log_run(db_path, "installed-dist", ["--demo"], run_entry_point=True)
            # assert sys.argv == ["installed-dist", "--demo"]

        captured = capsys.readouterr()
        assert "Entry points found for distribution 'installed-dist'" in captured.out
        assert "0 - main (value: fake_dist_module:main)" in captured.out
        assert "entry point ran" in captured.out
        assert "Invalid input. Please enter a number." in captured.out
        assert "Invalid entry point number selected." in captured.out


class TestSyncAsyncAndCallableTargets:
    def test_call_sync_or_async_sync_callable(self):
        def sync_func(a, b):
            return a + b

        assert logger_module.call_sync_or_async(sync_func, 2, 3) == 5

    def test_call_sync_or_async_async_callable(self):
        async def async_func():
            return "ok"

        assert logger_module.call_sync_or_async(async_func) == "ok"

    def test_run_module_logs_on_unexpected_exception(self, tmp_path: Path):
        my_logger = MyLogger(project_name="TestProject", db_path=tmp_path / "logs.db")
        with (
            patch(
                "src.my_logger.logger.logger.runpy.run_module",
                side_effect=RuntimeError("boom"),
            ),
            patch.object(my_logger, "log_exception") as mock_log_exception,
        ):
            result = logger_module.run_module(my_logger=my_logger, module_name="demo")

        assert result is None
        mock_log_exception.assert_called_once_with()

    def test_run_module_returns_false_on_import_error(self, tmp_path: Path):
        my_logger = MyLogger(project_name="TestProject", db_path=tmp_path / "logs.db")
        with patch(
            "src.my_logger.logger.logger.runpy.run_module",
            side_effect=ImportError("not importable"),
        ):
            result = logger_module.run_module(my_logger=my_logger, module_name="demo")

        assert result is False

    def test_run_path_returns_true_on_success(self, tmp_path: Path):
        my_logger = MyLogger(project_name="TestProject", db_path=tmp_path / "logs.db")
        with patch("src.my_logger.logger.logger.runpy.run_path", return_value=None):
            result = logger_module.run_path(my_logger=my_logger, module_name="demo")

        assert result is True

    def test_run_path_returns_false_on_missing_file(self, tmp_path: Path):
        my_logger = MyLogger(project_name="TestProject", db_path=tmp_path / "logs.db")
        with patch(
            "src.my_logger.logger.logger.runpy.run_path",
            side_effect=FileNotFoundError("missing"),
        ):
            result = logger_module.run_path(my_logger=my_logger, module_name="demo")

        assert result is False

    def test_run_path_logs_on_unexpected_exception(self, tmp_path: Path):
        my_logger = MyLogger(project_name="TestProject", db_path=tmp_path / "logs.db")
        with (
            patch(
                "src.my_logger.logger.logger.runpy.run_path",
                side_effect=RuntimeError("boom"),
            ),
            patch.object(my_logger, "log_exception") as mock_log_exception,
        ):
            result = logger_module.run_path(my_logger=my_logger, module_name="demo")

        assert result is None
        mock_log_exception.assert_called_once_with(file_path="demo.py")

    def test_run_callable_target_invalid_format(self, tmp_path: Path):
        assert (
            logger_module.run_callable_target(tmp_path / "logs.db", "invalid_target")
            is False
        )

    def test_run_callable_target_missing_module_or_func_name(self, tmp_path: Path):
        assert logger_module.run_callable_target(tmp_path / "logs.db", ":fn") is False
        assert logger_module.run_callable_target(tmp_path / "logs.db", "mod:") is False

    def test_run_callable_target_import_error(self, tmp_path: Path):
        assert (
            logger_module.run_callable_target(tmp_path / "logs.db", "missing_mod:main")
            is False
        )

    def test_run_callable_target_missing_attribute(self, tmp_path: Path):
        fake_module = ModuleType("fake_mod_no_attr")
        with patch.dict(sys.modules, {"fake_mod_no_attr": fake_module}):
            assert (
                logger_module.run_callable_target(
                    tmp_path / "logs.db", "fake_mod_no_attr:missing"
                )
                is False
            )

    def test_run_callable_target_success_sync(self, tmp_path: Path):
        called = {"ok": False}
        fake_module = ModuleType("fake_mod_sync")

        def main():
            called["ok"] = True

        fake_module.main = main
        with patch.dict(sys.modules, {"fake_mod_sync": fake_module}):
            assert (
                logger_module.run_callable_target(
                    tmp_path / "logs.db", "fake_mod_sync:main"
                )
                is True
            )

        assert called["ok"] is True

    def test_run_callable_target_logs_and_returns_true_on_exception(
        self, tmp_path: Path
    ):
        fake_module = ModuleType("fake_mod_raises")

        def main():
            raise RuntimeError("callable failed")

        fake_module.main = main
        with (
            patch.dict(sys.modules, {"fake_mod_raises": fake_module}),
            patch("src.my_logger.logger.logger.MyLogger.log_exception") as mock_log,
        ):
            assert (
                logger_module.run_callable_target(
                    tmp_path / "logs.db", "fake_mod_raises:main"
                )
                is True
            )

        mock_log.assert_called_once_with()


class TestLogRunBranches:
    def test_log_run_returns_early_for_callable_target(self, tmp_path: Path):
        with (
            patch("src.my_logger.logger.logger.run_callable_target", return_value=True),
            patch("src.my_logger.logger.logger.run_module") as mock_run_module,
            patch.object(sys, "argv", ["pytest"]),
        ):
            log_run(tmp_path / "logs.db", "fake_mod:main", ["--x"])
            assert sys.argv == ["pytest"]

        mock_run_module.assert_not_called()

    def test_log_run_handles_none_module_args(self, tmp_path: Path):
        with (
            patch(
                "src.my_logger.logger.logger.run_callable_target", return_value=False
            ),
            patch("src.my_logger.logger.logger.run_module") as mock_run_module,
            patch.object(sys, "argv", ["pytest"]),
        ):
            log_run(tmp_path / "logs.db", "demo.module", None)
            assert sys.argv == ["demo.module"]

        mock_run_module.assert_called_once()

    def test_logs_exceptions_from_distribution_entry_point(self, tmp_path: Path):
        db_path = tmp_path / "logs.db"
        entry_point = SimpleNamespace(name="main", value="fake_dist_module:main")
        fake_dist = SimpleNamespace(entry_points=[entry_point])
        fake_module = ModuleType("fake_dist_module")

        def raises():
            raise RuntimeError("boom")

        fake_module.main = raises

        with (
            patch(
                "src.my_logger.logger.logger.runpy.run_module",
                side_effect=ModuleNotFoundError,
            ),
            patch(
                "src.my_logger.logger.logger.runpy.run_path",
                side_effect=FileNotFoundError,
            ),
            patch("src.my_logger.logger.logger.distribution", return_value=fake_dist),
            patch("builtins.input", return_value="0"),
            patch.dict(sys.modules, {"fake_dist_module": fake_module}),
            patch(
                "src.my_logger.logger.logger.MyLogger.log_exception"
            ) as mock_log_exception,
        ):
            log_run(db_path, "installed-dist", run_entry_point=True)

        mock_log_exception.assert_called_once_with()
