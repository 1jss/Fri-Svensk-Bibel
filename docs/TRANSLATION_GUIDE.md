# Språkguide för Fri Svensk Bibel (FSB)

**Status:** principdokument, version 0.8, 2026-12-11.
**Gäller:** revision av Nya testamentet mot Nestle 1904.
**Gäller GT:** principerna i denna guide gäller även GT där de är
tillämpliga; grundtext, versnumrering och GT-specifika frågor finns i
[`TRANSLATION_GUIDE_OT.md`](TRANSLATION_GUIDE_OT.md).
**Målgrupp:** en kompetent översättare, människa eller LLM-agent. Guiden är
inte en nybörjarmanual i svenska.

## 1. Källhierarki

1. **Nestle 1904** är normerande. Den grekiska texten avgör betydelse,
   struktur, bildspråk och ambiguitet. Texten finns i
   `data/greek/nestle1904-verses.tsv` (word-level i
   `data/greek/nestle1904-morph.tsv`).
2. **FSB** är en rådgivande svensk referens. FSB är en startpunkt och ett stöd
   för naturlig svensk formulering, men aldrig normerande.
3. **1917** ingår inte i källhierarkin. Den är historisk bakgrund och används
   inte som norm eller jämförelsepunkt i denna fas.

Nestle 1904 är public domain och förenlig med projektets CC0-mål.

När FSB och grekiskan går isär vinner grekiskan. När grekiskan är tvetydig får
FSB vara ett av flera stöd, men får inte avgöra betydelsen.

Andra svenska bibelöversättningar ska inte användas som formuleringskälla eller
imiteras. Det skyddar både källtroheten och CC0-licensen. **Svenska
Folkbibeln** får bara användas för att jämföra versnumrering, inte som
formuleringskälla. GT:s versifiering följer SFB15 där FSB avviker; se
[`TRANSLATION_GUIDE_OT.md`](TRANSLATION_GUIDE_OT.md).

## 2. Översättningsprincip

**Källtroget men naturligt.**

- Betydelsen ska vara exakt, inte ungefärlig.
- Svenskan ska vara naturlig och följa svensk syntax, inte grekisk eller
  hebreisk ordföljd.
- Översättaren får omstrukturera meningar fritt när grundtexten kräver det.
- Behåll källans bildspråk, upprepningar, kontraster och retoriska struktur.
- Bevara helst ambiguitet som finns i grundtexten. När svenskan kräver en
  formulering ska alternativa läsarter anges i en kommentar eller fotnot enligt
  [`NOTES_POLICY.md`](NOTES_POLICY.md).
- Lägg inte till förklaringar eller tolkningar i versen.
- Harmonisera inte parallellställen.
- Fyll inte ut eller tar bort innehåll för att texten ska bli enklare.

Enkelhet handlar om klar syntax och vanliga ord, inte om att ta bort nyanser
eller teologiska begrepp.

## 3. Språklig nivå

**Modern bas med variation. Enkel och lättläst.**

- Grunden är nutida svenska: modern ortografi, ordföljd och idiom. Arkaismer,
  kanslispråk och grekiska eller semitiska konstruktioner som inte fungerar på
  svenska skrivs om.
- Modernisera formen, inte betydelsen. Behåll teologiska kärntermer, egennamn,
  konkreta bilder och ambiguitet.
- Använd korta meningar och vanliga ord. En huvudhandling per mening. Dela
  grekiska eller hebreiska participkedjor och genitivus absolutus.
- Variera meningslängd och inledning. Undvik att tre meningar i rad börjar med
  `Då`, `Och` eller `Men`. Variationen ska följa genre och sammanhang.
- Anpassa rytmen efter genre: berättelse är kort och rörlig, lära är klar och
  direkt, poesi får behålla rytm och bildspråk, brev behåller logiska bindeord.
- **Släktkedjor och listor.** Använd `X fick Y` och `X fick Y med Z` i
  släktkedjor. Dela inte en kedja som fortsätter över en versgräns i
  meningsfragment. Harmonisera inte släktregister med parallellställen.
- Undvik krångliga bisatskedjor och tunga nominaliseringar.
- Läs texten högt. Om en vanlig läsare stakar sig är den inte klar.
- Undvik slang, modeord, arkaismer och akademisk jargong.
- **Att-sats i stället för formell infinitivkonstruktion.** Skriv `han såg att
  folket kom` hellre än `han såg folket komma` när infinitivkonstruktionen
  känns stel eller ålderdomlig.
