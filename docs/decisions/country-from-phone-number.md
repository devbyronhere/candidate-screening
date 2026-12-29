---
title: Infer the country from the phone number, and say it out loud
status: agreed
date: 2026-12-27
basis: Judgment + Assumption
backed_by: none
settings: [country_from_phone_prefix, prefix_country_map, default_country]
---
# Infer the country from the phone number, and say it out loud

## At a glance
- **Decision:** the WhatsApp number's country code picks the starting country (Spain or Mexico), which sets the licence rules, the stores and the wording (Spain or Mexico Spanish). The agent names the country in its messages so the candidate can correct it.
- **Why:** Spain and Mexico Spanish differ in everyday words, and the licence rules differ by country. The number is free, early information.
- **Basis:** Judgment for the rule, Assumption for how foreign numbers map.
- **What would change it:** Grupo Sazón running one WhatsApp number per country, which would make the country known from the start.

## Decision
| Number starts with | Country assumed |
|---|---|
| +34 | Spain |
| +52 | Mexico |
| Another European code | Spain |
| A Latin American code, or +1 (USA and Canada) | Mexico |
| Anything else | `default_country`, Spain |

- **Say it, don't ask it.** The country is stated naturally, never as "we assumed": "These are delivery roles in Mexico City. Where would you like to work from?" If the candidate says otherwise, switch.
- **What they say wins.** The city or country they name, or a location pin, overrides the number. The right to work and the licence are then asked again for the new country (added 29 Dec, a build default in [open questions](../open-questions.md#build-assumptions-28-dec)).
- **A place that's only in the other country gets a question, not a pushback** (agreed 29 Dec 2026 by Byron). "Barcelona 08020" on a Mexican number gets "We hire in Spain and in Mexico. Which country do you want to work in?", with a button for each. It never switches by itself, since one mistyped digit would wipe their answers.
  - They pick the other country: we switch, and use the place they already gave.
  - They stay: we ask where they live. The same place again counts as a failed try, so it can't go round in circles.
- **After a switch, code writes the right to work question** (agreed 29 Dec 2026 by Byron). It opens with "Vale, España entonces." and never comes from the model. From then on the model is told the country changed and that earlier messages naming the old one no longer hold. A reply that still puts the jobs in the old country is [blocked](reply-checks-and-allowed-facts.md).
- **Wording follows the country:** vosotros, coche, móvil, carnet de conducir in Spain; ustedes, carro, celular, licencia de manejo in Mexico. Tú in both.
- The map is a setting, `prefix_country_map`, so it can be tuned without code.

## Why
- Migrants often keep a home number (a Venezuelan in Madrid, a Spaniard in Mexico City). Naming the country catches a wrong guess in one message.
- Mapping Europe to Spain and the Americas to Mexico is the likeliest guess for most foreign numbers, but it is only a guess, which is why it's stated and correctable.

## How we got here
- **"Barcelona 08020", from a Mexican number (29 Dec)** In a live test the agent insisted the jobs were in Mexico. They then said "Estoy en España", and it asked if they could work in Mexico. The code had switched, but the model was reading its own earlier messages. So the fix has three layers: tell the model, have code write that one question, and check every reply.

## What would change it
- One number per country, or country-specific ad links: use those and skip the guess.
