# HAMIOS 6 — backlog

Punten uit het testen van de bèta-EXE (23-11-2026).

| # | Punt | Status |
|---|------|--------|
| 1 | **Exit-knop (rood)** ontbreekt | ✅ Rode aan/uit-knop rechts in de bovenbalk (naast het tandwiel). |
| 2 | **Vinkjes in Lagen slecht zichtbaar** | ✅ Eigen HUD-vinkje (`hud/checks.py`): lichte rand, oranje met donker ✓ als aan. |
| 3 | **Landprefix: mouse-over toont niets** | ✅ Oorzaak: de schermcontainer boven de kaart ving alle muis-acties af (ook klikken/zoomen op de kaart). Container krijgt nu het masker van het scherm; test toegevoegd. |
| 4 | **Console → Selected doet niets** | ↓ Zie "Nog open" onder v6.0.8. |
| 5 | **Check for updates werkt niet** | ✅ version.json staat nu op https://hamios.space/hamios6/version.json (repo blijft privé); de app kijkt daar. |
| 6 | **Alle vinkjes hetzelfde als in Lagen** | ✅ Eén stijl app-breed: Lagen, Instellingen, sheets (Satellieten beheren), v5-lijsten, keuzerondjes. |
| 7 | **Propagatie-overzicht als pop-up in het dock** | ✅ Knop Overzicht in het dock (op elk scherm) opent het v5-overzicht als glazen pop-up; de dubbele subweergave op Banden is weg. |

## Volgende sessie (na v6.0.0-beta update, 23-11-2026)

| # | Punt | Aantekening |
|---|------|-------------|
| 8 | **Console: kaart in de beam-weergave** | ✅ Gedaan (23-11): azimutale kaart rond de QTH in de HUD-kaartstijl onder de roos, landnamen bij de open richtingen, stations als stipjes. — Oorspronkelijk: onder de kompasroos een azimutale (equidistante) wereldkaart vanuit de QTH, zodat te zien is naar welke landen de open richtingen en de antennebundel wijzen. Bron: de v5-AzimuthalWidget rendert die projectie al; die afbeelding als achtergrond in BeamSectorView, sectoren/bundel/doel erboven. |
| 9 | **Wereldkaart nog scherper (optioneel)** | ✅ Toch gedaan op 24-11, zie #9 hieronder (detailniveaus). |
| 10 | **Tag v6.0.0-beta** | ✅ Verplaatst naar de commit waarvan de gepubliceerde EXE gebouwd is. |

## Open na v6.0.1-beta (23-11-2026)

| # | Punt | Aantekening |
|---|------|-------------|
| 11 | **Twee startschermen sluiten nog niet naadloos aan** | ✅ Opgelost (24-11). Gefilmd in de echte EXE: PyInstaller verkleinde het plaatje tot max. 760×480 en Windows rekte het (Tk is niet DPI-bewust) 125 % op → 950 px i.p.v. 1125 px; magenta-transparantie gaf roze hoekjes; inhoud was een oude 6.0.0-afbeelding. Nu: `max_img_size` ruim (geen verkleining), Qt-scherm in dezelfde logische maat en op dezelfde (logische) plek als Tk (`place_like_boot`), `splash_boot.png` wordt bij elke build gemaakt van het echte opstartscherm (`make_boot_splash.py`: vaste delen op exact dezelfde plek, taal-/tijdafhankelijke delen verschijnen pas bij de wissel, hoekpixels dicht of doorzichtig). Film na de fix: kaart pixel-gelijk, niets verschuift. |
| 12 | **Programma hangt bij het wisselen van taal** | ✅ Opgelost (24-11). Oorzaak: de vraag 'opnieuw starten?' was een los Windows-venster (QMessageBox) dat al bij de klik op het taalrondje kwam en achter het HAMIOS-venster kon vallen → HAMIOS wachtte onzichtbaar. Nu een HUD-sheet ná het sluiten van Instellingen (Nu herstarten / Later), één keer per taal, niet als je terugzet naar de starttaal. Herstart zelf in de EXE getest: nieuw proces binnen 3 s in de nieuwe taal. Ook het NL-rondje werd nooit teruggezet ('ne' ≠ 'nl'). |
| 13 | **Betere, uitgebreidere en geïllustreerde Help** | ✅ Gedaan (24-11). 8 afbeeldingen per taal (venster, Kaart, Lagen, Banden, Console, Sats, Luisteren, Ruimte) met genummerde markeringen en genummerde uitleg eronder; tekst in `hud/help6.FIGURES`, afbeeldingen in `hud/help_img/<taal>/` via `make_help_images.py` (live gegevens, ~1 min per taal; opnieuw draaien als het uiterlijk verandert). Test bewaakt dat elke markering een onderdeel heeft. Meegenomen: 'Afstemmen'-knoppen in de briefing en de NL CAT-tekst pasten niet. |
| 4 | **Console → Selected doet niets** | ↓ Zie "Nog open" onder v6.0.8. |
| 9 | **Wereldkaart nog scherper** | ✅ Gedaan (24-11): detailniveaus zoals online kaarten (`hud/map_detail.py`). Niveau 1 = 8192 px, niveau 2 = 16384 px, tegels van 512 px; pas bij ver inzoomen, alleen de zichtbare tegels, async geladen (cache 72 tegels). De eerste keer per stijl: origineel downloaden (NASA Blue Marble 24000 px 20 MB, nachtlichten 8 MB, SRTM-reliëf 6 MB) en tegels maken in de achtergrond (~15 s; melding onder de bel), in config/maps/detail (5–16 MB per stijl). Nacht, grijze lijn, propagatie, D-RAP en aurora worden over de tegels getekend. Uit te zetten: Instellingen → Kaart → Scherpere kaart bij inzoomen. |

