# Ultron

Persoonlijke AI-assistent die lokaal op een Mac draait. De eigenaar is beginner en
programmeert niet: leg alles uit in gewone taal, in het Engels, stap voor stap.

Het project heette eerst Jarvis. De eigenaar noemt hem nu Ultron. Intern blijven de oude namen
bestaan (`kern/jarvis.py`, de variabele `jarvis`, `data/jarvis.db`, de cookie, de projectmap): zo
gaan gegevens en login niet verloren. Verander die niet zomaar. Alles wat de eigenaar ziet heet Ultron.

## Stand van zaken

- [x] Fase 1: chatpagina, login, gratis lokaal model (Ollama), Claude als keuze, PWA
- [x] Ollama en het model staan op de Mac van de eigenaar
- [x] De eigenaar heeft Ultron zelf gestart; chatten werkt
- [x] Startscherm met ring en infoscherm met echte gegevens
- [ ] Toegang vanaf de telefoon met Tailscale Serve (eigenaar wil dit later doen)
- [x] Gratis lokale stem met "Hey Ultron", zonder knoppen (Whisper en de stem van macOS)
- [ ] De eigenaar heeft de stem met een echte microfoon geprobeerd
- [x] Agentsysteem en eenmalige herinneringen, hardop en met een melding
- [x] Whoop-agent (alleen lezen), getest met een nagebootste WHOOP
- [x] De eigenaar heeft Whoop echt gekoppeld (2026-12-26); de verbinding vernieuwt zichzelf
- [x] Uitleg met beeld: eigen scherm met twee animaties (aarde en zon, beurs) en Wikipedia voor de rest
- [x] Beeld van elke beschrijving ("Ultron, show me a rocket launching into space"), daarna aan te passen
- [ ] De eigenaar heeft dat met zijn eigen stem en eigen ideeën geprobeerd
- [ ] De eigenaar heeft het uitlegscherm met de stem geprobeerd (loopt de stap gelijk met wat hij zegt?)
- [x] Mac-app met eigen venster en icoon (`~/Applications/Ultron.app`)
- [x] Onderbreken met de stem ("Ultron, stop", "Ultron, shorter", "Ultron, <nieuwe vraag>"); getest met nagespeeld geluid
- [x] Gewone taal: hij begrijpt zinnen in eigen woorden, bedient het scherm en vraagt door bij twijfel
- [ ] De eigenaar heeft gewone taal met zijn eigen stem geprobeerd (tot nu toe getypt en met nagespeelde spraak)
- [ ] De eigenaar heeft onderbreken met echte luidsprekers en microfoon geprobeerd
- [x] Deel 1 van "een persoon met gereedschap" (2026-12-27): vervolgvragen, een eigen mening, 10 beurten geheugen, korte zin plus kaart
- [x] Remember (2026-12-27): "Remember that my supplier needs three weeks", verbeteren, vergeten en terugvragen
- [x] De Mac bedienen (2026-12-27): volume, apps openen en sluiten, "undo that". Nog niet geprobeerd vanuit de Dock-app met zijn eigen stem
- [x] Briefing, vaste tijden en stille uren (2026-12-27), getest met een nagebootste klok en nagespeelde spraak
- [ ] De eigenaar heeft de briefing op een echte ochtend gehoord en met zijn eigen stem "yes" gezegd
- [ ] Afgesproken volgorde na vergelijking met Mark LVIII (github.com/FatihMakes, licentie niet-commercieel: ideeën ja, code overnemen nee):
      nu search_brain. Shopify zodra de sleutels er zijn; dan komen de verkoopcijfers ook in de briefing.
- [ ] search_brain, plan akkoord (2026-12-27): map Documents, alleen Word, PDF, Excel, md, csv, pptx (ongeveer 320 van 1,3 miljoen bestanden, de rest is van
      spellen). Hij kiest eerst zelf per hoofdmap, alles staat uit; "never read the folder X", "private" in de naam en gevoelige namen overslaan;
      alleen lezen, tekstkopie in data/ buiten de back-ups, "forget my files" wist die; bedragen letterlijk met de bestandsnaam erbij.
