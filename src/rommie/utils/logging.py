"""Logging configuration and utilities."""

import sys
import structlog
from typing import Any


def configure_logging(
    level: str = "INFO",
    format: str = "json",
) -> None:
    """Configure structured logging for the application."""
    
    processors = [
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
    
    # Configure stdlib logging
    import logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, level.upper()),
    )


def get_logger(name: str | None = None) -> structlog.BoundLogger:
    """Get a structured logger instance."""
    return structlog.get_logger(name)


class LoggerMixin:
    """Mixin to add logger to classes."""
    
    @property
    def logger(self) -> structlog.BoundLogger:
        if not hasattr(self, "_logger"):
            self._logger = get_logger(self.__class__.__name__)
        return self._logger


def log_function_call(logger: structlog.BoundLogger):
    """Decorator to log function calls."""
    def decorator(func):
        import functools
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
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


def log_async_function_call(logger: structlog.BoundLogger):
    """Decorator to log async function calls."""
    def decorator(func):
        import functools
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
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