## Gedaan in v6.0.3 t/m v6.0.7 (24 t/m 27-11-2026)

| # | Punt | Aantekening |
|---|------|-------------|
| 14 | **Feedbackformulier** (6.0.3) | ✅ Instellingen → Over: ervaring, tip of probleem sturen, naam en e-mail optioneel. HAMIOS-versie, Windows-versie, taal en huidig scherm gaan mee (zichtbaar in het formulier), verder niets. Naar `hamios.space/feedback.php`, opgeslagen buiten het web; de tekst blijft staan als versturen mislukt. |
| 15 | **Afsluiten hing tot ~20 s** (6.0.3) | ✅ `closeEvent` sloeg de instellingen pas op ná het wachten op CAT, NOAA-, ionosonde-, WSPR-threads en de bliksem-websocket. Nu eerst opslaan en venster weg; CAT krijgt max. 1 s, downloads alleen een stopsignaal. |
| 16 | **Satelliet-baanuren lieten HAMIOS bevriezen** (6.0.3) | ✅ Satellieten beheren startte per satelliet een eigen thread (~100 tegelijk). Nu max. één rekenthread per soort. Spinboxen in sheets: pijltjes rechts en min. 76 px breed (het getal was onzichtbaar); −/+-knoppen in het Sats-lagenpaneel. |
| 17 | **Weerlagen** (6.0.4) | ✅ Bewolking (NOAA GMGSI, infrarood, wereldwijd tot ~72°) en neerslag (RainViewer-radar), per scherm in Lagen, elke 10 min ververst zolang aan. |
| 18 | **Databronnen** (6.0.5) | ✅ Instellingen → Bronnen: elke bron met instelbare verversingstijd, laatste resultaat en "Nu verversen". TLE's (dagelijks) en EiBi (wekelijks) verversen nu automatisch. |
| 19 | **Overal glas** (6.0.5) | ✅ Alle panelen, sheets en pop-ups in de glasstijl; v5-grafieken en -panelen tekenen geen dichte grijze achtergrond meer. |
| 20 | **Afstemknoppen zonder radio** (6.0.5) | ✅ Grijs en niet klikbaar zolang geen radio via CAT antwoordt (briefing, banden, console, luisteren, Doppler); de tooltip zegt waarom. |
| 21 | **Tooltips onleesbaar** (6.0.5) | ✅ Waren zwart op zwart; nu overal een leesbare HUD-tooltip. |
| 22 | **Gedetailleerde kustlijnen en eilanden** (6.0.6) | ✅ Vectoren (Natural Earth 1:10M, eenmalig ~3,6 MB), scherp bij elke zoom, kleine eilanden als stip. Nieuwe kaartstijl "Alleen kustlijnen". |
| 23 | **DX-lijnen instelbaar** (6.0.6) | ✅ Instellingen → Kaart: alle / alleen recent / geen, dikte in schermpixels, doorzichtigheid, bewegende streepjes (standaard uit). |
| 24 | **Pannen en zoomen vlotter** (6.0.6) | ✅ Tijdens bewegen een momentopname verschuiven, 0,2 s later scherp: 106 → 22 ms per beeld bij pannen, 159 → 21 ms bij zoomen. |
| 25 | **Sneller opstarten, minder werk op de achtergrond** (6.0.7) | ✅ Opstarten tot venster 7,6 → 4,7 s (mediaan van 5). O.a. kustlijnen in de achtergrond voorbereid, EiBi-lijst pas later, Banden/Console rekenen alleen als ze in beeld zijn, tijdzone vooraf geladen, gelijke stylesheets niet opnieuw gezet, advies en nacht/grijze lijn veel sneller. Schermafbeeldingen van alle schermen gelijk aan voorheen. |
| 26 | **Bliksemringen stotterden** (6.0.7) | ✅ Liepen op 8 fps met de grove Windows-timer (ongelijke tussenpozen). Nu 25 fps met precieze timer; de kaart bewaart een beeld zonder ringen en tekent alleen de ringen opnieuw (~1,7 i.p.v. ~20 ms CPU per beeld). |
| 27 | **Ringen stotterden weer met de landcode-laag aan** (6.0.7) | ✅ Qt's pixmapcache (128 MB) was te klein voor alle laagcaches op een groot/geschaald scherm; Qt gooide caches elk beeld weg. Cache groeit nu mee met de venstergrootte (4K: 24 → 6 ms per beeld). |
| 28 | **Grijze lijn onder de weerlaag; kaart over lagen heen** (6.0.7) | ✅ Weer, nacht, grijze lijn, propagatie, D-RAP en aurora in één laag boven kaart, detailtegels en kustlijnen (de landvulling van de kustlaag dekte ze af). Nacht en grijze lijn vallen nu over de wolken. |
| 29 | **Inzoomen naar de muis; alleen de kaart zoomt** (6.0.7) | ✅ Zoomt rond de muisaanwijzer (was het midden). Stippen, iconen, markers, lijndiktes en labels houden hun schermgrootte en schuiven mee; labels houden de ingestelde lettergrootte, ook ver ingezoomd (landcodes en DX-calls verdwenen daar eerst). |
| 30 | **Bliksemzones** (6.0.7) | ✅ Alarm- en waarschuwingszone als aparte lagen in Lagen. De alarmzone was onzichtbaar: twee velden voor dezelfde straal (`lightning_radius` en het oude `lightning_beep_r`, dat 0 bleef); nu één. Per zone piepje aan/uit, toonhoogte en duur; Instellingen → Bliksem opnieuw ingedeeld (Blitzortung · Waarschuwing / Animatie · Alarm). |
| 31 | **Piepjes niet hoorbaar** (6.0.7) | ✅ `winsound.Beep` is op moderne Windows vaak stil, en 5–10 ms is te kort. Nu een echte toon via de geluidskaart, 20–1000 ms. |
| 32 | **Dockknoppen overal gelijk** (6.0.7) | ✅ Rechts in de onderste balk op elk scherm dezelfde knoppen in dezelfde volgorde (Lagen · Briefing · Zijpaneel · Nu · 24 uur · CAT-log · Beheren); wat niet bij het scherm hoort is grijs. Smal venster: alleen iconen. |
| 33 | **Glas slecht zichtbaar (Satellieten beheren, Ruimte)** (6.0.7) | ✅ Instellingen → Kaart → Doorzichtigheid panelen (schuifregelaar, live). Zonder instelling houdt elke kaartstijl zijn eigen waarde. |
| 34 | **Kustlijnlaag bij stijl "Alleen kustlijnen"** (6.0.7) | ✅ Vinkje grijs en uit (de kustlijnen zijn dan de kaart); de eigen keuze blijft bewaard voor andere stijlen. |


