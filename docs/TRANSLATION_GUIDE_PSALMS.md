# Psalmspecifika översättningsinstruktioner

**Status:** arbetsversion 1.0, 2026-12-15.
**Gäller:** översättning av Psaltaren mot UXLC.
**Huvudguider:** [`TRANSLATION_GUIDE.md`](TRANSLATION_GUIDE.md) och
[`TRANSLATION_GUIDE_OT.md`](TRANSLATION_GUIDE_OT.md). Allt som står där gäller
även Psaltaren. Det här dokumentet samlar de beslut och riktlinjer som är
särskilt viktiga för psalmerna.

## 1. Stilnivå och poetiskt register

- Samma moderna, enkla svenska som NT gäller. Psalmen får ha rytm, parallellism
  och konkreta bilder, men inte arkaisk syntax eller ålderdomliga utrop.
- Undvik utrop och vokativformer som `o Herre`, `o Gud` och `ack`. Skriv
  `Herre` eller `du Herre`.
- Undvik ålderdomliga eller ogenomskinliga ord som `spö`, `kalk`,
  `sannerligen`, `ty`, `såsom`, `icke` och `förvisso`.
- Behåll konkreta, begripliga bilder som `herde`, `dödsskugga`, `käpp`,
  `stav`, `bord`, `olja`, `bägare`, `skugga`, `fjädrar`, `vingar`, `sköld`,
  `tält`, `boning` och `Herrens hus`. Byt inte ut dem mot abstraktioner.
- Förklara inte bilder i versen. Lägg eventuell förklaring i en kort not.
- Lägg inte till förklarande bisatser eller hjälpverb som `så att`, `kan` eller
  `få` om de inte finns i grundtexten. Behåll emfatiska partiklar och pronomen
  där svenskan kan bära dem, t.ex. `גַּם כִּי` → `även om` och `הֵמָּה` →
  naturligt återupptagande `de`.

## 2. Parallellism och radstruktur

- Varje vers är en sammanhängande text utan radbrytningar i XML.
- Bevara båda eller flera parallella led i samma vers. Skriv dem som naturliga
  svenska satser med punkt, komma, `och`, `men` eller `eller`.
- Dela inte upp en tanke i korta fragment bara för att hebreiskan har korta
  rader. Varje svensk mening ska vara fullständig och naturlig.
- Använd inte semikolon eller talstreck. Punkt, komma, kolon och `och` räcker.
- Bevara anafoer (`Han ... Han ...`), nyckelord, upprepningar och kontraster.
- Harmonisera inte parallellställen och jämna inte ut synonymer i
  parallellismen.

## 3. Talarroller och citat

- Psaltaren växlar snabbt mellan tredje person om den troende, första person
  som talar till Gud, andra person tilltal till den troende och Guds eget
  jag-tal. Bevara växlingarna.
- Lägg inte till talformler som `han säger` eller `du har sagt` om de inte
  finns i UXLC.
- Direkt tal markeras med dubbla citattecken. Ett sammanhängande tal har ett
  par citattecken över alla verser där det pågår, utan nya citattecken vid
  versgränserna. Inre citat markeras med enkla citattecken.
- Om en mening fortsätter i nästa vers börjar nästa vers med liten bokstav och
  föregående vers avslutas inte med punkt.

## 4. Gudsbeteckningar och titlar

- `יהוה` återges alltid `Herren`, aldrig `HERREN` eller `Jehova`.
- `אֱלֹהִים` återges `Gud` om Israels Gud, `gudar` om andra gudar.
- `עֶלְיוֹן` återges `den Högste` med versal som titel.
- `שַׁדַּי` återges `den Allsmäktige` med versal som titel.
- Behåll parallella gudsbeteckningar som parallella uttryck. Byt inte ut en
  titel mot ett pronomen eller mot allmänt `Gud` för variationens skull.
- Nya beslut registreras i `data/translation/glossary-ot.tsv`.

## 5. Psalmöverskrifter och Sela

- Följ den kanoniska mappningen mellan UXLC och FSB för psalmernas
  överskrifter och versnummer. Överskriften hör till vers 1 där FSB/SFB15
  räknar den dit och ska stå kvar i versen.
