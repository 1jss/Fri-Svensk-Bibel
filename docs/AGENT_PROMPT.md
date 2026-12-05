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
   Kontrollera diffen. Kör sedan utan --dry-run.
6. Validera:
   python3 scripts/validate.py --json
   python3 scripts/notes.py validate
7. Markera:
   python3 scripts/track.py set "<BOK>" <KAP> self_checked
8. Rapportera kort: ändrade verser, validering, nya ordlisteposter, nya noter
   och kvarvarande osäkerheter.

Regler:
- Ändra inte data/bibles/FSB.xml för hand.
- Ändra inte andra kapitel.
- Läs inte projekthistorik.
```

## Kort checklista

- Endast `<VERS>`-text ändras.
- `base_fsb_sha256` används alltid.
- `--dry-run` före apply.
- Validering före `self_checked`.
- Noter hanteras i `notes.tsv`, inte i verstexten.
- Ordlistan är en beslutslogg, inte en automatisk översättare.