## Gedaan in v6.0.8 (30-11-2026)

Vooral een herstelrelease: de mac/Linux-downloads van 6.0.7 waren met PySide6 6.12 gebouwd.

| # | Punt | Aantekening |
|---|------|-------------|
| 36 | **Python 3.14 met PySide6 6.11.0** (6.0.8) | ✅ Zie M20: 6.12 gaf lege spinboxen en overlappende vinkjes. Alle platformen nu op dezelfde versies (`requirements-build.txt`). |
| 37 | **Crash in achtergrondthreads** (6.0.8) | ✅ Zie #35 en M17: `modules/qthreads.keep_thread_alive()` op alle 21 plekken. |
| 38 | **Lay-out bij 1440×900** (6.0.8) | ✅ Console, EiBi-filterregel en Ruimte-tabs passen (M7–M10). |
| 39 | **Linux: uitklaplijsten wit** (6.0.8) | ✅ Zie M21. |
| 40 | **macOS/Linux: `pyi_splash`-traceback bij het starten** (6.0.8) | ✅ Zie M16. |
| 41 | **Website: Ubuntu-pakketten** (6.0.8) | ✅ Bij de Linux-uitleg (EN/NL): `sudo apt install libxcb-cursor0 libxkbcommon-x11-0` (M22). |
| 42 | **`release_windows.ps1` in Windows PowerShell 5.1** (6.0.8) | ✅ Brak af op een `—` en op stderr van `gh`. Script nu ASCII-only (`9928056`). |

### Ook opgelost (30-11-2026)

| # | Punt | Aantekening |
|---|------|-------------|
| 35 | **Testrun brak één keer af** | ✅ Opgelost (30-11): crash in achtergrondthreads (QThread) die verdwenen terwijl ze nog liepen; Qt brak dan het proces af (Windows: access violation, macOS: segfault/abort). Twee varianten: (1) een thread met een widget als Qt-ouder werd met die widget mee verwijderd (azimutale kaart, Doppler, passages, mijn signaal, propagatiekaart, EiBi- en TLE-download); (2) een thread zonder ouder werd alleen door zijn eigenaar in Python vastgehouden (DX, PSK, grafieken, kaart inkleuren, Core: TLE/EiBi/weer, scherpe-kaartdownloads, kaartstijl/kustlijnen/detailtegels). In de tests gebeurde dat steeds bij het opruimen van testvensters; lokaal elke keer na te bootsen. Opgelost (30-11-2026) in twee stappen: eerst DX/PSK (`dac7f8c`), daarna op alle 21 plekken (`54c8bc8`), nadat de CI op `main` nog in de azimutale kaart crashte. `modules/qthreads.keep_thread_alive()` maakt de thread los van zijn ouder en houdt hem vast tot hij klaar is; een te laat antwoord voor een opgeruimde laag wordt genegeerd; in de tests (`HAMIOS_OFFLINE`) gaan DX en PSK niet meer naar buiten. Vaste test: `tests/test_threads.py` (beide varianten). CI groen op alle vijf de platformen. In de app kon het in theorie ook bij het sluiten van een venster of paneel tijdens het ophalen; nu afgedekt. |

