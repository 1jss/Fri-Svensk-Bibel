# Strongs – oberoende referensindex

Det här är ett fristående verktyg och dataområde för att koppla svenska ord i
FSB till grundtextens ord. Det importerar **inte** `scripts/` eller
översättningsarbetsflödet. Verktyget läser FSB:s XML och grundtextsfilerna
direkt och håller sina egna referenser i `strongs/data/refs/`.

Målet är att en läsare ska kunna klicka på ett svenskt ord och få upp
grundtextsordet, dess lemma, Strong-nummer, form och övriga förekomster – utan
att referenserna ligger inbäddade i själva bibeltexten.

## Principer

- **Källordet är ankaret.** Varje rad pekar från ett specifikt källord till ett
  spann i den svenska versen.
- **Spannet är `offset` + `length` + `text`.** `offset` och `length` räknas i
  Unicode-kodpunkter i NFC-normaliserad svensk text. `text` är den exakta
  delsträngen och används endast för att invalidera spannet om versen ändras.
- **Ingen `occurrence`.** Två förekomster av samma svenska ord har olika
  offset. Om samma källord (lemma) förekommer två gånger blir det två
  källordsposter med var sitt spann.
- **Många-till-många och diskontinuerliga spann är normala.** Ett källord kan
  ha flera rader med samma `src`; ett spann kan höra till flera källord.
  Exemplet ”han ska snabbt göra det” kan lagras som att verbet har spannen
  `han ska` och `göra det`, medan adverbet har spannen `snabbt`.
- **Indexet driver inte.** Om `verse_text[offset:offset+length] != text`
  invalideras referensen i stället för att peka på fel ord.
- **Tabellen är en kopplingstabell.** Det finns ingen `kind`, `unit` eller
  `note`. Ett källord som inte återges har helt enkelt en tom rad.
- **Förslag är inte sanning.** Rader med `status=suggested` är automatiskt
  ifyllda från bekräftade mönster. De sparas och kan läsas, men de räknas inte
  som granskade förrän en agent eller människa accepterar dem med `accept`
  eller bekräftar dem med `link`.

## Filer

```text
strongs/
  data/refs/ot.tsv     # kanoniska referenser, Gamla testamentet
  data/refs/nt.tsv     # kanoniska referenser, Nya testamentet
  data/mapping-index.tsv # härledd ordlista (byggs med index)
  build/               # genererad läsar-JSON (ignoreras av git)
  tools/strongs.py     # CLI
  tools/model.py       # datamodell, TSV, validering
  tools/sources.py     # FSB, Nestle 1904, UXLC/TAHOT
  tools/books.py       # boknamn och referensparsning
  tests/               # unittest
```

Alla kommandon accepterar `--data-dir` om man vill arbeta i en separat
katalog:

```sh
python3 strongs/tools/strongs.py init --all --data-dir /tmp/strongs
```

Verktyget läser `data/bibles/FSB.xml`, `data/greek/` och `data/hebrew/` direkt
och importerar inget från `scripts/`. Om `strongs/` flyttas till ett eget repo
kan `STRONGS_FSB_ROOT` peka ut FSB-repots rot:

```sh
STRONGS_FSB_ROOT=/path/till/Fri-Svensk-Bibel \
  python3 strongs/tools/strongs.py validate
```

## Referensformat

TSV med kolumnerna:

```text
book  chapter  verse  src  offset  length  text  status
```

- `book`: FSB:s `bnumber` (1–66).
- `chapter`, `verse`: FSB:s versnummer.
- `src`: källords-id, `G:40:1:1:1` eller `H:1:1:1:1`
  (testamente:bok:kapitel:vers:ordposition). Kapitel och vers är
  grundtextens numrering, inte FSB:s.
- `offset`, `length`: spannet i svensk NFC-text, i kodpunkter. `offset` är
  0-baserat och `length` är antalet kodpunkter. Intervallet är
  `[offset, offset + length)`.
