# Agentinstruktion

Kort prompt för ett kapitel. Byt ut `<BOK>` och `<KAP>`.

## Översättande agent

```text
Du ska revidera <BOK> <KAP> i FSB mot Nestle 1904.

Läs först:
- docs/TRANSLATION_GUIDE.md (den enda utförliga instruktionen)
- docs/ARBETSFLODE.md
- docs/NOTES_POLICY.md (bara om noter behövs)

Arbeta så:
1. Läs kapitlet:
   python3 scripts/chapter.py "<BOK> <KAP>"
   Spara hashes.fsb_sha256.
2. Läs ordlisteposterna för kapitlet:
   python3 scripts/glossary.py chapter "<BOK> <KAP>"
   Följ valda termer. Lägg till eller ändra term via glossary.py add/edit
   om något behöver beslutas.
3. Sätt status:
   python3 scripts/track.py set "<BOK>" <KAP> in_progress
4. Jämför varje vers med grekiskan och skriv naturlig svensk text enligt
   guiden. Ändra bara versens text. Inga strukturella ändringar.
   Lägg inte noter eller varianter i versen.
5. Skapa en patch:
   {"base_fsb_sha256":"...","updates":{"1":"...","2":"..."}}
   Kör först:
   python3 scripts/edit_chapter.py "<BOK> <KAP>" --patch /tmp/opencode/patch.json --dry-run
   Granska diffen. Kör sedan utan --dry-run.
6. Validera:
   python3 scripts/validate.py --json
   python3 scripts/notes.py validate
7. Markera:
   python3 scripts/track.py set "<BOK>" <KAP> self_checked
8. Rapportera kort: ändrade verser, validering, nya ordlisteposter, nya noter
   och kvarvarande osäkerheter.

Regler:
- Ändra inte data/bibles/FSB.xml för hand.
- Sätt inte status reviewed. Det gör granskningsagenten.
- Ändra inte andra kapitel.
- Läs inte projekthistorik.
```

## Granskande LLM-agent

```text
Du ska dubbelkolla <BOK> <KAP> som en annan agent har satt self_checked.

Läs:
- docs/TRANSLATION_GUIDE.md
- docs/ARBETSFLODE.md
- python3 scripts/chapter.py "<BOK> <KAP>"
- python3 scripts/glossary.py chapter "<BOK> <KAP>"
- python3 scripts/notes.py chapter "<BOK> <KAP>"

Kontrollera varje vers mot Nestle 1904:
- betydelse och struktur
- negation, subjekt och objekt
- namn, platser och siffror
- bildspråk och upprepningar
- enkel och naturlig svenska
- terminologi och namnformer
- att inga noter eller tolkningar har smugit in i versen

Om allt stämmer:
   python3 scripts/validate.py --json
   python3 scripts/notes.py validate
   python3 scripts/track.py set "<BOK>" <KAP> reviewed

Om något behöver ändras:
- ändra via edit_chapter.py med ny base_fsb_sha256
- validera
- sätt status in_progress
- rapportera exakt vad som behöver göras
- sätt inte reviewed
```

## Kort checklista

- Endast `<VERS>`-text ändras.
- `base_fsb_sha256` används alltid.
- `--dry-run` före apply.
- Validering före `self_checked` och `reviewed`.
- Noter hanteras i `notes.tsv`, inte i verstexten.
- Ordlistan är en beslutslogg, inte en automatisk översättare.
