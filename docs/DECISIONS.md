# Beslutlogg

| ID | Datum | Beslut | Motiv |
|---|---|---|---|
| D001 | 2026-12-05 | `data/bibles/FSB.xml` är kanonisk FSB-källa. | Den är nyast, har 31 149 verser och webbkopian är en exakt snapshot från 2026-03-29. |
| D002 | 2026-12-05 | `data/bibles/1917.xml` är fast referens och ändras inte. | 1917 är låst jämförelsebas. Endast strukturell rot/metadata får justeras. |
| D003 | 2026-12-05 | XML-filerna får en `<XMLBIBLE>`-rot och korrekt metadata. | Filerna var inte välformade XML-filer. Ändringen påverkar inte `<VERS>`-texten. |
| D004 | 2026-12-05 | Databasen arkiveras och används inte vidare. | Den innehöll ingen nyare text än `FSB.xml`; 10 äldre läsningar och 15 feltnumrerade dubbletter. Alla godkännanden var dessutom baserade på 1917. |
| D005 | 2026-12-05 | HTML-bygget tas bort som aktiv pipeline och arkiveras. | Det var en 29 mars-snapshot och behövs inte i grundprojektet. |
| D006 | 2026-12-05 | Gammalt material flyttas till `archive/`, inte raderas. | Reversibelt, spårbart och minskar distraktion utan att förlora arbete. |
| D007 | 2026-12-05 | Ingen bibeltext ändras i denna session. | Endast struktur, metadata och filstruktur konsolideras. Hash över `<VERS>`-texter är oförändrad. |
| D008 | 2026-12-05 | Grekisk grundtext, stilguide och ordlista skjuts upp. | Grundprojektet ska först vara ordnat kring en källa och en validerad struktur. |
| D009 | 2026-12-05 | FSB licensieras under CC0 1.0. | Projektets mål är fri användning utan attributionskrav. |