- `text`: exakt svensk delsträng, för invalidering.
- `status`:
  - `empty`: genererad rad, inget målspann ännu.
  - `draft`: målspann ifyllt, inte granskat.
  - `reviewed`: granskat.
  - `suggested`: maskinförslag (”förslag”), inte granskat.
  - `stale`: spannet matchar inte längre texten och måste granskas om.

Varje källord har minst en rad. En genererad rad har tomt `offset`, `length`
och `text`. Ett källord med två diskontinuerliga spann får två rader med samma
`src`. Om ett källord inte återges i svenskan lämnas dess rad tom. En
källordsförekomst som delas mellan två FSB-verser får en rad i varje målvers.

## Generera grundtabellen

Hela bibeln är redan genererad med en rad per källord:

```sh
python3 strongs/tools/strongs.py init --all
```

Det skriver 443 277 rader för 31 152 verser. Använd `--force` för att skriva
om en befintlig tabell. `--testament nt` eller `--testament ot` begränsar.

Ett enskilt kapitel kan genereras eller skrivas om:

```sh
python3 strongs/tools/strongs.py init --ref "Matt 1" --force
```

## Arbetsflöde per vers

Arbetsgången är två kommandon per vers:

1. `view --ref` – se svenska ord, källord, nuvarande kopplingar och
   `suggested`-förslag.
2. `accept --ref` – acceptera alla `suggested` i versen. Använd `link` när
   något ska rättas eller läggas till manuellt.

Varje bekräftad koppling (`draft`/`reviewed`) synkas automatiskt till hela
bibeln som `suggested`. Det finns inget separat synksteg.

### 1. Se versen

```sh
python3 strongs/tools/strongs.py view --ref "Joh 11:35"
```

```text
Joh 11:35  ·  11 tecken (NFC)
Text:
  Jesus grät.
  0         1
  01234567890

Svenska ord (2):
    0+5   Jesus  <- G:43:11:35:3 (draft)
    6+4   grät   <- G:43:11:35:1 (draft)

Källord (3):
  G:43:11:35:1  ἐδάκρυσεν δακρύω [V-AAI-3S]  1145  ->  6+4 'grät'
      förslag: grät (1) @6
  G:43:11:35:2  ὁ ὁ [T-NSM]  3588  ->  (tom)
      förslag: (inga)
  G:43:11:35:3  Ἰησοῦς Ἰησοῦς [N-NSM]  2424  ->  0+5 'Jesus'
      förslag: Jesus (1) @0
```

`view` visar båda riktningarna i samma svar:

- **Svenska ord**: varje svenskt ord med `offset+length`, nuvarande källord och
  `?` framför källord som ordlistan föreslår men som ännu inte är kopplade.
- **Källord**: varje grekiskt/hebreiskt ord med nuvarande spann och `förslag`
  från ordlistan. `@6` är offset för förslagets förekomst i den här versen.
- `(tom)` betyder att källordet saknar målspann. `(inga)` betyder att
  ordlistan inte har något förslag.
- `[lemma]` betyder att förslaget matchade lemmat i stället för exakt
  Strong-nummer.

För en LLM är JSON lämpligare än text:

```sh
python3 strongs/tools/strongs.py view --ref "Joh 11:35" --format json --pretty
```

Där finns `swedish`, `source`, `suggestions`, `matchedBy` och
`occurrences` som färdiga fält.

### Automatisk synk när du länkar

När `link` skriver en rad med `status=draft` eller `reviewed` bygger verktyget
ett mönster av alla bekräftade källord som pekar på samma svenska spann. Sedan
synkas mönstret till hela bibeln: varje vers där mönstret och den svenska
texten finns får `status=suggested`.

Detta gör att en ifylld vers sprider sig automatiskt. Exemplet med artikel och
huvudord i Joh 11:35:

```sh
python3 strongs/tools/strongs.py link \
  --ref "Joh 11:35" --src G:43:11:35:2 --text "Jesus"
python3 strongs/tools/strongs.py link \
  --ref "Joh 11:35" --src G:43:11:35:3 --text "Jesus"
```

