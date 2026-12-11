# Språkguide för Gamla testamentet

**Status:** första version, 2026-12-11.
**Gäller:** revision av Gamla testamentet mot UXLC.
**Komplement:** den allmänna språkguiden i
[`TRANSLATION_GUIDE.md`](TRANSLATION_GUIDE.md) gäller även GT där den är
tillämplig. Den här filen anger vad som skiljer GT-arbetet från NT-arbetet.

## 1. Källhierarki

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

Andra svenska bibelöversättningar ska inte användas som formuleringskälla eller
imiteras. Det skyddar både källtroheten och CC0-licensen.

## 2. Text och läsarter

UXLC är en diplomatisk text: den återger en viss handskrift, inte en
rekonstruerad eklektisk text. Det innebär att:

- ketiv och qere är två läsningar av samma textställe. Löptexten använder
  qere där en sådan finns, annars ketiv, annars den skrivna formen.
- skillnaden mellan ketiv och qere bara behöver förklaras i not när den
  påverkar betydelsen eller är viktig för läsaren.
- transkriptionsnoter från UXLC aldrig blir en del av den svenska
  verstexten.
- cantillation (te'amim) inte översätts. Den kan användas för att dela in
  satser och förstå betoning, men påverkar inte ordens betydelse.
- texten inte normaliseras till NFC. Bevara källans tecken i datafilerna.

Arameiska partier översätts från den arameiska texten på samma sätt som
hebreiskan: Daniel 2:4–7:28, Ezra 4:8–6:18 och 7:12–26, Jeremia 10:11 och
Genesis 31:47.

## 3. Versnumrering

Svensk och hebreisk numrering skiljer sig i ett antal böcker, bland annat
Genesis 31/32, Exodus 7/8 och 21/22, Leviticus 5/6, Joel 2/3/4, Malaki 3/4,
Daniel 3/4, 5/6 och 6/7 samt Psaltarens överskrifter.

- Den svenska FSB-numreringen är den som används i FSB.xml och i
  översättningsarbetet.
- `chapter.py` visar UXLC:s kapitelnummer. När FSB och UXLC har olika
  numrering varnar verktyget.
- En fullständig versmappning mellan UXLC och FSB är ett separat steg innan
  GT-revisionen börjar på allvar. Till dess ska kapitel med känd förskjutning
  kontrolleras manuellt mot `python3 scripts/parse_hebrew.py --details`.

## 4. Gudsnamnet och gudsbeteckningar

Gudsbeteckningar är ordlisteärenden. Följ `glossary-ot.tsv` när ett beslut
finns. Om ett beslut saknas:

- återge tetragrammet (יהוה) som **Herren** tills ett annat beslut har
  fattats och registrerats i ordlistan,
- skilj tetragrammet från אֱלֹהִים (Gud) och אֲדֹנָי (Herren),
- registrera beslutet med referenser innan det börjar användas brett.

FSB:s befintliga bruk är en rådgivande utgångspunkt, inte ett beslut.

## 5. Poesi och bildspråk

GT innehåller mycket poesi, särskilt Psaltaren, Profeterna och
vishetslitteraturen.

- Behåll parallellism och radstruktur när det går. Dela inte en vers i
  korta fragment bara för att hebreiskan har korta rader.
- Bevara bilder, upprepningar och nyckelord som återkommer i ett stycke.
- Harmonisera inte parallellställen.
- Fyll inte ut elliptiska satser med förklaringar. Använd svensk syntax som
  bär fram samma innebörd.
- Poesi får behålla rytm, men ska fortfarande vara begriplig för en vanlig
  läsare.

## 6. Ord, namn och realia

- Följ den svenska namnformen i ordlistan. Nya namn läggs in när de behöver
  ett beslut.
- Mått, vikter och mynt behålls som termer och förklaras i not när läsaren
  annars inte förstår dem. Registrera mått och mynt i `glossary-ot.tsv`.
- Ordlekar och ljudlikheter som inte kan återges får en `wordplay`-not enligt
  [`NOTES_POLICY.md`](NOTES_POLICY.md).
- Bruket av `Herren`, `Gud`, `den Helige Ande` och liknande titlar ska vara
  konsekvent och följa ordlistan.

## 7. Verktygsstöd

```sh
python3 scripts/chapter.py "Gen 1" --words
python3 scripts/glossary.py chapter "Gen 1"
python3 scripts/wordstats.py chapter "Gen 1" --format text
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

## 8. Kvalitetskrav för ett GT-kapitel

Ett kapitel är klart först när:

- betydelsen stämmer med UXLC,
- ketiv/qere och versnumrering är kontrollerade,
- inga namn, platser eller siffror har ändrats,
- ingen negation har ändrats,
- subjekt och objekt står kvar,
- inga nya tolkningar eller förklaringar har lagts till,
- poesins bildspråk och parallellism är bevarade där det är möjligt,
- terminologin är konsekvent och registrerad i `glossary-ot.tsv`,
- noter följer [`NOTES_POLICY.md`](NOTES_POLICY.md),
- XML, citattecken och valideringen är intakta,
- kapitlet är kontrollerat med `wordstats.py chapter` före och
  `--changes-only` efter.

## 9. Rekommenderat första provkapitel

**Genesis 1** är ett lämpligt första provkapitel: det är en sammanhängande
berättelse, versnumreringen stämmer med FSB i kapitlet och det innehåller
flera centrala ord (אֱלֹהִים, רוּחַ, אוֹר, תְּהוֹם, צֶלֶם) som kan bli
ordlisteposter. Kapitlet är längre än ett kort prov; vill man börja mindre kan
Jona 1 eller Rut 1 användas i stället.
