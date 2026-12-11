# Versifiering jämförd med Svenska Folkbibeln

Den här genomgången jämför versnumreringen i `data/bibles/FSB.xml` med
Svenska Folkbibeln så som texten finns i `breader`:

- `breader/data/verses/2015/` – SFB15
- `breader/data/verses/1998/` – SFB98

SFB15 och SFB98 har samma versnycklar utom i **Joh 7:53**, som finns i SFB98
men inte i SFB15. I övrigt gäller alltså samma jämförelse för båda
utgåvorna. Nedan utgår åtgärderna från SFB15.

Jämförelsen är gjord mot den kanoniska `data/bibles/FSB.xml`. Den genererade
texten i `breader/data/verses/fsb/` är just nu något äldre: den saknar de
tomma verserna Luk 23:17 och Apg 28:29 och har därför 31 168 verser i stället
för 31 170. Regenerera den med `breader/scripts/parse_fsb.js` innan den
används för en ny jämförelse.

## Sammanfattning

- Båda har 66 böcker och 1 189 kapitel.
- FSB har 31 170 verser, SFB15 31 153. FSB har alltså 17 fler versnycklar.
- 1 167 av 1 189 kapitel har exakt samma uppsättning versnummer.
- 22 kapitel skilde sig vid den första jämförelsen:
  - 14 kapitel skilde sig bara genom att FSB har tomma verser som SFB15 inte
    har (15 verser totalt).
  - 8 kapitel hade en verklig skillnad i versgränser eller versinnehåll.

Efter justeringen av GT (2026-12-11) är de sex gammaltestamentliga kapitlen
klara. Kvar är 16 kapitel, alla i NT: 14 med bara tomma verser samt Joh 5 och
Joh 7.

## Kapitel som skilde sig vid jämförelsen

| Kapitel | FSB | SFB15 | Åtgärd för att få SFB-numrering |
|---|---:|---:|---|
| 1 Sam 3 | 22 | 21 | Flytta 3:22 till början av 4:1 |
| 2 Kung 21 | 25 | 26 | Dela 21:25 i 21:25 och 21:26 |
| Esra 7 | 29 | 28 | Slå ihop 7:28 och 7:29 till 7:28 |
| Ps 49 | 20 | 21 | Dela 49:19 i 49:19 och 49:20; flytta nuvarande 49:20 till 49:21 |
| Ords 8 | 37 | 36 | Slå ihop 8:36 och 8:37 till 8:36 |
| Klag 1 | 21 | 22 | Lägg till den saknade 1:21; flytta nuvarande 1:21 till 1:22 |
| Matt 17 | 27 | 26 | Ta bort tom 17:21 |
| Matt 18 | 35 | 34 | Ta bort tom 18:11 |
| Matt 23 | 39 | 38 | Ta bort tom 23:14 |
| Mark 7 | 37 | 36 | Ta bort tom 7:16 |
| Mark 9 | 50 | 48 | Ta bort tom 9:44 och 9:46 |
| Mark 11 | 33 | 32 | Ta bort tom 11:26 |
| Mark 15 | 47 | 46 | Ta bort tom 15:28 |
| Luk 17 | 37 | 36 | Ta bort tom 17:36 |
| Luk 23 | 56 | 55 | Ta bort tom 23:17 |
| Joh 5 | 47 | 46 | Ta bort 5:4; flytta texten till en not |
| Joh 7 | 53 | 52 | Flytta 7:53 till början av 8:1 (gäller SFB15, inte SFB98) |
| Apg 8 | 40 | 39 | Ta bort tom 8:37 |
| Apg 15 | 41 | 40 | Ta bort tom 15:34 |
| Apg 24 | 27 | 26 | Ta bort tom 24:7 |
| Apg 28 | 31 | 30 | Ta bort tom 28:29 |
| Rom 16 | 27 | 26 | Ta bort tom 16:24 |

## Genomfört i GT

Följande är nu ändrat i `data/bibles/FSB.xml` och stämmer med SFB15:

- **1 Sam 3–4:** 3:22 är borttagen och meningen ingår nu i början av 4:1.
- **2 Kung 21:** 21:25 är delad i 21:25 och 21:26.
- **Esra 7:** 7:28 och 7:29 är sammanslagna till 7:28.
- **Ps 49:** 49:19 är delad i 49:19 och 49:20; den tidigare 49:20 är nu 49:21.
- **Ords 8:** 8:36 och 8:37 är sammanslagna till 8:36.
- **Klag 1:** den saknade 1:21 är tillagd och den tidigare 1:21 är nu 1:22.
- **Jos 21:36–37:** de två saknade verserna är översatta och tillagda.
- **Neh 7:68:** den saknade versen är översatt och tillagd enligt den bredare
  handskriftstraditionen. En `comment`-not dokumenterar varianten. I samma
  genomgång rättades också antalet sångare i Neh 7:67 (245) och kamelantalet i
  Neh 7:69 (435), samt motsvarande uppgifter i Esra 2:66–67. Två felaktiga
  citattecken i Neh 7:6 och 7:73 togs också bort.

`python3 scripts/validate.py` går igenom utan fel eller varningar, och
versnumren i GT stämmer nu med SFB15. Det finns inte längre några tomma
GT-verser.

## Verkliga versgränsskillnader

### 1 Sam 3:22 och 4:1

