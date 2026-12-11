# Nestle 1904 – grekisk grundtext

Nya testamentets normerande grundtext i FSB är **Nestle 1904** (Eberhard
Nestle, British and Foreign Bible Society, 1904). Texten är public domain och
förenlig med projektets CC0-licens. NA28/UBS5 används inte eftersom de är
upphovsrättsskyddade.

## Källa

- Repo: `biblicalhumanities/Nestle1904`
- Commit: `713f28a3b7d4d66132f5aa809fa223fe79762e5d`
- Fil: `morph/Nestle1904.csv`
- Nedladdad: 2026-12-05
- SHA-256 för `nestle1904-morph.tsv`:
  `3beee6abb6302f691110fe0fc949fc195593b999cf2d0e463c9b573c1bb67150`

## Filer

| Fil | Beskrivning |
|---|---|
| `nestle1904-morph.tsv` | Word-level, 137 779 ord. Ändra inte för hand. |
| `nestle1904-verses.tsv` | Genererad verse-level, 27 böcker och 7 943 verser. |
| `nestle_to_fsb.tsv` | Kanonisk versmappning mellan Nestle 1904 och FSB. |
| `osis_to_fsb.json` | OSIS-boknamn till FSB:s `bnumber` 40–66. |

## Format

Källfilen är tab-separerad UTF-8 med BOM och kolumnerna:

```text
BCV  text  func_morph  form_morph  strongs  lemma  normalized
```

Den genererade versfilen har:

```text
osis_book  fsb_bnumber  chapter  verse  text
```

Grekiskan är polytonisk. Text inom `[...]` och `[[...]]` markerar osäkra eller
senare tillägg och behålls i versfilen.

Versmappningen `nestle_to_fsb.tsv` har kolumnerna:

```text
book  fsb_chapter  fsb_verse  greek_chapter  greek_verse  relation  note
```

## Generera om

```sh
python3 scripts/parse_greek.py --verify-source
python3 scripts/parse_greek.py --write-mapping
python3 scripts/parse_greek.py --validate-mapping
```

`--write-mapping` bygger om `nestle_to_fsb.tsv` från FSB:s och Nestles
aktuella versnycklar. `--validate-mapping` kontrollerar att mappningen täcker
alla verser. `chapter.py`, `track.py` och `glossary.py` använder mappningen så
att grekisk text, morfologi och hashar följer FSB:s versindelning.

## Versnummer och kända skillnader

- FSB har 7 940 nytestamentliga versnycklar; Nestle 1904 har 7 943.
- Nestle 1904:s **Joh 5:4** saknas i FSB/SFB15. Varianten dokumenteras i en not
  till Joh 5:3.
- Nestle 1904:s **Joh 7:53** ingår i början av FSB:s Joh 8:1.
- **Mark 16:99** är ett specialblock i Nestle 1904 och saknas i FSB.
- FSB:s NT-numrering följer SFB15. Det finns inga tomma NT-verser.
- Luk 17:36 saknas i både Nestle 1904 och FSB; texten om kroppen och
  rovfåglarna står i Luk 17:37.
- Kol 3:25 och Kol 4:2–18 lades till 2026-12-05.

## Licens

Nestle 1904-texten är public domain. Morfologi, lemmatisering och Strong-nummer
är CC0 1.0 enligt källrepot. XML-markupen i källrepot är CC BY-SA 4.0 och
används inte här.

Attribution: Eberhard Nestle (grundtext), Diego Renato dos Santos
(transcription), Ulrik Sandborg-Petersen (morfologi/Strong), Jonathan Robie
(markup, används inte).
