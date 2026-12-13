# Arbetsflöde

Kapitel för kapitel. Detta är den enda detaljerade genomgången av läsning,
patch, validering, status, ordlista och noter. `chapter.py` visar text
automatiskt när stdout är en terminal och JSON när utdata pipingas.
`--format text` finns kvar för att tvinga läsbar text. `validate.py` använder
`--json`.

## 1. Läs

```sh
python3 scripts/chapter.py "Lukas 2" --format text
```

Utan `--format` väljer `chapter.py` text för terminal och JSON för pipe.
`make_patch.py` fyller i rätt `base_fsb_sha256` när patchen byggs, så du
behöver inte kopiera hashen för hand.

Behöver du kapitlets råa XML (t.ex. för att kontrollera struktur eller
citattecken), ta den via verktyget:

```sh
python3 scripts/chapter.py "Lukas 2" --xml
```

`--xml` skriver ut rätt `<CHAPTER>`-block utan att formatera om det. Öppna
inte `data/bibles/FSB.xml` direkt och ändra den aldrig för hand.

Behöver du bara den svenska texten, utan grundtext:

```sh
python3 scripts/chapter.py "Esra 1" --fsb-only --format text
python3 scripts/chapter.py "Matt 1" --fsb-only --verses 1-3
```

`--fsb-only` skriver `vers: text` utan kapitelrubrik och utan HB/GR-rader.
I JSON blir `data.verses` en lista med `{"verse": …, "text": …}`. Flaggan kan
kombineras med `--verses` och `--format`, men inte med `--xml`, `--morph`,
`--words` eller `--hebrew`.

### Söka i texten

Använd `search.py` i stället för att öppna `data/bibles/FSB.xml` med `grep`,
`rg` eller `git show`:

```sh
python3 scripts/search.py "Kores" --scope ot --format text
python3 scripts/search.py "tempelslav" --book Esra --format text
python3 scripts/search.py "Artasasta" --scope ot --count --format text
python3 scripts/search.py "Artasast(a|as)" --regex --scope ot --format text
```

Sökningen är skiftlägesokänslig och literal som standard. `--regex` tolkar
frågan som ett reguljärt uttryck, `--case-sensitive` skiljer på skiftläge och
`--whole-word` matchar bara hela ord. `--scope` väljer GT eller NT, `--book`
begränsar till en bok och `--chapter` till ett kapitel (kräver `--book`).
`--limit 0` visar alla träffar och `--count` skriver bara antalet. Textutdata
är `Bok kapitel:vers<TAB>text` följt av antalet träffar; JSON är standard för
maskinell användning. Verktyget söker bara i FSB-texten, inte i grundtexten.

### Läsa GT med hebreisk grundtext

Gamla testamentet läses mot UXLC (Leningradcodex):

```sh
python3 scripts/chapter.py "Ps 1"
python3 scripts/chapter.py "Gen 1" --words
```

`HB`-raderna visas automatiskt för GT. `--words` (och `--morph`) lägger till
UXLC:s ordnivå med ketiv/qere, transkriptionsnoter, Strong-nummer, källvers
(`source` med `chapter` och `verse`) och `position`. `word_index` är
originalindex inom UXLC-versen och börjar därför om vid varje källvers, medan
`position` är 1-baserad och unik inom FSB-versen. `source` och `position` finns
i JSON-utdata; textvyn visar i stället källrubriker när en FSB-vers bygger på
flera UXLC-verser, som `-- UXLC 7:72 --` och `-- UXLC 8:1 --`. Vanliga
en-till-en-verser får ingen extra rubrik. Exempel:
`python3 scripts/chapter.py "Neh 8" --words --format text`. Samma flagga
fungerar för NT och visar då grekisk morfologi med lemma och Strong-nummer.
Källa, format och versnumrering finns i
[`../data/hebrew/README.md`](../data/hebrew/README.md). Hebreisk och svensk
numrering skiljer sig i några böcker. Den kanoniska mappningen
`data/hebrew/uxlc_to_fsb.tsv` gör att `HB`-raderna och `--words` visar rätt
hebreisk text för FSB:s versnummer även vid kapitel- och versförskjutning.

Strong-nummer finns på UXLC:s ordnivå i `data/hebrew/strongs.tsv`. Filen
importeras från STEPBible TAHOT (CC BY 4.0) och kan användas som stöd vid
ordlistearbete:

```sh
python3 scripts/import_strongs.py --tahot-dir data/extra/tahot --validate
```