- **Relativsats i stället för participattribut.** Skriv hellre `vreden som
  kommer` än `den kommande vreden` när participformen känns stel eller
  ålderdomlig. Undvik tunga participattribut som härmar engelskans
  presensparticip. Undvik också predikativa presensparticip i samma stil:
  skriv `ett barn som är lindat och ligger i en krubba`, inte `ett barn,
  lindat och liggande i en krubba`. Regeln gäller verbala participformer,
  inte lexikaliserade ord som `levande`, `troende`, `fortfarande`,
  `medlidande` eller `Ande`.
- Direkt tal får vara naturligt och levande, men inte slangartat.
- Poesi får behålla rytm och bildspråk, men ska fortfarande vara begriplig.
- Lättläst betyder inte barnsligt eller platt. Behåll värdighet och tyngd där
  källan har det.

**Vanliga moderniseringar.** `sade` → `sa`, `skedde` → `hände`,
`svarade och sa` → `svarade`,
`bättring` → `omvändelse`, `hylla` → `tillbe`, `skor` → `sandaler`,
`sannerligen` → `Jag säger dig/er sanningen` i amen-formeln; dubbelt amen
återges `Jag säger verkligen sanningen till dig/er`, `ty` → `för`,
`såsom` → `som`, `icke` → `inte`, pronomenet `eder` → `er`. `Messias` →
`Kristus` utom när grekiskan har Μεσσίας och texten förklarar termen.
`Guds son` → `Guds Son` som titel och `den Helige Ande` → `den helige Ande`.
Fasta uttryck finns i avsnitt 4.1.

### 3.1 Arkaismer och biblisk stelhet

Leta inte bara efter enskilda gamla ord. Leta också efter konstruktioner som är
begripliga men inte naturliga i nutida svenska. Läs meningen högt och pröva om
en vanlig svensk skulle säga den i en tidning.

| Typ | Leta efter | Exempel | Modernare |
|---|---|---|---|
| Formella småord | `varmed`, `varom`, `fördenskull`, `likväl`, `sålunda`, `tillika` | `varmed ska det saltas?` | `vad ska man salta det med?` |
| Stela nominal- och formelfraser | `få ... i sin ägo`, `giva till känna`, `vara i tillfälle` | `få jorden i sin ägo` | `ärva jorden` |
| Bibliska verbformer | `hungrar och törstar` | `hungrar och törstar efter rättfärdighet` | `är hungriga och törstiga efter rättfärdighet` |
| Bibliska imperativformer | `Gläd er` | `Gläd er och jubla` | `Var glada och jubla` |
| Ogenomskinliga traditionalismer | `tinnar` | `templets tinnar` | `en avsats högt uppe på templet` |
| Stelt ordval | `befäl om` | `ge sina änglar befäl om dig` | `ge sina änglar befallning om dig` |

Byt formen, inte betydelsen. Om uttrycket bär en teologisk term, en konkret bild
eller ett antikt mått ska det stå kvar och förklaras i stället.

### 3.2 Sådant som inte ska moderniseras bort

| Behåll | Skäl |
|---|---|
| `eder` i `infria dina eder` | Det är substantivet `ed` i plural, inte pronomenet `eder`. |
| `sades` | Kan vara en normal passiv av `säga`; byt bara när formen känns stel i sammanhanget. |
| `fullkomlig`, `rättfärdighet`, `nåd`, `helig` | Teologiska kärntermer. |
| `Gehenna`, `skäppa`, `kvadrans`, `romersk mil` | Antika namn, mått och mynt som ska behållas och förklaras. |

Stilråden i denna guide är riktlinjer. Översättaren bedömer själv hur de
tillämpas i varje vers. Det finns ingen automatisk stilcheck för dessa råd.
Däremot kontrollerar valideringen mekaniska saker som XML, citatbalans och att
en vers som börjar med litet `och` inte föregås av en punkt. Den varnar också
när någon vers börjar med annan gemen efter en punkt.

## 4. Ordval, namn och interpunktion

- **Inga gamla namn-genitiver.** Skriv `Jesus Kristus`, `Paulus` och liknande
  i stället för `Jesu Kristi`, `Pauli` osv. Skriv hellre om med `av` eller
  `från` när en genitiv behövs.
- **Undvik sammansatta ord** där samma sak kan skrivas naturligt i två ord.
  Behåll etablerade sammansättningar.
- **Undvik talstreck och semikolon.** Använd punkt, kolon eller komma i
  stället.
