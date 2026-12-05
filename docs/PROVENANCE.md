# Provenance och versionshistorik

Denna fil dokumenterar vilken FSB-version som är kanonisk, vilka andra filer
som är derivat eller snapshots, och vilka belägg som ligger bakom besluten.

## Sammanfattning

| Roll | Fil | Status |
|---|---|---|
| Kanonisk FSB-källa | `data/bibles/FSB.xml` | Nyast. Senaste textändring `d694b9b`, 2026-05-11. |
| Historisk referens | `data/bibles/1917.xml` | Låst historisk referens. Ändras inte och är inte norm i språkguiden. |
| Arkivsnapshot | `archive/snapshots/FSB_pre_2026-01-17.xml` | Äldre arbetskopia. Inte kanonisk. |
| Arkiv | `archive/legacy-web/` | Gammal HTML, editor, DB-app och 29 mars-snapshot. |
| Arkiv | `archive/legacy-data/` | Gamla replacements- och checks-filer. |
| Arkiv | `archive/legacy-workflows/` | Gamla LLM-, moderniserings- och checkflöden. |

## Kanonisk källa: `data/bibles/FSB.xml`

`data/bibles/FSB.xml` är den enda källan för FSB-texten.

- 66 böcker.
- 31 149 verser.
- Senaste textändring: commit `d694b9b`, 2026-05-11.
- XML-roten är `<XMLBIBLE>` och filen validerar mot `scripts/validate.py`.

## Bevis: webbkopian är en fryst snapshot

`web/utils/FSB_xml/*.xml` (nu i `archive/legacy-web/utils/FSB_xml/`) är
vers-för-vers identisk med `FSB.xml` vid commit `54293ae`, 2026-03-29.

- 31 149 av 31 149 verser var identiska.
- Efter `54293ae` har `FSB.xml` fått 40 commits.
- 3 649 verser skiljer sig mellan 29 mars-snapshoten och nuvarande `FSB.xml`.

Webbkopian är alltså inte en alternativ källa. Den är en äldre kopia.

## Bevis: `FSB_pre.xml` är äldre

`FSB_pre.xml` (nu `archive/snapshots/FSB_pre_2026-01-17.xml`) är en äldre
arbetskopia.

- Senast ändrad 2026-01-17.
- 31 151 `<VERS>`-poster.
- Endast 31 120 unika versnycklar.
- 31 dubbletter.
- Den ska inte användas som källa eller jämförelsebas.

## Bevis: databasen innehåller ingen nyare text

`web/next/fsb_approval.db` (nu i `archive/legacy-web/next/`) var ett derivat av
FSB.xml och 1917.xml. Den innehöll:

- 31 148 rader.
- 651 verser med `approved=2`.
- 0 verser med `approved=1`.
- 30 497 verser med `approved=0`.

Jämförelse mot nuvarande `FSB.xml`:

- 31 123 av 31 133 gemensamma verser var identiska.
- 10 verser hade äldre eller annan text.
- 15 DB-poster saknade motsvarighet i `FSB.xml`.
- 16 tomma verser i `FSB.xml` saknades i DB.

De 10 avvikande verserna:

| Vers | DB-text | Slutsats |
|---|---|---|
| 1 Mos 3:15 | Saknar avslutande citattecken | Äldre citatläge. FSB.xml är nyare. |
| Matt 6:8 | "Ett far" | Äldre/ogrammatiskt. FSB.xml har "Er far". |
| Luk 1:27 | "förlovad" | Matchar 29 mars-snapshoten. FSB.xml har nyare "trolovad". |
| Luk 2:37 | "åttiofyra" | Matchar 29 mars-snapshoten. FSB.xml har "84". |
| Luk 23:34 | "Fader" | Matchar äldre commit. FSB.xml har "Far". |
| Luk 23:46 | "Fader" | Matchar äldre commit. FSB.xml har "Far". |
| Luk 3:7 | Avslutande citattecken | Äldre citatläge. FSB.xml är nyare. |
| Joh 6:40 | "Faders" | Matchar äldre commit. FSB.xml har "Fars". |
| Ef 3:15 | Avslutande "-" | Matchar 29 mars-snapshoten. FSB.xml har tagit bort strecket. |
| Ef 4:5 | "Fader" | Matchar äldre commit. FSB.xml har "Far". |

De 15 DB-posterna utan motsvarighet i `FSB.xml` var feltnumrerade dubbletter:

- Hesekiel 5:18–28 motsvarar Hesekiel 12:18–28.
- Hesekiel 13:24–27 motsvarar Hesekiel 7:24–27.

Slutsats: databasen innehöll ingen nyare text än `FSB.xml`. Den har arkiverats
och ska inte användas som källa. Alla godkännanden var dessutom baserade på
1917, inte på grekisk grundtext.

## HTML-bygget

`web/prod/FSB/*.html` var genererad HTML från 29 mars-snapshoten. Den kunde
reproduceras exakt från `web/utils/FSB_xml` med
`web/utils/ordlistorHtml/*.json` (verifierat på `01.html`).

HTML-bygget är arkiverat. Det finns ingen aktiv HTML-pipeline i grundprojektet.

## Gamla kontroller och statistik

- `data/checks/checks.json` innehöll 245 flaggade verser, alla i Psaltaren.
  Kontrollen var knuten till radnummer i `FSB.xml` och omfattade inte övriga
  böcker.
- `data/checks/checks_old.json` var en äldre version.
- `analysis/word_stats.json` var stale: 688 171 ord mot nuvarande `FSB.xml`s
  704 348 ord.
- `data/changes/replacements.json` innehöll 56 gamla replacementsregler.

Allt detta ligger i `archive/` och är inte en del av den aktiva grunden.

## Strukturella fel som åtgärdades

Före konsolideringen var XML-filerna inte välformade:

- `FSB.xml` saknade öppnande `<XMLBIBLE>` och slutade med `</xml>`.
- `1917.xml` saknade öppnande `<XMLBIBLE>`.
- Metadata var missvisande: `FSB.xml` angav `FSB 25.05` / `2025-05-17`, och
  `1917.xml` angav `FSB 20.03` / `2020-03-30`.

Åtgärder:

- `<XMLBIBLE>` lades till som rot i båda filerna.
- `</xml>` ersattes med `</XMLBIBLE>` i `FSB.xml`.
- `FSB.xml` fick titeln `FSB 26.05` och datumet `2026-05-11`.
- `1917.xml` fick titeln `Svenska 1917` och datumet `1917`.

## Bevis: ingen bibeltext ändrades

SHA-256 över alla `<VERS>`-texter före och efter de strukturella ändringarna:

| Fil | SHA-256 |
|---|---|
| `FSB.xml` | `6097011187892c289096f78c20fd2682e694f2abef3bd0eef63bc174f0c5fae5` |
| `1917.xml` | `1aa1e870af7d77a42d145b4b02be2c7e2272dcf64547d04b06e40ad02b363082` |

Hashen var oförändrad efter åtgärderna.