Se [`../data/hebrew/README.md`](../data/hebrew/README.md) för nedladdning av
TAHOT, filformat och licens.

Kontrollera mappningen efter ändringar i FSB:s GT-nycklar:

```sh
python3 scripts/parse_hebrew.py --validate-mapping
python3 scripts/parse_hebrew.py --write-mapping
```

`--validate-mapping` är read-only när det körs ensamt och skriver inte om
versfilen. `--write-mapping` bygger om och skriver mappningen. Vanliga
körningar av `parse_hebrew.py` skriver om `data/hebrew/uxlc-verses.tsv`
atomiskt. `--validate-mapping` rapporterar saknade, dubblerade och otydliga
mappningar. Se [`../data/hebrew/README.md`](../data/hebrew/README.md) för
format och de särskilda versdelningarna.

Nya testamentet läses mot Nestle 1904. Den kanoniska mappningen
`data/greek/nestle_to_fsb.tsv` gör att `GR`-rader, morfologi och hashar följer
FSB:s versnummer även när versgränserna skiljer sig, till exempel Joh 5:4 och
Joh 7:53. `--words` och `--morph` visar Nestle-morfologi med lemma,
Strong-nummer, källvers (`source` med `chapter` och `verse`) och `position`.
`source` och `position` finns i JSON-utdata; textvyn visar källrubriker när en
FSB-vers bygger på flera Nestle-verser, som `-- Nestle 7:53 --` och
`-- Nestle 8:1 --`. Exempel:
`python3 scripts/chapter.py "John 8" --words --format text`. Vanliga
en-till-en-verser får ingen extra rubrik. Kontrollera mappningen efter
ändringar i FSB:s NT-nycklar:

```sh
python3 scripts/parse_greek.py --validate-mapping
python3 scripts/parse_greek.py --write-mapping
```

`--validate-mapping` är read-only när det körs ensamt och skriver inte om
versfilen. `--write-mapping` skriver mappningen. Vanliga körningar av
`parse_greek.py` skriver om `data/greek/nestle1904-verses.tsv` atomiskt.
Se [`../data/greek/README.md`](../data/greek/README.md) för format och de
särskilda versskillnaderna.

### Versifiering mot SFB15

Den svenska versindelningen följer Svenska Folkbibeln 2015 (SFB15) i både GT
och NT. [`VERSIFIERING.md`](VERSIFIERING.md) sammanfattar jämförelsen och de
särskilda versflyttarna. Jämförelsen görs från `breader`:

```sh
cd ../breader
node scripts/compare_versification.js
```

Jämförelsen kontrollerar versnycklar, inte hur innehållet fördelas mellan
verserna. SFB15 styr innehållsplaceringen. När UXLC och SFB15 delar in samma
innehåll på olika sätt ska den svenska texten följa SFB15. Exempel:
tioårsuppgiften i Rut 1 hör till vers 5 enligt SFB15, även om den står i
UXLC:s vers 4. Se [`VERSIFIERING.md`](VERSIFIERING.md) för de särskilda
versflyttarna.

### Läsa i webbläsare

```sh
python3 scripts/serve.py
```

Kommandot bygger en read-only HTML-utgåva i `data/build/html/` och startar en
webbserver på det lokala nätet. Adressen skrivs ut, oftast som
`http://air.local:8000/`. Startsidan går direkt till Matteusevangeliet 1, och
bokväljaren uppe till vänster byter bok och kapitel. Sidan byggs om
automatiskt när FSB.xml ändras. `--build-only` bygger bara filerna, `--port`
byter port och `--no-watch` stänger av den automatiska ombyggnaden. Servern
har ingen inloggning och ska bara köras på ett betrott nät. Utseendet är
hämtat från läsaren på `stighem.se/bibeln`.

## 2. Ordstatistik

Ordstatistiken hjälper dig att hitta ovanliga och ålderdomliga ord och att
följa moderniseringen mot baslinjen. NT-baslinjen är `FSB.xml` omedelbart före
den grekiska revisionen och anges i `data/translation/baseline.json`.
GT-baslinjen är `FSB.xml` när GT-arbetet börjar och anges i
`data/translation/baseline-ot.json`. Revisionerna läses från git, så ingen
separat textkopia behöver underhållas. Verktyget ändrar aldrig bibeltexten.

