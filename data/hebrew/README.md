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
| `osis_to_fsb.json` | OSIS-boknamn till FSB:s `bnumber` 1–39. |
| `LICENSE` | Källans licens och attribution. |

Kontrollsummor för de genererade filerna:

```text
899857832a0544b6241b0ac9fd1a5857ccec934a8aa4e79dddf2aff5a703d00a  uxlc-words.tsv
09742e1c89891f53875747b0d45b7e83b6e162a350c92b53f351f18c2f8760b1  uxlc-verses.tsv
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

## Versnumrering

Den hebreiska och den svenska numreringen skiljer sig i ett antal böcker.
Både FSB och UXLC har 23 213 GT-verser, men 133 versnycklar skiljer sig.
Vanliga orsaker:

- Genesis 31/32
- Exodus 7/8 och 21/22
- Leviticus 5/6
- Joel 2/3/4
- Malaki 3/4
- Daniel 3/4, 5/6 och 6/7
- Psaltarens överskrifter och några psalmer

`uxlc-verses.tsv` behåller UXLC:s numrering. `chapter.py --hebrew` visar
samma kapitelnummer som FSB, vilket fungerar för de flesta böcker men inte
för böcker med kapitelförskjutning. En fullständig versmappning mot FSB är
ett separat steg och görs innan GT-revisionen börjar på allvar.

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