- [ ] Deel 2, elk eerst een eigen plan en akkoord: search_brain (eigen bestanden, altijd de bron noemen),
      Shopify, research_web (vertaald naar zijn eigen cijfers; gratis zoeken is nog uit te zoeken), read_inbox en agenda (alleen lezen),
      plan_day (hooguit vijf punten, op volgorde van wat geld oplevert). Nog te vragen: welke map, welke mail- en agenda-app.
- [ ] Shopify, plan akkoord (2026-12-26), nog niets gebouwd. Alleen lezen (read_orders, read_products, read_inventory), geen klantgegevens.
      Eigen app in het Dev Dashboard met client credentials; `SHOPIFY_SHOP`, `SHOPIFY_CLIENT_ID`, `SHOPIFY_CLIENT_SECRET` in `.env` (eigenaar vult in).
      Eerst testen of orders leesbaar zijn (op Basic onzeker), dan pas bouwen. Shopify geeft hooguit 60 dagen terug, daarom
      dagtotalen op de Mac bewaren. De eigenaar wil dat het lokale model de verkoopcijfers mag zien; rekenen doet de code.
- [ ] Afgesproken volgorde, telkens eerst akkoord vragen: 4. Shopify (alleen lezen),
      5. marketing voor het kledingmerk, 6. Saxo Bank (alleen lezen, nooit handelen)
- [ ] Later, nog NIET bouwen: planning/agenda, oproepen beantwoorden (voorbeeld van de eigenaar)

Doel van de eigenaar: Ultron moet een assistent zijn die dingen dóét, geen gewone chatbot.
Alles moet gratis en lokaal draaien. Stel geen betaalde diensten voor als er een gratis,
lokale manier is. Kan het echt niet gratis, leg dan eerst uit waarom. Claude staat daarom uit; ElevenLabs is vervallen.

Getest met het echte model llama3.2:3b via Ollama. Claude is alleen nagebootst.
Het kleine model vergeet snel de antwoordtaal; daarom stuurt `ai_lokaal.py` bij elke vraag een
herinnering mee. Vraag je om één antwoord in een andere taal, dan negeert het dat soms.

## Starten en testen

- Dagelijks gebruik: de app Ultron in het Dock. Stoppen: Command + Q.
- Zonder app (en de allereerste keer, of na een wijziging in `requirements.txt`): dubbelklik `start.command`, daarna http://localhost:8000. Stoppen: Control + C.
- Alle tests: dubbelklik `test.command`, of `.venv/bin/python -m pytest -q`
- Wachtwoord wijzigen: `.venv/bin/python wachtwoord.py`

## Indeling