Tokenizer tar bort interna bindestreck, så `Bet-Lehem` och `Betlehem` räknas
som samma ord. Avslutande bindestreck som i `mat- och drickoffer` påverkas
inte; det blir `mat` + `och` + `drickoffer`. Både aktuell text och baslinje
tokeniseras med samma regel, men siffrorna kan skilja sig från äldre
rapporter. Verktyget är ett analysstöd och föreslår inga byten.

Kör kapitelvyn innan du skriver utkastet. Den visar ovanliga ord, deras
percentil och skillnaden mot baslinjens kapitel:

```sh
python3 scripts/wordstats.py chapter "Matt 5" --format text
```

Som standard visas högst 40 ord. Använd `--limit 0` för att visa alla ord i
listan och `--all-words` för att även ta med vanliga funktionsord.

Kör samma vy med `--changes-only` efter ändringarna. Då syns vilka ord som
faktiskt försvann och tillkom i kapitlet. `--changes-only` visar alla ändrade
ord som standard, utan 40-ordstaket; ett uttryckligt `--limit N` gäller ändå:

```sh
python3 scripts/wordstats.py chapter "Matt 5" --changes-only --format text
python3 scripts/wordstats.py chapter "Matt 5" --changes-only --limit 10 --format text
```

Använd `--sort delta` för att sätta störst ändring först, `--sort frequent`
för vanligast ord, eller `--max-frequency 5` för att bara se ord som
förekommer högst fem gånger i texten. För borttagna ord räknas baslinjen.

Hela bibeln, Nya testamentet eller Gamla testamentet:

```sh
python3 scripts/wordstats.py report --format text
python3 scripts/wordstats.py report --scope nt --format text
python3 scripts/wordstats.py report --scope ot --format text
python3 scripts/wordstats.py compare --scope ot --limit 30 --format text
```

Kapitelöversikt för pågående arbete:

```sh
python3 scripts/wordstats.py chapters --format text
python3 scripts/wordstats.py chapters --book "Matteus" --all --format text
```

Språkguidens kända uppmärksamhetsord (`sade`, `ty`, `såsom`, `icke`, `samt`) med
antal och kapitelreferenser:

```sh
python3 scripts/wordstats.py watch --format text
python3 scripts/wordstats.py watch --scope nt --format text
```

`Perc.` är percentilen bland unika ord. Låg percentil betyder att ordet är
ovanligt. `Bas` är antalet i baslinjens kapitel och `Δ` är ändringen. Använd
listan som underlag tillsammans med språkguiden. Verktyget föreslår inga
automatiska byten: nya ord kan vara korrekta facktermer, namn eller
översättningsval och ska inte bytas bara för att de är ovanliga.

Använd `--baseline-rev` eller `--baseline-file` om du tillfälligt vill jämföra
mot en annan revision eller en sparad XML-fil. `--baseline-file` har företräde
framför `--baseline-rev`. Använd `--pretty` för läsbar JSON:

```sh
python3 scripts/wordstats.py chapter "Matt 5" --format json --pretty
```

JSON-svaret för `chapter` har fälten `words`, `removed`, `removed_truncated`,
`summary.shown/matching/new_words/removed_words/filters`, `chapter_profile`,
`baseline_chapter_profile`, `corpus` och `baseline`. Kör
`python3 scripts/wordstats.py chapter --help` för fältbeskrivning.

## 3. Ordlistor

Ordlistorna är separerade per testamente:

- `data/translation/glossary-nt.tsv` – grekiska former.
- `data/translation/glossary-ot.tsv` – hebreiska former.

`chapter` väljer ordlista automatiskt från boken:

```sh
python3 scripts/glossary.py chapter "Lukas 2"
python3 scripts/glossary.py chapter "Gen 1"
```

Matchingen sker i ordningen: Strongs (båda testamentena), därefter NT-lemma
eller GT-hebreisk form, därefter svensk form som fallback när Strongs inte kan
kontrolleras. GT-fallbacken tillåter ett vanligt hebreiskt prefix
(ו, ב, ל, מ, ה, כ, ש) och kräver minst tre tecken i stammen. Hebreiska
jämförelseformer rensas från niqqud, te'amim och osynliga formattecken.
Fältet för hebreisk form kan innehålla flera former åtskilda av ` / `, till
exempel singular och plural. Svensk-form-matchningen normaliserar interna
bindestreck, så `Bet-Lehem` och `Betlehem` räknas som samma form, på samma sätt
som i `wordstats.py`.
Textvyns parentes anger matchningsväg: `(strongs)`, `(lemma)`,
`(hebreisk form)` eller `(svensk form)`. ✓/– avser om den valda svenska formen
finns i FSB-kapitlet. Chapter-vyn är en heuristik; kontrollera betydelsen
manuellt och använd `--all` för att se alla poster.

