from __future__ import annotations

import os
import re
import sys

from loguru import logger

_SECRET_ENV = ["SMTP_PASSWORD", "TELEGRAM_BOT_TOKEN"]

def redact(text: str) -> str:
    for k in _SECRET_ENV:
        v = os.getenv(k)
        if v:
            text = text.replace(v, "***")
    return re.sub(r"(bot)\d+:[A-Za-z0-9_-]{20,}", r"\1***", text)

def setup_logging(level: str = "INFO", file: str | None = "reports/mse_quant.log") -> None:
    logger.remove()
    fmt = lambda r: redact(r["message"])
    logger.add(sys.stderr, level=level, serialize=False, filter=lambda r: r.update(message=fmt(r)) or True)
    if file:
        logger.add(file, level=level, rotation="10 MB", serialize=True, filter=lambda r: r.update(message=fmt(r)) or True)