| Plek | Inhoud |
|---|---|
| `config/instellingen.ini` | Alle instellingen, en welke modules aan staan |
| `config/persoonlijkheid.md`, `config/merk.md` | Karakter van Ultron en info over het merk |
| `kern/instellingen.py` | Leest config/ en .env |
| `kern/jarvis.py` | Laadt de vaste onderdelen en de modules die aan staan |
| `kern/paneel.py` | De afspraak voor panelen op het infoscherm |
| `kern/agenten.py` | De afspraak voor agenten, wie een vraag krijgt, en het rechtzetten van valse beweringen |
| `kern/scherm.py` | Onthoudt wat er op het scherm staat en stond, alleen in het geheugen |
| `kern/tijd.py` | Haalt een moment uit gewone taal (Engels en Nederlands) |
| `kern/ai.py` | De afspraak waaraan elke AI-module zich houdt |
| `modules/opslag.py`, `login.py`, `gesprekken.py`, `webpagina.py` | Vaste onderdelen |
| `modules/ai_lokaal.py`, `ai_claude.py` | AI-modules, uit te zetten onder `[modules]` |
| `modules/infoscherm.py`, `systeem.py` | Infoscherm en computermeters, ook uit te zetten |
| `modules/stem.py` | Luisteren en praten, ook uit te zetten. `stem_model.py` haalt het model op |
| `modules/herinneringen.py`, `web/herinneringen.js` | De agent voor herinneringen, ook uit te zetten |
| `modules/vaste_tijden.py` | Herhalende herinneringen, stille uren en "be quiet for two hours", ook uit te zetten |
| `modules/briefing.py` | "Brief me", en het aanbod in de ochtend, ook uit te zetten |
| `kern/aanbod.py`, `kern/aanwezig.py` | Een kort "yes" horen als hij zelf begon, en of je achter je Mac zit |
| `modules/mac.py`, `kern/ongedaan.py` | De Mac bedienen, en de laatste 10 veranderingen terugdraaien; ook uit te zetten |
| `modules/geheugen.py` | De agent die feiten onthoudt: één feit, één bestand in `data/memory/`, ook uit te zetten |
| `modules/whoop.py` | De agent voor Whoop: herstel, slaap, inspanning. Alleen lezen, ook uit te zetten |
| `modules/uitleg.py`, `web/uitleg.js` | Uitleg met beeld op een eigen scherm, ook uit te zetten |
| `modules/simulatie.py`, `web/simulatie.js` | Een bewegend beeld van wat je beschrijft, ook uit te zetten |
| `modules/scherm.py` | Het scherm bedienen door te praten: terug, dicht, opnieuw tonen, stappen. Ook uit te zetten |
| `modules/korter.py` | "Ultron, shorter": het laatste antwoord in één of twee zinnen, ook uit te zetten |
| `web/stem.js`, `web/microfoon.js` | Microfoon, "Hey Ultron" en voorlezen in de browser |
| `web/` | De webpagina, zonder bouwstap |
| `app/` | De Mac-app (Swift): `Ultron.swift`, `icoon.swift`; bouwen met `build-app.command` |
| `data/` | Gegevens en back-ups. Niet in git |
| `.env` | API-sleutels. Niet in git |

## Een module toevoegen

1. Maak `modules/naam.py` met een functie `start(jarvis)`. Die krijgt `jarvis.app` (adressen),
   `jarvis.opslag`, `jarvis.instellingen` en `jarvis.ai`.
2. Zet `naam = aan` onder `[modules]` en instellingen onder `[naam]`.
3. Zet adressen onder `/api/`; die zijn dan vanzelf alleen na login bereikbaar.
4. Iets op het infoscherm tonen? Meld een functie aan in `jarvis.panelen["naam"]`, zie
   `kern/paneel.py`. Alleen panelen met `agent=True` staan op het scherm (wens van de eigenaar); van de
   andere zie je alleen problemen, bovenaan. De webpagina hoeft niet aangepast te worden. Heeft het paneel dezelfde titel als
   een naam bij `nog_niet_gekoppeld`, dan verdwijnt het gedimde paneel vanzelf.
5. Moet hij iets dóén of gegevens ophalen? Meld een `Agent` aan in `jarvis.agenten["naam"]`, zie
   `kern/agenten.py`. Iets dat moet blijven lopen: een async functie in `jarvis.achtergrond`.
6. Schrijf `tests/test_naam.py`, zonder echt internet of echte sleutels.

Een optionele module die niet kan starten, wordt overgeslagen en op de pagina gemeld.

## Afspraken

- Eerst een plan in gewone taal en akkoord, dan pas bouwen. Kies de eenvoudigste techniek.
- Na elke wijziging alle tests draaien. Na elke werkende stap een git-commit met een
  duidelijke Engelse omschrijving.
- Alles wat de eigenaar ziet is Engels (wens van de eigenaar, 2026-12-25): antwoorden, pagina, meldingen,
  uitleg in instellingenbestanden en commits. Namen van instellingen, bestanden en code blijven Nederlands.
- Het gratis model is de standaard. Nooit vanzelf overschakelen naar een betaald model.
- Claude: de prijs van elk model staat onder `[ai_claude_prijzen]`; de maandlimiet rekent
  ermee. Het is een schatting, het echte bedrag staat in de Claude Console.
- Opslag: verander nooit een bestaande stap in `STRUCTUUR`, voeg een nieuwe toe. Dan maakt
  `opslag.py` eerst een back-up. De back-ups staan op dezelfde Mac.
