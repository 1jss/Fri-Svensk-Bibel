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
