# Cleanup 2026-12-05

Målet var att samla grundprojektet kring en enda kanonisk text och flytta allt
gammalt material som inte längre är relevant för nästa fas.

## Princip

- **Flytta, radera inte.** Allt ligger kvar i git-historiken och kan återställas.
- **Inga bibeltextändringar.** Endast XML-rot, metadata och filstruktur ändrades.
- **En källa.** `data/bibles/FSB.xml` är kanonisk. `1917.xml` är fast referens.

## Ny struktur

```
data/bibles/FSB.xml            Kanonisk FSB-text
data/bibles/1917.xml           Historisk 1917-referens
data/greek/                    Nestle 1904, word-level och verse-level
scripts/validate.py            Validering
scripts/parse_greek.py         Bygger grekisk verse-level TSV
docs/                          Dokumentation
archive/                       Legacy, snapshots och gamla byggen
README.md
LICENSE
config.js
package.json
.gitignore
.gitattributes
```

## Flyttat till `archive/`

| Från | Till | Innehåll |
|---|---|---|
| `web/` | `archive/legacy-web/` | `next` (DB-app), `prod` (gammal HTML/editor), `utils` (split/build, ordlistor, 29 mars-snapshot). |
| `workflows/` | `archive/legacy-workflows/` | Alla gamla LLM-, moderniserings-, numbers-, replacement- och QA-flöden, inklusive `xml-sync`. |
| `check_scripts/` | `archive/legacy-workflows/check_scripts/` | Gamla ad hoc-kontroller. |
| `utils/` | `archive/legacy-workflows/utils/` | Gammal LLM-runner. |
| `analysis/` | `archive/legacy-analysis/` | Gammal ordstatistik och rapporter. |
| `llm/` | `archive/legacy-llm/` | Träningsdata, blacklist och godkännandefiler. |
| `project_dashboard/` | `archive/legacy-dashboard/` | Gammal dashboard och edit-logg. |
| `data/changes/` | `archive/legacy-data/changes/` | Gamla replacements- och new_words-filer. |
| `data/checks/` | `archive/legacy-data/checks/` | Gamla checks och checks_old. |
| `data/bibles/FSB_pre.xml` | `archive/snapshots/FSB_pre_2026-01-17.xml` | Äldre arbetskopia med 31 dubbletter. |
| `README.md` | `archive/legacy-instructions/README.old.md` | Gammal README. |
| `PROMPT.md` | `archive/legacy-instructions/PROMPT.md` | Gammal LLM-instruktion. |
| `TODO.txt` | `archive/legacy-instructions/TODO.txt` | Gammal TODO. |
| `WEBPLAN.md` | `archive/legacy-instructions/WEBPLAN.md` | Gammal webbplan. |
| `package.json` | `archive/legacy-instructions/package.json` | Gammal package.json med LLM- och sqlite-beroenden. |
| `package-lock.json` | `archive/legacy-instructions/package-lock.json` | Gammal låsfil. |
| `config.js` | `archive/legacy-instructions/config.js` | Gammal konfiguration med paths till arkiverade mappar. |

## Kvar i aktivt träd

- `data/bibles/FSB.xml` och `data/bibles/1917.xml`.
- `data/greek/` med Nestle 1904.
- `scripts/validate.py` och `scripts/parse_greek.py`.
- `docs/`.
- `README.md`, `LICENSE`.
- Minimala `config.js` och `package.json` för framtida skript.
- `.gitignore`, `.gitattributes`.

## Vad som togs bort

Ingenting raderades. HTML-bygget är inte längre aktivt, men hela det gamla
bygget och dess output ligger i `archive/legacy-web/`.

## Återställning

Exempel:

```sh
git mv archive/legacy-web web
git mv archive/legacy-workflows workflows
git mv archive/legacy-data/changes data/changes
```

En enskild fil kan återställas från git-historiken med `git show` eller
`git checkout` från den commit där den fanns.

## Verifiering

```sh
python3 scripts/validate.py
```

Förväntat resultat:

- 0 errors.
- 66 böcker. Efter kompletteringen 2026-12-05: 31 168 verser i FSB och
  31 167 i 1917 (FSB har en extra vers i Luk 17).
- Varningar för kända versluckor och citatteckenbalans.

## Kända varningar efter cleanup

- `FSB.xml` och `1917.xml` har versluckor i Luk 23:17 och Apg 28:29.
- 16 tomma verser i `FSB.xml` (18 i `1917.xml`).
- Flera böcker har udda antal citattecken. Detta är en känd kvalitetsfråga och
  påverkar inte XML-strukturen. Den bör hanteras i en separat textgranskning.
