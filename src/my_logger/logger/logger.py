import asyncio
import inspect
import runpy
import sys
from functools import wraps
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
from typing import Any, Callable

from loguru import logger

from .. import utils
from ..db.db import MyDB


class MyLogger:
    def __init__(
        self,
        project_name: str,
        db_path: Path = None,
        std_msg: str = "An exception occurred (id {log_id}). Don't worry, we are "
        "looking into it! For dev, type {command_line} to see more details.",
        enqueue: bool = True,
    ):
        """Logger class to handle exception logging. Logs exceptions in sqlite3
        database. Doesn't log when pytest is running.
        It will try to get the project metadata using `get_dist_info` and store it in
        the database. If it fails, it will store "unknown" as the project version.

        If `std_msg` contains the placeholder `{log_id}`, it will be
        replaced with the log file path according to the `opt_print` option. If
        it contains the placeholder `{command_line}`, it will be replaced with the
        command line to be used to see more details about the log.

        Args:
            project_name (str): Name of the project.
            db_path (Path): Path to the sqlite3 database file. Defaults to None. If None
                , uses `%APPDATA%/my_logger/logs.db` on Windows and
                `~/.local/share/my_logger/logs.db` on Linux.
                Keep this equal in all your projects to have a centralized log database.
            std_msg (str): Standard message to be printed when an exception is logged.
                Defaults to "An Exception occurred (id {log_id}). Don't worry, we are
                looking into it! For dev, type {command_line} to see more details.".
            enqueue (bool): Whether to use enqueue in loguru logger sink. Defaults to
                True.
        """
        self.std_msg = std_msg
        try:
            dist = distribution(project_name)
            project_version = dist.version
        except Exception:
            project_version = "unknown"
        self.project_name = project_name
        self.project_version = project_version
        self.my_db = MyDB(db_path)
        self.enqueue = enqueue

    def log_exception(
        self, one_time_message: str = None, header_exc: str = "", file_path: str = None
    ) -> None:
        """Logs the current exception using the logger. Does nothing if pytest is
        running.

        if `one_time_message` contains the placeholder `{log_id}`, it will be
        replaced with the log file path according to the `opt_print` option.

        Args:
            one_time_message (str, optional): Message to be printed when an exception is
                logged. If None, uses the standard message defined in the constructor.
            header_exc (str, optional): Header to be added before the exception log.
                Defaults to "".
        """
        if utils.pytest_running():
            return
        if one_time_message is not None:
            print_msg = one_time_message
        else:
            print_msg = self.std_msg
        logger.remove()
        sink = logger.add(self.my_db.sqlite_sink, enqueue=self.enqueue)
        bind_kwargs = {
            "print_msg": print_msg,
            "project_name": self.project_name,
            "project_version": self.project_version,
        }
        if file_path:
            bind_kwargs["file_path"] = file_path
        logger.bind(**bind_kwargs).exception(header_exc)
        logger.remove(sink)

    def log_exception_decorator(
        self, re_raise: bool = False, one_time_message: str = None, header_exc: str = ""
    ) -> Callable:
        """
        Decorator that logs any exception raised by the wrapped function. It works for
        both synchronous and asynchronous functions. If pytest is running, it does
        nothing.

        Args:
            re_raise (bool): If True, re-raises the exception after logging it.
            one_time_message (str, optional): Message to be printed when an exception
                is logged. If None, uses the standard message defined in the
                constructor.
            header_exc (str, optional): Header to be added before the exception log.
                Defaults to "".

        Returns:
            Callable: The decorated function with exception logging.
        """

        def make_decorator(func):
            if inspect.iscoroutinefunction(func):

                @wraps(func)
                async def async_wrapper(*args, **kwargs):
                    try:
                        return await func(*args, **kwargs)
                    except Exception as e:
                        self.log_exception(
                            one_time_message=one_time_message, header_exc=header_exc
                        )
                        if re_raise:
                            raise e

                return async_wrapper
            else:

                @wraps(func)
                def sync_wrapper(*args, **kwargs):
                    try:
                        return func(*args, **kwargs)
                    except Exception as e:
                        self.log_exception(
                            one_time_message=one_time_message, header_exc=header_exc
                        )
                        if re_raise:
                            raise e

                return sync_wrapper

        return make_decorator


def run_module(my_logger: MyLogger, module_name: str) -> bool:
    """Try to run as module

    Args:
        my_logger (MyLogger): MyLogger instance.
        module_name (str): The name of the module to run (e.g. 'project_1' or
            'project_1.main').

    Returns:
        bool: True if the module ran successfully, False otherwise.
    """
    try:
        runpy.run_module(module_name, run_name="__main__")
        return True
    except (ModuleNotFoundError, ImportError):
        return False
    except Exception:
        my_logger.log_exception()


