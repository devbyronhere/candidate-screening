# Assumptions

**TL;DR:** Things we had no public answer for, so we picked a value and kept building. Each one has an on-site step to confirm it. Change the value in config, not the code.

Confidence is High, Medium or Low. Status is Open until someone on site confirms it.

| Assumption | Value used | Reason | Confidence | On-site step | Status |
|---|---|---|---|---|---|
| Which stores supply a vehicle | Per-store `vehicle_supplied`, default not supplied; no vehicle and no supplied store in reach means "not now" | Replaces "riders use their own vehicle". Comparable chains vary: Telepizza and Burger King Spain supply motos, Mexico is mixed ([vehicle supply](decisions/vehicle-supply-per-store.md)) | Low | Ask each store or area manager | Open |
| Riders work scheduled shifts, not log on when they like | Screening asks which shifts they can do; recruiters book them onto a rota. Free availability (Uber style) is ruled out | The brief's fields are contract words (full-time, part-time) and the client is a chain hiring its own drivers, not a marketplace. Comparable chains use fixed part-time contracts with lunch and dinner shifts. Spain's rider law, Mexico's 2025 reform and Glovo's 2025 switch push the same way ([comparable chains](investigations/comparable-chains-rider-ops.md)). Free availability would need a dispatch app, far outside a screening tool | Medium | Ask operations how rotas work | Open |
| In-window messages are close to free | No Meta fee for service messages up to 1,000 a month per number; utility templates paid even inside the window; Twilio $0.005 per message always | Meta pricing changed on 1 Oct 2026; earlier notes said in-window messages cost nothing ([Twilio sandbox](investigations/twilio-sandbox-limits.md)) | High | Check the client's monthly volume per number | Open |
| The demo runs on the Twilio sandbox, so our own templates are simulated | After-window nudges and recruiter template nudges are logged, not sent; a test clock shows the window closing | The sandbox only allows Twilio's three built-in templates; a production sender needs weeks of Meta verification ([Twilio sandbox](investigations/twilio-sandbox-limits.md)) | High | Move to a production sender for a pilot | Open |
| Inbound messages survive a Twilio outage | Delayed, not lost; a new message supersedes our failed reply (stale reply rule) | Partly confirmed 28 Dec: Meta retries delivery to the provider for 7 days and Twilio calls such outages delays, but no Twilio doc promises redelivery ([inbound delivery](investigations/twilio-inbound-delivery.md)) | Medium | Ask Twilio support before a pilot | Partly confirmed |
| A message is listable even if our webhook failed | The catch-up job relies on it | Twilio creates the Message record on receipt, before the webhook, so it should be; not stated outright ([inbound delivery](investigations/twilio-inbound-delivery.md)) | High | Day one: stop the server, send a sandbox message, list it | Open |
| Talent pool keep period | 12 months (`retention_months`) | A common default, short enough to defend | Medium | Grupo Sazón DPO sets it | Open |
| No FAQ was provided for RAG | No RAG in the core | Confirmed in Robert's email of 18 Dec | High | None | Confirmed |
| Bicycles are out | `bicycles_allowed` off | The brief talks about drivers | Medium | Ask Grupo Sazón operations | Open |
| A licence photo counts as a "personal ID" under the WhatsApp policy | Never in chat | It carries a licence number and photo ID | High | Confirm with the WhatsApp provider | Open |
| An external upload page is compliant | Upload page outside WhatsApp | The policy limits what's shared in chat, not links out | High | Confirm with the WhatsApp provider | Open |
| The document reminder counts as a utility template | Utility category | It's about an application the candidate started | Medium | Submit for approval and see the category given | Open |
| Recruiter call length | About 6 minutes | Typical for a short phone screen | Low | Measure in the pilot | Open |
| Queue ETA formula | About k × 6 min ÷ c (k people ahead, c recruiters) | Simple and good enough to set expectations | Medium | Measure in the pilot | Open |
| Callback delay | 30 seconds | 43% of callers abandon by about 60 seconds | Medium | Measure in the pilot | Open |
| Tokens per screening | Rough estimate for cost (short chat, small model) | Used only for the cost range | Low | Measure from demo logs | Open |
| Lead score weights | Placeholder weights, labelled Judgment | No data yet on what predicts show-up | Low | Tune on pilot outcomes | Open |
| Verification score boost | Placeholder weight (`verification_score_weight`) | Should nudge, not dominate | Low | Tune on pilot outcomes | Open |
| Mexico consent is express | Ask an explicit YES for the talent pool | Safer reading of the 2025 LFPDPPP | Medium | Mexican privacy lawyer | Open |
| A borrowed vehicle can be covered | Ask "insured for you to drive?" plus re-ask | Some policies cover named drivers only | Medium | Ask the insurer | Open |
| Personal policies may exclude delivery work | Re-ask names delivery work explicitly | Business use is often excluded | Medium | Ask the insurer | Open |
| Upload drop-off is acceptable | One upload required before recruiter contact | No public data found | Low | Measure drop-off at the upload page | Open |
| Candidates start the chat | Link or QR code on ads | Opens the free 24 hour window | High | Ask Grupo Sazón where ads run | Open |
| Stores for the demo | Synthetic stores at real neighbourhoods and postcodes (`stores`) | Grupo Sazón is fictional, so there are no real stores | High | Load the real store list | Open |
| Max distance from candidate to store | Moped 10 km, motorbike 10, car 12, e-bike 4, bicycle 4 (`max_distance_km_by_vehicle`) | Sized so the commute doesn't eat a 3 to 4 h shift, with 23 to 30 min delivery promises ([comparable chains](investigations/comparable-chains-rider-ops.md)). No source gives a figure | Low | Ask operations what commute works | Open |
| Riders can work at several stores | Show every store in reach, default "all of them" (`max_stores_shown` no limit) | No reason to limit a willing rider | Medium | Ask how rotas are built per store | Open |
| Foreign numbers map to a country | Europe to Spain, Latin America and +1 to Mexico (`prefix_country_map`) | Likeliest guess; stated in chat so it can be corrected | Medium | Check real applicant numbers in a pilot | Open |
| 30 days is "ready soon" | `start_date_max_days` 30, auto-promote on | A month is enough notice to plan rotas | Medium | Ask recruiters how far ahead they plan | Open |
| Recruiters use their personal phones and personal WhatsApp; the client doesn't issue work phones | Nudges go to personal WhatsApp as templates with counts and links only. Candidate contact goes through the company number, not the recruiter's own WhatsApp | Companies rarely give recruiters work phones. Personal WhatsApp for candidate contact is risky under GDPR, with AEPD fines on record ([recruiter phones](investigations/recruiter-phones-and-whatsapp.md)) | Medium | Ask the client | Open |