## Gedaan in v6.0.9 (01-12-2026)

| # | Punt | Aantekening |
|---|------|-------------|
| 43 | **Vaste kleur per satelliet** (6.0.9) | ✅ Icoon, naam, baan en footprint in één kleur per satelliet, zodat footprints uit elkaar te houden zijn. 8 kleuren zonder groen (groen = QTH ligt in de footprint, zoals voorheen). Een nieuwe satelliet krijgt de minst gebruikte kleur en houdt die (`cfg.sat_colors`, `modules/sat_colors.py`); zelf kiezen in Satellieten beheren, kolom Kleur. Vroeger hing de kleur af van de plek in de lijst en was elke footprint geel. Tests: `tests/test_sat_colors.py`. |

## Gedaan in v6.0.10 (04-12-2026)

| # | Punt | Aantekening |
|---|------|-------------|
| 44 | **macOS: vinkjes en keuzerondjes overlapten in rasters** (6.0.10) | ✅ De macOS-stijl gaf QCheckBox/QRadioButton een kleinere lay-outrechthoek dan de widget (native Mac-marges eraf), terwijl HAMIOS eigen 16 px-indicatoren tekent: rijen kwamen 12 px uit elkaar (Kaartlagen, kaartstijl, panels). Een proxy-stijl, alleen op macOS, laat de lay-out de echte widgetrechthoek gebruiken: nu 18 px. Windows en Linux ongewijzigd (`hud/osinfo.py`, `hud/style.py`, `4b4314b`). Tests: `tests/test_multiplatform.py`. |

## Gedaan in v6.0.11 (04-12-2026)

| # | Punt | Aantekening |
|---|------|-------------|
| 45 | **Meer contrast dag/nacht** (6.0.11) | ✅ Nachtzijde donkerder en scherper begrensd (`NIGHT_ALPHA` 225, `NIGHT_RAMP` 3.2, `modules/mapview.py`). |
| 46 | **Panelen verplaatsen en verbergen** (6.0.11) | ✅ Elk paneel (Kaart: briefing, zijpaneel, ruimteweer, onweer, volgende pass; Sats: passes, Doppler, lanceringen; propagatie-overzicht) heeft een greep om te slepen en een kruisje om te verbergen. Verborgen panelen komen terug via Lagen; dubbelklik op de greep of "Panelen terug op hun plek" zet ze terug. Plekken in `cfg.panel_pos` (`hud/movable.py`). Tests: `tests/test_panels_move.py`. |
| 47 | **Zijpaneel/Path: band aanklikken = band propagatiekaart** (6.0.11) | ✅ `hud/path_grid.py` `band_clicked`, kader om de huidige band. |
| 48 | **Satelliet: mouse-over met AOS/LOS in QTH-tijd** (6.0.11) | ✅ Zwevend label met de lopende of eerstvolgende pass (`sat_pass_html`, `next_pass` begint 30 min eerder voor een lopende pass). Tests: `tests/test_sat_hover.py`. |
| 49 | **Meer satellietgroepen** (6.0.11) | ✅ Stations, Earth obs. (o.a. Landsat), Science, Brightest, GNSS; één ronde per 24 uur van CelesTrak, met de TLE API (tle.ivanstanojevic.me) als reserve op naam. Groepkeuze in de satellietbeheerder nu een keuzelijst. Tests: `tests/test_tle_extra.py`. |
| 50 | **Satellietbronnen aan/uit** (6.0.11) | ✅ Instellingen → Resources: SatNOGS, AMSAT, CelesTrak en TLE API los aan/uit (`cfg.sat_sources`); een bron die uit staat wordt nooit benaderd. Space-Track (account) en N2YO (API-sleutel) niet ingebouwd. |
| 51 | **Satellieten bewegen vloeiend** (6.0.11) | ✅ Positie nu en over 10 s, daartussen elke 250 ms geïnterpoleerd (ook over de datumgrens); iconen worden over de bewaarde kaartafbeelding getekend (~2,5 ms per stap). |
| 52 | **Satelliet aanklikken = kader in Passes** (6.0.11) | ✅ Oranje ring op de kaart en kader om de rijen van die satelliet in Passes (`RowFrame`, `hud/sats_page.py`). |
| 53 | **Sats: paneel Lanceringen** (6.0.11) | ✅ Komende en recente raketlanceringen van Launch Library 2 (The Space Devs, gratis, 15 verzoeken per uur per IP). Filter per aanbieder, volgen per lancering of per aanbieder (standaard SpaceX en NASA), aftelling, meldingen op T-60 en T-10 en bij de uitslag. Vraagt eerst de limiet op (telt niet mee), volgt Retry-After, recente lanceringen elke 2 uur. Bron "Rocket launches" in Resources (0 = uit). `modules/launches.py`, `hud/launches_panel.py`. Tests: `tests/test_launches.py`. |
| 54 | **Foutmelding bij afsluiten (kaart)** (6.0.11) | ✅ Bij het opruimen schoof Qt de kaart nog en startte dat de interactiemodus; nu overgeslagen tijdens het afsluiten (`modules/mapview.py`). |

