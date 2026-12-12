# Strongs – oberoende referensindex

Det här är ett fristående verktyg och dataområde för att koppla svenska ord i
FSB till grundtextens ord. Det importerar **inte** `scripts/` eller
översättningsarbetsflödet. Verktyget läser FSB:s XML och grundtextsfilerna
direkt och håller sina egna referenser i `strongs/data/refs/`.

Målet är att en läsare ska kunna klicka på ett svenskt ord och få upp
grundtextsordet, dess lemma, Strong-nummer, form och övriga förekomster – utan
att referenserna ligger inbäddade i själva bibeltexten.

## Snabbstart

```sh
S=strongs/tools/strongs.py
python3 $S view --ref "Matt 2:3-6" --format plan > plan.json
# fyll i text/offset för poster med "text": null
python3 $S link --ref "Matt 2:3-6" --items plan.json
python3 $S sync --ref "Matt 2:3-6"
python3 $S validate --ref "Matt 2:3-6"
```

Planen är en ifyllnadsmall: säkra unika förslag är ifyllda, resten fyller du
i. Ordbanken `swedish` i planen ger `offset` och `length` för varje svenskt
ord. Skrivningar synkar inte automatiskt. Synken är explicit och scoped till
det `--ref` du anger.

## Principer

- **Källordet är ankaret.** Varje rad pekar från ett specifikt källord till ett
  spann i den svenska versen.
- **Spannet är `offset` + `length` + `text`.** `offset` och `length` räknas i
  Unicode-kodpunkter i NFC-normaliserad svensk text. `text` är den exakta
  delsträngen och används endast för att invalidera spannet om versen ändras.
- **Ingen `occurrence`-kolumn.** Två förekomster av samma svenska ord har olika
  offset. Om samma källord (lemma) förekommer två gånger blir det två
  källordsposter med var sitt spann. CLI-flaggan `--occurrence` är bara ett
  bekvämt sätt att välja den n:te förekomsten av `--text`; den sparas aldrig i
  tabellen.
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
  data/mapping-index.tsv # härledd ordlista (byggs med index eller av view)
  build/               # genererad läsar-JSON (ignoreras av git)
  build/cache/         # pickle-cache för källparsning (ignoreras av git)
  tools/strongs.py     # CLI
  tools/model.py       # datamodell, TSV, validering
  tools/sources.py     # FSB, Nestle 1904, UXLC/TAHOT
  tools/books.py       # boknamn och referensparsning
  tests/               # unittest för CLI, modell och cache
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

## Cache

Källparsningen (FSB.xml, grekisk morfologi och hebreiska ord) är den dyra
delen. `tools/sources.py` sparar därför parsedata som pickle i
`strongs/build/cache/`. Nyckeln byggs av datauppsättningens namn,
cacheformatets version samt absolut sökväg, mtime och storlek för varje
indatafil. Ändras en indatafil blir det en ny nyckel; den gamla cachefilen
lämnas kvar.

- Skrivningen är atomisk: först en temporär fil, sedan `os.replace`.
- En korrupt, trunkerad eller gammal cache läses inte. Datat parsas om och
  cachen skrivs om. En oanvändbar cachekatalog får aldrig kommandot att falla.
- `STRONGS_CACHE_DIR` pekar ut en annan katalog.
- `STRONGS_NO_CACHE=1` stänger av cachen helt (även `true`, `yes` och `on`).
- Inom en process finns dessutom `lru_cache`, så varje datauppsättning läses
  högst en gång.

I varma mätningar är cacheträffen cirka 9 gånger snabbare för FSB och cirka
5 gånger för grekisk morfologi. Siffrorna varierar med disk, filstorlek och
maskin; cachen är en optimering, inte ett krav.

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

### Stabil ordning

Raderna skrivs i numerisk källordsordning: position 2 före position 10, inte
lexikografiskt. `replace_refs` byter ut en vers på plats där versens första rad
står, behåller rubriken och lämnar alla andra rader orörda. En ändring i en vers
ger därför en diff med bara de rader som faktiskt ändrades, inte en omkastad
fil.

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

## Standardförfarande

Fyra steg per vers eller område. Rollfördelningen är fast: planen är en
ifyllnadsmall, skrivningen ändrar bara det du anger, synken är ett eget steg
och valideringen kontrollerar resultatet.

