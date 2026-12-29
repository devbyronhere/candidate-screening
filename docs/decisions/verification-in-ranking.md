---
title: Verified candidates rank higher
status: agreed
date: 2026-12-26
basis: Judgment
backed_by: [../investigations/lead-scoring-and-city-supply.md]
settings: none
---
# Verified candidates rank higher

**Not built yet** ([roadmap](../roadmap.md)). There's no lead score today: the portal lists the latest activity first, with a status filter. The design below is kept for when it's built.

## At a glance
- **Decision:** Verification raises the lead score, and the recruiter queue has a "verified first" toggle.
- **Why:** Recruiters should naturally see people with proof first, without hiding everyone else.
- **Basis:** Judgment. The weight is a guess until pilot data exists.
- **What would change it:** Pilot data showing verified status doesn't predict who shows up.

## Decision
- **Score boost.** Uploads add to the lead score. The weight would be a setting, `verification_score_weight`, labelled Judgment.
- Skipping an optional upload is a deliberate soft penalty: you don't get the boost.
- **Toggle.** The queue has a "verified first" toggle. A setting, `verified_first_default`, would say whether it starts on.
- **Told up front.** Candidates are told that uploading documents helps them get seen sooner.

## Why
- Both together: the score keeps the ranking honest, the toggle lets a recruiter cut straight to ready people.
- Telling candidates up front turns the penalty into an incentive and keeps it fair.

## Options considered

| Option | Pros | Cons |
|---|---|---|
| Score boost and toggle (chosen) | Natural ranking plus a quick filter | Two things to explain |
| Toggle only | Simple | Unverified people mixed in by default |
| Score only | One ranking | Recruiter can't filter fast |

## What would change it
- If recruiters always use the toggle, drop the score weight to keep ranking simple.
