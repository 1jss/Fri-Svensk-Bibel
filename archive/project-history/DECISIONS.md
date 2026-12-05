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
| D008 | 2026-12-05 | Grekisk grundtext, stilguide och ordlista skjuts upp. | Grundprojektet ska först vara ordnat kring en källa och en validerad struktur. Stilguiden justeras senare av D010. |
| D009 | 2026-12-05 | FSB licensieras under CC0 1.0. | Projektets mål är fri användning utan attributionskrav. |
| D010 | 2026-12-05 | Ny språkguide `docs/TRANSLATION_GUIDE.md` antas som arbetsdokument version 0.1. | Guiden sammanför tidigare instruktioner och löser motsägelserna mellan dem. D008 justeras: grekisk grundtext och ordlista är fortsatt uppskjutna. |
| D011 | 2026-12-05 | Preliminära stilval: modern/enkel/värdig svenska, minimalt ingrepp, behåll teologiska kärntermer, traditionella svenska namn, källtroget inkluderande språk, behåll antika mått och tomma verser. | Skapar en konsekvent riktning nu, utan att låsa frågor som hör till ordlistan och den grekiska fasen. |
| D012 | 2026-12-05 | Språkguiden revideras till version 0.2: Nestle 1904 är normerande, FSB är rådgivande, 1917 tas bort ur källhierarkin, språklig nivå är enkel och lättläst, NT revideras först. | Översättaren är mer kompetent och arbetet utgår nu från grekiskan. D011 justeras: "modern/enkel/värdig" ersätts av "enkel och lättläst", och 1917 är inte längre referens i språkguiden. |
| D013 | 2026-12-05 | Språkguiden version 0.3: syftesavsnittet tas bort; inga gamla namn-genitiver; undvik sammansättningar där två ord fungerar; undvik talstreck och semikolon; undvik `samt`. | Förtydligar konkreta stilregler och tar bort meta-text om dokumentets syfte. |
| D014 | 2026-12-05 | Nestle 1904 läggs in som grekisk grundtext från `biblicalhumanities/Nestle1904`, commit `713f28a`, med word-level TSV, parser och genererad verse-level TSV. | Texten är public domain och morfologin är CC0. XML-markupen (CC BY-SA) används inte. Nestle 1904 är den valda normerande grundtexten. |
| D015 | 2026-12-05 | FSB:s textlucka i Kolosserbrevet (3:25 och 4:2–18) dokumenteras och åtgärdas i en separat textgranskning. | Upptäcktes vid jämförelse med Nestle 1904. Åtgärdas i D016. |
| D016 | 2026-12-05 | FSB kompletteras med Kol 3:25, Kol 4:2–18 och Joh 5:4. Kol 3:1 rättas, Kol 3:2 förtydligas som imperativ, Kol 4:1 får tilltalet ”Ni herrar” och citattecknet i Kol 2:21 kompletteras. | 1917 saknade också Kol 3:25 och 4:2–18 samt Joh 5:4. Kolossertexten moderniserades från 1917 och kontrollerades mot Nestle 1904; Joh 5:4 översattes från Nestle 1904. |
| D017 | 2026-12-05 | Lukas 17 justeras till Nestle 1904:s numrering: tom 17:36 och texten ”Var, Herre?” i 17:37. 1917 behåller traditionell numrering. 1917-referensen kompletteras med Kol 3:25 och Kol 4:2–18 från Wikisource. | FSB följer den grekiska grundtextens versnumrering. Den lokala 1917-kopian var ofullständig i Kolosserbrevet; den kompletterades från den public-domain-text som finns på Wikisource. |
| D018 | 2026-12-05 | Översättningsstatus trackas per nytestamentligt kapitel i `data/translation/status.json`. Ett självkontrollerat kapitel sparar SHA-256-hashar för FSB-texten och den grekiska texten. `scripts/chapter.py` läser ett kapitel med Nestle 1904 och FSB sida vid sida. | Kapitel är arbetsenhet. Hasharna gör att ändrad text automatiskt räknas som inaktuell i stället för att stå kvar som klar. Verktygen ändrar ingen bibeltext. |
| D019 | 2026-12-05 | Manuell sign-off tas bort ur statusverktyget. Flödet är `in_progress` → `self_checked`, där `self_checked` är agentens egen kontroll. | Arbetet utförs av agenter. Maskinell egenkontroll ersätter manuell sign-off. |

