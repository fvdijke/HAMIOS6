# HAMIOS 6 — backlog

Punten uit het testen van de bèta-EXE (23-11-2026).

| # | Punt | Status |
|---|------|--------|
| 1 | **Exit-knop (rood)** ontbreekt | ✅ Rode aan/uit-knop rechts in de bovenbalk (naast het tandwiel). |
| 2 | **Vinkjes in Lagen slecht zichtbaar** | ✅ Eigen HUD-vinkje (`hud/checks.py`): lichte rand, oranje met donker ✓ als aan. |
| 3 | **Landprefix: mouse-over toont niets** | ✅ Oorzaak: de schermcontainer boven de kaart ving alle muis-acties af (ook klikken/zoomen op de kaart). Container krijgt nu het masker van het scherm; test toegevoegd. |
| 4 | **Console → Selected doet niets** | 🔍 Klik op een rij doet bij Frank niets; in tests (ook met echte spots, op elke plek in de rij) werkt het wel. De EXE schrijft nu fouten en elke klik naar `config/hamios6.log` — opnieuw testen en het log bekijken. |
| 5 | **Check for updates werkt niet** | ✅ version.json staat nu op https://hamios.space/hamios6/version.json (repo blijft privé); de app kijkt daar. |
| 6 | **Alle vinkjes hetzelfde als in Lagen** | ✅ Eén stijl app-breed: Lagen, Instellingen, sheets (Satellieten beheren), v5-lijsten, keuzerondjes. |
| 7 | **Propagatie-overzicht als pop-up in het dock** | ✅ Knop Overzicht in het dock (op elk scherm) opent het v5-overzicht als glazen pop-up; de dubbele subweergave op Banden is weg. |

## Volgende sessie (na v6.0.0-beta update, 23-11-2026)

| # | Punt | Aantekening |
|---|------|-------------|
| 8 | **Console: kaart in de beam-weergave** | ✅ Gedaan (23-11): azimutale kaart rond de QTH in de HUD-kaartstijl onder de roos, landnamen bij de open richtingen, stations als stipjes. — Oorspronkelijk: onder de kompasroos een azimutale (equidistante) wereldkaart vanuit de QTH, zodat te zien is naar welke landen de open richtingen en de antennebundel wijzen. Bron: de v5-AzimuthalWidget rendert die projectie al; die afbeelding als achtergrond in BeamSectorView, sectoren/bundel/doel erboven. |
| 9 | **Wereldkaart nog scherper (optioneel)** | Origineel 12000×6000 (20 MB) bij Wikimedia; vraagt een kaartbeeld groter dan de 4096-px scene. Voorlopig niet nodig (gebruiker, 23-11). |
| 10 | **Tag v6.0.0-beta** | ✅ Verplaatst naar de commit waarvan de gepubliceerde EXE gebouwd is. |

## Open na v6.0.1-beta (23-11-2026)

