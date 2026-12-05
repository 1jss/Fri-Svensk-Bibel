# Grundpipeline

## Nuvarande aktiv pipeline

1. **Kanonisk FSB-text:** `data/bibles/FSB.xml`.
2. **Historisk referens:** `data/bibles/1917.xml` (används inte som norm).
3. **Grekisk grundtext:** `data/greek/nestle1904-morph.tsv` och genererad
   `data/greek/nestle1904-verses.tsv`.
4. **Språkguide:** `docs/TRANSLATION_GUIDE.md` (principdokument version 0.3).
5. **Validering:** `python3 scripts/validate.py`.
6. **Greek parser:** `python3 scripts/parse_greek.py`.
7. **Kapitelläsning:** `python3 scripts/chapter.py "Bok KAP"`.
8. **Status per kapitel:** `python3 scripts/track.py` och
   `data/translation/status.json`.

Det finns ingen aktiv databas, ingen aktiv HTML-build och ingen aktiv
LLM-pipeline i grundprojektet. Allt sådant ligger i `archive/`.

## Regler

- `data/bibles/FSB.xml` är enda källan för FSB-texten.
- Nya testamentets text kontrolleras mot Nestle 1904. FSB är rådgivande, inte
  normerande.
- `data/bibles/1917.xml` är read-only och endast historisk referens. Den ingår
  inte i språkguidens källhierarki.
- `data/translation/status.json` är enda källan för status. Ett
  självkontrollerat kapitel sparar hashar för FSB- och grekisk text. Ändras
  någon av dem blir kapitlet inaktuellt och måste kontrolleras om.
- Derivat (databas, HTML, statistik) får aldrig redigeras direkt. De ska kunna
  genereras om från den kanoniska källan.
- Textändringar kräver ett uttryckligt beslut och ska dokumenteras. Strukturella
  ändringar (rot, metadata, formatering) får göras utan att `<VERS>`-texten
  ändras, men ska verifieras med hash eller diff.
- En ändring som påverkar `<VERS>`-texten ska alltid följas av
  `python3 scripts/validate.py`.

## Nästa fas

Nästa fas är revision av Nya testamentet mot Nestle 1904. Grundtexten,
kapitelläsaren och status trackern finns på plats, men själva revisionen är
inte påbörjad.

Följande är medvetet uppskjutet:

- versalignment och interlineärdata,
- ordlista och termbas,
- fotnots- och variantpolicy, inklusive XML-format,
- säkert kapitelbaserat redigeringsflöde,
- stil- och QA-kontroll utöver `scripts/validate.py`.

Språkguiden finns i `docs/TRANSLATION_GUIDE.md` (version 0.3) och ska läsas
tillsammans med `docs/ARBETSFLODE.md` och ordlistan när den tas fram.
