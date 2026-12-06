# Översättningsdata

- `status.json` – status per nytestamentligt kapitel, med hashar för FSB-text,
  grekisk text och noter.
- `baseline.json` – git-revisionen för `FSB.xml` omedelbart före den grekiska
  revisionen. Används av `scripts/wordstats.py`; texten läses från git.
- `glossary.tsv` – kanonisk ordlista och termbas.
- `notes.tsv` – kanoniska noter, kommentarer och textvarianter.
- `notes.xml` – genererad XML-vy av noterna. Redigera inte för hand.

Arbetsflöde och kommandon finns i
[`docs/ARBETSFLODE.md`](../../docs/ARBETSFLODE.md). Notformat och nottyper
finns i [`docs/NOTES_POLICY.md`](../../docs/NOTES_POLICY.md).