- Sleutels alleen in `.env`, die de eigenaar zelf invult. Nooit in chat, logboek of browser.
- De server luistert alleen op 127.0.0.1. Telefoon via Tailscale Serve (HTTPS). Nooit
  Tailscale Funnel, nooit poorten openen op de router.
- Voor Tailscale moet de volledige naam van de Mac bij `toegestane_namen` staan.
- Het infoscherm toont alleen echte gegevens. Nooit verzonnen cijfers of nepstatussen.
- Uiterlijk (wens van de eigenaar, 2026-12-25): donker rood en grijs, veel ringen en veel beweging; de ring zoomt uit naar het infoscherm,
  waarna alles tegelijk verschijnt. In het hart van de ring draait de wereldbol achter de letters
  (`canvas.wereld` in `app.js`); de tegels zijn doorzichtig met hoekjes.
  ULTRON als eigen getekende letters (`.merk`, geen lettertypebestand). Met de stem toont het startscherm
  alleen de ring: geen tekstbalk, knoppen of tekst, behalve bij een probleem. Een klik op de ring opent het
  infoscherm; knoppen voor typen en eerdere gesprekken staan daar linksboven.
  Kleur, tekstgrootte en animaties staan onder `[uiterlijk]`. Houd animaties licht.
- Agenten: de code doet het werk, het rekenen en het antwoord. Het AI-model kiest hooguit welke functie
  past, zie "Gewone taal". Verwijderen gebeurt nooit op een gok van het model.
- Het kleine model beweert soms dat het iets gedaan heeft. `rechtzetting()` zet dat recht. Komt er een
  nieuwe soort taak bij, kijk dan of `BEWERING` die ook herkent.
- Herinneringen gaan alleen af als de Mac wakker is en Ultron draait; anders meteen daarna, met uitleg.
- Naam wijzigen: `naam` onder `[algemeen]` en `klinkt_als` onder `[stem]`; de tekst op de pagina staat in
  `web/`. "Hey Alton" wekt hem soms ook; dat komt door de hint die "Ultron" beter laat verstaan.
- Stem: geluid wordt nooit bewaard. Wat hij hoort zonder "Hey Ultron" wordt meteen vergeten en
  komt nooit in een logboek. Luisteren kan alleen als de pagina open is.
- Wens van de eigenaar: geen praatknop en geen knop naar het infoscherm. Hij luistert vanzelf zodra de
  pagina open is. "Hey Ultron" opent het infoscherm. Daar moet elke vraag met "Ultron" beginnen, want de
  eigenaar belt tegelijk met vrienden; al het andere wordt genegeerd en vergeten. Alleen na een kale
  "Ultron" (piepje), of na een vraag van Ultron zelf (`antwoord_zonder_naam`, akkoord van de eigenaar 2026-12-26), mag het 8 seconden zonder naam. Het scherm sluit na
  "Ultron, that's all" of na `gesprek_minuten` zonder vraag. Met `altijd_naam = uit` is de naam daar niet nodig. "Microphone on/off" is er alleen voor privacy.
- Onderbreken (wens van de eigenaar): terwijl hij denkt of praat luistert `hoorMee()` in `stem.js` alleen naar zijn
  naam. Zonder naam gebeurt er niets, want de eigenaar belt met vrienden. Hoort hij zijn naam, dan is hij meteen
  stil en luistert hij de zin af. Lekt zijn eigen stem in de microfoon, dan herkent `is_echo()` zijn eigen zinnen.
- Whisper blijft soms hangen en schrijft dan tientallen keren "Ultron, stop." (gemeld door de eigenaar 2026-12-26; gebeurt met elke hint).
  `zonder_herhaling()` maakt daar één keer van. "Stop, Ultron" en meerdere keren stop tellen als één stop.
- Eén tabblad tegelijk heeft de microfoon (Web Locks); het nieuwste wint.
- De standaardbrowser van de eigenaar is Safari. Daar is dit niet automatisch te testen; getest in Edge.
- Tests gebruiken `tests/proefconfig/`, niet `config/`. Zet een nieuwe instelling in allebei.
- De login is met opzet niet uit te zetten.
- De service worker bewaart alleen de lege app, nooit gesprekken. Komt er een bestand bij
  in `web/`, zet het dan in `sw.js` en verhoog het nummer in `OPSLAG`.

