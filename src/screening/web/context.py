"""What every portal route shares: the app's settings, database and clock, and one way to
render a page so each template gets the login, CSRF token and test clock banner."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import Request
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from sqlalchemy.engine import Engine
from starlette.responses import HTMLResponse

from screening.clock import Clock
from screening.db import session_scope
from screening.sending import Senders
from screening.settings import Settings
from screening.store.clock_offset import get_offset
from screening.web import labels
from screening.web.assets import HTMX_JS, PICO_CSS
from screening.web.auth import Authenticator, LoginThrottle, Sessions, current_recruiter
from screening.web.clock_panel import ClockPanel
from screening.web.csrf import csrf_token

WEB_DIR = Path(__file__).parent
TEMPLATES_DIR = WEB_DIR / "templates"
STATIC_DIR = WEB_DIR / "static"


def make_templates() -> Jinja2Templates:
    # Autoescape every template: names and messages are typed by candidates, so untrusted.
    env = Environment(
        loader=FileSystemLoader(TEMPLATES_DIR), autoescape=True, undefined=StrictUndefined
    )
    env.filters["humanise"] = labels.humanise
    env.filters["status_label"] = labels.status_label
    env.filters["sent_via_label"] = labels.sent_via_label
    env.filters["notice_label"] = labels.notice_label
    env.filters["flag_label"] = labels.flag_label
    env.filters["value_label"] = labels.value_label
    env.filters["date_label"] = labels.date_label
    env.globals["LANGUAGE_LABELS"] = labels.LANGUAGE_LABELS
    env.globals["STATUS_LABELS"] = labels.STATUS_LABELS
    env.globals["COUNTRY_LABELS"] = labels.COUNTRY_LABELS
    env.globals["PICO_CSS"] = PICO_CSS
    env.globals["HTMX_JS"] = HTMX_JS
    return Jinja2Templates(env=env)


@dataclass(frozen=True)
class Portal:
    settings: Settings
    engine: Engine
    clock: Clock
    authenticator: Authenticator
    # Each password check takes 64 MiB, so only a few logins run at once and the rest wait.
    password_checks: asyncio.Semaphore
    throttle: LoginThrottle
    sessions: Sessions
    templates: Jinja2Templates
    clock_panel: ClockPanel | None
    senders: Senders

    def local_time(self, moment: Any, country: str) -> str:
        return labels.local_time(moment, country, self.settings)


def get_portal(request: Request) -> Portal:
    portal: Portal = request.app.state.portal
    return portal


def clock_context(request: Request, portal: Portal, message: str | None = None) -> dict[str, Any]:
    """The test clock banner for everyone, and the panel for admins."""
    if not portal.settings.test_clock_enabled:
        return {"test_clock": None}
    with session_scope(portal.engine) as session:
        offset = get_offset(session)
    recruiter = current_recruiter(request)
    return {
        "test_clock": {
            "offset": labels.offset_label(offset),
            "now": portal.clock.now().strftime("%d %b %Y, %H:%M UTC"),
            "panel": portal.clock_panel is not None and recruiter is not None and recruiter.admin,
            "presets": portal.settings.test_clock_presets,
            "max_jump": portal.settings.test_clock_max_jump_hours,
            "message": message,
        }
    }


def render(
    request: Request,
    portal: Portal,
    template: str,
    context: dict[str, Any] | None = None,
    *,
    status_code: int = 200,
    clock_message: str | None = None,
    headers: dict[str, str] | None = None,
) -> HTMLResponse:
    full = {
        "recruiter": current_recruiter(request),
        "csrf_token": csrf_token(request),
        **clock_context(request, portal, clock_message),
        **(context or {}),
    }
    return portal.templates.TemplateResponse(
        request, template, full, status_code=status_code, headers=headers
    )
