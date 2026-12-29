# On-site checks

**TL;DR:** Questions we couldn't answer from public sources. Each one goes to a named person or a pilot measurement. Answers update [the assumptions list](assumptions.md) and, where needed, a setting.

## Grupo Sazón operations
- Do riders use their own vehicle, or are vehicles provided? Changes the vehicle and insurance questions. [Vehicle and licence rules](investigations/vehicle-and-licence-rules.md)
- Are bicycles used in any zone? Sets `bicycles_allowed`. [Vehicle and licence rules](investigations/vehicle-and-licence-rules.md)
- What are the real shifts per zone? Needed to show real shifts in the chat. [Schedule fit claim check](investigations/schedule-fit-claim-check.md)
- Which cities and zones are short of riders? Feeds lead scoring. [Lead scoring and city supply](investigations/lead-scoring-and-city-supply.md)
- Where do job ads run, and can they carry a WhatsApp link or QR code? The flow relies on candidates starting the chat. [Channels](investigations/channels-whatsapp-vs-sms.md)
- Which cloud do you run on, and is there an LLM vendor preference? Picks the production model. [LLM neutral comparison](investigations/llm-neutral-comparison.md)
- How many recruiters, and what hours? Needed for the queue ETA. [Queue and callbacks](investigations/queue-and-callbacks.md)

## Grupo Sazón DPO
- How long can talent pool data be kept? Sets `retention_months`. [Talent pool consent](investigations/talent-pool-consent.md)
- Sign off the keep-me wording in Spanish and English. [Talent pool consent](investigations/talent-pool-consent.md)
- Is there a signed DPA and zero retention option with the LLM vendor? Gates production. [LLM neutral comparison](investigations/llm-neutral-comparison.md)
- How long are uploaded documents kept, and who can see them? [Document upload drop-off](investigations/document-upload-drop-off.md)

## Spanish labour and data protection lawyer
- Is recruiter confirmation of "not eligible" enough for GDPR art. 22? [Legal note](investigations/legal-ai-act-gdpr-mexico-incentives.md)
- What AI Act duties apply before 2 Dec 2027, and which after? [Legal note](investigations/legal-ai-act-gdpr-mexico-incentives.md)
- Can support calls or incentive pay for sign-ups be offered without labour risk? [Legal note](investigations/legal-ai-act-gdpr-mexico-incentives.md)
- Is asking for optional licence points proof proportionate? [Spain background checks](investigations/spain-background-checks.md)

## Mexican labour and privacy lawyer
- Does the 2025 LFPDPPP need express consent for the talent pool? [Legal note](investigations/legal-ai-act-gdpr-mexico-incentives.md)
- Is the SEMOVI public licence lookup fine for an employer to use? [Mexico background checks](investigations/mexico-background-checks.md)
- What privacy notice wording is needed in the first message? [Legal note](investigations/legal-ai-act-gdpr-mexico-incentives.md)

## Insurer
- Does a personal policy cover delivery work? Shapes the insurance re-ask. [Vehicle and licence rules](investigations/vehicle-and-licence-rules.md)
- Does a policy cover a driver who isn't the owner? [Vehicle and licence rules](investigations/vehicle-and-licence-rules.md)
- Is there a fleet policy that would make the insurance question unnecessary? [Vehicle and licence rules](investigations/vehicle-and-licence-rules.md)

## WhatsApp provider or Meta
- Confirm a licence photo and licence number count as sensitive ID under the policy. [WhatsApp ID document policy](investigations/whatsapp-id-document-policy.md)
- Confirm a link out to an external upload page is fine. [WhatsApp document intake](investigations/whatsapp-document-intake.md)
- Which category will the upload reminder template get (utility or marketing)? Changes cost. [Channels](investigations/channels-whatsapp-vs-sms.md)
- Current per-message prices for Spain and Mexico. [Channels](investigations/channels-whatsapp-vs-sms.md)

## Recruiters (measure in the pilot)
- Average screening call length (assumed about 6 minutes). [Queue and callbacks](investigations/queue-and-callbacks.md)
- Drop-off at the upload page. [Document upload drop-off](investigations/document-upload-drop-off.md)
- How often AI document checks agree with the recruiter. [Document check confidence](investigations/document-check-confidence.md)
- Show-up rate for verified against qualified candidates, to tune score weights. [Lead scoring and city supply](investigations/lead-scoring-and-city-supply.md)
- Tokens per screening, for the cost range. [LLM neutral comparison](investigations/llm-neutral-comparison.md)
