# Översättningsdata

- `status.json` – status per kapitel i hela bibeln. Självkontrollerade kapitel
  har hashar för FSB-text, grundtext och noter. Grundtexten är Nestle 1904 för
  NT och UXLC för GT.
- `baseline.json` – git-revisionen för `FSB.xml` omedelbart före den grekiska
  revisionen. Används av `scripts/wordstats.py` för NT och hela bibeln.
- `baseline-ot.json` – git-revisionen för `FSB.xml` när GT-arbetet börjar.
  Används av `scripts/wordstats.py --scope ot`.
- `glossary-nt.tsv` – kanonisk ordlista och termbas för Nya testamentet
  (grekiska former).
- `glossary-ot.tsv` – kanonisk ordlista och termbas för Gamla testamentet
  (hebreiska former).
- `notes.tsv` – kanoniska noter, kommentarer och textvarianter.
- `notes.xml` – genererad XML-vy av noterna. Redigera inte för hand.

Ordlistorna hålls åtskilda eftersom grundspråken, termerna och
versnumreringen skiljer sig. En post som behövs i båda testamentena läggs in
i respektive fil.

Arbetsflöde och kommandon finns i
[`docs/ARBETSFLODE.md`](../../docs/ARBETSFLODE.md). Om en merge från en
worktree stoppar på ordlistorna kör man `npm run resolve-glossary`; kommandot
sammanfogar ordlistorna per `id` och regenererar Markdown-filerna. Notformat
och nottyper finns i
[`docs/NOTES_POLICY.md`](../../docs/NOTES_POLICY.md). GT:s
översättningsprinciper finns i
[`docs/TRANSLATION_GUIDE_OT.md`](../../docs/TRANSLATION_GUIDE_OT.md).
