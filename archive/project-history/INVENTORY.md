# Inventering 2026-12-05

Detta är en ögonblicksbild av grundprojektet efter konsolideringen. Siffrorna
avser den kanoniska `data/bibles/FSB.xml` och den fasta referensen
`data/bibles/1917.xml`.

## Text

| Mått | FSB | 1917 |
|---|---:|---:|
| Böcker | 66 | 66 |
| Verser | 31 168 | 31 167 |
| Ord (enkel räkning) | 704 749 | 733 572 |
| Tomma verser | 16 | 18 |

- 30 971 av 31 167 gemensamma verser skiljer sig mellan FSB och 1917.
- 196 verser är identiska.
- FSB har en extra versnyckel: Luk 17:37, enligt Nestle 1904.
- Versluckor finns i Luk 23:17 och Apg 28:29 i båda filerna.
- XML-filerna är nu välformade och har `<XMLBIBLE>` som rot.

## Grekisk grundtext

- **Nestle 1904** finns i `data/greek/`.
  - 27 böcker, 7 943 verser, 137 779 ord.
  - Word-level: `data/greek/nestle1904-morph.tsv`.
  - Verse-level: `data/greek/nestle1904-verses.tsv`.
  - Källa: `biblicalhumanities/Nestle1904`, commit `713f28a`.
  - Licens: texten är public domain, morfologin CC0.
- FSB har 7 955 nytestamentliga versnycklar. Nestle 1904 har 7 943.
- **Komplettering 2026-12-05:** Kol 3:25 och Kol 4:2–18 är nu tillagda i både
  FSB och 1917. FSB:s Kol 3:1 är rättad, och Joh 5:4 är ifylld från Nestle
  1904.
- **Luk 17** är justerad till Nestle 1904:s numrering: FSB har nu en tom
  17:36 och texten ”Var, Herre?” i 17:37. 1917 behåller traditionell numrering.
- **Kvarvarande skillnad:** Endast Mark 16:99 saknas i FSB. Det är ett
  specialblock i Nestle 1904, inte en vanlig vers.
- **Tomma FSB-verser:** 13 tomma nytestamentliga verser saknas i Nestle 1904.
  Det är kända textutelämningar, inte textförluster.
- **Textvariant:** I Kol 4:15 följer FSB Nestle 1904 (Nymfa, hennes hem).
  1917 har Nymfas och hans hus.

## Kvarstående kvalitetsfrågor i texten

Dessa är inte åtgärdade i kompletteringen. De kräver en separat textgranskning.

- **Namnformer är inkonsekventa:** Mose 735 / Moses 105, Jesus 932 / Jesu 17,
  Sion 121, Hedningarna 8 / hedningarna 125, Fadern 110 / fadern 12,
  Anden 74 / anden 62, "den helige Ande" 45 / "den Helige Ande" 6.
- **Kvarvarande 1917-ord:** alltså 259, såsom 23, vilken/vilka/vilket ca 438,
  ty ca 20, icke 22, Fader 33, ske 145, må 80.
- **Misstänkta översättningsfel i Kol 3:** 3:5 har ”Så dör nu era lemmar” där
  imperativen bör vara ”Döda därför era lemmar”. 3:8 har ”intensitet” och
  ”skämtsamma ord” där 1917 har ”häftighet” och ”skamligt tal”. Dessa bör
  granskas i nästa textpass.
- **Metadata:** `bname` är delvis tysk/legacy, till exempel `Richter`,
  `2 Könige`, `1 Chronik`, `Sprüche`, `Matthäus`, `Apostelgeschichte`,
  `Römer`, `1 Korinther`, `Epheser`, `Philipper`, `Offenbarung`. `bsname` är
  modern svenska.
- **Citattecken:** flera böcker har udda antal citattecken. Kör
  `python3 scripts/validate.py` för aktuell lista. En del kan vara citat över
  kapitelgränser, men långt ifrån allt.
- **Tomma verser:** 16 i FSB, 18 i 1917. De är tomma även i 1917 och behöver en
  framtida policy för textvarianter.

## Legacy som arkiverades

| Material | Status |
|---|---|
| SQLite-databas | 31 148 rader, 651 `approved=2`, 10 äldre läsningar, 15 feltnumrerade Hesekiel-dubbletter. Innehöll ingen nyare text. |
| HTML-bygge | 29 mars-snapshot. Kunde reproduceras från `web/utils/FSB_xml` + ordlistor. |
| Checks | 245 flaggade verser, alla i Psaltaren. |
| Replacements | 56 gamla regler. |
| Statistik | `word_stats.json` med 688 171 ord, stale mot nuvarande 704 348. |
| LLM-workflows | Alla gamla moderniserings- och QA-flöden. |

## Översättningsstöd tillagt 2026-12-05

- `scripts/chapter.py` läser ett kapitel med Nestle 1904 och FSB sida vid sida.
  `--morph`, `--verses` och `--json` finns.
- `scripts/track.py` håller status per nytestamentligt kapitel.
- `data/translation/status.json` är statusfilen. Granskade kapitel sparar
  SHA-256-hashar för FSB- och grekisk text, så ändringar gör kapitlet
  inaktuellt.
- Se `docs/ARBETSFLODE.md`.

## Uppskjutet till nästa fas

- Versalignment och interlineärdata.
- Ordlista och termbas.
- Fotnots- och variantpolicy, inklusive XML-format.
- Säkert kapitelbaserat redigeringsflöde.
- Stil- och QA-kontroll utöver `scripts/validate.py`.
- Hebreisk grundtext för Gamla testamentet.

Språkguiden finns i `docs/TRANSLATION_GUIDE.md` (principdokument version 0.3).
