# UXLC 2.6 – hebreisk grundtext

Gamla testamentets grundtext i FSB är **Unicode/XML Leningrad Codex**
(UXLC), utgiven av Tanach.us Inc. Texten bygger på Westminster Leningrad
Codex (WLC 4.20) och är en noggrann transkription av Leningradcodex
(B19A, 1008 e.Kr.).

UXLC är en diplomatisk text: den återger en viss handskrift i stället för att
rekonstruera en eklektisk text. Det passar projektet eftersom texten är fri
att använda och bygger på WLC, som Groves Center beskriver som public domain.

## Källa

- Utgåva: **UXLC 2.6**
- Build: **27.7**, 18 oktober 2026 06:43
- Utgivare: Tanach.us Inc., West Redding, CT, USA
- Officiell fil: `Tanach.xml.zip`
  <https://www.tanach.us/Books/Tanach.xml.zip>
- SHA-256 för `Tanach.xml.zip`:
  `423469bdcc4bfe36d7666f8e76fbd02c1674d77469093c06cee9779c0fba83e3`
- Nedladdad: 2026-12-06

Den officiella zip-filen innehåller även bilder, sidor och webbplatsens
utseende. De filerna är upphovsrättsskyddade och ingår inte här. Endast den
bibliska texten har extraherats.

## Licens

All biblisk hebreisk text får läsas och kopieras **utan restriktion** enligt
Tanach.us. Övriga filer på webbplatsen, inklusive bilder och utseende, är
upphovsrättsskyddade.

Citera gärna:

> Unicode/XML Leningrad Codex: UXLC 2.6 (27.7), Tanach.us Inc.,
> West Redding, CT, USA, Oct 2026.

UXLC är **inte** samma sak som Westminster Leningrad Codex (WLC). Groves
Center säger att WLC-texten är public domain; använd rätt namn i dokumentation
och noter. För en publicerad CC0-utgåva bör licenskedjan dokumenteras och vid
behov granskas juridiskt, särskilt om texten kombineras med skyddade editioner.

## Filer

| Fil | Beskrivning |
|---|---|
| `uxlc-words.tsv` | Ordnivå, 306 771 rader. Bevarar ketiv, qere och transkriptionsnoter. |
| `uxlc-verses.tsv` | Versnivå, 39 böcker och 23 213 verser. Läses av `chapter.py --hebrew`. |
| `uxlc_to_fsb.tsv` | Kanonisk versmappning mellan UXLC och FSB:s svenska GT-numrering. |
| `osis_to_fsb.json` | OSIS-boknamn till FSB:s `bnumber` 1–39. |
| `strongs.tsv` | Ordnivå med Strong-nummer från STEPBible TAHOT. |
| `STRONGS-REPORT.md` | Genererad matchningsrapport för Strong-numren. |
| `STRONGS-LICENSE` | TAHOT:s licens och attribution. |
| `LICENSE` | UXLC-källans licens och attribution. |

Kontrollsummor för de genererade filerna:

```text
899857832a0544b6241b0ac9fd1a5857ccec934a8aa4e79dddf2aff5a703d00a  uxlc-words.tsv
09742e1c89891f53875747b0d45b7e83b6e162a350c92b53f351f18c2f8760b1  uxlc-verses.tsv
423e879dd7aa0a81d7370c470adbde6ff4146723b6b390dc12d6fa387e364d7a  uxlc_to_fsb.tsv
8c71bef0714aa5cccee02d4f597d5d3897ef4605a3e383d2eb4b56fb33352f59  strongs.tsv
```

## Format

`uxlc-words.tsv` är tab-separerad UTF-8 med kolumnerna:

```text
osis_book  fsb_bnumber  chapter  verse  word_index  kind  text  note
```

- `kind`: `w` (skriven form), `q` (qere) eller `k` (ketiv).
- Ketiv och qere har samma `word_index` eftersom de är två läsningar av samma
  textställe.
- `note`: transkriptionsnot från UXLC:s `<x>`-element. Noten ingår aldrig i
  verstexten.

`uxlc-verses.tsv` har:

```text
osis_book  fsb_bnumber  chapter  verse  text
```

Versraden använder qere där en sådan finns, annars ketiv, annars den skrivna
formen. Ord som slutar med maqqef (`־`) fogas ihop med nästa ord utan
mellanslag.

## Strong-nummer

`strongs.tsv` ger lexikala Strong-nummer på UXLC:s ordnivå. Filen är genererad
och ska inte redigeras för hand. Den är separat från UXLC-texten eftersom
taggningen har en annan licens: STEPBible TAHOT är **CC BY 4.0**, inte CC0.
FSB:s svenska text är fortfarande CC0.

Kolumner:

```text
osis_book  fsb_bnumber  chapter  verse  word_index  kind  strongs  dstrong  source
```

- `strongs`: enkla Strong-nummer utan `H`-prefix, t.ex. `7225`. Flera rötter
  skrivs kommaseparerade, t.ex. `1984,3050`. Vid qere/ketiv kan fältet
  innehålla alternativa rotnummer; `source` visar då vilken TAHOT-läsning som
  använts. Tomt för grammatiska partiklar som saknar lexikalt Strong-nummer.
- `dstrong`: TAHOT:s disambigerade taggar, t.ex. `H7225G`. Flera taggar skrivs
  kommaseparerade i samma ordning som `strongs`.
- `source`: `TAHOT:L`, `TAHOT:Q(K)`, `TAHOT:R` eller `TAHOT:L+L` när två
  TAHOT-ord slagits ihop. `unmapped` betyder att ingen TAHOT-post användes.
- `kind`: vald UXLC-läsning (`q` före `w` före `k`).

Filen har en rad per UXLC-ordposition, även när Strong-numret är tomt. Det gör
att den kan joinas direkt mot `uxlc-words.tsv` på
`osis_book`, `chapter`, `verse` och `word_index`.

`chapter.py --words` visar Strong-numren tillsammans med UXLC:s ordnivå, och
`glossary.py` använder dem för att matcha GT-poster på samma sätt som NT.

### Källor och licens

TAHOT (Translators Amalgamated Hebrew OT) ges ut av STEPBible.org baserat på
arbete vid Tyndale House, Cambridge, under CC BY 4.0. Attribution och
ändringsnot finns i `STRONGS-LICENSE`.

### Hämta TAHOT

TAHOT-filerna är stora och checkas inte in. Ladda ner dem till exempelvis
`data/extra/tahot/`:

```sh
mkdir -p data/extra/tahot
base="https://raw.githubusercontent.com/STEPBible/STEPBible-Data/master/Translators%20Amalgamated%20OT%2BNT"
for name in \
  "TAHOT Gen-Deu - Translators Amalgamated Hebrew OT - STEPBible.org CC BY.txt" \
  "TAHOT Jos-Est - Translators Amalgamated Hebrew OT - STEPBible.org CC BY.txt" \
  "TAHOT Job-Sng - Translators Amalgamated Hebrew OT - STEPBible.org CC BY.txt" \
  "TAHOT Isa-Mal - Translators Amalgamated Hebrew OT - STEPBible.org CC BY.txt"
do
  encoded=$(python3 -c 'import sys,urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$name")
  curl -L --fail --show-error "$base/$encoded" -o "data/extra/tahot/$name"
done
```

### Generera och validera

```sh
python3 scripts/import_strongs.py --tahot-dir data/extra/tahot
python3 scripts/import_strongs.py --tahot-dir data/extra/tahot --validate
```

Skriptet skriver om `strongs.tsv` och `STRONGS-REPORT.md`. `--validate`
avslutar med status 1 om någon rad är ogiltig. Rapporten listar bland annat
delade och sammanslagna verser samt textavvikelser som bör granskas.

## Generera om

Första gången, från den officiella zip-filen:

```sh
python3 scripts/parse_hebrew.py \
  --source-zip /path/to/Tanach.xml.zip \
  --verify-source
```

Därefter kan versfilen byggas om från den incheckade ordlistan:

```sh
python3 scripts/parse_hebrew.py
```

Jämför mot FSB:s GT-nycklar:

```sh
python3 scripts/parse_hebrew.py --details
```

## Versnumrering och versmappning

Den hebreiska och den svenska numreringen skiljer sig i ett antal böcker.
Både FSB och UXLC har 23 213 GT-verser, men versnycklarna skiljer sig.
Vanliga orsaker:

- Genesis 31/32
- Exodus 7/8 och 21/22
- Leviticus 5/6
- Numeri 12/13 och 16/17
- Joel 2/3/4
- Malaki 3/4
- Daniel 3/4, 5/6 och 6/7
- Psaltarens överskrifter och några psalmer

`uxlc-verses.tsv` behåller UXLC:s numrering. Den kanoniska mappningen i
`uxlc_to_fsb.tsv` översätter mellan UXLC:s och FSB:s aktuella GT-nycklar.
Mappningen används automatiskt av `chapter.py`, `track.py` och `glossary.py`,
så att hebreisk text, hashunderlag och ordlistematchning följer FSB:s
versindelning även i böcker med kapitel- eller versförskjutning.

### Format

`uxlc_to_fsb.tsv` är tab-separerad UTF-8 med kolumnerna:

```text
book  fsb_chapter  fsb_verse  uxlc_chapter  uxlc_verse  relation  note
```