Följ valda termer. Sök i en eller båda ordlistorna med id, källform, svenska
eller beslut:

```sh
python3 scripts/glossary.py list --scope nt --search "förvaltare"
python3 scripts/glossary.py list --scope all --search "förbund"
```

`chapter --all` visar även poster som inte matchar kapitlet. `list --status`
filtrerar på `approved`, `proposed` eller `deprecated`:

```sh
python3 scripts/glossary.py chapter "Esra 1" --all --format text
python3 scripts/glossary.py list --scope ot --status approved --search "Kores"
```

Lägg bara till termer, namn, mått och mynt som behöver ett beslut, inte vanliga
innehållsord. Lägg till eller ändra med `glossary.py add` / `glossary.py edit`;
de uppdaterar rätt Markdown-fil automatiskt. Ange `--scope` när id:t finns i
båda testamentena:

```sh
python3 scripts/glossary.py add --scope ot --id elohim --category term \
  --hebrew "אֱלֹהִים" --swedish "Gud" --decision "..."
python3 scripts/glossary.py edit --scope nt charis --status approved
```

`glossary.py validate` kontrollerar båda filerna. `glossary.py export
--scope all` skriver `docs/GLOSSARY-NT.md` och `docs/GLOSSARY-OT.md`.

### Sammanfoga ordlistor efter worktree-merge

Alla arbetar i egna worktrees och mergar in i main med vanlig `git merge`. Om
mergen stoppar på `glossary-nt.tsv`, `glossary-ot.tsv` eller de genererade
Markdown-filerna finns ett standardkommando:

```sh
npm run resolve-glossary
```

Kommandot läser de tre konfliktversionerna från git-indexet och sammanfogar
ordlistorna post för post med `id` som nyckel. Det skriver och stagear både
TSV-filerna och de regenererade Markdown-filerna. Därefter fortsätter man med
`git merge --continue`.

Nya poster och ändringar som bara finns på ena sidan slås ihop automatiskt.
Om båda sidor har ändrat samma `id` olika, eller om ena sidan har tagit bort en
post som andra sidan har ändrat, skriver kommandot ingenting. Det listar då
posterna och fälten som skiljer sig så att de kan lösas manuellt.

## 4. Ändra

Skriv utkastet i `draft.json`:

```json
{
  "updates": {"1": "Ny text för vers 1."}
}
```

`--input` tar även TSV med `versnummer<TAB>text`. Rubrikrad är valfri, och
rader som börjar med `#` samt tomma rader ignoreras. Formatet detekteras
automatiskt mellan JSON och TSV, och `--input-format` kan ange det explicit:

```sh
python3 scripts/make_patch.py "Lukas 2" --input draft.tsv \
  --input-format tsv --output patch.json
```

Bygg en patch mot kapitlets nuvarande FSB-text:

```sh
python3 scripts/make_patch.py "Lukas 2" --input draft.json --output patch.json
```

Verktyget fyller i `base_fsb_sha256`. Använd `--keep-unchanged` om även verser
med oförändrad text ska ingå i patchen. `--force` skriver över en befintlig
outputfil. `--summary` ger kompakt utdata och `--quiet` tystar den.

Applicera med kontroll först:

```sh
python3 scripts/edit_chapter.py "Lukas 2" --patch patch.json --dry-run
python3 scripts/edit_chapter.py "Lukas 2" --patch patch.json
```

`edit_chapter.py` har också `--summary` och `--quiet`. Verktyget kontrollerar
hash, XML, att bara kapitlet ändras, notankare och validering. Det återställer
FSB.xml om något misslyckas.

Verifiera vilka verser som skiljer sig från en git-revision utan att skriva
något till FSB.xml:

```sh
python3 scripts/edit_chapter.py "Lukas 2" --verify --format text
python3 scripts/edit_chapter.py "Lukas 2" --verify --diff-from HEAD~1
python3 scripts/edit_chapter.py "Lukas 2" --verify --expect "7,8,11"
```

`--verify` jämför med `HEAD` som standard. `--diff-from REV` väljer en annan
revision. `--expect` tar en kommaseparerad lista med versnummer och ger exitkod
1 om mängden ändrade verser inte är exakt den angivna. `--summary` ger kompakt
text, `--quiet` tystar lyckad utdata och `--format json --pretty` ger
maskinläsbar utdata.