Båda källorden pekar nu på samma svenska spann. Mönstret är
`(artikel, huvudord) -> "Jesus"`, och i t.ex. Matt 9:9 får både artikeln och
Ἰησοῦς `suggested` på samma svenska ord.

Mönstret bevarar formen från den bekräftade versen:

- Ligger artikel och huvudord intill varandra matchas bara intilliggande
  källord. Det förhindrar att en artikel flera ord bort kopplas fel.
- Om ett olinkat ord låg mellan två lankade ord blir det en jokertecken plats,
  så mönstret kräver samma struktur men inte samma mellanord.
- Ett ensamt grekiskt funktionsord (artikel, pronomen, konjunktion, preposition)
  synkas inte för sig självt. Det väntar tills huvudordet är länkat och ingår i
  samma mönster.

Auto-synken fyller bara källord som saknar målspann. Rader som redan är
`draft`, `reviewed` eller `stale` rörs aldrig, och en befintlig `suggested`
rad skrivs inte över.

### 2. Acceptera förslagen i versen

När en vers är nästan rätt ifylld:

```sh
python3 strongs/tools/strongs.py accept --ref "Matt 9:9"
```

```text
Matt 9:9: accepterade 2 förslag som draft.
  G:40:9:9:3 -> 4+5 'Jesus'
  G:40:9:9:4 -> 4+5 'Jesus'
```

`accept` gör om alla `suggested` i versen till `draft` om texten fortfarande
matchar. Använd `--status reviewed` för att markera dem som granskade, och
`--dry-run` för att bara se vad som skulle hända. Efteråt synkas de nya
mönstren automatiskt till hela bibeln.

Felaktiga förslag rättar du före `accept` med `link`, eller tar bort med
`remove`. `accept` rör aldrig tomma rader eller redan manuella rader.

### 3. Skriv eller rätta en referens

`link` är ett alias för `set` och är namnet som LLM-arbetsflödet använder:

```sh
python3 strongs/tools/strongs.py link \
  --ref "Joh 11:35" --src G:43:11:35:1 --text "grät"
```

`--text` räcker när den svenska texten är unik i versen. Om den förekommer
flera gånger tar du `offset` och `length` från `view`:

```sh
python3 strongs/tools/strongs.py link \
  --ref "Matt 1:1" --src G:40:1:1:5 --offset 57 --length 3 --text "son"
```

Regler:

- **Ett källord → en fras:** `--text` kan vara flera ord, t.ex.
  `--text "Davids son"`. Då täcker spannet hela frasen.
- **Ett källord → flera spann:** använd `link` för det första och `add` för
  varje ytterligare spann. `link`/`set` ersätter alla rader för källordet;
  `add` lägger till en rad och tar bort den genererade tomma raden.
- **Ett svenskt ord → flera källord:** kör `link` för varje källord med samma
  `--text`/`--offset`.
- **Svenskt ord utan källmotsvarighet:** gör ingenting. Lämna det otäckt;
  `validate` rapporterar det som ”svenskt ord utan referens”.
- **Källord utan svensk motsvarighet:** lämna raden tom.
- **Skiljetecken:** ta inte med omgivande kommatecken eller punkter. Interna
  mellanslag i en fras ingår i `length`.
- **Status:** `link` sätter `draft`. Lägg till `--status reviewed` när raden
  har granskats.
- **Automatisk synk:** varje `link`/`add` med `draft` eller `reviewed` synkar
  mönstret till hela bibeln som `suggested`.
- **Acceptera förslag:** använd `accept --ref` för att göra alla `suggested`
  i en vers till `draft`. Enstaka förslag kan också bekräftas med `link` och
  samma `--src`, `--offset` och `--length`.

Ett komplett exempel för Matt 1:1:

