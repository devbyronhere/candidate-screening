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
| `service_zones` | Sample list per city (synthetic for the demo) | Assumption | Zones that pass the city and zone check |
| `send_rejection_notices` | On | Judgment | Confirmed not-eligible candidates get a notice. Off means no notice is sent |
| `rejection_confirm_target_hours` | 24 | Judgment | Not-eligible drafts older than this get flagged in the recruiter reminder |
| `recruiter_review_reminder_time` | 09:00 local, daily | Judgment | When recruiters get the WhatsApp reminder to review the batch |
| `rejection_reply_promise_working_days` | 2 | Judgment | The "we'll get back to you within N working days" promise at the end of the chat |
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
