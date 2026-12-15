# Fri Svensk Bibel (FSB)

FSB är en svensk helbibel licensierad under **CC0 1.0 Universal**. Texten får
användas, ändras och spridas utan attributionskrav.

## Data

- `data/bibles/FSB.xml` – kanonisk FSB-text, 66 böcker och 31 153 verser.
- `data/greek/` – Nestle 1904, ordnivå och versnivå.
- `data/hebrew/` – UXLC (Leningradcodex), ordnivå och versnivå, samt
  Strong-nummer från STEPBible TAHOT.
- `data/translation/` – status, ordlistor för NT och GT samt noter.
- `archive/` – historik och äldre verktyg. Inte aktivt arbetsmaterial.

## Snabbstart

Läs ett kapitel och kontrollera projektet:

```sh
python3 scripts/chapter.py "Matt 1"
python3 scripts/chapter.py "Gen 1" --words
python3 scripts/chapter.py "Esra 1" --fsb-only --format text
python3 scripts/search.py "Kores" --scope ot --format text
python3 scripts/wordstats.py chapter "Matt 1" --format text
python3 scripts/wordstats.py chapter "Gen 1" --format text
python3 scripts/validate.py --summary --baseline
```

Arbeta kapitel för kapitel. Fullständig genomgång av läsning, patch,
validering, status, ordlista och noter finns i
[`docs/ARBETSFLODE.md`](docs/ARBETSFLODE.md).

## Läsa på telefon

Bygg en read-only HTML-utgåva och servera den bara på det lokala nätet:

```sh
npm run serve
# eller: python3 scripts/serve.py
```

Skriptet skriver ut adresser som `http://air.local:8000/` och
`http://192.168.x.x:8000/`. Öppna någon av dem i telefonens webbläsare.
Startsidan går direkt till Matteusevangeliet 1. Byt bok och kapitel med
knappen uppe till vänster; inställningsknappen byter textstorlek och tema.
Sidan byggs om automatiskt när `data/bibles/FSB.xml` ändras.

Utseendet är hämtat från läsaren på `stighem.se/bibeln`. Servern har ingen
inloggning, visar bara genererad HTML och ska bara köras på ett betrott nät.
Öppna inte porten mot internet. Genererade filer ligger i `data/build/html/`
och checkas inte in. Använd `npm run build-html` om du bara vill bygga
filerna.

## Dokumentation

- [`docs/ARBETSFLODE.md`](docs/ARBETSFLODE.md) – arbetsflödet och alla
  kommandon.
- [`docs/TRANSLATION_GUIDE.md`](docs/TRANSLATION_GUIDE.md) – språkbruk och
  översättning.
- [`docs/NOTES_POLICY.md`](docs/NOTES_POLICY.md) – noter, kommentarer och
  textvarianter.
- [`docs/GLOSSARY-NT.md`](docs/GLOSSARY-NT.md) – genererad ordlista för NT.
- [`docs/GLOSSARY-OT.md`](docs/GLOSSARY-OT.md) – genererad ordlista för GT.
- [`docs/TRANSLATION_GUIDE_OT.md`](docs/TRANSLATION_GUIDE_OT.md) – principer
  för GT-översättningen.
- [`docs/TRANSLATION_GUIDE_PSALMS.md`](docs/TRANSLATION_GUIDE_PSALMS.md) –
  psalmspecifika riktlinjer och beslut.
- [`docs/VERSIFIERING.md`](docs/VERSIFIERING.md) – versifiering jämförd med
  Svenska Folkbibeln (SFB15/SFB98) och åtgärder för att följa SFB15.
- [`data/translation/README.md`](data/translation/README.md) – datafilerna.
- [`strongs/README.md`](strongs/README.md) – fristående Strongs-referensindex:
  källord → svenska ordspann, med egna datafiler och verktyg.
- [`data/greek/README.md`](data/greek/README.md) – källa och format för
  Nestle 1904.
- [`data/hebrew/README.md`](data/hebrew/README.md) – källa och format för
  UXLC.
- `archive/project-history/` – projekthistorik. Läs bara vid behov.

## Licens

FSB-texten och projektets egna filer är CC0 1.0 Universal; se
[`LICENSE`](LICENSE). Vissa importerade datafiler har egna licenser:
Nestle 1904-morfologin är CC0, UXLC-texten är public domain och Strong-numren
från STEPBible TAHOT är CC BY 4.0. Se respektive README/LICENSE under `data/`.
