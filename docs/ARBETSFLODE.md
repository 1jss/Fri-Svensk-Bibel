# Arbetsflöde

Kapitel för kapitel. Alla verktyg skriver JSON; `--format text` är för läsning.

## 1. Läs

```sh
python3 scripts/chapter.py "Matt 1"
```

## 2. Ändra

Skapa `patch.json`:

```json
{
  "base_fsb_sha256": "hash från chapter.py",
  "updates": {"1": "Ny text för vers 1."}
}
```

```sh
python3 scripts/edit_chapter.py "Matt 1" --patch patch.json --dry-run
python3 scripts/edit_chapter.py "Matt 1" --patch patch.json
```

Verktyget kontrollerar hash, XML, att bara kapitlet ändras, notankare och
validering. Det återställer FSB.xml om något misslyckas.

## 3. Kontrollera

```sh
python3 scripts/validate.py --json
python3 scripts/notes.py validate
python3 scripts/glossary.py chapter "Matt 1"
```

## 4. Markera

```sh
python3 scripts/track.py set "Matteusevangeliet" 1 in_progress
python3 scripts/track.py set "Matteusevangeliet" 1 self_checked
python3 scripts/track.py set "Matteusevangeliet" 1 reviewed
```

Statusar:

- `not_started`: inte påbörjat
- `in_progress`: pågår
- `self_checked`: agenten har kontrollerat sitt eget arbete
- `reviewed`: en andra LLM-agent har dubbelkollat
- `stale`: var klart, men FSB-text, grekisk text eller noter har ändrats

`self_checked` räknas inte som klart förrän en andra LLM-agent har satt
`reviewed`. Ingen mänsklig reviewer används. Statusordningen är hård:
`in_progress` → `self_checked` → `reviewed`.

### Två kontroller

1. **Översättande agent:** arbetar kapitlet, validerar och sätter
   `self_checked`.
2. **Granskande LLM-agent:** läser kapitlet, kontrollerar varje vers mot
   grekiskan och språkguiden, och sätter `reviewed` eller skickar tillbaka
   kapitlet med `in_progress`.

Den granskande agenten ändrar också via `edit_chapter.py`, aldrig direkt i XML.

## 5. Nästa

```sh
python3 scripts/track.py
```

Använd `--books` för per-bok-tabellen.

## Ordlista och noter

```sh
python3 scripts/glossary.py validate
python3 scripts/glossary.py list --category term
python3 scripts/glossary.py show charis
python3 scripts/glossary.py add --id charis --category term --greek χάρις \
  --strongs 5485 --swedish nåd --status approved --decision "Kärnterm."
python3 scripts/glossary.py edit charis --status approved

python3 scripts/notes.py validate
python3 scripts/notes.py list --book "Matteusevangeliet" --chapter 1
python3 scripts/notes.py add "Matt 1:1" --type variant --text "..." \
  --source "Nestle 1904" --reading "..."
python3 scripts/notes.py edit n40-001-001-01 --status approved
```

Kanoniska filer:

- `data/translation/glossary.tsv`
- `data/translation/notes.tsv`
- `docs/GLOSSARY.md` (genererad, redigera inte)
- `data/translation/notes.xml` (genererad)
- `data/build/FSB_with_notes.xml` (genererad)

Notformat: [`NOTES_POLICY.md`](NOTES_POLICY.md).

## Regler

- Ändra inte `data/bibles/FSB.xml` för hand.
- Kör alltid validering före `reviewed`.
- Läs bara projekthistorik när den behövs: `archive/project-history/`.
- Enda utförliga dokumentet är [`TRANSLATION_GUIDE.md`](TRANSLATION_GUIDE.md).
