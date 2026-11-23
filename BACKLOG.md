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
| 11 | **Twee startschermen sluiten nog niet naadloos aan** | In de EXE verspringt het beeld nog bij de wissel van het bootloader-plaatje (`splash_boot.png`, Tk via PyInstaller `Splash`) naar het Qt-opstartscherm (`hud/splash.py`). Al gedaan: zelfde maat bij schermschaal ≠ 100 % (`ScaledSplashHost`, schaal 1/dpr) en zelfde plek (`place_like_boot`: Tk-som op het hele scherm, fysieke pixels). Nog uitzoeken in de echte EXE (alleen daar zichtbaar): screen-captures vlak vóór en na `close_boot_splash()` vergelijken (positie, maat, inhoud/tekstregel, ronde hoeken/transparantie, vervaagde kaart). Alternatieven: Tk-plaatje pas sluiten nadat het Qt-scherm echt getekend is; of de bootloader-splash weglaten en alleen het Qt-scherm houden. |
| 12 | **Programma hangt bij het wisselen van taal** | Gemeld 23-11 (v6.0.1-beta). Nog uitzoeken: in welk scherm gewisseld (Instellingen → Algemeen?), hangt het echt (niet meer reageren) of duurt het lang, en wat staat er in `config/hamios6.log`. Vermoedelijk wordt bij een taalwissel de hele HUD opnieuw opgebouwd (alle zes schermen, sheets, v5-onderdelen) terwijl threads/timers nog signalen sturen naar oude widgets, of de wissel draait op de hoofdthread met netwerk-/kaartwerk. Reproduceren met een test die `set_language` + de herbouw aanroept en de tijd meet. |
| 13 | **Betere, uitgebreidere en geïllustreerde Help** | Wens 23-11: Help (F1 / ?-knop) uitbreiden met plaatjes. Per scherm (Kaart, Banden, Console, Sats, Luisteren, Ruimte) een schermafdruk met genummerde aanwijzingen en uitleg per onderdeel; ook Lagen-paneel, Overzicht, CAT-balk, meldingen, instellingen en de update-knop. Beide talen (EN/NL). Schermafdrukken automatisch maken met een script (zoals de site-screenshots), zodat ze bij elke release opnieuw kunnen; meeleveren in de EXE (spec `datas`). Nu: `hud/help6.py` (alleen tekst, HTML). |
| 4 | **Console → Selected doet niets** | Nog open (zie boven): opnieuw testen met `config/hamios6.log`. |
| 9 | **Wereldkaart nog scherper** | Nog open, optioneel (zie boven). |
