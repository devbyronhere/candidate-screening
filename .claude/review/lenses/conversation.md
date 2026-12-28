# Lens: conversation

What the candidate actually reads in WhatsApp: short, on tone, in their language, and never promising what code hasn't decided.

**Rules to read:**
- [design.md](../../../docs/design.md), sections 1 (stages), 2 (personality), 4 (edge cases), 5 (outcomes) and 6 (tone and length)
- [reply-checks-and-allowed-facts.md](../../../docs/decisions/reply-checks-and-allowed-facts.md), [journey-order-booking-and-reprompts.md](../../../docs/decisions/journey-order-booking-and-reprompts.md), [whatsapp-first-24h-window.md](../../../docs/decisions/whatsapp-first-24h-window.md)
- [outcomes-and-statuses.md](../../../docs/decisions/outcomes-and-statuses.md), the "What the candidate hears" row
- The header comment in [config/messages/fallbacks.yaml](../../../config/messages/fallbacks.yaml)

## Mandate

- **Pre-written wording lives in `config/messages/`.** Candidate-facing text hard-coded in `src/` (other than tests) is a finding. Each key has `es` and `en`; `es-MX` overrides where Mexican wording differs (licencia, not carnet; colonia, not barrio). A new key missing a language, or a Spain-only word with no `es-MX` override, is a finding.
- **Placeholders are filled by code.** `{stores}`, `{min_age}`, `{upload_link}` and the rest come from stored data. A placeholder that no code fills, or one renamed in the YAML and not in the code, sends literal braces to a candidate.
- **Short and on tone** (design section 6). One idea per message, two at most, under about 300 characters, one question per message, at most one emoji and only in the hello and the outcome, no jargon ("licence for motorbikes up to 125cc", not "A1"), tú form. Check against `reply_max_chars_by_step` for the step.
- **Spanish and English, and a switch mid-chat** (gate item 3). The reply follows the language the candidate is using now, not the one they started in. Check the language passed to the reply call and to fallback wording.
- **Re-ask wording.** A re-ask says what was unclear and asks again, without blaming. It doesn't repeat the full original question word for word on the third try.
- **Nudges.** Short, resume the exact step the candidate stopped at, and respect the 24 hour window: inside it, free text; outside it, only a template.
- **Never promise what code hasn't decided.** A reply or message that says "you're hired", "a recruiter will call you tomorrow", or names a pay rate, shift or store not in `allowed_facts` or `public_job_facts` is a `bug`. Not eligible says "not eligible at this time" plus a human contact; the recruiter confirms first.
- **Read-backs are correct.** The confirm step reads back what's stored, in the candidate's language, with dates in a form they'll recognise. A read-back built from model output rather than stored fields can confirm something we never saved.
- **Bad news is short, kind and specific, with a next step** (design section 6).
- **No ID or photo requests in chat**, except the upload link itself. See [whatsapp-boundary.md](../../../docs/decisions/whatsapp-boundary.md).

## Report

Quote the message key or line and say what the candidate would see.

Good:
```
- **bug** `config/messages/fallbacks.yaml:40` - fallbacks.yaml header: `licence_class` has no `es-MX` override and says "carnet". Every Mexico candidate who hits the fallback is asked about a "carnet", which isn't the word used there.
```

Not a finding: "this could be friendlier" with no rule from design section 6 broken.
