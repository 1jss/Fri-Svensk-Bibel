# GT-tillägg till språkguiden

**Status:** utkast 0.2, 2026-12-11.
**Gäller:** revision av Gamla testamentet mot UXLC.
**Huvudguide:** [`TRANSLATION_GUIDE.md`](TRANSLATION_GUIDE.md). Allt som står
där gäller även GT. Det här dokumentet ersätter inte huvudguiden utan anger
bara det som skiljer GT-arbetet från NT-arbetet.
**Målgrupp:** en kompetent översättare, människa eller LLM-agent.

## 1. Samma svenska som NT

GT har inte en egen stilnivå. Samma moderna, enkla och naturliga svenska som
NT-revisionen använder gäller även GT.

- **Källtroget men naturligt.** Betydelsen ska vara exakt, svenskan naturlig.
- **Modern bas med variation.** Ingen arkaiserande bibelstil, ingen
  kanslisvenska och inga semitiska konstruktioner som inte fungerar på svenska.
- **Poesi får rytm och bildspråk**, men inte ålderdomlig syntax eller
  oförklarliga traditionalismer.
- **Samma ordval och interpunktion som NT.** Alla regler i huvudguiden §2–§10
  gäller oförändrat.

Följande NT-regler är särskilt lätta att tappa bort i GT:

| Regel | Gäller GT | Exempel |
|---|---|---|
| Moderna småord | Ja | `sade` → `sa`, `ty` → `för`, `såsom` → `som`, `icke` → `inte`, `samt` → `och` |
| Ingen gammal namn-genitiv | Ja | `Mose ord`, inte `Mosis ord` eller `Jesu`-former |
| Inga talstreck eller semikolon | Ja | Använd punkt, kolon eller komma |
| Korta meningar | Ja | Dela hebreiska particip- och genitivkedjor där svenskan kräver det |
| Tal med bokstäver | Ja | `fyrtio år`, `tolv stammar`; siffror i noter och stora summar |
| Citattecken över versgränser | Ja | Ett sammanhängande tal har ett par citattecken, även över flera verser |
| Mening över versgräns | Ja | Fortsätter meningen i nästa vers börjar nästa vers med liten bokstav |
| Inkluderande språk | Ja | Följ grundtexten och kontexten, inte en svensk agenda |
| Mått och mynt | Ja | Behåll `aln`, `talent` osv. och förklara i ordlista eller not |
| Tomma versnummer | Ja | Behåll dem enligt huvudguiden §9 tills projektet beslutar annat |
| Fotnoter sparsamt | Ja | Samma policy som NT, se [`NOTES_POLICY.md`](NOTES_POLICY.md) |

GT får alltså inte bli mer högtidligt, äldre eller mer "bibliskt" än NT bara
för att grundtexten är hebreisk. Om en formulering inte skulle godkännas i NT
ska den inte heller godkännas i GT utan särskilt skäl.

## 2. Källhierarki

1. **UXLC är normerande.** Den hebreiska grundtexten är Unicode/XML
   Leningrad Codex (UXLC) i `data/hebrew/uxlc-verses.tsv`, med ordnivå i
   `data/hebrew/uxlc-words.tsv`. Källa, licens och format finns i
   [`../data/hebrew/README.md`](../data/hebrew/README.md).
2. **FSB är en rådgivande svensk referens.** FSB är en startpunkt och ett stöd
   för naturlig svenska, men aldrig normerande.
3. **1917 ingår inte i källhierarkin.** Den används inte som norm eller
   jämförelsepunkt.

När FSB och UXLC går isär vinner UXLC. När den hebreiska texten är tvetydig får
FSB vara ett av flera stöd, men får inte avgöra betydelsen.

**Svenska Folkbibeln** används bara för jämförelse av versnumrering. Den får
inte användas som formuleringskälla, och text från Folkbibeln får inte
imiteras eller kopieras. Det skyddar både källtroheten och CC0-licensen.

## 3. Text och läsarter

UXLC är en diplomatisk text: den återger en viss handskrift, inte en
rekonstruerad eklektisk text.

- Ketiv och qere är två läsningar av samma textställe. Löptexten använder
  qere där en sådan finns, annars ketiv, annars den skrivna formen.
- Skillnaden mellan ketiv och qere förklaras bara i not när den påverkar
  betydelsen eller är viktig för läsaren.
