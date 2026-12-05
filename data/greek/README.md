# Nestle 1904 – grekisk grundtext

Den här mappen innehåller den grekiska grundtexten för Nya testamentet:
**Nestle 1904** (Eberhard Nestle, British and Foreign Bible Society, 1904).

Varför inte NA28? NA28/UBS5 är upphovsrättsskyddade och kan inte läggas in i en
CC0-repo. Nestle 1904 är public domain och den NA-linje som valts i
språkguiden.

## Källa

- **Repositorium:** `biblicalhumanities/Nestle1904`
- **Commit:** `713f28a3b7d4d66132f5aa809fa223fe79762e5d`
- **Fil:** `morph/Nestle1904.csv`
- **Pinned URL:**
  `https://raw.githubusercontent.com/biblicalhumanities/Nestle1904/713f28a3b7d4d66132f5aa809fa223fe79762e5d/morph/Nestle1904.csv`
- **Nedladdad:** 2026-12-05
- **SHA-256:** `3beee6abb6302f691110fe0fc949fc195593b999cf2d0e463c9b573c1bb67150`

## Filer

| Fil | Beskrivning |
|---|---|
| `nestle1904-morph.tsv` | Rå word-level-fil från källan. Heter `.csv` i källan men är tab-separerad. 137 779 ord. |
| `nestle1904-verses.tsv` | Genererad vers-för-vers-fil. 27 böcker, 7 943 verser. |
| `osis_to_fsb.json` | Mappning från OSIS-boknamn till FSB:s `bnumber` (40–66). |

Den genererade filen `nestle1904-verses.tsv` ska inte redigeras för hand. Kör
om `scripts/parse_greek.py` i stället.

## Licens och attribution

- **Nestle 1904-texten:** public domain. Källans transcription (Diego Renato
  dos Santos) deklarerar att innehållet är public domain.
- **Morfologi, lemmatisering och Strong-nummer:** CC0 1.0. Enligt
  `morph/README.md` i källrepot:

  > To the extent possible under law, biblicalhumanities.org has waived all
  > copyright and related or neighboring rights to the biblicalhumanities.org
  > Nestle 1904 Morphology. This work is published from: United States.

- **XML-markupen i källrepot:** CC BY-SA 4.0. Den används inte här. Vi använder
  endast `morph/Nestle1904.csv`, inte `xml/`-filerna.

Se även [`LICENSE`](LICENSE) i den här mappen.

Attribution:

- Eberhard Nestle – grundtexten (1904).
- Diego Renato dos Santos – transcription av bastexten.
- Ulrik Sandborg-Petersen – morfologi, lemmatisering och Strong-nummer.
- Jonathan Robie – markup i källrepot (används inte här).

## Format

Källfilen är tab-separerad och UTF-8 med BOM. Den har en rubrikrad och sju
fält:

1. `BCV` – OSIS-bok, kapitel och vers, t.ex. `Matt 1:1`.
2. `text` – grekisk ordform med eventuell interpunktion.
3. `func_morph` – funktionell morfologisk tagg.
4. `form_morph` – formorienterad morfologisk tagg.
5. `strongs` – Strong-nummer, ibland med TVM-nummer.
6. `lemma` – lemma.
7. `normalized` – normaliserad ordform.

Källfilen har ett extra tomt åttonde fält på de flesta rader och en rad med
två extra morfologifält. Parsern läser de första sju fälten och ignorerar
resten.

Den grekiska texten är polytonisk och Unicode-kodad.

## Generera versfilen

```sh
python3 scripts/parse_greek.py --verify-source
```

Scriptet skriver `data/greek/nestle1904-verses.tsv` med kolumnerna:

```text
osis_book  fsb_bnumber  chapter  verse  text
```

Det skriver också en sammanfattning och en jämförelse mot FSB:s
nytestamentliga versnycklar.

## Versnummer och alignment

OSIS-boknamnen motsvarar inte FSB:s bibelboksnummer direkt. Mappningen finns i
`osis_to_fsb.json`.

Versnumreringen är **inte alltid 1:1** mellan Nestle 1904 och FSB. Detta är
viktigt att känna till innan texten används för automatisk alignment.

Kända skillnader:

- FSB har 7 936 nytestamentliga versnycklar. Nestle 1904-filen har 7 943.
- FSB har 13 tomma nytestamentliga verser. Tolv av dem saknas helt i Nestle
  1904: Matt 17:21; 18:11; 23:14; Mark 7:16; 9:44; 9:46; 11:26; 15:28;
  Apg 8:37; 15:34; 24:7; Rom 16:24.
- **Joh 5:4** är tom i FSB men har text i Nestle 1904 (inom parentes). Det är
  den enda tomma FSB-versen i NT som har grekisk text i den valda grundtexten.
- FSB-nycklar som saknas i Nestle 1904 är 13: de tolv tomma verserna ovan plus
  Luk 17:36, som är förskjuten till 17:37.
- **Luk 17:36** är ett specialfall. FSB:s 17:36 innehåller texten som i Nestle
  1904 är 17:37. FSB har alltså hoppat över den utelämnade versen 36 och
  numrerat om.
- **Mark 16:99** är ett specialblock i Nestle 1904, inte en vanlig vers. Det
  innehåller den så kallade Freer-logion och står inom dubbla parenteser
  `[[...]]`.
- **Kolosserbrevet:** FSB saknar Kol 3:25 och hela Kol 4:2–18. Det är 18
  verser som finns i Nestle 1904 men inte i FSB. Detta är en verklig textlucka
  i FSB och måste hanteras i en separat textgranskning.

Text inom enkla parenteser `[...]` och dubbla parenteser `[[...]]` finns kvar i
den genererade versfilen. Det markerar osäkra eller senare tillägg i
grundtexten.

## Kontroll

Kör följande för att kontrollera att filerna är oförändrade:

```sh
sha256sum data/greek/nestle1904-morph.tsv data/greek/nestle1904-verses.tsv
```

Förväntade värden:

```text
3beee6abb6302f691110fe0fc949fc195593b999cf2d0e463c9b573c1bb67150  nestle1904-morph.tsv
22c8149b3c3429318454f75cb9b8faa1e2427a4f49015548824e5009fc1003ce  nestle1904-verses.tsv
```
