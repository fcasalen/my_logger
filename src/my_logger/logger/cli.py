import argparse

from .. import utils
from .logger import log_run


def main():
    parser = argparse.ArgumentParser(
        description="Run a project/module and log uncaught exceptions with my_logger."
    )
    parser.add_argument(
        "--db-path",
        type=str,
        default=None,
        help=(
            "Path to the SQLite database file. If None, uses the persisted path "
            "(it will persist across commands and over time). "
            "If passed, it will update the persisted path to the new one."
        ),
    )
    parser.add_argument(
        "--run-entry-point",
        action="store_true",
        help=(
            "If set, treat the target as a distribution name and run an entry point. "
            "The user will be prompted to select an entry point if multiple are found."
        ),
    )
    parser.add_argument(
        "target",
        help=(
            "Module, script, or distribution to run "
            "(e.g. 'project_1', 'project_1.main', 'path/to/script.py', or 'dist_name')."
        ),
    )
    parser.add_argument(
        "args",
        nargs=argparse.REMAINDER,
        help="Arguments to pass to the target module/script",
    )
    cli_args = parser.parse_args()
    db_path = utils.evaluate_db_path_saver(cli_args.db_path)
    if cli_args.db_path:
        return
    log_run(
        db_path,
        cli_args.target,
        cli_args.args,
        run_entry_point=cli_args.run_entry_point,
    )