FSB har en egen vers 3:22:

> Samuels ord nådde ut till hela Israel.

I SFB15 hör den meningen till början av 4:1. För att få SFB-numrering ska
3:22 tas bort och meningen flyttas till början av 4:1, före
"Israel drog ut i strid …". Kapitel 3 får då 21 verser.

### 2 Kung 21:25–26

FSB har slagit ihop SFB15:s två verser. FSB:s 21:25 innehåller både
krönikehänvisningen och uppgifterna om Amons begravning och Josia. Dela vid
"Vad mer … krönika." respektive "Han begravdes …". Kapitel 21 får då
26 verser.

### Esra 7:28–29

FSB har delat SFB15:s 7:28 i två verser. Slå ihop FSB:s 7:28 och 7:29 till en
vers 7:28. Kapitel 7 får då 28 verser.

### Ps 49:19–21

FSB:s 49:19 motsvarar SFB15:s 49:19–20, och FSB:s 49:20 motsvarar SFB15:s
49:21. Dela FSB:s 49:19 vid "… när du har det bra," så att första delen blir
49:19 och fortsättningen "så ska ändå …" blir 49:20. Flytta sedan nuvarande
49:20 till 49:21. Kapitel 49 får då 21 verser.

### Ords 8:36–37

FSB har delat SFB15:s 8:36 i två verser. Slå ihop FSB:s 8:36 och 8:37 till en
vers 8:36. Kapitel 8 får då 36 verser.

### Klag 1:21–22

Detta är inte bara en numreringsskillnad. FSB saknar texten som svarar mot
hebreiskans Klag 1:21 (UXLC). FSB:s nuvarande 1:21 innehåller i stället
innehållet från 1:22. För att få SFB-numrering behöver en ny 1:21 översättas
från hebreiskan och den nuvarande 1:21 flyttas till 1:22. Kapitel 1 får då
22 verser.

### Joh 5:3b–4

FSB har en vers 5:4 om ängeln som rörde upp vattnet. SFB15 har ingen vers 4;
motsvarande text behandlas som en textvariant. Enligt FSB:s egen not
`n43-005-004-01` är versen textkritiskt omstridd och står inom parentes i
Nestle 1904. För att få SFB-numrering ska vers 4 tas bort som versnummer och
innehållet flyttas till en not till 5:3 eller 5:5. Även den avslutande
satsen i FSB:s 5:3 om att vänta på vattnet hör till samma variant och kan
flyttas till noten. Kapitel 5 får då 46 verser.

### Joh 7:53 och 8:1

FSB har en egen vers 7:53:

> Sedan gick var och en hem till sitt.

SFB15 låter den meningen ingå i början av 8:1:
"Sedan gick var och en hem till sitt, och Jesus gick till Olivberget."
Flytta alltså FSB:s 7:53 till början av 8:1. Kapitel 7 får då 52 verser.
Noten `n43-007-053-01` som hör till 7:53 behöver samtidigt flyttas till 8:1.
SFB98 behåller 7:53 som egen vers, så den här ändringen gäller bara om
SFB15 är målet.

## Tomma verser

FSB har 15 tomma verser som SFB15 inte har alls:

- Matt 17:21, 18:11, 23:14
- Mark 7:16, 9:44, 9:46, 11:26, 15:28
- Luk 17:36, 23:17
- Apg 8:37, 15:34, 24:7, 28:29
- Rom 16:24

Alla tomma verser som återstår finns i NT.

Här krockar två principer:

- `docs/TRANSLATION_GUIDE.md` säger "Behåll tomma versnummer" och "Fyll inte
  ut tomma verser från andra handskrifter eller översättningar."
- SFB15 utelämnar dessa versnummer helt.

Om FSB ska ha exakt samma versnycklar som SFB15 måste de tomma verserna tas
bort. Det påverkar fyra noter som är knutna till tomma verser och därför
behöver flyttas till en närliggande vers:

- `n41-015-028-01` (Mark 15:28) → 15:27 eller 15:29
- `n44-008-037-01` (Apg 8:37) → 8:36
- `n44-024-007-01` (Apg 24:7) → 24:6
- `n45-016-024-01` (Rom 16:24) → 16:23

Om man i stället vill behålla de tomma versnumren enligt nuvarande
översättningsprincip kan FSB:s numrering ändå göras kompatibel med SFB15 för
alla verser som har text. Breader behöver då hoppa över tomma verser vid
rendering och i sökindex, så att läsaren inte får en tom vers där SFB15 går
direkt från 20 till 22.

## Rekommendation

GT-delen är klar. Kvar i NT:

1. Bestäm om målet är SFB15 eller SFB98. Skillnaden är bara Joh 7:53.
2. Bestäm om tomma versnummer ska bort (full nyckelparitet) eller behållas
   men döljas i läsaren (numrering för textverser).
3. Hantera Joh 5:4 som en textvariant och flytta innehållet till en not.
4. Flytta Joh 7:53 till 8:1 om SFB15 är målet; behåll den separat om SFB98 är
   målet.
5. Flytta noterna för Joh 5:4, Joh 7:53 och de fyra tomma verserna i samma
   ändring.

Jämförelsen kan göras om från `breader`:

```sh
node scripts/compare_versification.js
node scripts/compare_versification.js --translation 1998
```
