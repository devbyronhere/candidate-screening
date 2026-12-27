---
title: Settings live in config, admin panel comes after the gate
status: agreed
date: 2026-12-26
basis: Judgment
backed_by: none
settings: all, listed below
---
# Settings live in config, admin panel comes after the gate

## At a glance
- **Decision:** The core reads every setting from `config/defaults.py`. There's no settings UI until the gate passes.
- **Why:** A real admin panel is needed in the end, but it isn't on the gate. Config keeps the behaviour switchable now without the UI cost.
- **Basis:** Judgment.
- **What would change it:** The gate passing early.

## Decision

**Rule:** where a choice rests on an assumption, or on how recruiters and candidates will really behave, it's a setting with a sensible default, not hard-coded. That way the client can tune it, and A/B tests or real use can inform it later.

Every setting named so far:

| Setting | Default | Basis | What it does |
|---|---|---|---|
| `bicycles_allowed` | Off | Judgment | Bicycles pass the vehicle gate |
| `insurance_reask_enabled` | On | Judgment | Explicit re-ask on insurance cover |
| `require_licence_upload` | On | Judgment | Licence photo needed before recruiter contact |
| `require_insurance_upload` | Off | Judgment | Insurance proof needed before recruiter contact |
| `require_registration_upload` | Off | Judgment | Registration needed before recruiter contact |
| `require_dgt_proof_upload` | Off | Judgment | Spain DGT proof needed before recruiter contact |
| `upload_reminder_hours` | 24, 72 | Judgment | When upload reminders go |
| `retention_months` | 12 | Assumption | Talent pool keep period, set by the client's DPO |
| `verification_score_weight` | To be set | Judgment | Score boost for uploads |
| `verified_first_default` | On | Judgment | Queue toggle starts on |
| `nudge_in_window_minutes` | To be set | Judgment | When the free nudge goes inside the 24 h window |
| `template_nudge_after_window` | On | Judgment | One template nudge after the window closes |
| `ai_document_checks_enabled` | Off | Judgment | AI pre-checks on uploads (after the gate) |
| `llm_model` | Claude Haiku 5.5 | Evidence + Judgment | Main model |
| `llm_fallback_model` | Claude Sonnet 5.6 | Judgment | Used after two failed validations |
| `start_date_max_days` | 30 | Assumption | A start date later than this means not now |
| `stores` | Synthetic stores at real neighbourhoods in Madrid and Mexico City | Assumption | Store list used for matching ([store matching](store-matching-by-distance.md)) |
| `max_distance_km_by_vehicle` | Placeholder: moped 5, motorbike 8, car 10, e-bike 4, bicycle 3 | Assumption | Straight-line distance limit from candidate to store |
| `max_stores_shown` | No limit | Judgment | How many matching stores to list |
| `location_pin_allowed` | On | Judgment | Accept a WhatsApp location pin |
| `offer_commute_when_none_nearby` | On | Judgment | Ask about commuting to the nearest store when none are in reach |
| `country_from_phone_prefix` | On | Judgment | Starting country from the number's country code |
| `prefix_country_map` | +34 Spain, +52 Mexico, other Europe Spain, Latin America and +1 Mexico | Assumption | How country codes map to a country |
| `default_country` | Spain | Judgment | Used when the code doesn't map |
| `start_date_auto_promote` | On | Judgment | Move not-now candidates back to qualified near their start date |
| `send_rejection_notices` | On | Judgment | Confirmed not-eligible candidates get a notice. Off means no notice is sent |
| `rejection_confirm_target_hours` | 24 | Judgment | Not-eligible drafts older than this get flagged in the recruiter reminder |
| `recruiter_review_reminder_time` | 09:00 local, daily | Judgment | When recruiters get the WhatsApp reminder to review the batch |
| `recruiter_nudge_active_only` | On | Judgment | Nudge only recruiters who messaged in the last 24 h (free, and skips people not working) |
| `recruiter_nudge_fallback_enabled` | On | Judgment | If no recruiter was active in 24 h, nudge the fallback group instead |
| `recruiter_nudge_fallback_group` | All recruiters (multi-select) | Judgment | Who gets the fallback nudge |
| `default_language` | Spanish | Judgment | Used when the first message doesn't show a language |
| `sim_model` | Claude Haiku 5.5 (v1), then a non-Claude model | Judgment | Model that plays the simulated candidate in evals |

## Why
- Settings in one file are easy to test and easy to show in the video.
- The admin panel, with an AI-readable change log, is on [the ideas list](../ideas.md).

## What would change it
- Time left after the gate. The panel is a strong extra for the demo.
