---
title: Spain background and document checks
question: Which licence, fines, criminal record and identity checks can an employer in Spain lawfully run on a delivery driver?
date: 2026-12-26
strength: Weak
status: on-site needed
feeds_decisions: [../decisions/onboarding-document-checks.md]
supersedes: none
superseded_by: none
---
# Spain background and document checks

## At a glance
- **Question:** What can we check on a Spanish driver candidate, and how?
- **Answer:** Licence class and validity through the candidate's own DGT proof, plus an identity document match. No criminal records, fines, social media or credit checks.
- **Changed in the build:** the candidate uploads their DGT licence proof on the upload page and a recruiter reads class and validity against the declared vehicle.
- **Confidence:** Weak. DGT pages timed out, so points and fines rest on one search summary; the court ruling comes from a law firm article. Desk research, not legal advice.
- **Open on site:** criminal records and fines with a Spanish employment and data protection lawyer; a real DGT proof sample.

## Checks

| Check | Available to employer | Legal for this role | In the flow |
| --- | --- | --- | --- |
| Licence validity and classes | Yes, via candidate | Yes | Upload DGT proof, recruiter checks |
| Points balance | Yes, via candidate | Only if shared freely | Optional, recruiter signal only |
| Fines history | No | Unclear | Not offered |
| Criminal record certificate | Via candidate | Unsettled | Not built |
| Sexual offence certificate | Via candidate | No (roles with minors only) | Never |
| Social media, credit | Partly | No | Never |
| DNI or NIE | Via candidate | Yes, if limited | Upload, match name to licence, work permit check |

## Conclusions
- No public route for a normal employer to query the DGT. The holder can see their own licence and points with Cl@ve or the miDGT app and download proof (Weak, search summary). [DGT consulta de puntos](https://sede.dgt.gob.es/es/permisos-de-conducir/permiso-por-puntos/consulta-de-puntos/).
- Criminal data can only be processed when a rule with force of law allows it (Strong). [LOPDGDD art. 10](https://www.boe.es/buscar/act.php?id=BOE-A-2018-16673&p=20210101&tn=1#a10).
- The AEPD says an employer generally can't require a criminal record certificate (Strong). [AEPD FAQ](https://www.aepd.es/preguntas-frecuentes/3-proteccion-de-datos-en-el-ambito-laboral/FAQ-0307-se-pueden-solicitar-los-antecedentes-penales-para-un-puesto-de-trabajo).
- A 2026 Audiencia Nacional ruling annulled the AEPD's fine on Amazon Flex for asking delivery drivers for one. Not a general permission, and the appeal status is unknown (Weak). [Ecija](https://www.ecija.com/actualidad-insights/la-audiencia-nacional-anula-la-sancion-de-la-aepd-a-amazon-por-exigir-certificados-negativos-de-antecedentes-penales/), 2026-08-17.
- Points balance is a weak proxy for heavy fines anyway, and fines aren't shown (Judgment).

## Reasoning
- The law and the regulator point one way on criminal records and one court points the other, so it's unsettled. Unsettled plus high harm means don't build it.
- Licence proof through the candidate avoids needing a lookup we can't get, and the candidate already has free access.
- Searched for a CSV code or QR on the free DGT proof to verify it's genuine. Found nothing, so the free proof is treated as unverified.
- The minors certificate rule moved in LO 8/2021; the new text wasn't read.
- The "informe de conductor" page wasn't read, so we don't rely on it.

## Assumptions
- **A1 Fines:** no employer route found, so don't ask. On-site: Spanish employment and data protection lawyer.
- **A2 Minors certificate:** limited to roles with regular contact with minors. On-site: read LO 8/2021 art. 57.
- **A3 Social media and credit:** no, on data minimisation and job relevance. Not checked against a live source.
- **A4 Identity:** yes, minimal. On-site: confirm retention with the lawyer.
- **A5 Proof validity:** treat the free proof as unverified; ask for the official certificate (EUR 8.67) only if real proof is needed. On-site: check a real DGT sample for a CSV code.

## Sources
- [DGT consulta de puntos](https://sede.dgt.gob.es/es/permisos-de-conducir/permiso-por-puntos/consulta-de-puntos/), accessed 2026-12-26, search summary only.
- [BOE, LOPDGDD art. 10](https://www.boe.es/buscar/act.php?id=BOE-A-2018-16673&p=20210101&tn=1#a10), updated 2025-12-27, criminal data rule.
- [AEPD FAQ on criminal records](https://www.aepd.es/preguntas-frecuentes/3-proteccion-de-datos-en-el-ambito-laboral/FAQ-0307-se-pueden-solicitar-los-antecedentes-penales-para-un-puesto-de-trabajo), accessed 2026-12-26, regulator's view.
- [Ecija on the Audiencia Nacional ruling](https://www.ecija.com/actualidad-insights/la-audiencia-nacional-anula-la-sancion-de-la-aepd-a-amazon-por-exigir-certificados-negativos-de-antecedentes-penales/), 2026-08-17, law firm article.
- [BOE, LO 1/1996](https://www.boe.es/buscar/act.php?id=BOE-A-1996-1069), updated 2021-06-05, old minors rule.