- `מִזְמוֹר לְדָוִד` återges `En psalm av David`. När `מִזְמוֹר` saknas kan
  `לְדָוִד` återges `Av David`.
- `לַמְנַצֵּחַ` normaliseras till `För sångledaren`.
- Musikaliteter, instrumentbeteckningar och melodiangivelser som `Seminit`,
  `Mutlabbén` och `Gittít` behandlas som namntermer och translittereras
  konsekvent. De ska inte gissningsvis översättas.
- `Sela` behålls som etablerad liturgisk markör där det förekommer. Lägg inte
  in tomma verser.

## 6. Terminologi och formler

Följ `glossary-ot.tsv`. Viktiga beslut från pilotkapitlen Ps 23 och 91:

- `מִזְמוֹר` → `psalm`; `רֹעֶה` → `herde`; `נֶפֶשׁ` → `själ / liv` efter
  kontext; `שֵׁבֶט` → `käpp` i herdesammanhang; `מִשְׁעֶנֶת` → `stav`.
- `צֶדֶק` → `rättfärdighet / rätt`; konkreta väguttryck som
  `מַעְגְּלֵי־צֶדֶק` får idiomatisk svensk form, t.ex. `rätta vägar`.
- `שֵׁם` → `namn`; `לְמַעַן שְׁמוֹ` → `för sitt namns skull`.
- `טוֹב` → `gott / godhet`; `חֶסֶד` → `nåd` för Guds trofasta godhet enligt
  ordlistan; `בֵּית יְהוָה` → `Herrens hus`;
  `לְאֹרֶךְ יָמִים` → `för alltid / lång tid` efter kontext.
- `מַחְסֶה` → `tillflykt`; `מָעוֹן` → `boning`; `מְצוּדָה` → `borg / fäste`;
  `צֵל` → `skugga`; `סֵתֶר` → `skydd / fördolt rum`; `אֶבְרָה` → `fjäder`;
  `כָּנָף` → `vinge`; `צִנָּה` → `sköld`; `סֹחֵרָה` → `värn`;
  `אֱמֶת` → `pålitlighet / trohet`; `תַּנִּין` → `drake` i Ps 91:13 och
  `havsvidunder` i Job 7:12; `יְשׁוּעָה` → `räddning` i Psaltaren.
- `רָשָׁע` / `רְשָׁעִים` återges `ogudaktig` / `ogudaktiga` i Psaltaren om
  inte sammanhanget kräver annat.
- `אַךְ` i bekräftande ställning återges `ja` eller `visst`, inte restriktivt
  `bara`.
- `לְאֹרֶךְ יָמִים` och liknande formler återges idiomatiskt, inte ordagrant.
- Skilj homonymer och kontrollera inför nya ordlisteposter att id inte redan
  används av en annan post (t.ex. `maon` är namnet Maon, `ohel` är namnet
  Ohel och `chasah` gäller חוּס H2347). Använd nya id vid behov.

## 7. Noter

- Använd noter sparsamt enligt [`NOTES_POLICY.md`](NOTES_POLICY.md).
- Motiverade noter är svåra eller osäkra bilder och ord, viktiga textvarianter,
  syntaktisk ambiguitet och alternativa läsarter.
- Undvik rutinförklaringar av gudsbeteckningar, `Sela`, änglar och vanliga
  metaforer.
- Nya noter godkänns först efter granskning om inte annat är uttryckligt sagt.

## 8. Verktyg och kontroller

Kör före arbetet:

```sh
python3 scripts/chapter.py "Ps 1" --words --format text
python3 scripts/wordstats.py chapter "Ps 1" --scope ot --format text
python3 scripts/glossary.py chapter "Ps 1" --format text
```

Kontrollera särskilt:

- att hebreiskans ketiv/qere och versmappning följs,
- att ordlisteträffar kontrolleras manuellt; heuristiken kan ge falska träffar
  på homonymer,
- att texten följer språkguidernas stilregler,
- att `python3 scripts/validate.py --summary --baseline`,
  `python3 scripts/notes.py validate`, `python3 scripts/glossary.py validate`
  och `python3 scripts/parse_hebrew.py --validate-mapping` går igenom,
- att `track.py set "Ps N" in_progress` följs av `self_checked` först efter
  validering.
