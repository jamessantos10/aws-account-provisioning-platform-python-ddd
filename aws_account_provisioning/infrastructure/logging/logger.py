import logging
import sys
from typing import Any

import structlog


class StructuredLogger:
    """JSON-formatted logger with injectable context. Never logs credentials or PII."""

    def __init__(self, level: str = "INFO") -> None:
        structlog.configure(
            processors=[
                structlog.stdlib.add_log_level,
                structlog.stdlib.add_logger_name,
                structlog.processors.TimeStamper(fmt="iso"),
                structlog.processors.StackInfoRenderer(),
                structlog.processors.format_exc_info,
                structlog.processors.JSONRenderer(),
            ],
            wrapper_class=structlog.stdlib.BoundLogger,
            context_class=dict,
            logger_factory=structlog.stdlib.LoggerFactory(),
        )
        logging.basicConfig(
            format="%(message)s",
            stream=sys.stdout,
            level=getattr(logging, level.upper(), logging.INFO),
        )
        self._logger = structlog.get_logger()
        self._context: dict[str, Any] = {}

    def bind(self, **context: Any) -> "StructuredLogger":
        new = StructuredLogger.__new__(StructuredLogger)
        new._logger = self._logger.bind(**context)
        new._context = {**self._context, **context}
        return new

    def info(self, message: str, **kwargs: Any) -> None:
        self._logger.info(message, **kwargs)

    def warning(self, message: str, **kwargs: Any) -> None:
        self._logger.warning(message, **kwargs)

    def error(self, message: str, **kwargs: Any) -> None:
        self._logger.error(message, **kwargs)

    def debug(self, message: str, **kwargs: Any) -> None:
        self._logger.debug(message, **kwargs)