```sh
S=strongs/tools/strongs.py
python3 $S link --ref "Matt 1:1" --src G:40:1:1:1 --text "boken"
python3 $S link --ref "Matt 1:1" --src G:40:1:1:2 --text "släkttavlan"
python3 $S link --ref "Matt 1:1" --src G:40:1:1:3 --text "Jesus"
python3 $S link --ref "Matt 1:1" --src G:40:1:1:4 --text "Kristus"
python3 $S link --ref "Matt 1:1" --src G:40:1:1:5 --offset 57 --length 3 --text "son"
python3 $S link --ref "Matt 1:1" --src G:40:1:1:6 --text "Davids"
python3 $S link --ref "Matt 1:1" --src G:40:1:1:7 --offset 74 --length 3 --text "son"
python3 $S link --ref "Matt 1:1" --src G:40:1:1:8 --text "Abrahams"
python3 $S validate --ref "Matt 1:1"
```

Svenska ord som ”Detta är”, ”med”, ”för” och ”och” har ingen egen källrad i
det här exemplet. De blir kvar som otäckta svenska ord och rapporteras av
`validate`; läsaren kan visa att de saknar direkt grundtextsmotsvarighet.

### Kontrollera

```sh
python3 strongs/tools/strongs.py view --ref "Matt 1:1"
python3 strongs/tools/strongs.py validate --ref "Matt 1:1"
```

`show` och `words` finns kvar för detaljgranskning och för människor som vill
se en riktning i taget. `words --missing` visar bara otäckta svenska ord.

## Mappningsindex (ordlista)

`view` använder en härledd ordlista i `data/mapping-index.tsv`. Den byggs från
ifyllda referenser och används för att föreslå svenska ord till nya källord:

```sh
python3 strongs/tools/strongs.py index
```

Bara rader med `status=draft` eller `reviewed` och ett målspann används. Tomma
och `stale` rader ignoreras. Filen har kolumnerna:

```text
testament  strongs_root  lemma  target  count  examples
```

Exempel:

```text
G  1145  δακρύω   grät   1  G:43:11:35:1
G  2424  Ἰησοῦς  Jesus  2  G:40:1:1:3;G:43:11:35:3
```

- `strongs_root` är det lexikala Strong-numret (för hebreiska den
  disambiguerade formen om den finns).
- `target` är den svenska text som källordet kopplades till.
- `count` är hur många gånger kopplingen har setts.
- `examples` är exempel på källords-id:n.

En ny förekomst av ett känt ord får förslag direkt i `view`. En exakt träff på
`strongs_root` prioriteras; om ordet inte har setts tidigare används `lemma`
som reserv. Förslagen sorteras efter antal och varje förslag får
`occurrences` – de offset i den aktuella versen där texten finns exakt.

Ordlistan används av `view` för att visa förslag. Den automatiska synken
använder i stället **mönster** som bevarar hela källordsgruppen från en
bekräftad vers, t.ex. artikel + huvudord. Mönstren skrivs inte till
`mapping-index.tsv`; de byggs alltid om från `draft`/`reviewed`-raderna.

Bygg om indexet efter en arbetsomgång, eller begränsa det:

```sh
python3 strongs/tools/strongs.py index --testament nt
python3 strongs/tools/strongs.py index --ref "Matt 1"
python3 strongs/tools/strongs.py index --out /tmp/mapping-index.tsv
```

## Vanliga fel

- **”texten förekommer N gånger”** – `--text` är inte unikt. Ta `offset` och
  `length` från `words` och ange dem.
- **”texten stämmer inte … (referensen är stale)”** – versen har ändrats.
  Kör `validate --write-status` för att markera raden `stale`, granska och
  sätt om spannet.
- **”spannen börjar/slutar inuti ett ord”** – du har valt en delsträng av ett
  ord. Använd hela ordet, eller kontrollera att delningen är avsiktlig.
- **”källordet har både tom rad och målspann”** – använd `add` (som tar bort
  den tomma raden) eller `remove` följt av `set`.
- **”src finns inte i versen”** – fel vers eller fel id. Kopiera id:t från
  `sources`/`show` för rätt vers.
- **”status draft kräver ett målspann”** – en rad utan spann ska ha
  `status=empty`. Sätt ett spann eller lämna raden tom.
- **”inga suggested-rader att acceptera”** – versen har inga maskinförslag.
  Använd `view` för att se läget och `link` för att koppla manuellt.