## Gedaan in v6.0.12 (04-12-2026)

| # | Punt | Aantekening |
|---|------|-------------|
| 56 | **Alle panelen groter/kleiner maken** (6.0.12) | ✅ Elke rand en hoek van een verplaatsbaar paneel is te verslepen (cursor laat de richting zien, greepje rechtsonder). Nooit kleiner dan de inhoud nodig heeft, binnen de pagina. Formaat in `cfg.panel_pos` als `[x, y, w, h]`; dubbelklik op de greep of *Panelen terug op hun plek en formaat* zet ook het formaat terug (`hud/movable.py`). Tests: `tests/test_panels_move.py`. |
| 57 | **Lanceringspaneel ruimer, met payload** (6.0.12) | ✅ Breder, streep tussen lijst en details, details scrollbaar met de volledige missiebeschrijving, blok *Payload* (missie, type, baan, klant). De payloadlijst van Launch Library 2 is ook in `mode=detailed` vrijwel altijd leeg; de missie is in de praktijk de payload. Geen blauwe streepjes meer bij de gekozen rij. |
| 58 | **Lancering op T-0: melding en kaart** (6.0.12) | ✅ Melding op T-0 (alleen bij status Go) naast T-60, T-10 en de uitslag. Op de kaart: raketje op de lanceerplaats (gevolgde lanceringen vanaf T-60, en de in het paneel gekozen lancering), pulserende ring van T-10 tot T+15. Na T-0 alleen het raketje op een **geschatte** baan met de info (`modules/launch_track.py`: azimut uit inclinatie van de baansoort en breedte van het platform, klim ~1900 km in 9 min, daarna 92-minutenbaan; geen vrije live-telemetrie). Vinkje *Op de kaart* in het paneel (`cfg.launch_map`). `hud/launch_layer.py`. Tests: `tests/test_launches.py`. |
| 59 | **Pass aanklikken = ring op de kaart** (6.0.12) | ✅ Omgekeerde van 52: een pass in *Passes* aanklikken geeft een ring om die satelliet op de kaart en een kader om al zijn passen; nog eens klikken = uit. |
| 60 | **Doppler volgt de gekozen satelliet** (6.0.12) | ✅ Satelliet aanklikken op de kaart of in *Passes* zet het Doppler-paneel op die satelliet, behalve als *Follow* aan staat (anders zou de radio ongemerkt verstemmen). |
| 61 | **Footprints schuiven vloeiend** (6.0.12) | ✅ Footprints bewegen mee met de iconen. Getekend in één eigen beeld van schermformaat, alleen opnieuw als er één ≥ 0,5 px is opgeschoven (hele kaart: ~elke 2 s) of bij pannen/zoomen; ~5 ms per stap met 20 footprints. Een nieuwe positieberekening tekent niet langer elke 10 s de hele kaart opnieuw. |

## Gedaan in v6.0.13 (04-12-2026)

| # | Punt | Aantekening |
|---|------|-------------|
| 62 | **Helderheid/zichtbaarheid van satellieten** (6.0.13) | ✅ `modules/sat_visibility.py`: te zien als de satelliet ≥ 10° hoog staat, in de zon (cilindrische aardschaduw), de zon bij de QTH ≥ 6° onder de horizon en magnitude ≤ 6. Magnitude uit de standaardmagnitude (1000 km, half verlicht), afstand en fasehoek: `m = m_std + 5·log10(d/1000) − 2,5·log10(sin φ + (π − φ)·cos φ)`. Standaardmagnitudes: vaste lijst (ISS −1,8, CSS, HST, weer- en aardobservatiesatellieten, Starlink); onbekend (o.a. de meeste amateursatellieten) = alleen "te zien", zonder helderheid. *Passes*: nieuwe kolom *Zicht* met ✦ en de helderste magnitude, tooltip met van–tot. Hover op de kaart: nu te zien met helderheid, of waarom niet (te laag, te licht, aardschaduw, te zwak), of wanneer de volgende pass te zien is. ~1 ms per pass. Tests: `tests/test_sat_visibility.py`. |
| 63 | **Doppler-paneel standaard breed genoeg** (6.0.13) | ✅ Standaard 640 px (max. 40 % van de breedte, was 400 px): de omschrijving van de zenders past (ISS: ~630 px). Doppler laat onder zich ruimte voor *Lanceringen* (de tabel scrolt dan); Lanceringen toont daarvoor minstens 4 rijen en 90 px details (was 6 en 130), groter slepen kan altijd. |
| 64 | **"Alleen kustlijnen" echt alleen lijnen** (6.0.13) | ✅ Kaartstijl *Alleen kustlijnen* vult het land niet meer: effen achtergrond met alleen de omtrek van land en eilanden (iets helderder lijn), kleine eilanden als stipje (`hud/coast.py`). Test in `tests/test_hud_map.py`. |