- **Undvik ordet `samt`.** Använd `och`.
- **Meningar över versgränser.** Om en vers fortsätter föregående mening med
  litet `och` ska föregående vers inte avslutas med punkt. Behåll `och` i nästa
  vers och ta bort punkten. Exempel: Matteus 2:1 slutar utan punkt eftersom
  2:2 börjar med `och sa`, och 2:19 avslutas utan punkt eftersom 2:20 börjar
  med `och sa`.
- **Tal.** Skriv ut tal med bokstäver när det är naturligt, även antal dagar
  och år: `fjorton generationer`, `två år`, `fyrtio dagar`. Siffror kan
  användas för stora summar och i noter. Var konsekvent inom en enhet.

### Fasta uttryck

Följ dessa formler konsekvent och harmonisera inte parallellställen. Variation
får inte bryta en formel.

| Funktion | Svenskt uttryck | Exempel |
|---|---|---|
| Släktkedja | `X fick Y`; `X fick Y med Z` | Matt 1:2–6 |
| Deportation | `deportationen till Babylon` | Matt 1:11–12, 1:17 |
| Ängel och Ande | `Herrens ängel`; `den helige Ande`; `Guds Ande` | Matt 1:20; 3:11, 3:16 |
| Riket | `himmelriket`; `Guds rike` | Matt 3:2; 12:28 |
| Omvändelse och tillbedjan | `Omvänd er`; `tillbe` | Matt 3:2; 2:2, 2:8, 2:11 |
| Uppfyllelse | `för att det som Herren hade sagt genom profeten skulle uppfyllas`; `Då uppfylldes det som var sagt genom …` | Matt 1:22; 2:17 |
| Citat och tal | `Det står:`; `Jag säger er sanningen:` | Matt 4:4; 5:18 |
| Svar och titlar | `svarade`; `Davids son`; `Människosonen` | Matt 3:15; 1:1; 8:20 |

### Citattecken och tal över vers- och kapitelgränser

- Citattecken sätts bara i början och slutet av ett sammanhängande tal, även
  när talet sträcker sig över flera verser eller kapitel. Inga citattecken vid
  vers- eller kapitelgränser inuti talet.
- Om en mening fortsätter i nästa vers börjar nästa vers med liten bokstav,
  även om den börjar ett nytt versnummer. Om föregående vers avslutar meningen
  börjar nästa vers med stor bokstav.
- Inre citat markeras med enkla citattecken. Det yttre citatet är dubbla
  citattecken och omsluter hela det sammanhängande talet eller skriftcitatet.
  Det inre citatet öppnas och stängs runt den inre repliken, även när repliken
  sträcker sig över en vers- eller kapitelgräns. Det yttre citatet stängs först
  efter det inre.
- Verser kan därför börja med liten bokstav. Det är avsiktligt och ska inte
  rättas.

Exempel på inre citat: "En röst ropar i öknen: 'Bana väg för Herren.'" Hela
skriftcitatet står inom dubbla citattecken, medan rösten talar inom enkla. Om
den inre repliken fortsätter i nästa vers, stängs den enkla citatteckningen
först där repliken slutar, och därefter stängs det dubbla citatet.

Exempel: ängelns tal i Lukas 1:13–17 är ett sammanhängande citat. Sakarias svar
i 1:18 är ett eget citat, och ängelns tal fortsätter i 1:19–20. Marias lovsång
i Lukas 1:46–55 är på samma sätt ett sammanhängande tal. Citattecken sätts
inte vid vers- eller kapitelgränserna inuti ett tal.

## 5. FSB:s roll

FSB är en startpunkt och rådgivare, inte facit.

- Behåll FSB:s formulering när den stämmer med grundtexten och är tydlig.
- Skriv om när grundtexten kräver det, när FSB är otydlig eller när FSB bär
  spår av en äldre tolkning som inte stöds av grundtexten.
- Bevara inte FSB-fel av tradition.
- Använd FSB för att hitta naturlig svensk formulering, inte för att styra
  betydelsen.
- Större avvikelser från FSB bör kunna motiveras mot grundtexten.

## 6. Teologiska termer

Behåll vedertagna kärntermer:

- `nåd`
- `rättfärdighet`
- `förbund`
- `omvändelse`
- `försoning`
- `synd`
- `frälsning` / `frälst`
- `helig`
- `profet`
- `apostel`
- `lärjunge`
- `församling`
- `evangelium`

Termerna ska förklaras i ordlistan eller, vid behov, i en sparsam fotnot. De
ska inte bytas ut mot vaga vardagsord om det förändrar betydelsen.

