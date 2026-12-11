# Versifiering jämförd med Svenska Folkbibeln

FSB följer nu Svenska Folkbibeln 2015 (SFB15) i både Gamla och Nya
testamentet. Jämförelsen är gjord mot texten i `breader`:

- `breader/data/verses/2015/` – SFB15
- `breader/data/verses/1998/` – SFB98

SFB15 och SFB98 har samma versnycklar utom i **Joh 7:53**, som finns i SFB98
men inte i SFB15. FSB följer SFB15.

## Sammanfattning

- Båda har 66 böcker och 1 189 kapitel.
- FSB och SFB15 har nu exakt samma versnycklar: **31 153 verser**.
- **0 kapitel** skiljer sig.
- Det finns inga tomma verser kvar i FSB.
- Jämförelsen kan göras om från `breader`:

```sh
cd ../breader
node scripts/compare_versification.js
```

## Ändrade kapitel

Följande 22 kapitel behövde ändras för att följa SFB15.

| Kapitel | Tidigare FSB | SFB15 | Åtgärd |
|---|---:|---:|---|
| 1 Sam 3 | 22 | 21 | 3:22 flyttad till början av 4:1 |
| 2 Kung 21 | 25 | 26 | 21:25 delad i 21:25 och 21:26 |
| Esra 7 | 29 | 28 | 7:28 och 7:29 sammanslagna till 7:28 |
| Ps 49 | 20 | 21 | 49:19 delad; tidigare 49:20 är nu 49:21 |
| Ords 8 | 37 | 36 | 8:36 och 8:37 sammanslagna till 8:36 |
| Klag 1 | 21 | 22 | saknad 1:21 tillagd; tidigare 1:21 är nu 1:22 |
| Matt 17 | 27 | 26 | tom 17:21 borttagen |
| Matt 18 | 35 | 34 | tom 18:11 borttagen |
| Matt 23 | 39 | 38 | tom 23:14 borttagen |
| Mark 7 | 37 | 36 | tom 7:16 borttagen |
| Mark 9 | 50 | 48 | tom 9:44 och 9:46 borttagna |
| Mark 11 | 33 | 32 | tom 11:26 borttagen |
| Mark 15 | 47 | 46 | tom 15:28 borttagen |
| Luk 17 | 37 | 36 | tom 17:36 borttagen |
| Luk 23 | 56 | 55 | tom 23:17 borttagen |
| Joh 5 | 47 | 46 | 5:4 borttagen som vers; varianten flyttad till not |
| Joh 7 | 53 | 52 | 7:53 flyttad till början av 8:1 |
| Apg 8 | 40 | 39 | tom 8:37 borttagen |
| Apg 15 | 41 | 40 | tom 15:34 borttagen |
| Apg 24 | 27 | 26 | tom 24:7 borttagen |
| Apg 28 | 31 | 30 | tom 28:29 borttagen |
| Rom 16 | 27 | 26 | tom 16:24 borttagen |

## Gamla testamentet

### Versflyttar

- **Rut 1:** tioårsuppgiften står i UXLC 1:4 men hör till FSB 1:5 enligt
  SFB15. Versnycklarna är desamma, så jämförelsen ovan fångar inte den här
  typen av innehållsförskjutning inom ett kapitel.
- **1 Sam 3–4:** 3:22 är borttagen och meningen ingår nu i början av 4:1.
- **2 Kung 21:** 21:25 är delad i 21:25 och 21:26.
- **Esra 7:** 7:28 och 7:29 är sammanslagna till 7:28.
- **Ps 49:** 49:19 är delad i 49:19 och 49:20; den tidigare 49:20 är nu 49:21.
- **Ords 8:** 8:36 och 8:37 är sammanslagna till 8:36.
- **Klag 1:** den saknade 1:21 är tillagd och den tidigare 1:21 är nu 1:22.

### Saknade verser som fyllts

- **Jos 21:36–37:** de två saknade verserna är översatta och tillagda.
- **Neh 7:68:** versen är översatt och tillagd enligt den bredare
  handskriftstraditionen. En `comment`-not dokumenterar varianten.
- I samma genomgång rättades antalet sångare i Neh 7:67 (245) och kamelantalet
  i Neh 7:69 (435), samt motsvarande uppgifter i Esra 2:66–67. Två felaktiga
  citattecken i Neh 7:6 och 7:73 togs också bort.

## Nya testamentet

- De 15 tomma verserna som SFB15 utelämnar är borttagna: Matt 17:21, 18:11,
  23:14; Mark 7:16, 9:44, 9:46, 11:26, 15:28; Luk 17:36, 23:17; Apg 8:37,
  15:34, 24:7, 28:29; Rom 16:24.
- **Joh 5:4** är borttagen som versnummer. Varianten, inklusive 5:3b om att
  vänta på vattnet, dokumenteras i noten `n43-005-004-01` till Joh 5:3.
- **Joh 7:53** ingår nu i början av **Joh 8:1**. Noten `n43-007-053-01` är
  flyttad till 8:1.
- Noterna som låg på borttagna tomma verser är flyttade till närmast föregående
  vers: Mark 15:27, Apg 8:36, Apg 24:6 och Rom 16:23.
- `scripts/validate.py` känner igen de avsiktliga versluckorna och varnar inte
  för dem.

## Versmappning för översättningsverktygen

Både GT och NT har kanoniska versmappningar:

- `data/hebrew/uxlc_to_fsb.tsv` – UXLC till FSB.
- `data/greek/nestle_to_fsb.tsv` – Nestle 1904 till FSB.

`chapter.py`, `track.py` och `glossary.py` använder mappningarna så att
grundtext, morfologi, ordlistematchning och hashar följer FSB:s versnummer.

För NT gäller särskilt:

- Nestle 1904:s **Joh 5:4** saknas i FSB och är en `greek_only`-rad.
- Nestle 1904:s **Joh 7:53** mappas till FSB **Joh 8:1** tillsammans med
  Nestle 8:1.
- Nestle 1904:s **Mark 16:99** är ett specialblock och saknas i FSB.

Bygg och validera mappningarna:

```sh
python3 scripts/parse_hebrew.py --validate-mapping
python3 scripts/parse_greek.py --validate-mapping
```

Skriv om dem efter ändringar i FSB:s versnycklar:

```sh
python3 scripts/parse_hebrew.py --write-mapping
python3 scripts/parse_greek.py --write-mapping
```

## Kontroll

```sh
python3 scripts/validate.py --json
python3 scripts/notes.py validate
python3 scripts/parse_hebrew.py --validate-mapping
python3 scripts/parse_greek.py --validate-mapping
```

`breader`-texten regenereras med:

```sh
cd ../breader
node scripts/parse_fsb.js
```

## Om SFB98 i stället väljs

Om målet i stället är SFB98 behöver bara **Joh 7:53** återinföras som egen
vers. Övriga ändringar gäller båda utgåvorna.