1. **Planera** – `view --format plan` ger en ifyllnadsmall för alla källord
   som saknar en godkänd koppling. Fyll i `text` (och vid behov
   `offset`/`length`) för poster med `"text": null`.
2. **Skriv** – `link --items plan.json` skriver hela planen i ett anrop.
   Skrivningen synkar inte automatiskt.
3. **Synka** – `sync --ref ...` kör mönstersynken explicit och bara inom det
   angivna området.
4. **Validera** – `validate --ref ...` kontrollerar spann, status och täckning.

```sh
S=strongs/tools/strongs.py
python3 $S view --ref "Matt 2:3-6" --format plan > plan.json
# fyll i text/offset för poster med "text": null
python3 $S link --ref "Matt 2:3-6" --items plan.json
python3 $S sync --ref "Matt 2:3-6"
python3 $S validate --ref "Matt 2:3-6"
```

Planen är en ifyllnadsmall: säkra unika förslag är ifyllda, resten måste du
fylla i. Skrivningar synkar inte automatiskt. Synken är explicit och scoped
till det `--ref` du anger.

Stegen är medvetet separerade: inget steg kör nästa automatiskt.

### 1. Planera – view

`view` visar både svenska ord och källord. En enskild vers ger detaljvyn; en
range, ett kapitel eller flera `--ref` ger en kompakt sammanfattningsrad per
vers. Använd `--full` när du vill ha detaljvyn även för flera verser.

```sh
python3 strongs/tools/strongs.py view --ref "Matt 1:1"
python3 strongs/tools/strongs.py view --ref "Matt 2:3-6" --full
python3 strongs/tools/strongs.py view --ref "Matt 2:3-6" --ref "Matt 2:8"
```

`--ref` kan upprepas i `view`, `validate`, `sync` och `accept`. Flera refs slås
ihop. Range skrivs `"Matt 1:9-12"` eller med en-dash `"Matt 1:9–12"`; båda
formerna fungerar i `view`, `validate`, `sync`, `accept` och `link` (batch).

Detaljvyn visar:

- **Svenska ord**: varje svenskt ord med `offset+length`, nuvarande källord och
  `?` framför källord som ordlistan föreslår men som ännu inte är kopplade.
- **Källord**: varje grekiskt/hebreiskt ord med nuvarande spann och `förslag`
  från ordlistan. `@35` är offset för förslagets förekomst i den här versen.
- `(tom)` betyder att källordet saknar målspann. `(inga)` betyder att
  ordlistan inte har något förslag.
- En träff på `strongs+morph` eller `strongs` visas utan markering. `[lemma]`
  betyder att förslaget kom från lemma-fallbacken (med eller utan morph),
  eftersom en exakt Strong-träff saknades.

I textläget visas högst tre förslag per källord. `--format json` innehåller fler
förslag och är lämpligt när du behöver mer underlag.

```sh
python3 strongs/tools/strongs.py view --ref "Matt 1:1" --format json --pretty
```

Där finns `swedish`, `source`, `suggestions` och `occurrences` som färdiga
fält, plus ett `index`-objekt med `available`, `entries`, `built` och
`message`. Varje förslag har `matchedBy`: `strongs+morph`, `strongs`,
`lemma+morph` eller `lemma`.

`view` bygger mappningsindex automatiskt om filen saknas, har en äldre
kolumnrubrik (utan `morph`) eller är tom men det finns godkända länkar. Då
skrivs filen och raden `Byggde mappningsindex automatiskt (N poster).` visas.
Finns det varken index eller godkända länkar visas i stället
`Mappningsindex är tomt (inga godkända kopplingar ännu).`

#### Planen

`--format plan` är den råa JSON-mall som en agent fyller i och skickar till
`link --items`:

```sh
python3 strongs/tools/strongs.py view --ref "Matt 2:3-6" --format plan --pretty > plan.json
```

Ett avkortat exempel:

```json
{
  "ref": "Matt 2:3-6",
  "items": [
    {
      "verse": 3,
      "src": "G:40:2:3:1",
      "text": null,
      "form": "ἀκούσας",
      "lemma": "ἀκούω",
      "morph": "V-AAP-NSM",
      "strongs": "191&5660",
      "suggestions": []
    },
    {
      "verse": 3,
      "src": "G:40:2:3:2",
      "text": null,
      "form": "δὲ",
      "lemma": "δέ",
      "morph": "CONJ",
      "strongs": "1161",
      "suggestions": [
        {
          "text": "och",
          "count": 12,
          "matchedBy": "strongs+morph",
          "occurrences": [{"offset": 45, "length": 3}]
        }
      ],
      "functionWord": true
    }
  ],
  "done": [],
  "swedish": {
    "3": [
      {"text": "När", "offset": 0, "length": 3},
      {"text": "Herodes", "offset": 4, "length": 7}
    ],
    "4": [
      {"text": "Då", "offset": 0, "length": 2}
    ]
  }
}
```