- **”texten matchar inte längre; granska förslaget”** – en `suggested`-rad
  stämmer inte med versen. Granska den i `view`, rätta med `link` eller ta
  bort den med `remove`.

## Ta bort

```sh
python3 strongs/tools/strongs.py remove --ref "Matt 1:1" --src G:40:1:1:1
python3 strongs/tools/strongs.py remove --ref "Matt 1:1" --src G:40:1:1:5 --offset 57 --length 3
python3 strongs/tools/strongs.py remove --ref "Matt 1:1" --all
```

`remove` tar bort target-spann men behåller en tom rad per källord. `--all`
nollställer alla target-spann i versen och ser till att varje källord har en
tom rad kvar.

## Validera

```sh
python3 strongs/tools/strongs.py validate
python3 strongs/tools/strongs.py validate --ref "Matt 1"
python3 strongs/tools/strongs.py validate --strict
python3 strongs/tools/strongs.py validate --write-status
```

Valideringen kontrollerar bland annat:

- att `offset`/`length` ligger inom versen och att `text` matchar exakt,
- att källords-id:t finns i rätt vers och rätt testamente,
- att `status` är giltig och att `draft`/`reviewed`/`suggested` har ett
  målspann,
- att varje källord har minst en rad och inte har både tom rad och målspann,
- att det inte finns dubbelrader eller delvis överlappande spann,
- hur många källord och svenska ord som saknar referens.

`--write-status` markerar referenser vars text inte längre matchar som
`stale`. En `stale`-referens är en känd invalidering och rapporteras som
varning; en `draft`/`reviewed`-referens som plötsligt inte matchar är ett fel.

## Statistik

```sh
python3 strongs/tools/strongs.py stats
python3 strongs/tools/strongs.py stats --ref "Matt 1"
```

## Bygg läsar-JSON

```sh
python3 strongs/tools/strongs.py build --ref "Matt 1"
python3 strongs/tools/strongs.py build --testament nt
```

Bygger `strongs/build/nt/40/1.json` (och motsvarande för GT) samt
`strongs/build/manifest.json`. Varje vers innehåller:

```json
{
  "text": "...",
  "textHash": "sha256:...",
  "source": [
    {
      "id": "G:40:1:1:1",
      "form": "Βίβλος",
      "lemma": "βίβλος",
      "strongs": "976",
      "morph": "N-NSF",
      "status": "draft",
      "spans": [
        { "offset": 9, "length": 5, "text": "boken", "status": "draft" }
      ]
    }
  ]
}
```

Tomma källord har `"status": "empty"` och `"spans": []`. `suggested` betyder
att spannet är ett maskinförslag som ännu inte har granskats. Läsaren kan bygga
den omvända indexen själv:

```js
function sourcesAt(verse, pos) {
  return verse.source.filter(word =>
    word.spans.some(span => pos >= span.offset && pos < span.offset + span.length)
  );
}
```

## Textändringar och invalidering

Referenserna är en annotering av en viss textversion. När en vers ändras:

- ändras texten före spannet → offset pekar fel → `text`-jämförelsen faller,
- ändras texten i spannet → `text`-jämförelsen faller,
- ändras texten efter spannet → referensen är fortfarande giltig.

Kör `validate --write-status` för att markera träffade rader som `stale`.
Verktyget gissar inte. Det är avsiktligt: en tyst felaktig koppling är värre än
en synlig stale rad.

## Källords-id

- Grekiska: `G:<fsb_bnumber>:<greek_chapter>:<greek_verse>:<word_position>`.
- Hebreiska: `H:<fsb_bnumber>:<uxlc_chapter>:<uxlc_verse>:<word_index>`.

Positionen är 1-baserad och unik inom källversen. Eftersom FSB-versen kan
byggas av flera grundtextsverser ingår grundtextens kapitel och vers i id:t.
Referenserna förutsätter nuvarande grundtextsutgåvor (Nestle 1904, UXLC 2.6
och TAHOT). Om källdata byts ut ska `validate` köras så att inga id:n pekar
fel.

## Test

```sh
python3 -m unittest discover -s strongs/tests -v
```