## 5. Kontrollera

Kapitelfiltrerad validering:

```sh
python3 scripts/validate.py --json --details --chapter "Lukas 2"
```

För en snabb sammanfattning utan alla fel- och varningslistor:

```sh
python3 scripts/validate.py --summary
python3 scripts/validate.py --summary --baseline
python3 scripts/validate.py --summary --chapter "Lukas 2"
```

`--summary` skriver bara `Summary: …` (och `Baseline: …` med `--baseline`).
Med `--json` returneras enbart `ok`, `tool` och `data.summary`, vilket gör det
enkelt att läsa `new_errors`/`new_warnings`/`fixed_warnings` utan att parsa
hela rapporten. `--pretty` fungerar med `--json`. `--strict` och `--chapter`
fungerar som vanligt och exitkoden är oförändrad.

Citatbalans rapporteras per kapitel med vers. Dubbla citattecken kontrolleras
över hela boken, så att ett tal kan sträcka sig över både vers- och
kapitelgränser. `--chapter` är en snabb vy under arbetet. Kör alltid hela
valideringen utan `--chapter`, gärna med `--baseline`, före `self_checked`, så
att globala fel inte kan döljas.

Valideringen varnar också när en vers börjar med litet `och` men föregående
vers slutar med punkt. En sådan vers fortsätter nästa mening, och föregående
vers ska då inte avslutas. Kontrollera hela bibeln och rätta perioderna
automatiskt:

```sh
python3 scripts/fix_continuations.py --format text
python3 scripts/fix_continuations.py --apply --format text
```

Första kommandot är en provkörning. `--apply` tar bort slutpunkten men behåller
`och` i nästa vers. Frågetecken och utropstecken lämnas för manuell bedömning;
verktyget listar dem separat. Verktyget validerar och rullar tillbaka om något
går fel. Använd `--details` för att lista varje ändrad vers.

Samma validering kontrollerar också alla andra verspar där föregående vers
slutar med punkt men nästa börjar med gemen, oavsett inledningsord. Det gäller
både GT och NT; GT kan ännu ha många träffar som inte är genomgångna. Träffarna
visas som varningar med versreferenser:

```sh
python3 scripts/validate.py --json --details
python3 scripts/validate.py --json --details --chapter "Luk 2"
```

Använd `--strict` om varningarna ska ge exitkod 1. Rättelsen är oftast att byta
slutpunkten mot komma, men varje träff behöver bedömas: nästa vers kan också
vara en ny mening som ska börja med versal.

Valideringen varnar också för gamla namn-genitiver (`Jesu`, `Kristi`, `Pauli`,
`Petri`, `Johannis`). Skriv om enligt guide §4, till exempel `Jesus Kristus`
eller en omskrivning med `av`/`från`.

Samma kontroll varnar för ålderdomliga eller stela ord enligt guide §3:
`skedde`, `utgjuts`, `bestänkelse`, `förökas`, `ostraffliga`, `ögontjänst`,
`själiska`, `lemmar`, `sannerligen`, `såsom`, `hylla`, `tillika`, `likväl`,
`ty`, `förvisso`, `varmed` och `icke`. `sades` och substantivet `eder` är
medvetet undantagna eftersom de är normal svenska i sina sammanhang.

Valideringen omfattar som standard bara FSB. 1917 ingår inte. Använd
`--include-1917` bara när referensen uttryckligen behövs.

Jämför mot HEAD för att bara se nya och åtgärdade fel och varningar:

```sh
python3 scripts/validate.py --json --baseline
python3 scripts/validate.py --json --baseline --chapter "Lukas 2"
```

Exitkoden i baseline-läget styrs av nya fel, och av nya varningar endast med
`--strict`. `--details` tar med fullständiga listor och citatdiagnostik.
Kontrollera också noter, ordlista och versmappning:

```sh
python3 scripts/notes.py validate
python3 scripts/glossary.py chapter "Lukas 2"
python3 scripts/parse_hebrew.py --validate-mapping
python3 scripts/parse_greek.py --validate-mapping
```

## 6. Markera

Samma referenssyntax som `chapter.py`. Statusen gäller hela bibeln; välj
testamente i översikten med `--scope`:

```sh
python3 scripts/track.py status --scope nt
python3 scripts/track.py status --scope ot
python3 scripts/track.py show "Lukas 2"
python3 scripts/track.py show "Gen 1"
python3 scripts/track.py set "Lukas 2" in_progress
python3 scripts/track.py set "Gen 1" in_progress
python3 scripts/track.py set "Lukas 2" in_progress --note "Språkliga val: ..."
python3 scripts/track.py set "Lukas 2" self_checked
```