## Whoop

- Koppelen: eigen app op developer-dashboard.whoop.com, `WHOOP_CLIENT_ID` en `WHOOP_CLIENT_SECRET` in `.env`,
  als redirect URL de waarde van `terugadres` onder `[whoop]`, rechten read:recovery, read:sleep,
  read:cycles (en offline). Of WHOOP een `http://localhost`-adres aanneemt is niet gedocumenteerd. Kan
  alleen `https`: zet dat in de app en bij `terugadres`, en verander na het inloggen in de adresbalk
  `https` in `http`.
- `/api/whoop/callback` is met opzet zonder login (de cookie komt niet mee vanaf WHOOP); de eenmalige
  `state` beschermt het.
- Voorwaarden van WHOOP: geen blijvende kopieën en niet gebruiken voor AI. Daarom geen geschiedenis of
  trends, cijfers alleen 5 minuten in het geheugen, en antwoorden met cijfers (`NietBewaren`) komen niet in
  het gesprek en niet bij het AI-model. Verander dat niet zonder akkoord van de eigenaar. Ook geen advies geven.
- Gratis, maar een WHOOP-abonnement is nodig. De toegangssleutel staat in `data/whoop.json`.

## Uitleg met beeld

- "Explain ...", "How does ... work" en "Tell me about ..." openen het uitlegscherm (wens van de eigenaar, naar een
  filmbeeld: stappen links, groot beeld midden, feiten rechts; in rood en grijs).
- Eigen animatie: tekst en feiten staan in `EIGEN_ONDERWERPEN` (`modules/uitleg.py`), de tekening in `SCENES`
  (`web/uitleg.js`). Geen verzonnen cijfers; bij een voorbeeldlijn staat dat het een voorbeeld is.
- "Tell me about X": letterlijk het begin van het artikel uit de Engelse Wikipedia.
- Een echte vraag ("How did X ...", wens van de eigenaar): `beste_stukken()` zoekt de passende alinea's en het lokale
  model vat die samen (ongeveer 8 seconden; hij zegt eerst "Let me look that up"). Het scherm zegt dat het een
  samenvatting is. Vindt hij niets passends, dan zegt hij dat en vertelt hij het algemene verhaal. Nooit het betaalde model.
- Lukt Wikipedia niet, dan antwoordt het AI-model gewoon, zonder
  scherm. Uit te zetten met `wikipedia = uit` onder `[uitleg]`. De server haalt het plaatje op, niet de browser.
- Wikipedia weigerde zoekopdrachten zonder contactgegevens. De eigenaar vult `WIKIPEDIA_CONTACT` in `.env` zelf in;
  vul nooit zelf een e-mailadres in. Daarmee werkt het (getest 2026-12-25).
- Eerst het onderwerp zelf als titel (`titels()`), dan pas zoeken: zoeken geeft soms een leeg antwoord of een verkeerd artikel.

## Beeld van een beschrijving

- "Show me / simulate / draw / visualize ..." (wens van de eigenaar). De code in `ontleed()` herkent voorwerpen en bewegingen en
  `bouw()` bepaalt waar alles staat; het lokale model kiest alleen een vorm voor een woord dat de code niet kent
  ("ferrari" lijkt op "car"). Het model de hele scène laten maken is geprobeerd: de plekken klopten niet.
- Nieuw voorwerp: in `GETEKEND` (eigen tekening in `TEKEN` in `simulatie.js`) of in `ANDERS` (naam van een emoji). Nieuwe
  beweging: in `DOET` en in `bereken()`. Elke plek is een functie van de tijd; bewaar niets tussen twee beelden.
- Aanpassen ("bigger", "blue", "add a moon", "slower") werkt alleen op de laatste scène, die alleen in het geheugen staat.
- Na "shorter" blijft het beeld staan (`HoudBeeld`); een andere vraag zonder beeld sluit het.

## Een persoon met gereedschap

