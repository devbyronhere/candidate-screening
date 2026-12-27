---
title: Right to work and minimum age, Spain and Mexico
question: Should right to work and age be screening questions in each country, how often do they disqualify, and how is proof normally checked?
date: 2026-12-27
strength: Moderate
status: on-site needed
feeds_decisions: [../decisions/right-to-work-and-age.md]
supersedes: none
superseded_by: none
---
# Right to work and minimum age, Spain and Mexico

## At a glance
- **Question:** do we ask about right to work and age, and how is proof checked?
- **Answer:** Spain: both are yes or no knockouts, and lack of a permit is likely a frequent disqualifier, so non-EU applicants upload proof before a recruiter calls. Mexico: 18+ is a legal must for moto delivery, right to work is a light yes or no that rarely triggers, proof checked at onboarding.
- **Changed in the build:** two new questions, a per-country proof upload setting.
- **Confidence:** Moderate. Law is Strong; how often it disqualifies has no official figure. Desk research, not legal advice.
- **Open on site:** lawyer checks listed under Assumptions.

## Spain
- **Who needs a permit:** Spanish, EU, EEA and Swiss nationals need nothing. Everyone else needs a status that authorises work; a NIE alone isn't one, and the TIE must say it authorises work (Strong, [Factorial](https://factorial.es/blog/como-contratar-extranjeros-espana-requisitos/)).
- **Asylum seekers:** the first red card doesn't allow work, the renewal after 6 months does (Strong, [UNHCR Spain](https://help.unhcr.org/spain/solicitar-asilo-en-espana/solicitantes-de-asilo/)).
- **Students:** a study stay allows up to 30 h a week since 20 May 2025 (Strong, [La Moncloa](https://www.lamoncloa.gob.es/serviciosdeprensa/notasprensa/inclusion/Paginas/2025/200525-nuevo-reglamento-extranjeria.aspx)).
- **Sanction:** hiring without authorisation is "muy grave", EUR 10,001 to 100,000 per worker (Strong, [Iberley, LO 4/2000 art. 54](https://www.iberley.es/legislacion/articulo-54-ley-organica-extranjeria)).
- **How often it disqualifies:** about 29% of hostelería affiliates are foreign ([La Moncloa](https://www.lamoncloa.gob.es/serviciosdeprensa/notasprensa/inclusion/paginas/2026/160126-balance-anual-afiliados-extranjeros.aspx)), and reports on Glovo account renting describe many riders without papers ([Merca2](https://www.merca2.es/2025/06/21/la-contratacion-no-acaba-con-el-alquiler-ilegal-de-cuentas-de-glovo-2205774/)). No official figure. Likely frequent (Moderate).
- **Age:** work allowed from 16 with parental consent, no night work under 18 (22:00 to 06:00) ([ET art. 6](https://www.cuestioneslaborales.es/estatuto-trabajadores/articulo-6/)). AM from 15, A1 from 16, B from 18 ([Mapfre](https://www.motor.mapfre.es/consejos-practicos/seguridad-vial/limite-de-edad-para-conducir-en-espana/)). Chains still ask for 18+ ([InfoJobs Telepizza](https://www.infojobs.net/valladolid/repartidor-de-pizzas-para-valladolid/of-ib3268c95a54be4add153d3ef94c129)), likely because dinner shifts run past 22:00 and fleet insurance (Moderate, our inference).

## Mexico
- **Who needs a permit:** Mexicans need nothing beyond CURP and INE. Foreigners need a residence or visitor status that allows paid work (Strong, [Ley de Migración](https://www.gob.mx/cms/uploads/attachment/file/907543/LMigra.pdf)).
- **Employer duty:** INM employer registration to hire foreigners ([Justia](https://mexico.justia.com/derecho-corporativo/constancia-de-inscripcion-de-empleador-de-extranjeros)); no specific employer fine found (Weak, lawyer check).
- **How often it disqualifies:** about 3 in 10 platform riders are migrants ([Grupo Animal, Jun 2026](https://grupoanimal.mx/estados/operativos-motociclistas-cdmx-repartidores-migrantes-acoso-inm-policia)), many with pending refugee claims. For an own fleet, occasional, not the main problem (Weak).
- **Age:** work from 15, but under 18s are banned from driving motor vehicles for work (Strong, [LFT art. 176 VI](https://mexico.justia.com/federales/leyes/ley-federal-del-trabajo/titulo-quinto-bis)), even though CDMX issues a moto permit from 16 ([Time Out](https://www.timeoutmexico.mx/ciudad-de-mexico/que-hacer/permiso-conducir-moto-menores-de-edad-requisitos-cdmx)).

## Verification
- Spain: employer sees the original DNI, TIE or passport, keeps a copy, registers with Seguridad Social. No public right-to-work lookup.
- Mexico: CURP on RENAPO, INE on the [lista nominal](https://listanominal.ine.mx/scpln/) page, migration card copy for foreigners. Vendors such as [Veriff](https://devdocs.veriff.com/docs/combined-inecurp-database-verification-guide) and [Truora](https://dev.truora.com/guides/check_type_person_guide/) do database plus photo checks.
- A document photo is the norm in both countries.

## Assumptions
- **Assumption:** 18+ in Spain is client policy, not law. Check: client ops and insurer.
- **Assumption:** a pre-call proof upload in Spain won't cause heavy drop-off. Check: pilot and measure.
- **Assumption:** asking about work authorisation (not nationality) is lawful and minimal under GDPR. Check: Spanish lawyer.
- **Assumption:** LFT art. 176 VI covers moto delivery; Mexico has no employer fine. Check: Mexican lawyer.

## Sources
All accessed 2026-12-27.
- [Factorial](https://factorial.es/blog/como-contratar-extranjeros-espana-requisitos/): what employers check when hiring foreigners.
- [UNHCR Spain](https://help.unhcr.org/spain/solicitar-asilo-en-espana/solicitantes-de-asilo/): asylum seekers can work after 6 months.
- [La Moncloa, new Reglamento](https://www.lamoncloa.gob.es/serviciosdeprensa/notasprensa/inclusion/Paginas/2025/200525-nuevo-reglamento-extranjeria.aspx): students 30 h a week.
- [Iberley, LOEX art. 54](https://www.iberley.es/legislacion/articulo-54-ley-organica-extranjeria): offence and fine.
- [La Moncloa, foreign affiliates 2025](https://www.lamoncloa.gob.es/serviciosdeprensa/notasprensa/inclusion/paginas/2026/160126-balance-anual-afiliados-extranjeros.aspx): hostelería 28.8% foreign.
- [Merca2](https://www.merca2.es/2025/06/21/la-contratacion-no-acaba-con-el-alquiler-ilegal-de-cuentas-de-glovo-2205774/): account renting.
- [Cuestiones Laborales, ET art. 6](https://www.cuestioneslaborales.es/estatuto-trabajadores/articulo-6/): minors at work.
- [Mapfre](https://www.motor.mapfre.es/consejos-practicos/seguridad-vial/limite-de-edad-para-conducir-en-espana/): licence ages.
- [InfoJobs Telepizza](https://www.infojobs.net/valladolid/repartidor-de-pizzas-para-valladolid/of-ib3268c95a54be4add153d3ef94c129): 18+.
- [Ley de Migración](https://www.gob.mx/cms/uploads/attachment/file/907543/LMigra.pdf): official text.
- [Justia, employer registration](https://mexico.justia.com/derecho-corporativo/constancia-de-inscripcion-de-empleador-de-extranjeros): INM registration.
- [Grupo Animal](https://grupoanimal.mx/estados/operativos-motociclistas-cdmx-repartidores-migrantes-acoso-inm-policia): migrant share of riders.
- [Justia, LFT minors](https://mexico.justia.com/federales/leyes/ley-federal-del-trabajo/titulo-quinto-bis): art. 176 VI.
- [Time Out Mexico](https://www.timeoutmexico.mx/ciudad-de-mexico/que-hacer/permiso-conducir-moto-menores-de-edad-requisitos-cdmx): moto permit from 16.
- [INE lista nominal](https://listanominal.ine.mx/scpln/), [Veriff](https://devdocs.veriff.com/docs/combined-inecurp-database-verification-guide), [Truora](https://dev.truora.com/guides/check_type_person_guide/): verification options.
