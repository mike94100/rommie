"""Logging configuration and utilities."""

import logging
import sys
from collections import deque
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any, cast

import structlog


class RingBufferHandler(logging.Handler):
    """In-memory ring buffer of recent log records for the admin logs endpoint."""

    def __init__(self, capacity: int = 1000) -> None:
        super().__init__()
        self._records: deque[dict[str, Any]] = deque(maxlen=capacity)

    def emit(self, record: logging.LogRecord) -> None:
        # A logging handler must never raise.
        with suppress(Exception):
            self._records.append(
                {
                    "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
                    "level": record.levelname,
                    "logger": record.name,
                    "message": record.getMessage(),
                }
            )

    def recent(self, limit: int) -> list[dict[str, Any]]:
        return list(self._records)[-limit:]


log_buffer = RingBufferHandler()


def install_log_buffer() -> None:
    """Attach the ring-buffer handler to the root logger (idempotent)."""
    root = logging.getLogger()
    if log_buffer not in root.handlers:
        root.addHandler(log_buffer)


def get_recent_logs(limit: int = 100) -> list[dict[str, Any]]:
    """Return the most recent ``limit`` buffered log records, oldest first."""
    return log_buffer.recent(limit)


def configure_logging(
    level: str = "INFO",
    format: str = "json",
) -> None:
    """Configure structured logging for the application."""

    processors: list[Any] = [
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
    ]

    if format == "json":
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer())

    structlog.configure(
        processors=processors,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    install_log_buffer()

    # Configure stdlib logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, level.upper()),
    )


def get_logger(name: str | None = None) -> structlog.BoundLogger:
    """Get a structured logger instance."""
    return cast("structlog.BoundLogger", structlog.get_logger(name))


class LoggerMixin:
    """Mixin to add logger to classes."""

    @property
    def logger(self) -> structlog.BoundLogger:
        if not hasattr(self, "_logger"):
            self._logger = get_logger(self.__class__.__name__)
        return self._logger


def log_function_call(
    logger: structlog.BoundLogger,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator to log function calls."""

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        import functools

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            logger.debug("Calling function", function=func.__name__, args=args, kwargs=kwargs)
            try:
                result = func(*args, **kwargs)
                logger.debug("Function completed", function=func.__name__)
                return result
            except Exception as e:
                logger.exception("Function failed", function=func.__name__, error=str(e))
                raise

        return wrapper

    return decorator


def log_async_function_call(
    logger: structlog.BoundLogger,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator to log async function calls."""

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        import functools

        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            logger.debug("Calling async function", function=func.__name__, args=args, kwargs=kwargs)
            try:
                result = await func(*args, **kwargs)
                logger.debug("Async function completed", function=func.__name__)
                return result
            except Exception as e:
                logger.exception("Async function failed", function=func.__name__, error=str(e))
                raise

        return wrapper

    return decorator
