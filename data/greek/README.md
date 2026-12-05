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

## Generera om

```sh
python3 scripts/parse_greek.py --verify-source
```

## Versnummer och kända skillnader

- FSB har 7 955 nytestamentliga versnycklar; Nestle 1904 har 7 943.
- 13 tomma FSB-verser saknas i Nestle 1904: Matt 17:21; 18:11; 23:14;
  Mark 7:16; 9:44; 9:46; 11:26; 15:28; Apg 8:37; 15:34; 24:7; Rom 16:24;
  Luk 17:36.
- Mark 16:99 är ett specialblock i Nestle 1904 och saknas i FSB.
- Luk 17 följer Nestle 1904:s numrering: tom 17:36 och text i 17:37.
- Kol 3:25 och Kol 4:2–18 lades till 2026-12-05.

## Licens

Nestle 1904-texten är public domain. Morfologi, lemmatisering och Strong-nummer
är CC0 1.0 enligt källrepot. XML-markupen i källrepot är CC BY-SA 4.0 och
används inte här.

Attribution: Eberhard Nestle (grundtext), Diego Renato dos Santos
(transcription), Ulrik Sandborg-Petersen (morfologi/Strong), Jonathan Robie
(markup, används inte).
