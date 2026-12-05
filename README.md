# Fri Svensk Bibel (FSB)

FSB är en svensk helbibel som ska vara fri att använda, ändra och sprida utan
krav på attribution. Texten är licensierad under **CC0 1.0 Universal**.

## Status

Grundprojektet konsoliderades 2026-12-05.

- `data/bibles/FSB.xml` är den enda kanoniska FSB-källan.
  - 66 böcker, 31 168 verser.
  - Kompletterad 2026-12-05 med Kol 3:25, Kol 4:2–18, Joh 5:4 och
    Lukas 17 enligt Nestle 1904.
- `data/bibles/1917.xml` är en historisk referens. Den ingår inte i
  språkguidens källhierarki. Referensen kompletterades 2026-12-05 med de
  kolossverser som saknades i den lokala kopian.
- All äldre moderniserings-, LLM-, HTML- och databaspipeline är flyttad till
  `archive/`.
- Ingen bibeltext ändrades vid konsolideringen. Endast XML-rot, metadata och
  filstruktur rensades.
- Språkguiden finns som principdokument i `docs/TRANSLATION_GUIDE.md`
  (version 0.3).
- Nestle 1904 finns i `data/greek/` som word-level TSV och genererad
  verse-level TSV.
- Nästa fas är en ny gransknings- och översättningspipeline för revision mot
  Nestle 1904. Den är inte påbörjad i detta steg.

## Struktur

```
data/bibles/FSB.xml          Kanonisk FSB-text
data/bibles/1917.xml         Historisk 1917-referens
data/greek/                  Nestle 1904, word-level och verse-level
scripts/validate.py          Strukturell validering av XML-filerna
scripts/parse_greek.py       Bygger verse-level TSV från Nestle 1904
docs/                        Provenance, cleanup, pipeline och beslut
archive/                     Äldre verktyg, versioner och snapshots
LICENSE                      CC0 1.0
```

## Validering

Kör:

```sh
python3 scripts/validate.py
```

Scriptet kontrollerar bland annat:

- att båda filerna är välformade XML-filer med `<XMLBIBLE>` som rot,
- att det finns 66 böcker och 31 168 verser i FSB samt 31 167 i 1917,
- att FSB och 1917 har samma versnycklar,
- dubbletter, versluckor och tomma verser,
- citatteckenbalans per bok (varning).

Fel ger exitkod 1. Varningar påverkar inte exitkoden om du inte kör
`--strict`.

För att bygga om den grekiska versfilen:

```sh
python3 scripts/parse_greek.py
```

## Dokumentation

- [`docs/INVENTORY.md`](docs/INVENTORY.md) – inventering av text, struktur och
  kvarstående kvalitetsfrågor.
- [`docs/PROVENANCE.md`](docs/PROVENANCE.md) – vilken version som är kanonisk
  och varför.
- [`docs/TRANSLATION_GUIDE.md`](docs/TRANSLATION_GUIDE.md) – språkguiden för
  revision mot Nestle 1904.
- [`data/greek/README.md`](data/greek/README.md) – källa, licens, format och
  kända alignmentskillnader för Nestle 1904.
- [`docs/CLEANUP.md`](docs/CLEANUP.md) – vad som flyttades och varför.
- [`docs/PIPELINE.md`](docs/PIPELINE.md) – regler för grundprojektet och nästa
  fas.
- [`docs/DECISIONS.md`](docs/DECISIONS.md) – beslutlogg.

## Varför `archive/`?

Arkivet finns för att gamla verktyg, statistik, HTML-byggen och snapshots inte
ska blandas ihop med den kanoniska texten. Inget i `archive/` är en källa.
Flyttade filer kan återställas med git om de behövs igen.

## Licens

Hela texten och alla versioner av FSB är licensierade under CC0 1.0 Universal.
Se [`LICENSE`](LICENSE). Du får citera, publicera, ändra och sprida texten utan
att hänvisa till FSB. Om du ändrar texten får den nya texten inte kallas för
Fri Svensk Bibel.