Wens van de eigenaar (2026-12-27): praten is de standaard, gereedschap alleen als het antwoord dat echt nodig heeft.
- Elke agent geeft twee dingen: een zin of twee om te zeggen, en een kaart met de details. Nooit dezelfde tekst in allebei.
  `Kaart` (cijfers, lijsten) wordt niet onthouden; `MetBeeld` wel. Bij één herinnering en bij instellen is de tegel op het infoscherm de kaart.
- `eerder()` in `gesprekken.py` geeft een nieuw gesproken gesprek de laatste 10 beurten mee sinds Ultron draait. Een nieuw getypt gesprek begint leeg.
  Van Whoop-antwoorden staat daar alleen `NIET_BEWAARD`.
- `herinnering` in `ai_lokaal.py` weegt zwaar bij dit kleine model. "Je kunt niets uitvoeren" staat er alleen bij opdrachten (`TAAK`); stond het er altijd,
  dan weigerde hij gewone vragen ("is 60 euro te duur?"). Test na elke wijziging met echte gesprekken.

## Onthouden

- Eén feit is één tekstbestand met de datum in de naam. De code schrijft de eigen woorden van de eigenaar op, nooit het AI-model. Zonder
  duidelijk verzoek vraagt hij eerst "Shall I write down ...?". Verwijderen vraagt altijd en gaat via `/usr/bin/trash` naar de prullenmand.
- Verbeteren herschrijft alleen de notitie die hij net schreef; bij een oudere komt er een nieuwe bij. De nieuwste telt.
- "Remember to ..." is een herinnering, "remember that ..." een feit. Kan het allebei, dan vraagt hij het.
- Wachtwoorden, pincodes en kaart- of rekeningnummers weigert hij (`GEHEIM`); de zin staat dan nog wel in de chat.
- `jarvis.leest_mee`: bij een gewoon gesprek leest alleen het lokale model passende notities mee, nooit Claude.
- Het kleine model vergelijkt tijden niet betrouwbaar (gemeten): staat er een duur in de vraag en in de notitie, dan leest de code de notitie voor.
- De dagelijkse back-up bewaart de notities in een zip; een verwijderde notitie staat daar dus nog hooguit `dagelijkse_backups` back-ups in.

## Briefing, vaste tijden en stille uren

- De code schrijft de briefing, nooit het AI-model. Een nieuw onderdeel (zoals Shopify): `jarvis.brief_delen["naam"] = (volgorde, async functie(nu))`,
  die een `Deel(zin, regels, prive)` teruggeeft. `prive=True` (Whoop) komt niet in het gesprek en niet bij het model.
- Zelf beginnen met praten mag alleen via `Stilte` (`jarvis.vaste_tijden.stilte`). In stille uren klinkt alleen een eenmalige herinnering die de eigenaar
  zelf op die tijd zette. Bij "be quiet for ..." klinkt niets; wat er kwam, zegt hij daarna. Alles staat wel op het scherm.
- Het aanbod: één keer per dag, tot 4 uur na de ingestelde tijd, alleen als de eigenaar er zit (laatste toets of muisbeweging onder de 60 seconden, scherm
  niet vergrendeld) en niet midden in een gesprek. Geen antwoord: die dag niet meer.
- Zijn vraag opent 10 seconden waarin een kort "yes" zonder naam telt. Alleen een duidelijk ja of nee, niet "okay" of "right": de eigenaar belt met vrienden.
- Vaste tijden: elke dag of vaste weekdagen. Tot een uur te laat zegt hij het als de eigenaar er weer is, daarna staat het alleen op het scherm.
- `[vaste_tijden]` en `[briefing]` zijn de beginwaarden; wat de eigenaar met zijn stem verandert staat in de tabel `dagritme` en gaat voor.
- Getest wordt met een eigen klok (`Dag` in `tests/test_vaste_tijden.py`); zet daar geen echte wachttijden in.

## De Mac bedienen