def run_path(my_logger: MyLogger, module_name: str) -> bool:
    """Try to run as path

    Args:
        my_logger (MyLogger): MyLogger instance.
        module_name (str): The name of the module to run (e.g. 'project_1' or
            'project_1.main').

    Returns:
        bool: True if the module ran successfully, False otherwise.
    """
    try:
        file_path = f"{module_name.replace('.', '/')}.py"
        runpy.run_path(file_path, run_name="__main__")
        print("eita")
        return True
    except FileNotFoundError:
        print("eita 2")
        return False
    except Exception as e:
        print(e)
        my_logger.log_exception(file_path=file_path)


def call_sync_or_async(func: Callable[..., Any], *args, **kwargs) -> Any:
    """
    Call `func` handling both sync and async functions.

    - If `func` is a coroutine function, use asyncio.run(func(*args, **kwargs)).
    - Otherwise, call it directly.

    Args:
        func (Callable[..., Any]): The function to call.
        *args: Positional arguments to pass to the function.
        **kwargs: Keyword arguments to pass to the function.

    Returns:
        Any: The result of the function call.
    """
    if inspect.iscoroutinefunction(func):
        return asyncio.run(func(*args, **kwargs))
    return func(*args, **kwargs)


def run_entrypoint(db_path: str, module_name: str) -> bool:
    """Try to run as entry point distribution

    Args:
        db_path (str): Path to the sqlite3 database file.
        module_name (str): The name of the module to run (e.g. 'project_1' or
            'project_1.main').

    Raises:
        ValueError: If the target is not a module, script path, or installed
            distribution.

    Returns:
        bool: True if the module ran successfully, False otherwise.
    """
    try:
        dist = distribution(module_name)
    except PackageNotFoundError:
        raise ValueError(
            f"Target '{module_name}' is not a module, script path, or installed "
            "distribution."
        )
    entry_points = list(dist.entry_points) or []
    entry_point = utils.select_entry_point(
        module_name=module_name, entry_points=entry_points
    )
    mod_name, func_name = entry_point.value.split(":")
    module = __import__(mod_name, fromlist=[func_name])
    func = getattr(module, func_name)
    my_logger = MyLogger(project_name=module_name, db_path=db_path)
    try:
        call_sync_or_async(func)
    except Exception:
        my_logger.log_exception()


def run_callable_target(db_path: str, target: str) -> bool:
    """
    Run a callable specified as 'module.submodule:func'.

    Args:
        db_path (str): Path to the sqlite3 database file.
        target (str): The target to run, in the format 'module.submodule:func'.

    Returns:
        bool: True if it ran successfully, False if the target is not in
        the expected format or cannot be imported.
    """
    if ":" not in target:
        return False

    mod_name, func_name = target.split(":", 1)
    if not mod_name or not func_name:
        return False

    my_logger = MyLogger(project_name=mod_name, db_path=db_path)

    try:
        module = __import__(mod_name, fromlist=[func_name])
    except (ModuleNotFoundError, ImportError):
        return False

    try:
        func = getattr(module, func_name)
    except AttributeError:
        return False

    try:
        call_sync_or_async(func)  # handles sync vs async
        return True
    except Exception:
        my_logger.log_exception()
        return True


def log_run(
    db_path: str,
    module_name: str,
    module_args: list = None,
    run_entry_point: bool = False,
) -> None:
    """Run a module, script, or entry point and log uncaught exceptions with MyLogger.

    Args:
        db_path (Path): Path to the sqlite3 database file.
        module_name (str): The name of the module to run (e.g. 'project_1' or
            'project_1.main').
        module_args (list, optional): List of arguments to pass to the module.
            Defaults to None.
        run_entry_point (bool, optional): If True, treat the target as a distribution
            name, asks the user to select an entry point if multiple are found, and
            runs it. Defaults to False.

    """
    if run_entry_point:
        run_entrypoint(db_path=db_path, module_name=module_name.split(".")[0])
        return
    if run_callable_target(db_path=db_path, target=module_name):
        return
    if module_args is None:
        module_args = []
    sys.argv = [module_name, *module_args]
    my_logger = MyLogger(module_name, db_path=db_path)
    if run_module(my_logger=my_logger, module_name=module_name):
        return
    run_path(my_logger=my_logger, module_name=module_name)
