# Översättningsdata

- `status.json` – status per nytestamentligt kapitel.
- `glossary.tsv` – kanonisk ordlista och termbas.
- `notes.tsv` – kanoniska noter och textvarianter.
- `notes.xml` – genererad XML-vy av noterna. Redigera inte för hand.

Status poster sparar hashar för FSB-text, grekisk text och noter. Om något
ändras blir kapitlet `stale`.

Statusflöde: `in_progress` → `self_checked`. `stale` beräknas automatiskt.

Se [`docs/ARBETSFLODE.md`](../../docs/ARBETSFLODE.md) och
[`docs/NOTES_POLICY.md`](../../docs/NOTES_POLICY.md).