- `items` innehåller alla källord som saknar `draft`, `reviewed` eller `stale`.
  Ett säkert unikt förslag fylls i med `offset`, `length` och `text`. Annars
  sätts `"text": null` och posten får `form`, `lemma`, `morph`, `strongs` och
  `suggestions`.
- Enstaka funktionsord (grekisk artikel, pronomen, konjunktion, preposition)
  har alltid `"text": null` och `"functionWord": true`, även om det finns ett
  förslag. Agenten måste välja själv.
- `done` listar källord som redan är kopplade.
- `swedish` är en ordbank per vers med `text`, `offset` och `length` för varje
  svenskt ord. Använd den för att fylla i `offset`/`length` utan extra
  `view`-anrop. `link --items` ignorerar fältet.
- `link --items` accepterar planen direkt. En post med `"text": null` ger
  felet `post N: 'text' saknas (fyll i planen)`.
- Generera planen för samma `--ref` som du sedan ger `link --items`; posterna
  bär `verse` men inte bok och kapitel.

### 2. Skriv – link och add

`link` skriver eller ersätter en referens. `add` lägger till ytterligare ett
spann för samma källord. Ingen av dem synkar automatiskt.

```sh
python3 strongs/tools/strongs.py link \
  --ref "Joh 11:35" --src G:43:11:35:1 --text "grät"
```

Efter en skrivning visas en tipsrad med rätt synkkommando:

```text
Joh 11:35: G:43:11:35:1 -> 6+4 'grät' (draft)
Ingen synk körd. Kör: python3 strongs/tools/strongs.py sync --ref "Joh 11:35"
```

`--text` räcker när den svenska texten är unik i versen. Om den förekommer
flera gånger tar du `offset` och `length` från `view`, eller väljer förekomst
med `--occurrence` (1-baserad):

```sh
python3 strongs/tools/strongs.py link \
  --ref "Matt 1:1" --src G:40:1:1:5 --text "son" --occurrence 1 --dry-run
python3 strongs/tools/strongs.py link \
  --ref "Matt 1:1" --src G:40:1:1:7 --text "son" --occurrence 2 --dry-run
```

De två torrkörningarna ger:

```text
Torrkörning: Matt 1:1: G:40:1:1:5 -> 57+3 'son' (draft)
Torrkörning: inget skrevs och ingen synk kördes.
Torrkörning: Matt 1:1: G:40:1:1:7 -> 74+3 'son' (draft)
Torrkörning: inget skrevs och ingen synk kördes.
```

`--occurrence` kräver `--text`, kan inte kombineras med `--offset`/`--length`,
och måste ligga inom intervallet. I tabellen sparas ändå bara `offset` och
`length`; `--occurrence` är en väljare, inte en kolumn.

Regler:

- **Ett källord → en fras:** `--text` kan vara flera ord, t.ex.
  `--text "Davids son"`. Då täcker spannet hela frasen.
- **Ett källord → flera spann:** använd `link` för det första och `add` för
  varje ytterligare spann. `link` ersätter alla rader för källordet; `add`
  lägger till en rad och tar bort den genererade tomma raden.
- **Ett svenskt ord → flera källord:** kör `link` för varje källord med samma
  `--text`/`--offset`.
- **Svenskt ord utan källmotsvarighet:** gör ingenting. Lämna det otäckt;
  `validate` rapporterar det som ”svenskt ord utan referens”.
- **Källord utan svensk motsvarighet:** lämna raden tom.
- **Prepositioner:** följ FSB:s faktiska text. `ἐκ` kan t.ex. återges som både
  ”med” och ”från”; kopiera inte en fast glosa.
- **Skiljetecken:** ta inte med omgivande kommatecken eller punkter. Interna
  mellanslag i en fras ingår i `length`.
- **Status:** `link` sätter `draft`. Lägg till `--status reviewed` när raden
  har granskats.
