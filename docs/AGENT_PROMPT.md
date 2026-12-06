# Agentinstruktion

Kort prompt för ett kapitel. Byt ut `<BOK>` och `<KAP>`.

## Översättande agent

```text
Du ska revidera <BOK> <KAP> i FSB mot Nestle 1904.

Läs först:
- docs/TRANSLATION_GUIDE.md (språk och översättning)
- docs/ARBETSFLODE.md (arbetsordning och kommandon)
- docs/NOTES_POLICY.md (när noter behövs)

Följ arbetsflödet i docs/ARBETSFLODE.md. Läs kapitlet, kontrollera ordlistan,
ändra bara versens text via patch och validera före self_checked.

Regler:
- Ändra bara texten i <VERS>. Inga strukturella ändringar.
- Läs kapitlet via `chapter.py`. Behöver du rå XML, använd `--xml`. Öppna inte
  `data/bibles/FSB.xml` direkt.
- Ändra inte data/bibles/FSB.xml för hand och inte andra kapitel.
- Läs inte projekthistorik.
- 1917 ingår inte i valideringen som standard. Använd `--include-1917` bara när
  referensen uttryckligen behövs.
- Använd `validate.py --baseline` för att skilja nya fel och varningar från
  befintliga.
- Kör hela valideringen före self_checked.
- Behåll hellre ambiguitet som finns i grundtexten. När svenskan kräver en
  formulering, dokumentera alternativa läsarter som comment-not enligt
  docs/NOTES_POLICY.md.
- Följ den moderna basen i guide §3 och de fasta uttrycken i §4.1.
- Stilguiden är riktlinjer som du själv bedömer. Det finns ingen automatisk
  stilcheck och ingen sådan ska införas.
- Citattecken sätts bara kring ett sammanhängande tal, även över vers- och
  kapitelgränser.
  Fortsätter meningen i nästa vers börjar den med liten bokstav.
- Noter hanteras i notes.tsv, inte i verstexten.

Rapportera kort: ändrade verser, validering, nya ordlisteposter, nya noter och
kvarvarande osäkerheter.
```

## Kort checklista

- Endast `<VERS>`-text ändras.
- Patchen byggs med `base_fsb_sha256`.
- `--dry-run` före apply.
- Validering före `self_checked`.
- Citattecken följer talet över vers- och kapitelgränser; fortsatt mening
  börjar med liten bokstav.
- Noter hanteras i `notes.tsv`, inte i verstexten.
- Ordlistan är en beslutslogg, inte en automatisk översättare.
- Modern bas och fasta uttryck enligt guide §3 och §4.1.
- Tider, mått och mynt behålls i texten och förklaras i not.
- Stil bedöms av översättaren. Ingen automatisk stilcheck.
