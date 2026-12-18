import json
import logging
from datetime import UTC, datetime
from logging.config import dictConfig
from time import perf_counter
from uuid import uuid4

from flask import Flask, Response, g, has_request_context, request

logger = logging.getLogger(__name__)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
        }
        if has_request_context():
            event.update(
                request_id=g.get("request_id"),
                method=request.method,
                route=request.url_rule.rule if request.url_rule else None,
                actor_id=g.get("actor_id"),
                target_id=(request.view_args or {}).get("user_id"),
            )

        # Flask logs unhandled exceptions with the raw path. Exception messages
        # may also include SQL parameters, so keep only the type and code location.
        if record.exc_info and record.exc_info[0]:
            event.update(event="unhandled_exception", error=record.exc_info[0].__name__)
            tb = record.exc_info[2]
            if tb:
                while tb.tb_next:
                    tb = tb.tb_next
                event.update(function=tb.tb_frame.f_code.co_name, line=tb.tb_lineno)
        else:
            event["event"] = record.getMessage()
        for field in ("status", "duration_ms", "old_role", "new_role", "changed_permissions", "article_id"):
            if hasattr(record, field):
                event[field] = getattr(record, field)
        return json.dumps(event, ensure_ascii=False)


def init_logging(app: Flask) -> None:
    output = {"handlers": ["console"], "level": "INFO", "propagate": False}
    dictConfig({
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"json": {"()": JsonFormatter}},
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "stream": "ext://sys.stdout",
                "formatter": "json",
            },
        },
        "loggers": {
            app.name: output,
            __name__: output,
            "users": output,
            "articles": output,
            "article_routes": output,
            # Our access log omits the query string and replaces Werkzeug's.
            "werkzeug": {**output, "level": "WARNING"},
        },
    })

    @app.before_request
    def start_request() -> None:
        g.request_id = uuid4().hex
        g.started_at = perf_counter()

    @app.after_request
    def log_response(response: Response) -> Response:
        response.headers["X-Request-ID"] = g.request_id
        status = response.status_code
        level = logging.INFO
        if status >= 500:
            level = logging.ERROR
        elif status >= 400:
            level = logging.WARNING
        elif request.endpoint == "health":
            level = logging.DEBUG

        logger.log(
            level,
            "access_denied" if status in (401, 403) else "request_completed",
            extra={
                "status": status,
                "duration_ms": round((perf_counter() - g.started_at) * 1000, 2),
            },
        )
        return response