- `Mac` is het enige stuk dat de echte Mac aanraakt. Tests gebruiken altijd `tests/nep_mac.py` (vanzelf via `conftest.py`). Probeer sluiten nooit op
  een echte app van de eigenaar; maak daarvoor zelf een app. In JavaScript voor macOS voert `x.terminate` al uit als je het alleen leest.
- Een app wordt netjes gevraagd om te sluiten, nooit gedwongen. Daarna kijkt de code of het echt gebeurd is; zo niet, dan zegt hij dat.
- Eerst vragen: apps waarin je kunt bellen (`BELLEN`, ook browsers), "close everything", en alles wat het AI-model raadde.
  Nooit sluiten: Ultron, Finder en de app waarin hij draait. Bewust niet: afsluiten van de Mac, bestanden wissen, typen of klikken.
- Iets dat je kunt terugdraaien: `jarvis.ongedaan.onthoud(functie)`. Samen gesloten apps gaan ook samen weer open.

## Gewone taal

- Wens van de eigenaar: praten zoals met een mens, geen vaste opdrachten. Vaste zinnen (`direct()`) gaan meteen; elke
  andere zin leest het lokale model (`begrijp()` in `ai_lokaal.py`, ongeveer een halve seconde), samen met wat er op het scherm staat.
- Een nieuwe taak: een `Functie` met een Engelse omschrijving. `kan_nu` verbergt hem als hij nu niet kan, `met_over` vraagt
  ook het onderwerp op (duurt langer), `anders` is de functie die het daarna mag proberen.
- Het model vergist zich in ongeveer 1 op de 10 nieuwe zinnen. Elke functie controleert daarom zelf of de zin erbij past en geeft
  anders None (dan is het gewoon een gesprek). Iets vastleggen of verwijderen op een gok: eerst vragen ("Shall I ...?").
- "Terug" en "opnieuw tonen" werken met de laatste 8 beelden, ook in een nieuw gesprek. Na afsluiten van Ultron is dat weg.
- "Why do they erupt?" en "tell me more" gaan over het beeld dat open staat of net langskwam (`VERVOLG` en `MEER` in `uitleg.py`).
- Verander je omschrijvingen of het model, meet dan opnieuw met echte zinnen: `.venv/bin/python tests/meet_gewone_taal.py` (Ollama moet aan staan,
  ongeveer 3 minuten; met groepsletters erachter alleen die groepen). Voeg zinnen toe die misgingen.

## De Mac-app

- Een venster (WKWebView) rond dezelfde webpagina. Hij start `server.py` zelf, of gebruikt een Ultron die al draait.
  Uitvoer staat in `data/app.log` (menu Ultron > Show Log), bij elke start opnieuw.
- Venster sluiten verbergt hem: herinneringen en "Hey Ultron" blijven werken (gemeten: de microfoon loopt door).
  Command + Q stopt ook de server; crasht de app, dan stopt de server vanzelf.
- Wijzigingen in `web/` of Python vragen geen nieuwe app, alleen opnieuw starten. Na een wijziging in `app/` of
  het verplaatsen van de projectmap: sluit Ultron en dubbelklik `app/build-app.command`. macOS vraagt daarna
  misschien opnieuw om de microfoon.
- Adressen buiten Ultron (Wikipedia, WHOOP) openen in de gewone browser. Met WHOOP is dat nog niet getest.

## Verhuizen naar een server

Kopieer de map met `data/` en `.env`, zet een HTTPS-doorgeefluik (reverse proxy) voor
127.0.0.1:8000 dat `X-Forwarded-Proto` meestuurt, en zet de servernaam bij
`toegestane_namen`. `start.command` is alleen voor de Mac; gebruik daar `server.py`.

## Bijzonderheden

- Spraakmodel: Whisper base (150 MB, in `data/modellen/`). Engels gaat goed, Nederlands matig.
  Voor beter Nederlands is het model "small" nodig; dat vraagt meer geheugen.
- Python 3.10.0 op deze Mac: pytest 9 werkt daar niet mee, daarom versie 8. Python 3.10
  krijgt geen beveiligingsupdates meer; een nieuwere versie is aan te raden.
- De Mac heeft 8 GB geheugen en een bijna volle schijf: wees zuinig met grote modellen.
