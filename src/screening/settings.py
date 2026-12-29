"""Load and validate the settings in config/*.yaml.

Each top-level key in a YAML file is one setting with three parts: ``value``, ``reason`` and
``decision`` (the decision file it comes from). The values are validated into one typed,
frozen ``Settings`` object at start-up, so a typo stops the app at once instead of
misbehaving later. Defaults live only in the YAML: nothing here has a default value.

Settings change only by editing the YAML and pushing. There are no database overrides and
environment variables hold secrets only (docs/decisions/settings-yaml-pydantic.md), with two
exceptions: ``PUBLIC_BASE_URL``, the address of this deployment, and ``PORT``, which the host
sets (read in run.py). Tests and evals may layer overrides on top, which exist only in that
process.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import time
from pathlib import Path
from typing import Annotated, Any, Literal, get_args

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from screening.vocab import (
    UTILITY,
    CheckMode,
    Country,
    Language,
    LicenceClass,
    VehicleType,
    Weekday,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "config"
# Word lists, not settings: agent/common_answers.py reads and checks this one.
_NOT_SETTINGS = frozenset({"common_answers.yaml"})

MonthPart = Literal["start", "middle", "end"]

# HTTPS only, except on this machine, where a browser treats localhost as secure.
PUBLIC_URL_PATTERN = r"^(https://[^/\s]+|http://(localhost|127\.0\.0\.1)(:\d+)?)$"


class SettingsError(Exception):
    """A settings file is missing, malformed or holds an invalid value."""


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class StoreConfig(_Frozen):
    id: str
    name: str
    neighbourhood: str
    city: str
    country: Country
    postcode: str
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    open: bool
    vehicle_supplied: bool


class LicenceRule(_Frozen):
    classes: tuple[LicenceClass, ...]
    b_with_years: int | None = Field(default=None, ge=0)
    none_needed: bool = False


class ReplyChecks(_Frozen):
    schema_: CheckMode = Field(alias="schema")
    asks: CheckMode
    length: CheckMode
    id_requests: CheckMode
    id_numbers: CheckMode
    outcome_before_signoff: CheckMode
    invented_money: CheckMode
    invented_times: CheckMode
    invented_dates: CheckMode
    invented_urls: CheckMode
    upload_link: CheckMode
    country_named: CheckMode
    other_country: CheckMode
    step_words: CheckMode
    language: CheckMode
    other_numbers: CheckMode


class InWindowNudge(_Frozen):
    """A free nudge inside the 24 h window: after some silence, or some time before it closes."""

    id: str
    after_silence_minutes: float | None = Field(default=None, gt=0)
    before_close_minutes: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _one_timing(self) -> InWindowNudge:
        if (self.after_silence_minutes is None) == (self.before_close_minutes is None):
            raise ValueError(f"nudge {self.id!r} needs exactly one of the two timings")
        return self


class OutsideWindowNudge(_Frozen):
    """A paid template some time after the window closed."""

    id: str
    after_close_minutes: float = Field(ge=0)
    template: str
    category: str


class StageReprompt(_Frozen):
    in_window: bool
    outside_window: bool


class CallSlots(_Frozen):
    """When a call can start: every ``minutes`` from ``start``, the last one over by ``end``."""

    minutes: int = Field(gt=0)
    start: time
    end: time
    days: tuple[Weekday, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _in_order(self) -> CallSlots:
        if self.start >= self.end:
            raise ValueError("call_slots: start must be before end")
        return self


class RecruiterConfig(_Frozen):
    username: str = Field(min_length=1, max_length=64)
    name: str
    password_hash: str = Field(pattern=r"^\$argon2id\$")
    admin: bool = False


class TokenPrice(_Frozen):
    """US dollars per million tokens for one model."""

    input: float = Field(ge=0)
    output: float = Field(ge=0)
    cache_read: float = Field(ge=0)
    cache_write: float = Field(ge=0)


class Settings(_Frozen):
    # Models and calls
    llm_model: str
    llm_fallback_model: str
    llm_effort: str
    llm_max_tokens: int = Field(gt=0)
    llm_connect_timeout_seconds: float = Field(gt=0)
    llm_timeout_seconds: float = Field(gt=0)
    llm_max_retries: int = Field(ge=0)
    llm_bad_output_retries: int = Field(ge=0)
    llm_retry_max_tokens: int = Field(gt=0)
    llm_fallback_budget_share: float = Field(ge=0, lt=1)
    llm_schema_in_prompt_calls: list[Literal["extract", "reply"]]
    turn_budget_seconds: float = Field(gt=0)
    holding_message_after_seconds: float = Field(gt=0)
    llm_price_usd_per_million_tokens: dict[str, TokenPrice] = Field(min_length=1)
    max_cost_per_screening_usd: float = Field(gt=0)

    # Stalled turns
    stalled_turn_retry_minutes: tuple[Annotated[float, Field(gt=0)], ...]
    missed_message_max_tries: int = Field(ge=1)

    # Language and country
    default_language: Language
    country_from_phone_prefix: bool
    prefix_country_map: dict[str, Country]
    default_country: Country
    country_timezones: dict[Country, str]

    # Gates
    min_age: dict[Country, int]
    require_work_permit_upload: dict[Country, bool]
    nationality_words: dict[Literal["ES", "EU", "MX"], tuple[str, ...]]
    dual_nationality_words: tuple[str, ...] = Field(min_length=1)
    retention_months: int = Field(gt=0)
    bicycles_allowed: bool
    insurance_reask_enabled: bool
    start_date_max_days: int = Field(gt=0)
    example_date_days_ahead: int = Field(gt=0)
    month_part_days: dict[MonthPart, Annotated[int, Field(ge=1, le=28)]]
    max_field_attempts: int = Field(ge=1)
    max_redirects_per_field: int = Field(ge=0)

    # Stores and distance
    stores: tuple[StoreConfig, ...]
    max_distance_km_by_vehicle: dict[VehicleType, float]
    supplied_vehicle_max_distance_km: float = Field(gt=0)
    max_stores_shown: int | None = Field(ge=1)
    location_fuzzy_cutoff: float = Field(gt=0, le=1)
    location_pin_allowed: bool
    offer_commute_when_none_nearby: bool
    licence_rules: dict[Country, dict[VehicleType, LicenceRule]]
    supplied_vehicle_type: VehicleType

    # Work fit
    shift_slots: tuple[str, ...]
    experience_platforms: dict[str, tuple[str, ...]]

    # Conversation and replies
    chat_history_max_messages: int = Field(gt=0)
    memory_max_items: int = Field(gt=0)
    memory_note_max_chars: int = Field(gt=0)
    max_questions_per_message: int = Field(ge=1, le=2)
    reply_max_chars: int = Field(gt=0)
    reply_max_chars_by_step: dict[str, int]
    reply_checks: ReplyChecks
    language_check_min_chars: int = Field(ge=0)
    language_check_min_words: int = Field(gt=0)
    language_check_min_ratio: float = Field(gt=0)
    language_check_sentence_min_words: int = Field(gt=0)
    public_job_facts: tuple[str, ...]
    interactive_messages_enabled: bool

    # Traces and logs
    trace_store_allowed_facts: bool

    # Storage
    database_url: str
    sqlite_busy_timeout_ms: int = Field(ge=0)

    # Window, nudges, scheduler and test clock
    whatsapp_window_hours: float = Field(gt=0)
    in_window_nudges: tuple[InWindowNudge, ...]
    outside_window_nudges: tuple[OutsideWindowNudge, ...]
    reprompt_enabled_by_stage: dict[str, StageReprompt]
    recap_after_silence_minutes: float = Field(gt=0)
    scheduler_tick_seconds: float = Field(gt=0)
    simulated_templates: bool
    template_cost_usd: dict[str, float]
    test_clock_enabled: bool
    test_clock_presets: tuple[float, ...]  # hours
    test_clock_max_jump_hours: float = Field(gt=0)

    # Recruiter portal
    recruiters: tuple[RecruiterConfig, ...]
    session_cookie_days: float = Field(gt=0)
    portal_list_limit: int = Field(gt=0)
    send_rejection_notices: bool
    rejection_confirm_target_hours: float = Field(gt=0)
    rejection_contact_email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$")
    acknowledgement_words: tuple[str, ...]
    login_max_failures: int = Field(gt=0)
    login_lockout_minutes: float = Field(gt=0)
    login_max_parallel_checks: int = Field(gt=0)
    hsts_max_age_days: float = Field(ge=0)

    # Document uploads
    require_licence_upload: bool
    require_insurance_upload: bool
    require_registration_upload: bool
    require_dgt_proof_upload: bool
    uploads_dir: str = Field(min_length=1)
    upload_max_mb: float = Field(gt=0)
    upload_allowed_types: tuple[Literal["JPEG", "PNG"], ...] = Field(min_length=1)
    upload_max_megapixels: float = Field(gt=0)
    upload_max_megapixels_whole: float = Field(gt=0)
    upload_photo_max_side_px: int = Field(gt=0)
    upload_jpeg_quality: int = Field(ge=1, le=95)
    upload_max_parallel: int = Field(gt=0)
    upload_link_valid_days: float = Field(gt=0)
    upload_link_single_use: bool
    uploads_done_max_attempts: int = Field(gt=0)
    upload_reminder_hours: tuple[Annotated[float, Field(gt=0)], ...]

    # Booking the recruiter call, and the optional questions
    call_slots: CallSlots
    call_slots_offered: int = Field(gt=0, le=10)
    call_slots_offered_per_day: int = Field(gt=0)
    call_slots_days_ahead: int = Field(ge=0)
    call_min_notice_minutes: float = Field(ge=0)
    call_reminder_enabled: bool
    call_reminder_minutes_before: float = Field(gt=0)
    optional_questions: tuple[Literal["vehicle_in_own_name", "hours_per_week"], ...]
    shift_length_hours: float = Field(gt=0)

    # Twilio, the webhook and serving
    text_sender: Literal["twilio", "recorded"]
    twilio_whatsapp_from: str = Field(pattern=r"^whatsapp:\+\d+$")
    public_base_url: str | None = Field(pattern=PUBLIC_URL_PATTERN)
    send_min_interval_seconds: float = Field(ge=0)
    twilio_http_timeout_seconds: float = Field(gt=0)
    quick_reply_keep_seconds: float = Field(ge=0)
    delete_inbound_media: bool
    inbound_reconcile_enabled: bool
    inbound_reconcile_minutes: float = Field(gt=0)
    inbound_reconcile_overlap_minutes: float = Field(ge=0)
    inbound_reconcile_page_size: int = Field(gt=0, le=1000)
    notice_lookup_slack_seconds: float = Field(ge=0)
    server_host: str
    server_port: int = Field(gt=0, lt=65536)
    max_request_body_bytes: int = Field(gt=0)
    shutdown_drain_seconds: float = Field(ge=0)

    # The demo web chat
    web_chats_per_day: int = Field(ge=0)
    web_chat_message_max_chars: int = Field(gt=0)
    web_chat_poll_seconds: float = Field(gt=0)

    # Scenario evals
    eval_turn_gap_seconds: float = Field(ge=0)
    eval_max_message_chars: int = Field(gt=0)
    eval_max_list_message_chars: int = Field(gt=0)
    eval_max_tip_message_chars: int = Field(gt=0)
    eval_max_emoji: int = Field(ge=0)
    eval_max_fallback_replies: int = Field(ge=0)
    eval_min_replayed_runs: int = Field(ge=0)

    @model_validator(mode="after")
    def _cross_checks(self) -> Settings:
        ids = [s.id for s in self.stores]
        if len(ids) != len(set(ids)):
            raise ValueError("store ids must be unique")
        for country in ("ES", "MX"):
            for name, table in (
                ("min_age", self.min_age),
                ("require_work_permit_upload", self.require_work_permit_upload),
                ("country_timezones", self.country_timezones),
                ("licence_rules", self.licence_rules),
            ):
                if country not in table:
                    raise ValueError(f"{name} has no entry for {country}")
        if not all(self.nationality_words.get(group) for group in ("ES", "EU", "MX")):
            raise ValueError("nationality_words needs words for ES, EU and MX")
        if set(self.month_part_days) != set(get_args(MonthPart)):
            raise ValueError("month_part_days needs exactly start, middle and end")
        if any(h < self.whatsapp_window_hours for h in self.upload_reminder_hours):
            raise ValueError("upload_reminder_hours are after the window; in_window_nudges covers "
                             "the time inside it")  # fmt: skip
        if UTILITY not in self.template_cost_usd:
            raise ValueError("template_cost_usd has no price for utility templates")
        for nudge in self.outside_window_nudges:
            if nudge.category not in self.template_cost_usd:
                raise ValueError(f"template_cost_usd has no price for {nudge.category!r}")
        for model in (self.llm_model, self.llm_fallback_model):
            if model not in self.llm_price_usd_per_million_tokens:
                raise ValueError(f"llm_price_usd_per_million_tokens has no price for {model!r}")
        names = [r.username for r in self.recruiters]
        if len(names) != len(set(names)):
            raise ValueError("recruiter usernames must be unique")
        if any(h > self.test_clock_max_jump_hours for h in self.test_clock_presets):
            raise ValueError("a test clock preset is longer than test_clock_max_jump_hours")
        for prefix in self.prefix_country_map:
            if not prefix.isdigit():
                raise ValueError(f"prefix_country_map keys are digits only, got {prefix!r}")
        return self

    def store(self, store_id: str) -> StoreConfig:
        for s in self.stores:
            if s.id == store_id:
                return s
        raise KeyError(store_id)


class _Entry(BaseModel):
    """One setting as written in YAML."""

    model_config = ConfigDict(extra="forbid")

    value: Any
    reason: str = Field(min_length=10)
    decision: str = Field(min_length=1)


def read_entries(config_dir: Path = CONFIG_DIR) -> dict[str, _Entry]:
    """Read every setting entry from config/*.yaml, checking each has a reason and a decision."""
    files = sorted(p for p in config_dir.glob("*.yaml") if p.name not in _NOT_SETTINGS)
    if not files:
        raise SettingsError(f"no settings files in {config_dir}")
    entries: dict[str, _Entry] = {}
    for path in files:
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise SettingsError(f"{path.name}: not valid YAML: {exc}") from exc
        if not isinstance(raw, dict):
            raise SettingsError(f"{path.name}: top level must be a mapping of settings")
        for key, body in raw.items():
            if key in entries:
                raise SettingsError(f"{path.name}: setting {key!r} is defined twice")
            try:
                entries[key] = _Entry.model_validate(body)
            except ValidationError as exc:
                raise SettingsError(
                    f"{path.name}: {key!r} needs value, reason and decision: {exc}"
                ) from exc
    return entries


def load_settings(
    config_dir: Path = CONFIG_DIR, overrides: Mapping[str, Any] | None = None
) -> Settings:
    """Build the validated settings. ``overrides`` is for tests and evals only."""
    values: dict[str, Any] = {key: entry.value for key, entry in read_entries(config_dir).items()}
    for key, value in (overrides or {}).items():
        if key not in values:
            raise SettingsError(f"override for unknown setting {key!r}")
        values[key] = value
    return _validated(values)


def with_public_base_url(settings: Settings, url: str | None) -> Settings:
    """The settings with this deployment's own address (``PUBLIC_BASE_URL``), which differs per
    host, so it can't live in the repo. Nothing given keeps the one in config/."""
    if not url:
        return settings
    values = settings.model_dump(by_alias=True) | {"public_base_url": url.rstrip("/")}
    return _validated(values)


def _validated(values: Mapping[str, Any]) -> Settings:
    try:
        return Settings.model_validate(values)
    except ValidationError as exc:
        raise SettingsError(f"invalid settings: {exc}") from exc
