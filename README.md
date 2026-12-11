# my_logger
![coverage](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Ffcasalen%2Fmy_logger%2Frefs%2Fheads%2Fmain%2Fcoverage_state.json&query=%24.totals.percent_covered_display&suffix=%25&label=coverage
)
![versions](https://img.shields.io/badge/python-3.11+-blue)
[![license](https://img.shields.io/badge/license-MIT-green)](./LICENSE)

A custom logger implementation using loguru for exception handling.

It creates a sqlite3 database in the specified folder and logs exceptions with detailed information, including the stack trace and any additional context provided:
```sql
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
bug_fix_status TEXT NOT NULL CHECK (bug_fix_status IN ('OPEN', 'IN_PROGRESS', 'CLOSED')) DEFAULT 'OPEN',
bug_fix_info TEXT DEFAULT NULL,
bug_fix_commit_hash TEXT DEFAULT NULL,
bug_fix_datetime_isoformat TEXT DEFAULT NULL
```
It have columns to bug_fix_info, bug_fix_commit_hash and bug_fix_datetime to facilitate the tracking of exceptions and their resolutions.
By default, the db file is created in the user's APPDATA folder on Windows or in a default path in the user's home directory on other platforms,
but you can specify a custom path when initializing the logger.

## Installation
Clone the repository and install the package:

```bash
pip install .
```

## Usage Examples

### Python API

Use `MyLogger` directly in your code to log uncaught exceptions:

```python
from pathlib import Path

from my_logger import MyLogger

logger = MyLogger(
    project_name="my_project",
    db_path=Path("logs.db"),
)

try:
    1 / 0
except Exception:
    logger.log_exception()
```

You can also use the decorator form for synchronous and asynchronous functions:

```python
from my_logger import MyLogger

logger = MyLogger("my_project")


@logger.log_exception_decorator()
def run_task():
    raise RuntimeError("sync failure")


@logger.log_exception_decorator(re_raise=True)
async def run_async_task():
    raise RuntimeError("async failure")
```

Optional parameters let you customize the user-facing message and the stored header:

```python
from my_logger import MyLogger

logger = MyLogger(
    "my_project",
    std_msg="An error occurred (id {log_id}). Run {command_line} for details.",
)

try:
    raise ValueError("invalid input")
except Exception:
    logger.log_exception(
        one_time_message="Processing user import failed.",
        header_exc="User import job",
    )
```

If you want to run a module, a script path, or an installed distribution and log any uncaught exception, use `log_run`:

```python
from pathlib import Path

from my_logger import log_run

log_run(
    db_path=Path("logs.db"),
    module_name="your_module",
    module_args=["--env", "prod"],
)
```

### CLI

The package exposes two entry points:

- `my_logger_db`: inspect and update stored logs in the SQLite database.
- `my_logger_log`: run a module, script, or installed distribution and log uncaught exceptions.

Persist the database path that both commands should use:

```bash
my_logger_db --db-path /path/to/your/logs.db status
```

Use `my_logger_db` to inspect logs, export data, and update bug-fix metadata:

```bash
# Show available commands
my_logger_db -h

# Set the database path (it will persist across commands and over time)
my_logger_db --db-path /path/to/your/logs.db status

# Export counts by project
my_logger_db status --export-json-path stats.json

# Export unsolved logs only
my_logger_db get_logs --only-unsolved --export-json-path exported_logs.json

# Update one log entry with fix information
my_logger_db update --id 1 --bug_fix_status CLOSED --bug_fix_info "Handled empty payload"
```

Use `my_logger_log` to run a target and pass the remaining arguments through to it:

```bash
# Show command help
my_logger_log -h

# Set the database path (it will persist across commands and over time)
my_logger_log --db-path /path/to/your/logs.db

# Run a Python module
my_logger_log your_package.main -- --env prod

# Run an entrypoint from an installed distribution (it will ask you to select one if there are multiple)
my_logger_log some_installed_package --run-entry-point

# Run a function
my_logger_log "my_package.some_module:main"

# Run a file in "path/to/script.py"
my_logger_log path.to.script
```
## Development
Feel free to contribute! Fork the repository, make your changes, and submit a pull request.

Run the following commands to set up pre-commit hooks for code quality and security checks and to check for any secrets in the codebase before committing.

```bash
pre-commit install
detect-secrets scan > .secrets.baseline
```
