# Noter, kommentarer och textvarianter

Noter ska hjälpa läsaren, inte styra tolkningen. En not är motiverad när den
tillför något som läsaren annars missar: en viktig textvariant, ett antikt mått
eller mynt, en ordlek, en kulturell gest, en svår grundtext eller en alternativ
läsart. Var återhållsam med rutinförklaringar och egna tolkningar, men tveka
inte att förklara sådant som faktiskt behövs. Hellre en kort, saklig not än en
läsare som stannar upp.

## När

- `variant`: viktig textvariant
- `measure`: antikt mått
- `coin`: antikt mynt
- `wordplay`: ordlek som inte kan återges
- `culture`: kulturell eller historisk upplysning som behövs
- `omitted`: förklaring till tom vers eller utesluten text
- `comment`: textkommentar för översättningsosäkerhet, alternativa läsarter,
  ordlekar eller annan upplysning som läsaren har nytta av.
- `other`: undantag

Undvik rutinförklaringar och egna tolkningar i noten. En `comment` får
redovisa alternativa läsarter utan att välja åt läsaren.

## Källa

`source` anger den externa grunden för noten, t.ex. en textutgåva eller ett
uppslagsverk. Kravet gäller påståenden som bygger på en viss utgåva eller
referens; en förklarande not kan stå på egna ben.

| Typ | Källa | Regel |
|---|---|---|
| `variant` | krävs | Varning om källan är tom; varianten måste styrkas. |
| `measure` | krävs | Varning om källan är tom; måttet behöver belägg. |
| `coin` | krävs | Varning om källan är tom; myntet behöver belägg. |
| `wordplay` | krävs | Varning om källan är tom; ordleken behöver belägg. |
| `comment` | rekommenderas | Tom källa tillåts, men ange källa när noten bygger på en utgåva. |
| `culture` | rekommenderas | Tom källa tillåts för allmän historisk/kulturell förklaring. |
| `omitted` | får vara tom | Noten förklarar ofta textens struktur, inte en extern källa. |
| `other` | får vara tom | Undantagsnot; källa anges bara när den är relevant. |

Exempel på `culture`:

- Motiverad: Luk 1:69, "ett frälsningens horn". Hornet är en främmande bild
  för styrka och makt och behöver förklaras för läsaren.
- Mindre motiverad: en not som bara säger att en herde tar hand om får. Bilden
  är begriplig i sammanhanget. En sådan not kan ändå vara rimlig i en utgåva
  för läsare som inte känner Bibelns bildvärld.

## Fil

Kanonisk fil: `data/translation/notes.tsv`.

```text
id	book	chapter	verse	type	anchor	text	source	reading	status
```

- `id`: stabilt, `n40-001-001-01`.
- `anchor`: valfritt exakt svenskt ord eller fras i versen. Tomt = hela versen.
- `reading`: grundtextens variantläsning för `variant` (grekisk i NT,
  hebreisk eller arameisk i GT).
- `status`: `proposed`, `approved` eller `deprecated`.

## XML-format

Noter ligger som ett `<NOTES>`-block i kapitlet, efter `<VERS>`-elementen.
Versens text förblir ren text. Kanonisk FSB.xml innehåller inga inbäddade
noter; `notes.tsv` är källan och `notes.xml` / `data/build/FSB_with_notes.xml`
visar XML-formatet.

```xml
<CHAPTER cnumber="1">
  <VERS vnumber="1">Text ...</VERS>
  <NOTES>
    <NOTE id="n40-001-001-01" verse="1" type="variant" anchor="..." status="approved">
      <TEXT>Notens text.</TEXT>
      <SOURCE>Nestle 1904</SOURCE>
      <READING>Grekisk variantläsning.</READING>
    </NOTE>
  </NOTES>
</CHAPTER>
```

Numrering i rendering sker per kapitel. ID:t är stabilt och används för
redigering.

## Varianter

- Nestle 1904:s `[...]` och `[[...]]` behålls i den grekiska filen.
- UXLC:s ketiv/qere och transkriptionsnoter behålls i de hebreiska filerna.
  Löptexten använder qere där en sådan finns.
- Viktiga varianter får en `variant`-not med `reading`.
- Mark 16:99 är ett specialblock och blir inte en vanlig FSB-vers. Hanteras
  som not vid Mark 16:20 om den behöver förklaras.
- Tomma verser fylls inte ut. En `omitted`-not kan förklara dem.

## Kommentarer

`comment` används när en översättning behöver en formulering som inte fullt ut
återger grundtextens ambiguitet eller när en alternativ läsart bör vara synlig
för läsaren. Noten ska vara kort och saklig. Ange källa när den är relevant.

```sh
python3 scripts/notes.py add "Luk 2:14" --type comment --text "..." \
  --source "Nestle 1904"
```

## Kommandon

Fullständig kommandogång för noter finns i [`ARBETSFLODE.md`](ARBETSFLODE.md).
