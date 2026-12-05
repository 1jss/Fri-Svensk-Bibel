# Fri Svensk Bibel (FSB)

FSB är en svensk helbibel licensierad under **CC0 1.0 Universal**. Texten får
användas, ändras och spridas utan attributionskrav.

## Data

- `data/bibles/FSB.xml` – kanonisk FSB-text, 66 böcker och 31 168 verser.
- `data/greek/` – Nestle 1904, ordnivå och versnivå.
- `data/translation/` – status, ordlista och noter.
- `archive/` – historik och äldre verktyg. Inte aktivt arbetsmaterial.

## Snabbstart

Läs ett kapitel och kontrollera projektet:

```sh
python3 scripts/chapter.py "Matt 1"
python3 scripts/validate.py --json
```

Arbeta kapitel för kapitel. Fullständig genomgång av läsning, patch,
validering, status, ordlista och noter finns i
[`docs/ARBETSFLODE.md`](docs/ARBETSFLODE.md).

## Dokumentation

- [`docs/ARBETSFLODE.md`](docs/ARBETSFLODE.md) – arbetsflödet och alla
  kommandon.
- [`docs/TRANSLATION_GUIDE.md`](docs/TRANSLATION_GUIDE.md) – språkbruk och
  översättning.
- [`docs/AGENT_PROMPT.md`](docs/AGENT_PROMPT.md) – prompt för översättande
  agent.
- [`docs/NOTES_POLICY.md`](docs/NOTES_POLICY.md) – noter, kommentarer och
  textvarianter.
- [`docs/GLOSSARY.md`](docs/GLOSSARY.md) – genererad ordlista.
- [`data/translation/README.md`](data/translation/README.md) – datafilerna.
- [`data/greek/README.md`](data/greek/README.md) – källa och format för
  Nestle 1904.
- `archive/project-history/` – projekthistorik. Läs bara vid behov.

## Licens

Se [`LICENSE`](LICENSE). CC0 1.0 Universal.
