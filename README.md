# Fri Svensk Bibel (FSB)

FSB är en svensk helbibel licensierad under **CC0 1.0 Universal**. Texten får
användas, ändras och spridas utan attributionskrav.

## Data

- `data/bibles/FSB.xml` – kanonisk FSB-text, 66 böcker och 31 168 verser.
- `data/greek/` – Nestle 1904, ordnivå och versnivå.
- `data/translation/` – status, ordlista och noter.
- `archive/` – historik och äldre verktyg. Inte aktivt arbetsmaterial.

## Arbete

Arbeta kapitel för kapitel. Alla verktyg skriver JSON som standard;
`--format text` är för mänsklig läsning.

```sh
python3 scripts/chapter.py "Matt 1"
python3 scripts/track.py
```

Redigera via patch:

```sh
python3 scripts/edit_chapter.py "Matt 1" --patch patch.json --dry-run
python3 scripts/edit_chapter.py "Matt 1" --patch patch.json
```

Kontrollera och markera:

```sh
python3 scripts/validate.py --json
python3 scripts/notes.py validate
python3 scripts/glossary.py chapter "Matt 1"
python3 scripts/track.py set "Matteusevangeliet" 1 in_progress
python3 scripts/track.py set "Matteusevangeliet" 1 self_checked
python3 scripts/track.py set "Matteusevangeliet" 1 reviewed
```

`self_checked` är agentens egen kontroll. `reviewed` sätts först efter att en
annan LLM-agent har dubbelkollat kapitlet. Statusordningen är
`in_progress` → `self_checked` → `reviewed`.

## Dokumentation

- [`docs/TRANSLATION_GUIDE.md`](docs/TRANSLATION_GUIDE.md) – språkbruk och
  översättning. Det enda utförliga dokumentet.
- [`docs/ARBETSFLODE.md`](docs/ARBETSFLODE.md) – den enkla standarden.
- [`docs/AGENT_PROMPT.md`](docs/AGENT_PROMPT.md) – prompt för översättande
  och granskande agent.
- [`docs/NOTES_POLICY.md`](docs/NOTES_POLICY.md) – noter och textvarianter.
- [`docs/GLOSSARY.md`](docs/GLOSSARY.md) – genererad ordlista.
- [`data/greek/README.md`](data/greek/README.md) – källa och format för
  Nestle 1904.
- `archive/project-history/` – projekthistorik. Läs bara vid behov.

## Validering

```sh
python3 scripts/validate.py --json
```

Kontrollerar XML, böcker, versnycklar, dubbletter, luckor och tomma verser.
Fel ger exitkod 1.

## Licens

Se [`LICENSE`](LICENSE). CC0 1.0 Universal.
