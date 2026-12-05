# Grundpipeline

## Nuvarande aktiv pipeline

1. **Kanonisk FSB-text:** `data/bibles/FSB.xml`.
2. **Historisk referens:** `data/bibles/1917.xml` (används inte som norm).
3. **Grekisk grundtext:** `data/greek/nestle1904-morph.tsv` och genererad
   `data/greek/nestle1904-verses.tsv`.
4. **Språkguide:** `docs/TRANSLATION_GUIDE.md` (principdokument version 0.3).
5. **Validering:** `python3 scripts/validate.py`.
6. **Greek parser:** `python3 scripts/parse_greek.py`.

Det finns ingen aktiv databas, ingen aktiv HTML-build och ingen aktiv
LLM-pipeline i grundprojektet. Allt sådant ligger i `archive/`.

## Regler

- `data/bibles/FSB.xml` är enda källan för FSB-texten.
- Nya testamentets text granskas mot Nestle 1904. FSB är rådgivande, inte
  normerande.
- `data/bibles/1917.xml` är read-only och endast historisk referens. Den ingår
  inte i språkguidens källhierarki.
- Derivat (databas, HTML, statistik) får aldrig redigeras direkt. De ska kunna
  genereras om från den kanoniska källan.
- Textändringar kräver ett uttryckligt beslut och ska dokumenteras. Strukturella
  ändringar (rot, metadata, formatering) får göras utan att `<VERS>`-texten
  ändras, men ska verifieras med hash eller diff.
- En ändring som påverkar `<VERS>`-texten ska alltid följas av
  `python3 scripts/validate.py`.

## Nästa fas

Nästa fas är en ny gransknings- och översättningspipeline för revision av Nya
testamentet mot Nestle 1904. Grundtexten är vald och inlagd i `data/greek/`,
men själva revisionsflödet är inte påbörjat.

Följande är medvetet uppskjutet:

- versalignment och interlineärdata,
- ny tracker för översättningsstatus,
- ordlista,
- fotnots- och variantpolicy.

Språkguiden finns i `docs/TRANSLATION_GUIDE.md` (version 0.3) och ska läsas
tillsammans med ordlistan när den tas fram.

Beslut om dessa ska fattas i nästa fas, inte i cleanup-fasen.