Undantag: en term som är en ren arkaism utan teologisk laddning får
moderniseras. Men om bytet tar bort en teologisk distinktion ska termen stanna.

## 7. Namn och gudsbeteckningar

Använd etablerade svenska former:

- `Mose`
- `Jesus`
- `Josef`
- `Maria` i Nya testamentet; `Mirjam` i Gamla testamentet
- `Noa`
- `Isak`
- `Jakob`
- `Sion`
- `Kristus`
- `Paulus`, `Petrus`, `Johannes`

Använd etablerade svenska former när de finns. Normalisera inkonsekventa
FSB-former när de inte är en del av en fast formel. Saknas en självklar form
får namnet en konsekvent translitterering, och valet dokumenteras i ordlistan.
Översätt inte namn utifrån en gissad betydelse. Exempel där en sådan bedömning
kan behövas är `Ituréen`, `Trakonitis` och `Kainam`. Ordlistan är projektets
beslutslogg för sådana val. Gamla namn-genitiver undviks; se avsnitt 4.

Nytestamentliga namn följer grekiskans form i Nestle 1904 och etablerat
svenskt bruk, inte hebreiska eller engelska former. Exempel: `Peres`, `Sera`,
`Jekonja`, `Sorobabel`; `Judeen`, `Betlehem`, `Nasaret`. Behåll grundtextens
beteckning vid omskrivningar, t.ex. `Urias hustru` (Matt 1:6). Fullständig
lista finns i ordlistan.

Gudsbeteckningar:

- `Gud` om Israels Gud; `gudar` om andra gudar
- `Herren` (inte `HERREN`, inte `Jehova`)
- `Fadern`, `Sonen`, `Anden` och `Ordet` som titlar
- `den helige Ande` som enhetlig form

Var konsekvent med versaler. `Guds Son` och `min älskade Son` är
kristologiska titlar och skrivs med versal; `Davids son` skrivs med gemen.
`den helige Ande` har gemen `helige` och versal `Ande`. `himmelriket` är ett
ord med gemen; `Guds rike` har versal `Guds`. I GT-citat kan `son` vara gemen
när det inte är en kristologisk titel, t.ex. Matt 2:15. Gemener används annars
för vanliga substantiv.

## 8. Inkluderande språk

Utgå från grundtexten och kontexten.

- Lägg inte till könade eller könsneutrala formuleringar som inte finns i
  grundtexten.
- `bröder`, `syskon` eller `människor` väljs efter vad som faktiskt avses.
- När grundtexten använder ett maskulint kollektivt tilltal får `bröder`
  behållas om det är källtroget.
- När sammanhanget uppenbart omfattar både kvinnor och män och `bröder` blir
  missvisande kan `syskon` användas.
- Dokumentera sådana val i ordlistan.

## 9. Mått, mynt, tider och textvarianter

- Behåll antika mått och mynt i texten.
- Förklara mått och mynt i ordlistan eller i en sparsam fotnot.
- Räkna inte om `aln` till meter eller `talent` till kilo i versen.
- Modernisera tidsuttryck när det är naturligt, t.ex. `morgondagen` →
  `imorgon`.
- Behåll antika tidsangivelser i texten, t.ex. `tredje timmen`. Förklara i en
  not vilken västerländsk klocktid uttrycket motsvarar, t.ex. att tredje
  timmen motsvarar ungefär klockan nio. Räkna inte om tiden i versen, på samma
  sätt som mått och mynt behålls.
- Följ SFB15:s versnummer. Verser som saknas i grundtexten och i SFB15
  utelämnas i stället för att läggas till som tomma verser.
- Fyll inte ut verser från andra handskrifter eller översättningar utan att
  varianten dokumenteras i en not.
- Viktiga textvarianter kan markeras i fotnot. Format och policy finns i
  [`NOTES_POLICY.md`](NOTES_POLICY.md).

## 10. Fotnoter

Fotnoter ska vara korta och sakliga och användas när de tillför något som
läsaren annars missar:

- viktiga textvarianter,
- antika mått, mynt och tidsangivelser,
- ordlekar eller ord som inte kan återges,
- kulturella eller historiska upplysningar som behövs för förståelsen,
- översättningsosäkerhet eller alternativa läsarter som läsaren bör se
  (`comment`).

En not får gärna förklara en svår bild eller ett antikt bruk när texten annars
blir onödigt svår. Undvik rutinförklaringar och egna tolkningar som hör hemma i
texten.

