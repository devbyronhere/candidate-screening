"""One command to run everything: ``uv run screening-serve``.

    alembic upgrade head ─► uvicorn ─► the app (portal + webhook)
                                       ├─ scheduler tick   (nudges, reminders)
                                       └─ inbound catch-up (messages missed while down)

The scheduler and catch-up run inside the app's lifespan, so one process is the whole service,
as the hosting decision needs (docs/decisions/hosting-railway-always-on.md). The port comes
from ``PORT`` when the host sets one, as Railway does, otherwise from ``server_port``.
"""

from __future__ import annotations

import logging
import os

import uvicorn
from alembic import command
from alembic.config import Config

from screening.settings import REPO_ROOT, load_settings

PORT_ENV = "PORT"


def upgrade_database() -> None:
    command.upgrade(Config(str(REPO_ROOT / "alembic.ini")), "head")


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # httpx logs every request's full URL, and Twilio's hold the account SID and message SIDs.
    logging.getLogger("httpx").setLevel(logging.WARNING)


def main() -> None:
    configure_logging()
    settings = load_settings()
    upgrade_database()
    port = int(os.environ.get(PORT_ENV) or settings.server_port)
    uvicorn.run(
        "screening.web.app:main",
        factory=True,
        host=settings.server_host,
        port=port,
        # The access log prints the query string, and the portal's search puts names in it
        # (docs/decisions/logging-security-privacy.md).
        access_log=False,
        # Behind Railway's proxy or a tunnel, take the public scheme and host from the
        # forwarded headers, so the URL we check Twilio's signature against is the one it
        # signed. Spoofed headers gain nothing: the signature still needs our auth token.
        proxy_headers=True,
        forwarded_allow_ips="*",
    )


if __name__ == "__main__":
    main()