## Gedaan in v6.0.14 (04-12-2026)

| # | Punt | Aantekening |
|---|------|-------------|
| 65 | **Alle tijden in QTH-tijd, of in UTC** (6.0.14) | ✅ Eén plek voor tijden op het scherm: `modules/qtime.py`. Standaard QTH-tijd (tijdzone van de QTH, niet van de pc); *Instellingen → Station → Tijd*: vinkje *Alle tijden in UTC tonen* (`cfg.time_utc`, uit) en *Zomertijd (DST)* (`cfg.time_dst`, aan; uit = hele jaar standaardtijd). Omgezet: Passes (Op, Zicht), satelliet-hover, kaart (volgende pass, zon, D-RAP, briefingtijd, DX-pop-up), Lanceringen, Bronnen, Banden (radar, tijd-as, volgende verandering), DX-spots en Watchlist (UTC-tijden omgerekend, kolomkop = zone), WSPR, Mijn signaal, Pad-voorspelling, 24-uurs heatmap, adviseur, EiBi-schema (kolom en details). De klok in de bovenbalk toont altijd QTH-tijd (met de DST-keuze) én UTC. Bewust in UTC gelaten: logregels in de notities (Luisteren) en interne berekeningen. Tests: `tests/test_qtime.py`. |
| 66 | **HAMIOS hing bij CAT uitzetten** (6.0.14, nagekomen: zelfde versie opnieuw gebouwd) | ✅ Melding 04-12: *Enable CAT* uitvinken in Instellingen → HAMIOS reageerde niet meer (FT-950 op COM7; proces wachtte, geen CPU). Oorzaak: de COM-poort werd op de hoofdthread gesloten, wachtend op het slot van de poll-thread, die zonder schrijf-time-out kon blijven hangen in de USB-driver. Nu: loskoppelen in een achtergrond-thread (HUD meteen "uit"), `write_timeout` 1 s op de poort, `disconnect()` wacht max. 3 s op het slot en sluit de poort dan toch; opnieuw aanzetten gebruikt een nieuwe CatInterface zodra de oude poort dicht is. Tests: `tests/test_cat_stop.py`. |

## Gedaan in v6.0.15 (04-12-2026)

| # | Punt | Aantekening |
|---|------|-------------|
| 67 | **Graticule: aan/uit, hoofd- en sublijnen, kleur en dikte** (6.0.15) | ✅ *Instellingen → Kaart → Graticule*: graticule tonen (`show_grat`), hoofdlijnen om de 10/15/20/30/45° met labels (`grat_step`), sublijnen om de 1/2/5/10/15° of uit (`grat_sub`), lijnkleur (blauw, wit, lichtgrijs, grijs, donkergrijs, zwart, cyaan, groen, geel, oranje, rood; `grat_color`), dikte hoofd- en sublijnen (`grat_width`, `grat_sub_width`) en dekking (`grat_opacity`). Sublijnen zijn lichter en altijd dunner dan de hoofdlijnen (max. 75 %). Tests: `tests/test_graticule.py`. |
| 65 | **Nagekomen: Bands → Openingen vandaag in QTH-tijd** (6.0.15) | ✅ Het blok *Openingen vandaag* stond nog in UTC. Nu in QTH-tijd (of UTC als dat is aangevinkt); de kop noemt de zone (bv. "Openingen vandaag · CET"). Test: `test_openings_in_qth_time`. |

### Nog open

| # | Punt | Aantekening |
|---|------|-------------|
| 4 | **Console → Selected doet niets** | Sinds 24-11 niet meer te reproduceren; nog niet bevestigd in een nieuwe bèta. Elke klik staat in `config/hamios6.log`. |
| 55 | **SSTV-schema (o.a. ISS)** (idee 04-12-2026) | Schema van SSTV-uitzendingen vanuit de ruimte (ARISS-SSTV vanaf het ISS, eventueel andere satellieten) in een eigen paneel, vermoedelijk in *Sats* (verplaatsbaar, in Lagen, net als *Lanceringen*). Per uitzending: periode (begin/eind), satelliet, frequentie en mode (ISS meestal 145,800 MHz FM, PD120), en de eerstvolgende passes van die satelliet over de QTH in die periode, met een melding vooraf. Als bron toevoegen aan *Instellingen → Resources* (verversingstijd, aan/uit, nooit benaderen als hij uit staat). Nog uitzoeken: welke bron de uitzendingen machineleesbaar geeft. ARISS kondigt ze aan op zijn website en blog, maar een API is niet bekend; anders een kleine eigen lijst op hamios.space die HAMIOS ophaalt. |
| 68 | **Website: Help online** (06-12-2026) | ✅ Nieuwe pagina `help.html` op hamios.space met alle 45 helponderwerpen en de geïllustreerde afbeeldingen, in EN/NL/DE/FR: zoeken (met markering), inhoudsopgave per categorie, vorige/volgende, directe links per onderwerp (`help.html#map`), taalwissel houdt het onderwerp vast, afbeelding vergroten. Gegenereerd met `python tools/export_web_help.py` (schrijft `help/<taal>.json` en `help/img/<taal>/` in de website-map), dus opnieuw draaien na elke helpwijziging. Menulink *Help* op alle pagina's; menu klapt nu onder 1320 px in (was 1240) omdat het anders niet meer paste. |