- **Ingen automatisk synk:** `link` och `add` skriver bara. `--sync` är
  opt-in och kör den gamla globala synken över hela bibeln. Utan `--sync`
  visas en tipsrad med rätt `sync --ref ...`.
- **Acceptera förslag:** `accept` finns kvar som ett valfritt steg när en vers
  redan har bra `suggested`-rader (se nedan).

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
python3 $S sync --ref "Matt 1:1"
python3 $S validate --ref "Matt 1:1"
```

Svenska ord som ”Detta är”, ”med”, ”för” och ”och” har ingen egen källrad i
det här exemplet. De blir kvar som otäckta svenska ord och rapporteras av
`validate`; läsaren kan visa att de saknar direkt grundtextsmotsvarighet.

#### Batch: hela planen i ett anrop

`link` och `add` tar `--items` med en JSON-array eller en plan från
`view --format plan`. Värdet är antingen en sökväg, `-` för stdin eller inline
JSON som börjar med `[` eller `{`. Varje post är ett objekt:

```json
{"verse": 5, "src": "G:40:1:5:1", "offset": 0, "length": 6,
 "text": "Salmon", "status": "draft"}
```

`verse`, `offset`, `length`, `text` och `status` är valfria; `src` krävs.
`status` får vara `draft` eller `reviewed`. Vid `--items` får `--ref` peka på
en vers, en range eller ett kapitel. Är `--ref` en range eller ett kapitel
måste varje post ha `verse`, precis som för ett kapitel. Utan `offset`/`length`
måste `text` vara unik i versen.

Ett källord kan ha flera spann. Lägg då till extra poster med samma `src` och
`"add": true`:

```json
[
  {"verse": 11, "src": "G:40:2:11:6", "offset": 23, "length": 4, "text": "fick"},
  {"verse": 11, "src": "G:40:2:11:6", "add": true, "offset": 31, "length": 2, "text": "se"}
]
```

Den första posten ersätter källordets rader; poster med `"add": true` lägger
till spann. En andra post för samma `src` utan `"add"` ger ett tydligt fel.

Alla poster valideras innan något skrivs. Hela batchen skrivs sedan som en
atomisk operation, en gång. Den synkar inte automatiskt; `--sync` kör i så
fall en global synk efter skrivningen. `--dry-run` validerar och visar
resultatet utan att skriva eller synka.

Ett komplett exempel för Matt 1:5. Lägg posterna i `matt-1-5.json`:

```json
[
  {"src": "G:40:1:5:1", "text": "Salmon"},
  {"src": "G:40:1:5:3", "offset": 7, "length": 4, "text": "fick"},
  {"src": "G:40:1:5:5", "offset": 12, "length": 4, "text": "Boas"},
  {"src": "G:40:1:5:8", "text": "Rahab"},
  {"src": "G:40:1:5:9", "offset": 28, "length": 4, "text": "Boas"},
  {"src": "G:40:1:5:13", "offset": 38, "length": 4, "text": "Obed"},
  {"src": "G:40:1:5:16", "text": "Rut"},
  {"src": "G:40:1:5:21", "text": "Isai"}
]
```

`Boas` och `fick` förekommer flera gånger, så där anges `offset`/`length` i
stället för enbart `text`. Kör först en torrkörning:

```sh
python3 strongs/tools/strongs.py link --ref "Matt 1:5" --items matt-1-5.json --dry-run
```

```text
Torrkörning: Matt 1:5: 8 länkar (8 källord, 0 delade spann)
Torrkörning: inget skrevs och ingen synk kördes.
```

Utan `--dry-run` skrivs raderna; sista raden blir då tipsraden med
`sync --ref "Matt 1:5"`. Samma sak kan anges inline:

```sh
python3 strongs/tools/strongs.py link --ref "Matt 1:5" \
  --items '[{"src":"G:40:1:5:1","text":"Salmon"}]'
```

Enkelordsflödet med `--src` och `--text` finns kvar oförändrat.

### 3. Explicit synk

Synken är ett eget kommando. Den bygger mönster från `draft`/`reviewed` i det
valda området och applicerar dem som `suggested` i samma område:

```text
strongs.py sync [--ref REF ...] [--testament nt|ot] [--all] [--dry-run] [--reset-suggested]
```

- `--ref` kan upprepas och tar vers, range eller kapitel. Flera refs slås ihop.
- Minst ett av `--ref`, `--testament` eller `--all` krävs. Det finns ingen
  implicit synk av hela bibeln.
- `--reset-suggested` rensar alla `suggested`-rader i området och synkar sedan
  om från kvarvarande `draft`/`reviewed`. Det kräver också `--ref`,
  `--testament` eller `--all`.
- `--dry-run` visar antal förslag och vilka verser som skulle ändras utan att
  skriva.

```sh
python3 strongs/tools/strongs.py sync --ref "Matt 1" --dry-run
```

```text
Torrkörning: skulle synka 2 suggested-förslag i 1 verser (181 mönster).
  Matt 1:18
```

Endast verser som faktiskt ändras skrivs tillbaka. `suggested` kan ersättas av
ett nytt förslag även om spannet är ett annat, men `draft`, `reviewed` och
`stale` rörs aldrig. Ett källord som saknar ny länk behåller sin
`suggested`-rad. Poängen är att maskinförslag ska kunna korrigeras när mer text
blir bekräftad, medan manuellt arbete är fredat.

Matchningen kräver hela ord: ett mönster med målet `se` matchar inte inuti
`Josef`, och `till` matchar inte inuti `tills`. Synken fyller också rader som
du medvetet lämnat tomma. Granska nya `suggested` och ta bort dem med `remove`
om raden ska vara tom.

#### Så byggs mönstren

Mönstret bevarar hela källordsgruppen från en bekräftad vers, t.ex. artikel +
huvudord:

- Ligger artikel och huvudord intill varandra matchas bara intilliggande
  källord. Det förhindrar att en artikel flera ord bort kopplas fel.
- Om ett olinkat ord låg mellan två lankade ord blir det en jokertecken plats,
  så mönstret kräver samma struktur men inte samma mellanord.
- Ett ensamt grekiskt funktionsord (artikel, pronomen, konjunktion, preposition)
  synkas inte för sig självt. Det väntar tills huvudordet är länkat och ingår i
  samma mönster.
- Mönstret matchas först med morfologi, t.ex. artikelns `T-NSM` och
  huvudordets `N-NSM`. Om formmallen inte ger träff i en vers används den
  lexikala mallen som reserv, så en annan form av samma ord ändå kan få ett
  förslag.

### Acceptera befintliga förslag (valfritt)

`accept` är valfritt. Använd det när en vers redan har bra `suggested`-rader
och du vill göra dem till `draft` i ett svep:

```sh
python3 strongs/tools/strongs.py accept --ref "Matt 9:9" --dry-run
python3 strongs/tools/strongs.py accept --ref "Matt 9:9"
```

```text
Torrkörning: Matt 9:9: accepterade 1 förslag som draft.
  G:40:9:9:4 -> 4+5 'Jesus'
```

- `accept` gör om alla `suggested` i området till `draft` om texten fortfarande
  matchar.
- `--only SRC` accepterar exakt det en torrkörning visade. Flaggan kan
  upprepas och ta kommaseparerade id:n. Ett okänt src ger fel.
- `--status reviewed` markerar de accepterade raderna som granskade.
- `--dry-run` visar exakt vad som skulle accepteras.
- `accept` synkar inte automatiskt; efter en skrivning visas en tipsrad med
  rätt synkkommando. `--sync` är opt-in och kör den globala synken.

Felaktiga förslag rättar du före `accept` med `link`, eller tar bort med
`remove`. `accept` rör aldrig tomma rader eller redan manuella rader.

### 4. Validera – kontrollera

```sh
python3 strongs/tools/strongs.py view --ref "Matt 1:1"
python3 strongs/tools/strongs.py validate --ref "Matt 1:1"
```

Använd `view --format json` när du behöver detaljer i maskinläsbar form.

## Mappningsindex (ordlista)

`view` använder en härledd ordlista i `data/mapping-index.tsv`. Den byggs från
ifyllda referenser och används för att föreslå svenska ord till nya källord:

```sh
python3 strongs/tools/strongs.py index
```

Bara rader med `status=draft` eller `reviewed` och ett målspann används. Tomma
och `stale` rader ignoreras. Filen har kolumnerna:

```text
testament  strongs_root  lemma  morph  target  count  examples
```

Exempel:

```text
testament  strongs_root  lemma    morph     target  count  examples
G          1145          δακρύω   V-AAI-3S  grät    1      G:43:11:35:1
G          2424          Ἰησοῦς  N-NSM     Jesus   2      G:40:9:9:4;G:43:11:35:3
G          5207          υἱός     N-GSM     son     2      G:40:1:1:5;G:40:1:1:7
```

- `strongs_root` är det lexikala Strong-numret (för hebreiska den
  disambiguerade formen om den finns).
- `testament` är `G` eller `H`.
- `morph` är källordets morfologiska kod, t.ex. `N-NSM` eller `V-AAI-3S`.
- `target` är den svenska text som källordet kopplades till.
- `count` är hur många gånger kopplingen har setts.
- `examples` är exempel på källords-id:n.

En ny förekomst av ett känt ord får förslag direkt i `view`. Uppslagningen
sker i den här prioritetsordningen:

1. `strongs+morph` – samma Strong-nummer och exakt samma morfologi.
2. `strongs` – samma Strong-nummer, vilken form som helst.
3. `lemma+morph` – samma lemma och exakt samma morfologi.
4. `lemma` – samma lemma, vilken form som helst.

Den första nivån som har träffar används; nivåerna blandas inte. Morfologin gör
att ett verb i en viss form, t.ex. `V-AAI-3S`, hellre matchas mot samma form än
mot samma Strong-nummer i en annan form. Om formen inte har setts tidigare
finns lemma-fallbacken kvar, så ett känt ord i en ny form ändå får ett
förslag. Förslagen sorteras efter antal och varje förslag får `occurrences` – de
offset i den aktuella versen där texten finns exakt.

Ordlistan används av `view` för att visa förslag. Den explicita synken
använder i stället **mönster** som bevarar hela källordsgruppen från en
bekräftad vers, t.ex. artikel + huvudord. Mönstren skrivs inte till
`mapping-index.tsv`; de byggs alltid om från `draft`/`reviewed`-raderna.

`view` bygger indexet automatiskt när det behövs. `index` bygger alltid om hela
indexet; det finns ingen `--ref` eller `--testament`:

```sh
python3 strongs/tools/strongs.py index
python3 strongs/tools/strongs.py index --out /tmp/mapping-index.tsv
```

`--out` skriver en kopia någon annanstans. Standardfilen är
`strongs/data/mapping-index.tsv`.

## Vanliga fel

- **”texten förekommer N gånger”** – `--text` är inte unikt. Ta `offset` och
  `length` från `view`, eller välj förekomst med `--occurrence`.
- **”'verse' krävs när --ref är ett kapitel eller intervall”** – batchposterna
  måste ha `verse` när `--ref` pekar på en range eller ett kapitel, t.ex.
  `"verse": 5`.
- **”vers N ligger utanför --ref ...”** – posten pekar på en vers som inte
  ingår i den range eller det kapitel som `--ref` anger. Kontrollera
  versnumret eller dela upp anropet.
- **”--items kan inte kombineras med --src, --text …”** – spannet anges i
  varje post. Ta bort `--src`, `--text`, `--offset`, `--length` och
  `--occurrence` när du använder `--items`.
- **”post N: 'text' saknas (fyll i planen)”** – planen från
  `view --format plan` har en post med `"text": null`. Fyll i `text` och vid
  behov `offset`/`length`, eller ta bort posten.
- **”--occurrence N ligger utanför versen …”** – förekomsten finns inte.
  Kontrollera antalet med `view`; räkningen är 1-baserad.
- **”--occurrence kan inte kombineras med --offset/--length”** – välj antingen
  `--occurrence` eller ett explicit spann, inte båda.
- **”ogiltigt intervall …”** – range måste ha startvers ≤ slutvers och alla
  verser måste finnas. Skriv t.ex. `"Matt 1:9-12"` eller `"Matt 1:9–12"`.
- **”ange --ref, --testament eller --all”** – `sync` och
  `sync --reset-suggested` kräver ett uttryckligt scope. Lägg till t.ex.
  `--ref "Matt 1"` eller `--all`.
- **”texten stämmer inte … (referensen är stale)”** – versen har ändrats.
  Kör `validate --write-status` för att markera raden `stale`, granska och
  sätt om spannet.
- **”spannen börjar/slutar inuti ett ord”** – du har valt en delsträng av ett
  ord. Använd hela ordet, eller kontrollera att delningen är avsiktlig.
  Citatapostrofer räknas inte som ordtecken, så `Bered` i `'Bered` är ett helt
  ord; bara apostrofer mellan två ordtecken binder ihop ett ord.
- **”källordet har både tom rad och målspann”** – använd `add` (som tar bort
  den tomma raden) eller `remove` följt av `link`.
- **”src finns inte i versen”** – fel vers eller fel id. Kopiera id:t från
  `view` eller `sources` för rätt vers.
- **”status draft kräver ett målspann”** – en rad utan spann ska ha
  `status=empty`. Sätt ett spann eller lämna raden tom.
- **”inga suggested-rader att acceptera”** – versen har inga maskinförslag.
  Använd `view --format plan` för att se läget och `link` för att koppla
  manuellt.
- **”okänt src i --only …”** – id:t finns inte bland `suggested`-raderna i
  området. Kör `accept --dry-run` och kopiera ett id som faktiskt visas.
- **”texten matchar inte längre; granska förslaget”** – en `suggested`-rad
  stämmer inte med versen. Granska den i `view`, rätta med `link` eller ta
  bort den med `remove`.

## Ta bort

```sh
python3 strongs/tools/strongs.py remove --ref "Matt 1:1" --src G:40:1:1:1
python3 strongs/tools/strongs.py remove --ref "Matt 1" --src G:40:1:1:1
python3 strongs/tools/strongs.py remove --ref "Matt 1:1-3" --all
python3 strongs/tools/strongs.py remove --ref "Matt 1:1" --src G:40:1:1:5 --offset 57 --length 3
python3 strongs/tools/strongs.py remove --ref "Matt 1:1" --items '[{"src":"G:40:1:1:1"}]'
python3 strongs/tools/strongs.py remove --ref "Matt 1:1" --src G:40:1:1:1 --if-present
python3 strongs/tools/strongs.py remove --ref "Matt 1:1" --all
```

`remove` tar bort target-spann men behåller en tom rad per källord. `--all`
nollställer alla target-spann i versen och ser till att varje källord har en
tom rad kvar. `--items` tar samma postformat som `link` (utan `status`), och
`--if-present` gör ingenting i stället för att felanropa när det redan saknas
en target-referens.

`--ref` kan vara en vers, en range eller ett kapitel. I en range eller ett
kapitel letar `--src` och `--text` i alla verser i området, och `--all`
nollställer varje vers i området. `--text` som inte finns i en viss vers
hoppas över där i stället för att avbryta hela området.

## Validera

```sh
python3 strongs/tools/strongs.py validate
python3 strongs/tools/strongs.py validate --ref "Matt 1"
python3 strongs/tools/strongs.py validate --ref "Matt 1:9-12"
python3 strongs/tools/strongs.py validate --strict
python3 strongs/tools/strongs.py validate --write-status
```

`--ref` kan upprepas och ta vers, range eller kapitel; flera refs slås ihop.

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

`stats` använder samma per-versvalidering som `validate`, så antalet varningar
stämmer mellan kommandona även när varningstaket per vers slår till.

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

Raderna skrivs i numerisk källordsordning och `replace_refs` byter ut en vers på
plats. En textändring som bara berör en vers ger därför en diff med den versens
rader, inte en omskriven fil.

## Källords-id

- Grekiska: `G:<fsb_bnumber>:<greek_chapter>:<greek_verse>:<word_position>`.
- Hebreiska: `H:<fsb_bnumber>:<uxlc_chapter>:<uxlc_verse>:<word_index>`.

Positionen är 1-baserad och unik inom källversen. Eftersom FSB-versen kan
byggas av flera grundtextsverser ingår grundtextens kapitel och vers i id:t.
Referenserna förutsätter nuvarande grundtextsutgåvor (Nestle 1904, UXLC 2.6
och TAHOT). Om källdata byts ut ska `validate` köras så att inga id:n pekar
fel.

## Borttaget

Följande finns inte längre. Använd ersättningen i stället:

- `set` → `link`.
- `show` och `words` → `view` (använd `--format json` för detaljer).
- `index --ref` och `index --testament` → `index` bygger alltid hela indexet.
  Använd `--out` för att skriva en separat fil.
- `--limit` → textläget visar max tre förslag per källord; `--format json`
  innehåller fler.
- `--no-sync` → `link`, `add` och `accept` synkar aldrig automatiskt. Använd
  `--sync` som opt-in, eller kör `sync` separat.

## Test

```sh
python3 -m unittest discover -s strongs/tests -v
```
