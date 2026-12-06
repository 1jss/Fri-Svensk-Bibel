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

### Läsa GT med hebreisk grundtext

Gamla testamentet läses mot UXLC (Leningradcodex):

```sh
python3 scripts/chapter.py "Ps 1" --hebrew
```

`--hebrew` visar `HB`-rader. Källa, format och versnumrering finns i
[`../data/hebrew/README.md`](../data/hebrew/README.md). Hebreisk och svensk
numrering skiljer sig i några böcker; jämför med
`python3 scripts/parse_hebrew.py --details`.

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
följa moderniseringen mot baslinjen. Baslinjen är `FSB.xml` omedelbart före den
grekiska revisionen. Revisionen anges i `data/translation/baseline.json` och
läses från git, så ingen separat textkopia behöver underhållas. Verktyget
ändrar aldrig bibeltexten.

Kör kapitelvyn innan du skriver utkastet. Den visar ovanliga ord, deras
percentil och skillnaden mot baslinjens kapitel:

```sh
python3 scripts/wordstats.py chapter "Matt 5" --format text
```

Kör samma vy med `--changes-only` efter ändringarna. Då syns vilka ord som
faktiskt försvann och tillkom i kapitlet:

```sh
python3 scripts/wordstats.py chapter "Matt 5" --changes-only --format text
```

Hela bibeln eller bara Nya testamentet:

```sh
python3 scripts/wordstats.py report --format text
python3 scripts/wordstats.py report --scope nt --format text
python3 scripts/wordstats.py compare --scope nt --limit 30 --format text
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
mot en annan revision eller en sparad XML-fil.

## 3. Ordlista

Läs de ordlisteposter som förekommer i kapitlet:

```sh
python3 scripts/glossary.py chapter "Lukas 2"
```

Visa grekiska ord som saknar ordlistepost:

```sh
python3 scripts/glossary.py chapter "Lukas 2" --missing
```

`--missing` visar som standard innehållsord. Saknade lemman delas upp i termer
och egennamn. Standardvyn visar termerna och anger hur många namn som döljs.
Visa namn med `--names` eller bara termer med `--terms`:

```sh
python3 scripts/glossary.py chapter "Lukas 3" --missing --names
python3 scripts/glossary.py chapter "Lukas 3" --missing --terms
```

`--all-words` tar med alla ord och `--min-count` filtrerar på förekomst. Listan
är en rå lemma-lista, inte en översättningsnyckel. Lägg bara till termer, namn,
mått och mynt som behöver ett beslut.

Följ valda termer. Lägg till eller ändra en term med `glossary.py add` /
`glossary.py edit` när något behöver beslutas.

## 4. Ändra

Skriv utkastet i `draft.json`:

```json
{
  "updates": {"1": "Ny text för vers 1."}
}
```

`--input` tar även TSV med `versnummer<TAB>text`. Rubrikrad är valfri, och
rader som börjar med `#` samt tomma rader ignoreras. Formatet detekteras
automatiskt mellan JSON och TSV, och `--input-format` kan ange det explicit.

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

## 5. Kontrollera

Kapitelfiltrerad validering:

```sh
python3 scripts/validate.py --json --details --chapter "Lukas 2"
```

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

Valideringen omfattar som standard bara FSB. 1917 ingår inte. Använd
`--include-1917` bara när referensen uttryckligen behövs.

Jämför mot HEAD för att bara se nya och åtgärdade fel och varningar:

```sh
python3 scripts/validate.py --json --baseline
python3 scripts/validate.py --json --baseline --chapter "Lukas 2"
```

Exitkoden i baseline-läget styrs av nya fel, och av nya varningar endast med
`--strict`. `--details` tar med fullständiga listor och citatdiagnostik.
Kontrollera också noter och ordlista:

```sh
python3 scripts/notes.py validate
python3 scripts/glossary.py chapter "Lukas 2" --missing
```

## 6. Markera

Samma referenssyntax som `chapter.py`:

```sh
python3 scripts/track.py show "Lukas 2"
python3 scripts/track.py set "Lukas 2" in_progress
python3 scripts/track.py set "Lukas 2" self_checked
```

Statusar:

- `not_started`: inte påbörjat
- `in_progress`: pågår
- `self_checked`: agenten har kontrollerat sitt eget arbete
- `stale`: var klart, men FSB-text, grekisk text eller noter har ändrats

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
python3 scripts/notes.py add "Luk 2:14" --type comment --text "..." \
  --source "Nestle 1904"
python3 scripts/notes.py edit n42-002-014-01 --status approved
```

## Kanoniska filer

- `data/translation/glossary.tsv`
- `data/translation/notes.tsv`
- `data/translation/baseline.json` (baslinjerevision för `wordstats.py`)
- `docs/GLOSSARY.md` (genererad, redigera inte)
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
