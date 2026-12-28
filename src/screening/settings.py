"""Load and validate the settings in config/*.yaml.

Each top-level key in a YAML file is one setting with three parts: ``value``, ``reason`` and
``decision`` (the decision file it comes from). The values are validated into one typed,
frozen ``Settings`` object at start-up, so a typo stops the app at once instead of
misbehaving later. Defaults live only in the YAML: nothing here has a default value.

Settings change only by editing the YAML and pushing. There are no database overrides and
environment variables hold secrets only (docs/decisions/settings-yaml-pydantic.md). Tests and
evals may layer overrides on top, which exist only in that process.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from screening.vocab import (
    CheckMode,
    Country,
    Language,
    LicenceClass,
    VehicleType,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "config"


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
    step_words: CheckMode
    language: CheckMode
    other_numbers: CheckMode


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
    turn_budget_seconds: float = Field(gt=0)
    holding_message_after_seconds: float = Field(gt=0)

    # Language and country
    default_language: Language
    country_from_phone_prefix: bool
    prefix_country_map: dict[str, Country]
    default_country: Country
    country_timezones: dict[Country, str]

    # Gates
    min_age: dict[Country, int]
    require_work_permit_upload: dict[Country, bool]
    bicycles_allowed: bool
    insurance_reask_enabled: bool
    start_date_max_days: int = Field(gt=0)
    max_field_attempts: int = Field(ge=1)

    # Stores and distance
    stores: tuple[StoreConfig, ...]
    max_distance_km_by_vehicle: dict[VehicleType, float]
    supplied_vehicle_max_distance_km: float = Field(gt=0)
    max_stores_shown: int | None = Field(ge=1)
    location_pin_allowed: bool
    offer_commute_when_none_nearby: bool
    licence_rules: dict[Country, dict[VehicleType, LicenceRule]]
    supplied_vehicle_type: VehicleType

    # Work fit
    shift_slots: tuple[str, ...]
    experience_platforms: tuple[str, ...]

    # Conversation and replies
    chat_history_max_messages: int = Field(gt=0)
    memory_max_items: int = Field(gt=0)
    max_questions_per_message: int = Field(ge=1, le=2)
    reply_max_chars: int = Field(gt=0)
    reply_max_chars_by_step: dict[str, int]
    reply_checks: ReplyChecks
    public_job_facts: tuple[str, ...]
    interactive_messages_enabled: bool

    # Traces and logs
    trace_enabled: bool
    trace_store_allowed_facts: bool
    log_message_bodies: bool

    # Storage
    database_url: str
    sqlite_busy_timeout_ms: int = Field(ge=0)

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
    files = sorted(config_dir.glob("*.yaml"))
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
    try:
        return Settings.model_validate(values)
    except ValidationError as exc:
        raise SettingsError(f"invalid settings: {exc}") from exc