| # | Punt | Aantekening |
|---|------|-------------|
| 11 | **Twee startschermen sluiten nog niet naadloos aan** | ✅ Opgelost (24-11). Gefilmd in de echte EXE: PyInstaller verkleinde het plaatje tot max. 760×480 en Windows rekte het (Tk is niet DPI-bewust) 125 % op → 950 px i.p.v. 1125 px; magenta-transparantie gaf roze hoekjes; inhoud was een oude 6.0.0-afbeelding. Nu: `max_img_size` ruim (geen verkleining), Qt-scherm in dezelfde logische maat en op dezelfde (logische) plek als Tk (`place_like_boot`), `splash_boot.png` wordt bij elke build gemaakt van het echte opstartscherm (`make_boot_splash.py`: vaste delen op exact dezelfde plek, taal-/tijdafhankelijke delen verschijnen pas bij de wissel, hoekpixels dicht of doorzichtig). Film na de fix: kaart pixel-gelijk, niets verschuift. |
| 12 | **Programma hangt bij het wisselen van taal** | ✅ Opgelost (24-11). Oorzaak: de vraag 'opnieuw starten?' was een los Windows-venster (QMessageBox) dat al bij de klik op het taalrondje kwam en achter het HAMIOS-venster kon vallen → HAMIOS wachtte onzichtbaar. Nu een HUD-sheet ná het sluiten van Instellingen (Nu herstarten / Later), één keer per taal, niet als je terugzet naar de starttaal. Herstart zelf in de EXE getest: nieuw proces binnen 3 s in de nieuwe taal. Ook het NL-rondje werd nooit teruggezet ('ne' ≠ 'nl'). |
| 13 | **Betere, uitgebreidere en geïllustreerde Help** | ✅ Gedaan (24-11). 8 afbeeldingen per taal (venster, Kaart, Lagen, Banden, Console, Sats, Luisteren, Ruimte) met genummerde markeringen en genummerde uitleg eronder; tekst in `hud/help6.FIGURES`, afbeeldingen in `hud/help_img/<taal>/` via `make_help_images.py` (live gegevens, ~1 min per taal; opnieuw draaien als het uiterlijk verandert). Test bewaakt dat elke markering een onderdeel heeft. Meegenomen: 'Afstemmen'-knoppen in de briefing en de NL CAT-tekst pasten niet. |
| 4 | **Console → Selected doet niets** | Niet meer te reproduceren (24-11): echte hit-test op alle rijen (ook na wisselen vanaf Kaart/Sats/Banden) en klik via het venster werken. Waarschijnlijk opgelost door de maskerfix (#3). Graag bevestigen in de nieuwe bèta; elke klik staat in `config/hamios6.log`. |
| 9 | **Wereldkaart nog scherper** | ✅ Gedaan (24-11): detailniveaus zoals online kaarten (`hud/map_detail.py`). Niveau 1 = 8192 px, niveau 2 = 16384 px, tegels van 512 px; pas bij ver inzoomen, alleen de zichtbare tegels, async geladen (cache 72 tegels). De eerste keer per stijl: origineel downloaden (NASA Blue Marble 24000 px 20 MB, nachtlichten 8 MB, SRTM-reliëf 6 MB) en tegels maken in de achtergrond (~15 s; melding onder de bel), in config/maps/detail (5–16 MB per stijl). Nacht, grijze lijn, propagatie, D-RAP en aurora worden over de tegels getekend. Uit te zetten: Instellingen → Kaart → Scherpere kaart bij inzoomen. |

## Multiplatform fase 1: macOS-test (29-11-2026)

Getest op de MacBook (Intel i7, macOS 15.7, 2880×1800 Retina), vanuit de broncode met Python 3.11.17, PySide6 6.12.0 en numpy 2.4.6.
Schermafbeeldingen staan in `docs/fase1-macos/`. Linux en Raspberry Pi zijn nog niet getest (geen VM/Pi beschikbaar), dat volgt in CI (fase 4) of in een VM.

| # | Punt | Status |
|---|------|--------|
| M1 | **Testsuite** | ✅ Alle 294 tests slagen op macOS (158 s). |
| M2 | **Starten, kaart en alle zes de views** | ✅ Start zonder fouten, venster na 8,5 s. Kaart, Banden, Console, Sats, Luisteren, Ruimte en Instellingen werken en zijn scherp op Retina. |
| M3 | **Geen geluid** | ✅ Fase 2: op macOS/Linux dezelfde WAV-toon via `afplay` (mac) of `paplay`/`pw-play`/`aplay` (Linux), op de achtergrond, max. 4 tegelijk. Windows ongewijzigd. Getest op de Mac: tonen hoorbaar. |
| M4 | **Instellingen in de .app** | ✅ Fase 2: gebouwde app op macOS → `~/Library/Application Support/HAMIOS6`, Linux → `~/.local/share/HAMIOS6` (of `$XDG_DATA_HOME`). Windows en draaien vanuit de broncode ongewijzigd. |
| M5 | **Antenna Designer** | ✅ Fase 2: menu-item alleen als `tools/HAM_Antenna_Designer` voor dit systeem bestaat; Windows ongewijzigd. Porten: fase 6. |
| M6 | **Font "Segoe UI" ontbreekt** | ⚠️ Geaccepteerd (~0,5 s extra opstarttijd op mac/Linux). Font-substitutie geprobeerd: helpt niet, Qt zoekt toch. Echte oplossing: Inter/JetBrains Mono meeleveren (staat al als voorkeur in `hud/style.py`) én de vaste `QFont("Segoe UI")` in de v5-modules vervangen. Later, geen prio. |
| M7 | **Banden → "Banden nu": rijen vallen over elkaar** | ⚠️ Bij 1440×900 (scherm van deze Mac) zijn de rijen samengeperst; statuslabels overlappen. Eerst controleren op Windows bij dezelfde venstergrootte: waarschijnlijk geen mac-probleem maar een klein scherm. |
| M8 | **Console: invoer "Typ MHz/kHz" valt over de LSB-knop** | ⚠️ Zelfde vraag: venstergrootte of fontbreedte? Vergelijken met Windows bij 1440×900. |
| M9 | **Luisteren → EiBi-filterregel te krap** | ⚠️ Placeholder "Station, frequentie of taal" loopt onder het label "Band". |
| M10 | **Ruimte → Grafieken: tabs afgekapt** | ⚠️ "…ongeschieden" / "…ndgeschieden" passen niet. |
| M11 | **Sneltoetshint "Ctrl K"** | ✅ Fase 2: zoekveld toont op macOS "⌘K", elders "Ctrl K". (Help-tekst noemt nog Ctrl K; Qt zet de toets op de Mac zelf om.) |
| M12 | **Seriële poorten** | ✅ pyserial toont op macOS alleen `/dev/cu.*`. Fase 2: voorbeeld in Instellingen per systeem (COM3 / `/dev/cu.usbserial-…` / `/dev/ttyUSB0`). |
| M13 | **Python-versie** | ✅ **3.14** voor alle platformen (29-11; eerst 3.11 besloten, herzien). Windows: omgeving `C:\Users\fvdij\venvs\hamios6-py314`, alle tests groen, EXE gebouwd en getest; `requirements-build.txt` gepind met `pip freeze`. Meegenomen: `tzdata` toegevoegd (zonder geen tijdzones op Windows), `h3` optioneel in de spec (timezonefinder 9), drie AppDir-tests faalden op Windows (zetten alleen `HOME`, Windows gebruikt `USERPROFILE`), ongeldige escape `\H` in `_appdir.py`. Mac: nog een 3.14-omgeving maken en de tests draaien. |
