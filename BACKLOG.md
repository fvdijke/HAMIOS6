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
