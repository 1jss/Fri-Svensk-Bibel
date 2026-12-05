# Noter, kommentarer och textvarianter

Sparsamt. En not används bara när läsaren rimligen inte kan förstå texten utan
den, eller när en `comment` behövs för att visa en alternativ läsart.

## När

- `variant`: viktig textvariant
- `measure`: antikt mått
- `coin`: antikt mynt
- `wordplay`: ordlek som inte kan återges
- `culture`: kulturell eller historisk upplysning som behövs
- `omitted`: förklaring till tom vers eller utesluten text
- `comment`: textkommentar för översättningsosäkerhet, alternativa läsarter
  eller annan upplysning som läsaren bör se. Används sparsamt.
- `other`: undantag

Inga rutinförklaringar och inga egna tolkningar i noten. En `comment` får
redovisa alternativa läsarter utan att välja åt läsaren.

## Fil

Kanonisk fil: `data/translation/notes.tsv`.

```text
id	book	chapter	verse	type	anchor	text	source	reading	status
```

- `id`: stabilt, `n40-001-001-01`.
- `anchor`: valfritt exakt svenskt ord eller fras i versen. Tomt = hela versen.
- `reading`: grekisk variantläsning för `variant`.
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
