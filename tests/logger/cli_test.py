from unittest.mock import patch

from src.my_logger.logger.cli import main


def test_cli():
    with (
        patch("sys.argv", ["cli", "pandas"]),
        patch(
            "src.my_logger.db.cli.utils.evaluate_db_path_saver"
        ) as mock_evaluate_db_path_saver,
        patch("src.my_logger.logger.cli.log_run") as mock_log_run,
    ):
        main()
        mock_evaluate_db_path_saver.assert_called_once_with(None)
        mock_log_run.assert_called_once_with(
            mock_evaluate_db_path_saver.return_value,
            "pandas",
            [],
            run_entry_point=False,
        )


def test_set_db_path():
    with (
        patch("sys.argv", ["cli", "--db-path", "test.db", "pandas"]),
        patch(
            "src.my_logger.db.cli.utils.evaluate_db_path_saver"
        ) as mock_evaluate_db_path_saver,
        patch("src.my_logger.logger.cli.log_run") as mock_log_run,
    ):
        main()
        mock_evaluate_db_path_saver.assert_called_once_with("test.db")
        mock_log_run.assert_not_called()
