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
- **A bare postcode or neighbourhood doesn't switch it** (29 Dec, build default, Byron to review). If it only exists in the other country, the agent says which country the jobs are in and asks for the city or postcode. Five digits look the same in both countries, so one typo used to move someone to Mexico and wipe their answers.
- **Wording follows the country:** vosotros, coche, móvil, carnet de conducir in Spain; ustedes, carro, celular, licencia de manejo in Mexico. Tú in both.
- The map is a setting, `prefix_country_map`, so it can be tuned without code.

## Why
- Migrants often keep a home number (a Venezuelan in Madrid, a Spaniard in Mexico City). Naming the country catches a wrong guess in one message.
- Mapping Europe to Spain and the Americas to Mexico is the likeliest guess for most foreign numbers, but it is only a guess, which is why it's stated and correctable.

## What would change it
- One number per country, or country-specific ad links: use those and skip the guess.
