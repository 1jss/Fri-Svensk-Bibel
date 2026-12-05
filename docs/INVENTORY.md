# Inventering 2026-12-05

Detta är en ögonblicksbild av grundprojektet efter konsolideringen. Siffrorna
avser den kanoniska `data/bibles/FSB.xml` och den fasta referensen
`data/bibles/1917.xml`.

## Text

| Mått | FSB | 1917 |
|---|---:|---:|
| Böcker | 66 | 66 |
| Verser | 31 149 | 31 149 |
| Ord (tidigare räkning) | 704 348 | 733 191 |
| Tomma verser | 16 | 18 |

- 30 953 av 31 149 verser skiljer sig mellan FSB och 1917.
- 196 verser är identiska.
- Versluckor finns i Luk 23:17 och Apg 28:29 i båda filerna.
- XML-filerna är nu välformade och har `<XMLBIBLE>` som rot.

## Grekisk grundtext

- **Nestle 1904** finns i `data/greek/`.
  - 27 böcker, 7 943 verser, 137 779 ord.
  - Word-level: `data/greek/nestle1904-morph.tsv`.
  - Verse-level: `data/greek/nestle1904-verses.tsv`.
  - Källa: `biblicalhumanities/Nestle1904`, commit `713f28a`.
  - Licens: texten är public domain, morfologin CC0.
- FSB har 7 936 nytestamentliga versnycklar. Nestle 1904 har 7 943.
  Skillnaden beror delvis på versnumrering och delvis på textluckor.
- Versnumreringen är inte alltid 1:1 mot FSB. Se `data/greek/README.md`.
- **Känd textlucka i FSB:** Kolosserbrevet 3:25 och hela 4:2–18 saknas i FSB
  men finns i Nestle 1904. Det är 18 verser som måste hanteras i en separat
  textgranskning.
- **Luk 17:36/37** är förskjutet: FSB:s 17:36 motsvarar Nestle 1904:s 17:37.
- **Mark 16:99** är ett specialblock i Nestle 1904, inte en vanlig vers.
- **Tomma FSB-verser:** 12 av FSB:s tomma nytestamentliga verser saknas i
  Nestle 1904. **Joh 5:4** är tom i FSB men har text i Nestle 1904.

## Kvarstående kvalitetsfrågor i texten

Dessa är inte åtgärdade i cleanup-fasen. De kräver en separat textgranskning.

- **Namnformer är inkonsekventa:** Mose 735 / Moses 105, Jesus 932 / Jesu 17,
  Sion 121, Hedningarna 8 / hedningarna 125, Fadern 110 / fadern 12,
  Anden 74 / anden 62, "den helige Ande" 45 / "den Helige Ande" 6.
- **Kvarvarande 1917-ord:** alltså 259, såsom 23, vilken/vilka/vilket ca 438,
  ty ca 20, icke 22, Fader 33, ske 145, må 80.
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

## Uppskjutet till nästa fas

- Versalignment och interlineärdata.
- Ny tracker för översättningsstatus.
- Ordlista.
- Fotnots- och variantpolicy.
- Hebreisk grundtext för Gamla testamentet.

Språkguiden finns i `docs/TRANSLATION_GUIDE.md` (principdokument version 0.3).