## Multiplatform fase 1: macOS-test (29-11-2026)

Getest op de MacBook (Intel i7, macOS 15.7, 2880×1800 Retina), vanuit de broncode met Python 3.11.17, PySide6 6.12.0 en numpy 2.4.6.
Schermafbeeldingen staan in `docs/fase1-macos/`. Linux is op 30-11 getest in WSL2 (zie M22); Raspberry Pi nog niet (M15).

| # | Punt | Status |
|---|------|--------|
| M1 | **Testsuite** | ✅ Alle 294 tests slagen op macOS (158 s). |
| M2 | **Starten, kaart en alle zes de views** | ✅ Start zonder fouten, venster na 8,5 s. Kaart, Banden, Console, Sats, Luisteren, Ruimte en Instellingen werken en zijn scherp op Retina. |
| M3 | **Geen geluid** | ✅ Fase 2: op macOS/Linux dezelfde WAV-toon via `afplay` (mac) of `paplay`/`pw-play`/`aplay` (Linux), op de achtergrond, max. 4 tegelijk. Windows ongewijzigd. Getest op de Mac: tonen hoorbaar. |
| M4 | **Instellingen in de .app** | ✅ Fase 2: gebouwde app op macOS → `~/Library/Application Support/HAMIOS6`, Linux → `~/.local/share/HAMIOS6` (of `$XDG_DATA_HOME`). Windows en draaien vanuit de broncode ongewijzigd. |
| M5 | **Antenna Designer** | ✅ Fase 2: menu-item alleen als `tools/HAM_Antenna_Designer` voor dit systeem bestaat; Windows ongewijzigd. ✅ Fase 6: wordt nu voor mac/Linux/RPi meegebouwd (vanaf de volgende release). |
| M6 | **Font "Segoe UI" ontbreekt** | ⚠️ Geaccepteerd (~0,5 s extra opstarttijd op mac/Linux). Font-substitutie geprobeerd: helpt niet, Qt zoekt toch. Echte oplossing: Inter/JetBrains Mono meeleveren (staat al als voorkeur in `hud/style.py`) én de vaste `QFont("Segoe UI")` in de v5-modules vervangen. Later, geen prio. |
| M7 | **Banden → "Banden nu": rijen vallen over elkaar** | ✅ Gecontroleerd (30-11) op Windows bij 1440×900 en 125 % schaal, EN en NL: rijen staan netjes, geen overlap. Alleen op de Mac gezien; daar is het venster lager (menubalk, Dock). Opnieuw bekijken op de Mac met PySide6 6.11 (zie M20). |
| M8 | **Console: invoer "Typ MHz/kHz" valt over de LSB-knop** | ✅ Opgelost (30-11). Ook op Windows bij 1440×900: de regel stappen + invoer + modes had vaste breedtes (> 650 px) en paste niet in de middenkolom. Knoppen en invoerveld mogen nu krimpen (stappen 54→40, modes 48→38, invoer 130→90 px; volledige tekst als tooltip). Op een groot scherm gelijk. |
| M9 | **Luisteren → EiBi-filterregel te krap** | ✅ Opgelost (30-11). Ook op Windows: zoekveld was vast 320 px. Nu 160–320 px; keuzelijsten min. 100 px (Band 120 px, "Alle banden" past). |
| M10 | **Ruimte → Grafieken: tabs afgekapt** | ✅ Opgelost (30-11). Alleen in het Nederlands: "Zongeschiedenis"/"Bandgeschiedenis" → "Zonhistorie"/"Bandhistorie", tabs iets minder ruimte (padding 10→8 px). Alle vijf passen bij 1440×900. |
| M11 | **Sneltoetshint "Ctrl K"** | ✅ Fase 2: zoekveld toont op macOS "⌘K", elders "Ctrl K". (Help-tekst noemt nog Ctrl K; Qt zet de toets op de Mac zelf om.) |
| M12 | **Seriële poorten** | ✅ pyserial toont op macOS alleen `/dev/cu.*`. Fase 2: voorbeeld in Instellingen per systeem (COM3 / `/dev/cu.usbserial-…` / `/dev/ttyUSB0`). |
| M13 | **Python-versie** | ✅ **3.14** voor alle platformen (29-11; eerst 3.11 besloten, herzien). Windows: omgeving `C:\Users\fvdij\venvs\hamios6-py314`, alle tests groen, EXE gebouwd en getest; `requirements-build.txt` gepind met `pip freeze`. Meegenomen: `tzdata` toegevoegd (zonder geen tijdzones op Windows), `h3` optioneel in de spec (timezonefinder 9), drie AppDir-tests faalden op Windows (zetten alleen `HOME`, Windows gebruikt `USERPROFILE`), ongeldige escape `\H` in `_appdir.py`. Mac: nog een 3.14-omgeving maken en de tests draaien. |

