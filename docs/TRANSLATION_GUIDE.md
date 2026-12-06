# Språkguide för Fri Svensk Bibel (FSB)

**Status:** principdokument, version 0.4, 2026-12-05.
**Gäller:** revision av Nya testamentet mot Nestle 1904.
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
imiteras. Det skyddar både källtroheten och CC0-licensen.

## 2. Översättningsprincip

**Källtroget men naturligt.**

- Betydelsen ska vara exakt, inte ungefärlig.
- Svenskan ska vara naturlig och följa svensk syntax, inte grekisk ordföljd.
- Översättaren får omstrukturera meningar fritt när grekiskan kräver det.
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

**Enkel och lättläst.**

- Använd korta meningar och vanliga ord.
- Dela långa meningar när det behövs.
- **Släktkedjor och listor.** Upprepade kedjor som `son till ...` får behållas
  som en lista. Dela inte en kedja som fortsätter över en versgräns i
  meningsfragment. Använd hellre kommatecken eller listformat när kedjan
  fortsätter. Harmonisera inte släktregister med parallellställen. Detta är en
  riktlinje, inte en fast regel.
- Undvik krångliga bisatskedjor och tunga nominaliseringar.
- Läs texten högt. Om en vanlig läsare stakar sig är den inte klar.
- Undvik slang, modeord, arkaismer och akademisk jargong.
- **Att-sats i stället för formell infinitivkonstruktion.** Skriv `han såg att
  folket kom` hellre än `han såg folket komma` när infinitivkonstruktionen
  känns stel eller ålderdomlig.
- **Relativsats i stället för participattribut.** Skriv hellre `vreden som
  kommer` än `den kommande vreden` när participformen känns stel eller
  ålderdomlig. Undvik tunga participattribut som härmar engelskans
  presensparticip.
- Direkt tal får vara naturligt och levande, men inte slangartat.
- Poesi får behålla rytm och bildspråk, men ska fortfarande vara begriplig.
- Lättläst betyder inte barnsligt eller platt. Behåll värdighet och tyngd där
  källan har det.

Stilråden i denna guide är riktlinjer. Översättaren bedömer själv hur de
tillämpas i varje vers. Det finns ingen automatisk stilcheck för dessa råd.
Däremot kontrollerar valideringen mekaniska saker som XML, citatbalans och att
en vers som börjar med litet `och` inte föregås av en punkt.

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
  2:2 börjar med `och sa`.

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

- Behåll FSB:s formulering när den stämmer med grekiskan och är tydlig.
- Skriv om när grekiskan kräver det, när FSB är otydlig eller när FSB bär spår
  av en äldre tolkning som inte stöds av grundtexten.
- Bevara inte FSB-fel av tradition.
- Använd FSB för att hitta naturlig svensk formulering, inte för att styra
  betydelsen.
- Större avvikelser från FSB bör kunna motiveras mot grekiskan.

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

Gudsbeteckningar:

- `Gud` om Israels Gud; `gudar` om andra gudar
- `Herren` (inte `HERREN`, inte `Jehova`)
- `Fadern`, `Sonen`, `Anden` och `Ordet` som titlar
- `den helige Ande` som enhetlig form

Var konsekvent med versaler. Gemener används för vanliga substantiv.

## 8. Inkluderande språk

Utgå från grekiskan och kontexten.

- Lägg inte till könade eller könsneutrala formuleringar som inte finns i
  grundtexten.
- `bröder`, `syskon` eller `människor` väljs efter vad som faktiskt avses.
- När grekiskan använder ett maskulint kollektivt tilltal får `bröder` behållas
  om det är källtroget.
- När sammanhanget uppenbart omfattar både kvinnor och män och `bröder` blir
  missvisande kan `syskon` användas.
- Dokumentera sådana val i ordlistan.

## 9. Mått, mynt, tider och textvarianter

- Behåll antika mått och mynt i texten.
- Förklara mått och mynt i ordlistan eller i en sparsam fotnot.
- Räkna inte om `aln` till meter eller `talent` till kilo i versen.
- Modernisera tidsuttryck när det är naturligt, t.ex. `morgondagen` →
  `imorgon`.
- Behåll tomma versnummer.
- Fyll inte ut tomma verser från andra handskrifter eller översättningar.
- Viktiga textvarianter kan markeras i fotnot. Format och policy finns i
  [`NOTES_POLICY.md`](NOTES_POLICY.md).

## 10. Fotnoter

Fotnoter ska vara sparsamma och användas för sådant som läsaren inte rimligen
kan förstå utan hjälp:

- viktiga textvarianter,
- antika mått och mynt,
- ordlekar eller ord som inte kan återges,
- kulturella eller historiska upplysningar som behövs för förståelsen,
- översättningsosäkerhet eller alternativa läsarter som läsaren bör se
  (`comment`).

Fotnoter ska inte användas för rutinförklaringar eller för att lägga in
tolkningar som hör hemma i texten.

Format och rutin finns i [`NOTES_POLICY.md`](NOTES_POLICY.md).

## 11. Omfattning och ordning

- **Nya testamentet revideras först** mot Nestle 1904.
- **Gamla testamentet** behålls som FSB-referens till en senare fas med
  hebreisk grundtext.
- Guiden gäller i första hand Nya testamentet. GT-principerna utformas när den
  hebreiska fasen börjar.

## 12. Arbetsflöde

1. Läs den grekiska versen i sitt sammanhang.
2. Jämför med FSB som svensk referens.
3. Skriv en naturlig svensk version utifrån grekiskan.
4. Kontrollera betydelse, namn, platser, siffror, negation och subjekt/objekt.
5. Läs högt och förenkla där det behövs.
6. Kontrollera terminologi och namn mot ordlistan.
7. Ändra endast textinnehållet i `<VERS>`.
8. Validera enligt [`ARBETSFLODE.md`](ARBETSFLODE.md).
9. Dokumentera större principbeslut.
10. Markera kapitlet som `self_checked` när kontrollen är klar.

## 13. Kvalitetskrav

En vers är klar först när:

- betydelsen stämmer med Nestle 1904,
- inga namn, platser eller siffror har ändrats,
- ingen negation har ändrats,
- subjekt och objekt står kvar,
- inga nya tolkningar eller förklaringar har lagts till,
- texten är enkel och begriplig när den läses högt,
- inga slanguttryck eller arkaismer har smugit in,
- terminologin är konsekvent,
- inga gamla namn-genitiver finns kvar,
- inga onödiga sammansättningar finns kvar,
- inga talstreck eller semikolon finns kvar,
- ordet `samt` inte används i stället för `och`,
- citattecken följer talet över vers- och kapitelgränser enligt avsnitt 4,
- XML och citattecken är intakta.

## 14. Öppna frågor

Följande är fortsatt öppna:

- ordlistans terminologi växer fram i `data/translation/glossary.tsv`,
- hebreisk grundtext och GT-principer,
- eventuell variantapparat för studerande.

Hantering av fotnoter, kommentarer och textvarianter finns i
[`NOTES_POLICY.md`](NOTES_POLICY.md).

## 15. Bakgrund

Guiden ersätter de tidigare instruktionsfilerna som nu ligger i `archive/`.
De äldre filerna är historiska arbetsdokument och ska inte användas som norm.
Den viktigaste förändringen är att grekiskan nu är överordnad, att FSB endast
är rådgivande och att 1917 inte längre ingår i källhierarkin.