Format och rutin finns i [`NOTES_POLICY.md`](NOTES_POLICY.md).

## 11. Omfattning och ordning

- **Nya testamentet** revideras mot Nestle 1904.
- **Gamla testamentet** revideras mot UXLC i `data/hebrew/`
  (Leningradcodex). GT använder samma svenska stilnivå som NT.
  GT-specifika principer finns i
  [`TRANSLATION_GUIDE_OT.md`](TRANSLATION_GUIDE_OT.md).
- Guiden gäller båda testamentena där den är tillämplig. GT:s grundtext,
  versnumrering och läsarter hanteras i den separata GT-guiden.

## 12. Arbetsflöde

1. Läs grundtextversen i sitt sammanhang, gärna med
   `python3 scripts/chapter.py "<BOK> <KAP>" --words` (eller `--morph`), som
   visar lemma, Strong-nummer, källvers (`source`) och `position` för NT.
2. Jämför med FSB som svensk referens.
3. Kör `python3 scripts/wordstats.py chapter "<BOK> <KAP>" --format text` och
   notera ovanliga ord samt skillnaden mot baslinjen. Använd `--scope ot` för
   GT. Listan är ett underlag; byt bara ord när grundtexten och språkguiden
   stöder det.
4. Skriv en naturlig svensk version utifrån grundtexten.
5. Kontrollera betydelse, namn, platser, siffror, negation och subjekt/objekt.
6. Läs högt, gör arkaismkontroll enligt §3.1 och förenkla där det behövs.
7. Kör samma `wordstats.py chapter` med `--changes-only` (och `--scope ot` för
   GT) och kontrollera att inga oavsiktliga arkaismer eller nya udda ord har
   tillkommit.
8. Kontrollera terminologi och namn mot ordlistan.
9. Ändra endast textinnehållet i `<VERS>`.
10. Validera enligt [`ARBETSFLODE.md`](ARBETSFLODE.md).
11. Dokumentera större principbeslut.
12. Markera kapitlet som `self_checked` när kontrollen är klar.

## 13. Kvalitetskrav

En vers är klar först när:

- betydelsen stämmer med Nestle 1904 (NT) eller UXLC (GT),
- inga namn, platser eller siffror har ändrats,
- ingen negation har ändrats,
- subjekt och objekt står kvar,
- inga nya tolkningar eller förklaringar har lagts till,
- texten är enkel och begriplig när den läses högt,
- inga slanguttryck eller arkaismer har smugit in,
- inga ålderdomliga småord som `varmed`, `varom`, `fördenskull`, `likväl` eller `sålunda` finns kvar,
- inga stela nominal- eller formelfraser som `få ... i sin ägo` finns kvar,
- den moderna basen och de fasta uttrycken i avsnitt 3–4.1 följs,
- inga `sade`, `svarade och sa`, `ty`, `såsom` eller `icke` finns kvar,
- pronomenet `eder` är utbytt mot `er`; substantivet `eder` (plural av `ed`) behålls,
- `Messias`, `Guds Son` och `den helige Ande` följer term- och versalreglerna,
- tal är utskrivna där det är naturligt,
- terminologin är konsekvent,
- inga gamla namn-genitiver finns kvar,
- inga onödiga sammansättningar finns kvar,
- inga talstreck eller semikolon finns kvar,
- ordet `samt` inte används i stället för `och`,
- citattecken följer talet över vers- och kapitelgränser enligt avsnitt 4,
- kapitlet är kontrollerat med `wordstats.py chapter` före och `--changes-only`
  efter, och kvarvarande ovanliga ord är medvetna val,
- XML och citattecken är intakta.

## 14. Öppna frågor

Följande är fortsatt öppna:

- ordlistans terminologi växer fram i `data/translation/glossary-nt.tsv` och
  `data/translation/glossary-ot.tsv`,
- versmappning mellan hebreisk och svensk numrering i de böcker där den
  skiljer sig (se [`TRANSLATION_GUIDE_OT.md`](TRANSLATION_GUIDE_OT.md)),
- eventuell variantapparat för studerande.

Hantering av fotnoter, kommentarer och textvarianter finns i
[`NOTES_POLICY.md`](NOTES_POLICY.md).

## 15. Bakgrund

Guiden ersätter de tidigare instruktionsfilerna som nu ligger i `archive/`.
De äldre filerna är historiska arbetsdokument och ska inte användas som norm.
Den viktigaste förändringen är att grekiskan nu är överordnad, att FSB endast
är rådgivande och att 1917 inte längre ingår i källhierarkin.