## Multiplatform fase 3–4 (29-11-2026)

| # | Punt | Status |
|---|------|--------|
| M14 | **HTTPS faalt in gebouwde mac-app** | ✅ Opgelost: certifi + runtime hook `packaging/rthook_ssl_certs.py` (geen wijziging in HAMIOS-code). CI controleert het bij elke build. |
| M15 | **Raspberry Pi: welke OS-versie** | ⚠️ Alleen 64-bit Raspberry Pi OS 13 "Trixie" of nieuwer (PySide6 arm64 vraagt glibc 2.39+). Op de site vermelden. Nog testen op een echte Pi 4/5: later, zodra er een Pi beschikbaar is. |
| M16 | **`pyi_splash`-traceback op macOS/Linux** | ✅ Opgelost (30-11). `pyi_splash` wordt alleen nog geïmporteerd als de bootloader het plaatje echt toont (`_PYI_SPLASH_IPC`, bij het starten vastgelegd: pyi_splash haalt die variabele zelf weg). Windows-EXE getest: het plaatje sluit gewoon. Test in `tests/test_multiplatform.py`. |
| M17 | **Windows-testjob faalde één keer zonder melding** | ✅ Opgelost (30-11), zelfde oorzaak als #35: achtergrondthreads die verdwenen terwijl ze liepen (`modules/qthreads.py`, alle 21 plekken). CI groen op alle vijf de platformen. |
| M18 | **Gebouwde mac-app op een andere Mac testen** | ➖ Vervallen (30-11): geen tweede Mac beschikbaar. De Gatekeeper-tekst op de site blijft zoals hij is. |
| M19 | **Mac: TLE's downloaden lukte niet** | ✅ Opgelost (29-11). Geen fout in de release: een proefbuild zonder certificaten (15:30) gebruikte de echte map `~/Library/Application Support/HAMIOS6`. Daardoor stonden SatNOGS en AMSAT 1 uur en CelesTrak 24 uur op wacht (`hamios_tle_meta.json`). Bestand gewist, daarna in de vrijgegeven 6.0.7-app getest: SatNOGS en AMSAT OK, log zonder fouten. Les: proefbuilds altijd met `HAMIOS6_HOME` op een tijdelijke map starten. CelesTrak gaf vanaf deze Mac een timeout (derde bron, niet nodig). |
| M20 | **PySide6 6.12: getallen in spinboxen onzichtbaar, vinkjes overlappen** | ✅ Opgelost (30-11) door PySide6 terug te zetten naar **6.11.0** (`requirements-build.txt`). Regressie in 6.12 (kwam mee met de overstap naar Python 3.14): een QSpinBox met een rand of padding in de stylesheet krijgt een tekstveld van 1–15 px, dus o.a. de baanuren in het Sats-lagenpaneel waren leeg; en vinkjes werden te smal gemeten, waardoor in het Lagenpaneel tekst en vinkjes overlapten. Gemeten: 6.11 → tekstveld 42–56 px, 6.12 → 1–15 px. 6.11 heeft abi3-wheels voor Python 3.14 op alle platformen (Linux x86_64 glibc 2.34+, arm64 2.39+). De 6.0.7-downloads voor mac/Linux waren met 6.12 gebouwd; vervangen door **6.0.8** (30-11). Mac: omgeving opnieuw maken met `requirements-build.txt`. Bij een volgende PySide6-versie eerst deze punten controleren. |
| M21 | **Linux: uitklaplijsten wit, tekst onleesbaar (Sats → Doppler)** | ✅ Opgelost (30-11). `hud/hudify.py` gaf de uitklaplijst van een keuzelijst de doorzichtige tabelstijl; op Linux ligt dat venster op wit. Uitklaplijsten krijgen nu een eigen donkere stijl (`POPUP_QSS`), geldt voor alle ingebouwde v5-panelen. Getest in WSL: leesbaar. Test in `tests/test_hudify.py`. |
| M22 | **Linux-desktop testen** | ✅ Getest (30-11) in WSL2 (Ubuntu 24.04, WSLg, X11) met een CI-AppImage van de nieuwste code (testtag, geen release): start goed, geen fouten in de log; daarbij M21 gevonden en opgelost. Nodig op Ubuntu: `libxcb-cursor0` en `libxkbcommon-x11-0` (vermelden op de site). Wayland (`QT_QPA_PLATFORM=wayland`) en een echte Linux-pc nog niet apart gecontroleerd. |