- Transkriptionsnoter från UXLC blir aldrig en del av den svenska verstexten.
- Cantillation (te'amim) översätts inte. Den kan användas för att dela in
  satser och förstå betoning, men påverkar inte ordens betydelse.
- Texten normaliseras inte till NFC. Bevara källans tecken i datafilerna.

Arameiska partier översätts från den arameiska texten på samma sätt som
hebreiskan: Daniel 2:4–7:28, Ezra 4:8–6:18 och 7:12–26, Jeremia 10:11 och
Genesis 31:47.

## 4. Versifiering

- Den svenska FSB-numreringen är den som används i `FSB.xml` och i
  översättningsarbetet.
- Projektets mål är att FSB:s versnummer följer Svenska Folkbibeln (SFB15).
  SFB15 och SFB98 skiljer sig bara i Joh 7:53, som är NT, så för GT räcker
  SFB15 som jämförelse. Arbetet med att justera FSB pågår.
- En fullständig versmappning mellan UXLC och FSB byggs som ett separat steg.
  Till dess ska kapitel med känd förskjutning kontrolleras manuellt mot
  `python3 scripts/parse_hebrew.py --details`.
- Den pågående Folkbibeljämförelsen är arbetsmaterial. Den anger var
  versgränser och tomma verser skiljer sig, men den är inte en
  översättningskälla.

Kända områden som kräver särskild kontroll: Genesis 31/32, Exodus 7/8 och
21/22, Leviticus 5/6, Numeri 12/13 och 16/17, 1 Samuelsboken 20/21, Joel
2/3/4, Malaki 3/4, Daniel 5/6 och Psaltarens överskrifter.

## 5. Gudsnamnet och gudsbeteckningar

Gudsbeteckningar är ordlisteärenden. Följ `glossary-ot.tsv` när ett beslut
finns. Om ett beslut saknas:

- återge tetragrammet (יהוה) som **Herren** tills ett annat beslut har
  fattats och registrerats i ordlistan,
- skilj tetragrammet från אֱלֹהִים (Gud) och אֲדֹנָי (Herren),
- registrera beslutet med referenser innan det börjar användas brett.

Samma versalregler som NT gäller: `Gud`, `Herren`, `Fadern`, `Sonen`,
`Anden` och `Ordet` som titlar; `den helige Ande` som enhetlig form. Gamla
namn-genitiver undviks även i GT.

## 6. Poesi

GT innehåller mycket poesi, särskilt Psaltaren, Profeterna och
vishetslitteraturen.

- Behåll parallellism och radstruktur när det går. Dela inte en vers i korta
  fragment bara för att hebreiskan har korta rader.
- Bevara bilder, upprepningar och nyckelord som återkommer i ett stycke.
- Harmonisera inte parallellställen.
- Fyll inte ut elliptiska satser med förklaringar. Använd svensk syntax som
  bär fram samma innebörd.
- Poesi får behålla rytm, men ska fortfarande vara begriplig för en vanlig
  läsare. Rytmen får inte köpas med arkaismer.

## 7. Ord, namn och realia

- Följ den svenska namnformen i ordlistan. Nya namn läggs in när de behöver
  ett beslut. GT-namn följer hebreiskan och etablerat svenskt bruk, t.ex.
  `Mirjam`, `Noa`, `Josef` och `Mose`.
- Mått, vikter och mynt behålls som termer och förklaras i not när läsaren
  annars inte förstår dem. Registrera mått och mynt i `glossary-ot.tsv`.
- Ordlekar och ljudlikheter som inte kan återges får en `wordplay`-not enligt
  [`NOTES_POLICY.md`](NOTES_POLICY.md).
- Bruket av `Herren`, `Gud`, `den helige Ande` och liknande titlar ska vara
  konsekvent och följa ordlistan.

## 8. Verktygsstöd

```sh
python3 scripts/chapter.py "Gen 1" --words
python3 scripts/glossary.py chapter "Gen 1"
python3 scripts/wordstats.py chapter "Gen 1" --scope ot --format text
python3 scripts/track.py set "Gen 1" in_progress
```

- `chapter.py` visar UXLC automatiskt för GT. `--words` visar ordnivå med
  ketiv/qere.
- `glossary.py` väljer `glossary-ot.tsv` automatiskt för GT.
- `wordstats.py` har `--scope ot`.
- `track.py` hashar GT-kapitel mot UXLC i stället för Nestle 1904.

Projektet har ännu ingen incheckad hebreisk morfologi eller lexikon. `--words`
ger ordnivå men inte lemman eller Strong's-nummer. Vid behov används externa
lexikon som stöd; översättningsbeslut ska ändå vila på UXLC och registreras i
ordlistan.

## 9. Kvalitetskrav

Alla kvalitetskrav i huvudguiden §13 gäller. För GT tillkommer:

- betydelsen stämmer med UXLC,
- ketiv/qere och versnumrering är kontrollerade,
- hebreiska particip-, genitiv- och infinitivkedjor är upplösta till naturlig
  svensk syntax,
- poesins bildspråk och parallellism är bevarade där det är möjligt,
- GT-texten håller samma moderna stilnivå som NT,
- terminologin är konsekvent och registrerad i `glossary-ot.tsv`,
- noter följer [`NOTES_POLICY.md`](NOTES_POLICY.md).

## 10. Rekommenderat första provkapitel

**Genesis 1** är ett lämpligt första provkapitel: det är en sammanhängande
berättelse, versnumreringen stämmer med FSB i kapitlet och det innehåller
flera centrala ord (אֱלֹהִים, רוּחַ, אוֹר, תְּהוֹם, צֶלֶם) som kan bli
ordlisteposter. Kapitlet är längre än ett kort prov; vill man börja mindre kan
Jona 1 eller Rut 1 användas i stället.
