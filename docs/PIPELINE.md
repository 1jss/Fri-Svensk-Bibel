# Grundpipeline

## Nuvarande aktiv pipeline

1. **Kanonisk text:** `data/bibles/FSB.xml`.
2. **Fast referens:** `data/bibles/1917.xml`.
3. **Validering:** `python3 scripts/validate.py`.

Det finns ingen aktiv databas, ingen aktiv HTML-build och ingen aktiv
LLM-pipeline i grundprojektet. Allt sådant ligger i `archive/`.

## Regler

- `data/bibles/FSB.xml` är enda källan för FSB-texten.
- `data/bibles/1917.xml` är read-only. Den används som referens, inte som
  redigerbar text.
- Derivat (databas, HTML, statistik) får aldrig redigeras direkt. De ska kunna
  genereras om från den kanoniska källan.
- Textändringar kräver ett uttryckligt beslut och ska dokumenteras. Strukturella
  ändringar (rot, metadata, formatering) får göras utan att `<VERS>`-texten
  ändras, men ska verifieras med hash eller diff.
- En ändring som påverkar `<VERS>`-texten ska alltid följas av
  `python3 scripts/validate.py`.

## Nästa fas

Nästa fas är en ny gransknings- och översättningspipeline för revision mot
grekisk grundtext. Den är inte påbörjad här.

Följande är medvetet uppskjutet:

- val av grekisk grundtext och licens,
- versalignment och interlineärdata,
- ny tracker för översättningsstatus,
- stilguide och ordlista.

Beslut om dessa ska fattas i nästa fas, inte i cleanup-fasen.