- `book`: FSB:s `bnumber` 1–39. Samma boknummer används för UXLC-sidan.
- `fsb_chapter` / `fsb_verse`: FSB:s versnyckel. Fälten får vara tomma
  tillsammans när en UXLC-vers saknar en egen FSB-vers.
- `uxlc_chapter` / `uxlc_verse`: UXLC:s versnyckel. Fälten får vara tomma
  tillsammans när en FSB-vers saknar en UXLC-motsvarighet.
- `relation`: en av `one_to_one`, `one_fsb_to_many_uxlc`,
  `many_fsb_to_one_uxlc`, `many_to_many`, `fsb_only` eller `uxlc_only`.
  `one_fsb_to_many_uxlc` betyder att en FSB-vers bygger på flera UXLC-verser;
  `many_fsb_to_one_uxlc` betyder att flera FSB-verser bygger på samma
  UXLC-vers. `fsb_only` och `uxlc_only` används när en sida helt saknar
  motsvarighet.
- `note`: kort förklaring till varje flerversmappning. Tom för vanliga
  en-till-en-rader.

Varje exakt rad får förekomma bara en gång. En versnyckel får däremot
förekomma i flera rader när den ingår i en versdelning eller sammanslagning.
Alla 23 213 FSB-verser och alla 23 213 UXLC-verser ska finnas med.

### Särskilda beslut

De flesta skillnader är vanliga kapitelförskjutningar och följer den ordnade
versföljden i varje bok. Fyra ställen kräver en explicit regel:

- **Numeri 25:19 → FSB 26:1.** UXLC har en egen kort vers, ”efter
  hemsökelsen”, som FSB återger som inledning till 26:1.
- **1 Krönikeboken 12:4–5 → FSB 12:4.** UXLC:s 12:5 ingår i FSB:s 12:4.
- **Nehemja 7:68 och 7:72 → FSB 7:68, 7:73 och 8:1.** FSB:s 7:68 saknar
  UXLC-motsvarighet och återges enligt bredare handskriftstradition (jfr Esra
  2:66). UXLC:s 7:72 delas mellan FSB 7:73 och början av 8:1; FSB:s 8:1
  innehåller alltså både resten av 7:72 och UXLC:s 8:1.
- **Jesaja 63:19 → FSB 63:19 och 64:1.** UXLC:s 63:19 delas mellan FSB:s
  sista vers i kapitel 63 och första vers i kapitel 64.

Dessa regler finns i `HEBREW_VERSE_ALIGNMENT_GROUPS` i
`scripts/biblelib.py`. Övriga skillnader kräver ingen särskild regel.

Vid de två partiella delningarna (Neh 7:72 och Jes 63:19) pekar mappningen ut
rätt UXLC-vers för båda FSB-verserna. `chapter.py` visar hela UXLC-versen på
båda ställena; en exakt ordnivådelning av versen ingår inte i mappningen.

### Bygg och validera

Mappningen byggs från FSB:s och UXLC:s aktuella versnycklar:

```sh
python3 scripts/parse_hebrew.py --write-mapping
python3 scripts/parse_hebrew.py --validate-mapping
python3 scripts/parse_hebrew.py --validate-mapping --details
```

`--write-mapping` skriver om `data/hebrew/uxlc_to_fsb.tsv`. Kör om kommandot
när FSB:s GT-versnycklar ändras. `--validate-mapping` rapporterar saknade,
dubblerade och otydliga mappningar samt rader med fel `relation`. Exitkoden
är 1 om mappningen inte är giltig.

Verktygen läser den kanoniska filen. Om FSB:s nycklar har ändrats och filen
ännu inte är ombyggd, beräknar de en dynamisk mappning i minnet och varnar i
`chapter.py`. Uppdatera då filen med `--write-mapping`.

## Unicode och textdetaljer

- Texten normaliseras **inte** till NFC. Bevara källans teckenkoder; vissa ord
  innehåller Combining Grapheme Joiner (CGJ, U+034F) och andra masoretiska
  tecken.
- Cantillation (te'amim) finns kvar i texten. Den kan användas för att dela
  satser, men påverkar inte ordens betydelse.
- Arameiska partier ingår som i källan: Daniel 2:4–7:28, Ezra 4:8–6:18 och
  7:12–26, Jeremia 10:11 och Genesis 31:47.
- Kanon är den hebreiska Tanakh, 39 böcker. Deuterokanoniska böcker ingår inte.

## Attribution

- Grundtext: Shemu'el ben Ya'akov och Aharon ben-Mosheh ben-Asher,
  Leningradcodex.
- Digital transkription och UXLC: Christopher V. Kimball, Tanach.us Inc.
- WLC 4.20: The J. Alan Groves Center for Advanced Biblical Research.
