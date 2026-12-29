# Docs: where to find what

**TL;DR:** candidates in Spain and Mexico apply on WhatsApp, an app nearly everyone online there already has, with nothing to install and no form. That chat feeds a real recruitment platform. Read [features](features.md) first: it covers the whole product without any code. Everything else here is the detail behind it.

| If you want to know | Read | Minutes |
|---|---|---|
| **Start here** | | |
| What it does, why, and what's left out | [Features](features.md) | 10 |
| How the conversation works, on two pages | [Process design at a glance](design.md#process-design-at-a-glance) | 4 |
| What the assignment asked for | [The brief](brief.md) | 5 |
| **The product** | | |
| What a real chat looks like | [Sample conversations](../samples/README.md) | 3 |
| Every rule and edge case | [Full design](design.md#the-detail) | 11 |
| Where each requirement is built and tested | [Requirements map](requirements.md) | 4 |
| **Why it's built this way** | | |
| The choices that matter most, then all of them | [Decisions](decisions/README.md) | 3 to skim |
| The reason for each one, in a few lines | [Why we chose it](why-we-chose.md) | Dip in |
| The research behind them | [Investigations](investigations/README.md) | Dip in |
| **How it's built** | | |
| Architecture, message flow and data | [Technical design](technical-design.md) | 12 |
| The rules the code follows | [Coding rules](coding-rules.md) | 5 |
| How to deploy it, or turn on WhatsApp | [Setup and deploy](setup-twilio-and-deploy.md) | 7 |
| **Quality** | | |
| How well it works, and what it gets wrong | [Eval scorecard](eval-scorecard.md) | 6 |
| What could go wrong, and the fallback | [Risks](risks.md) | 5 |
| What we guessed | [Assumptions](assumptions.md) | 10 |
| **What's next** | | |
| What comes before real candidates, and after | [Roadmap](roadmap.md) | 13 |

## Working notes
These helped build it. You don't need them to understand it.

- [Demo script](demo-script.md): what the video shows and says
- [Interview prep](interview-prep.md): questions to expect, with answers
- [Open questions](open-questions.md): to-dos, and defaults still to confirm
- [On-site checks](on-site-checks.md): what to ask the client
- [Live eval findings](live-eval-findings.md): what the first live runs broke
- [CLAUDE.md](CLAUDE.md): writing rules for this folder