`--note` sparar en kort anteckning tillsammans med statusen.

Utan `--scope` visar `status` hela bibeln. Självkontrollerade GT-kapitel
haschas mot UXLC i stället för Nestle 1904. Hashen använder den mappade
hebreiska texten för FSB-kapitlet, inte UXLC:s råa kapitelnummer. Det gör att
hasharna följer FSB:s versindelning även i böcker med kapitelförskjutning.

Statusar:

- `not_started`: inte påbörjat
- `in_progress`: pågår
- `self_checked`: agenten har kontrollerat sitt eget arbete
- `stale`: var klart, men FSB-text, grundtext eller noter har ändrats

Statusordningen är hård: `in_progress` → `self_checked`. Kapitlet är klart när
det är `self_checked` och valideringen går igenom.

## 7. Nästa

```sh
python3 scripts/track.py
```

Använd `python3 scripts/track.py status --books` för per-bok-tabellen.

## Noter

Noter hanteras i `data/translation/notes.tsv`, aldrig i verstexten. Format,
nottyper och när de ska användas finns i [`NOTES_POLICY.md`](NOTES_POLICY.md).

`source` krävs för `variant`, `measure`, `coin` och `wordplay`; valideringen
varnar om det saknas. För `culture`, `comment`, `omitted` och `other` får
`source` vara tom. Detaljer finns i
[`NOTES_POLICY.md`](NOTES_POLICY.md).

```sh
python3 scripts/notes.py list --book "Lukasevangeliet" --chapter 2
python3 scripts/notes.py list --type comment --status approved
python3 scripts/notes.py add "Luk 2:14" --type comment --text "..." \
  --source "Nestle 1904"
python3 scripts/notes.py edit n42-002-014-01 --status approved
```

`list` kan filtreras med `--type` och `--status`.

`add` och `edit` uppdaterar `notes.xml` automatiskt. `export` behövs bara om
TSV-filen har redigerats för hand. Nya noter är `proposed` tills de granskats.

## Kanoniska filer

- `data/translation/glossary-nt.tsv`
- `data/translation/glossary-ot.tsv`
- `data/translation/notes.tsv`
- `data/translation/baseline.json` (NT-baslinje för `wordstats.py`)
- `data/translation/baseline-ot.json` (GT-baslinje för `wordstats.py --scope ot`)
- `docs/GLOSSARY-NT.md` (genererad, redigera inte)
- `docs/GLOSSARY-OT.md` (genererad, redigera inte)
- `data/translation/notes.xml` (genererad)
- `data/build/FSB_with_notes.xml` (genererad)

## Regler

- Läs `data/bibles/FSB.xml` via `chapter.py` (`--xml` för rå XML). Öppna den
  inte direkt.
- Ändra inte `data/bibles/FSB.xml` för hand.
- Kör alltid validering före `self_checked`.
- Läs bara projekthistorik när den behövs: `archive/project-history/`.
- `archive/` är historik och ingår inte i standardsökningar. Använd
  `rg --no-ignore` vid behov.
- Stilguiden i [`TRANSLATION_GUIDE.md`](TRANSLATION_GUIDE.md) är riktlinjer som
  översättaren själv bedömer. Det finns ingen automatisk stilcheck.
  `wordstats.py` är ett analysstöd och föreslår inga byten.

## Kända begränsningar

- **GT-ordnivån är inte full morfologi.** UXLC-ordnivån har Strong-nummer men
  ingen incheckad full morfologi eller lemma. `--words` är ordnivå, inte en
  fullständig grammatisk analys; använd externa lexikon som stöd och låt
  översättningsbesluten vila på UXLC.
- **Ordlistematchningen är en heuristik.** Strongs kontrolleras först, men
  svensk-form-fallbacken kan visa en post även när källformen inte kan
  kontrolleras. Kontrollera betydelsen manuellt.
- **Wordstats är ett analysstöd.** Bindestrecksnormaliseringen påverkar
  räkningssiffror och kan skilja sig från äldre rapporter. Verktyget gör inga
  automatiska ordbyten.
- **Versifieringsjämförelsen kontrollerar nycklar, inte innehåll.** Den säger
  inget om hur innehållet fördelas mellan verserna; SFB15 styr placeringen. Se
  [`VERSIFIERING.md`](VERSIFIERING.md).
