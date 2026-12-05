# Archive

Här ligger material som inte längre är en del av det aktiva grundprojektet.
Inget i denna mapp är kanoniskt. Redigera inte filerna här; återställ dem med
git om de behövs igen.

## Innehåll

| Mapp | Innehåll |
|---|---|
| `legacy-web/` | Gammal webbapp (`next`), gammal HTML/editor (`prod`) och gammalt bygge (`utils`), inklusive 29 mars-snapshoten av FSB och genererad HTML. |
| `legacy-workflows/` | Gamla LLM-, moderniserings-, numbers-, replacement- och QA-flöden samt gamla check_scripts och LLM-runner. |
| `legacy-analysis/` | Gammal ordstatistik och analysrapport. |
| `legacy-llm/` | Träningsdata, blacklist och godkännandefiler för LLM. |
| `legacy-dashboard/` | Gammal dashboard, edit-logg och xml_content. |
| `legacy-data/changes/` | Gamla replacements- och new_words-filer. |
| `legacy-data/checks/` | Gamla checks och checks_old. |
| `snapshots/` | Äldre arbetskopior, bland annat `FSB_pre_2026-01-17.xml`. |
| `legacy-instructions/` | Gammal README, PROMPT, TODO, WEBPLAN, package.json, package-lock och config.js. |

## Varför ligger det här?

- Det gamla materialet är bundet till 1917-baserad modernisering, gamla
  radnummer eller en databas som nu är arkiverad.
- Det skulle annars blandas ihop med den kanoniska texten och den nya
  grekiska revisionsfasen.
- Git-historiken finns kvar, så inget arbete är förlorat.

## Återställning

Exempel:

```sh
git mv archive/legacy-web web
git mv archive/legacy-workflows workflows
git mv archive/legacy-data/changes data/changes
```
