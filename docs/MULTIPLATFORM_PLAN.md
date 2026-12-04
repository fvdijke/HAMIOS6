# HAMIOS 6 multiplatform: gefaseerd plan

Doel: HAMIOS 6 ook op **macOS** en **Linux** naast de bestaande Windows-EXE. Eén codebasis:
een wijziging wordt één keer gecommit en bij een release voor alle platformen gebouwd en
gepubliceerd. Elke download heeft een eigen teller, plus een totaal.

Status (04-12-2026): fase 0 t/m 6 uitgevoerd. HAMIOS **6.0.11** staat voor vijf platformen in `fvdijke/HAMIOS` (6.0.8 was de eerste release volgens de nieuwe werkwijze: tag → CI → Windows-EXE → website, zie "Release 6.0.8" onder fase 4; 6.0.9 t/m 6.0.11 op dezelfde manier); de website toont vijf downloads met tellers. Nog open: zie onderaan fase 4 en 5 en `BACKLOG.md` (M15 Raspberry Pi, later; M18 vervallen; Linux-desktop getest in WSL2 op 30-11, zie M22).

## Besluiten (29-11-2026)

| # | Vraag | Besluit | Gevolg voor het plan |
|---|---|---|---|
| 1 | Platformen | **Alles:** Windows x64, macOS Apple Silicon, macOS Intel, Linux x86_64, Raspberry Pi (Linux ARM64) | Vijf builds per release, Intel-mac en RPi zitten nu in fase 3/4 (niet meer optioneel) |
| 2 | Apple Developer ID | **Nee** | Mac-app is alleen ad-hoc gesigneerd; gebruikers moeten één keer "Toch openen" doen. Duidelijke uitleg op de site is nodig |
| 3 | Windows-EXE | **Blijft lokaal gebouwd** | CI bouwt alleen mac/Linux/RPi. Een klein script `tools/release_windows.ps1` (nieuw) uploadt de lokale EXE naar dezelfde release |
| 4 | Repo publiek | **Ja**, `HAMIOS6` mag publiek | Actions-minuten gratis (ook mac en ARM). Releases kunnen in `HAMIOS6` zelf. Vóór publiek maken: geheimen-scan (fase 0) |
| 5 | Linux-formaat | **AppImage** (zie uitleg hieronder) | Eén bestand per architectuur: x86_64 en aarch64 |
| 6 | Antenna Designer | **Ook porten, geen prio** | Fase 6; tot die tijd knop verborgen op mac/Linux |
| 7 | Website | **Claude past aan, als allerlaatste** | Fase 5 wordt de laatste fase |
| 8 | Python | **3.14 voor alle platformen, met PySide6 6.11.0** (6.12 heeft een stylesheet-regressie, zie BACKLOG M20); (29-11-2026; eerst 3.11 besloten, herzien: 3.11 krijgt maar tot okt. 2027 updates, 3.14 tot 2030; de Windows-build gebruikte 3.10, dat is EOL) | CI gebruikt 3.14. ✅ Windows: omgeving `C:\Users\fvdij\venvs\hamios6-py314`, tests groen, EXE gebouwd en getest; `pip freeze` daarvan pint `requirements-build.txt`. Teksten `py -3.14` in README en scripts |

**Wat is een AppImage?** Eén bestand (`HAMIOS6-linux-x86_64.AppImage`) dat het hele programma
bevat, net als de `.exe` op Windows. Downloaden, `chmod +x` (of in de bestandsbeheerder
"uitvoerbaar maken") en dubbelklikken. Geen installatie en geen root nodig, en het werkt op
vrijwel elke distributie (Ubuntu, Mint, Fedora, Raspberry Pi OS). Alternatieven zoals `.deb`
(alleen Debian/Ubuntu) of Flatpak (via een appstore, meer gedoe) zijn niet nodig.

**Publiek maken: let op.** Een eerste snelle scan van de git-geschiedenis op API-sleutels en
tokens vond niets. In fase 0 nog een volledige scan met `gitleaks`, en controleren van
`config/*.json` en het auteurs-e-mailadres in de commits (wordt zichtbaar). Wordt de repo
publiek, dan kunnen de releases ook in `HAMIOS6` zelf staan in plaats van in `HAMIOS`. Voorstel:
**releases in `fvdijke/HAMIOS` houden**, want de bestaande tellers en links wijzen daarheen.

---

## 1. Uitgangssituatie (onderzocht op 29-11-2026)

| Onderdeel | Nu |
|---|---|
| GUI | PySide6 (Qt 6): draait al op Windows, macOS en Linux. Grootste voordeel. |
| Overige libs | numpy, pyserial, websocket-client, timezonefinder/h3, cffi: alle drie de platformen hebben wheels. |
| Build | `HAMIOS6.spec` (PyInstaller, één EXE met Tk-bootsplash), lokaal gebouwd op Windows uit een `git archive`. |
| Publicatie | `HAMIOS6.exe` als asset bij een release in de **publieke** repo `fvdijke/HAMIOS` (tag `v6.0.x-beta`). Code-repo `fvdijke/HAMIOS6` is **privé**. |
| Update-check | `https://hamios.space/hamios6/version.json`: platform-onafhankelijk, kan zo blijven. |
| Downloadteller | Website (privé repo `Hamios-Website`) telt `download_count` van GitHub-assets die met `HAMIOS6` beginnen en op `.exe` eindigen, plus kliks via `counter_beta.php`. |
| Tests | `run_tests.py` + ~40 testbestanden: kunnen ook in CI op alle platformen draaien. |

### Windows-specifieke plekken in de code

Weinig, en goed afgebakend:

| Plek | Probleem op macOS/Linux | Ernst |
|---|---|---|
| `modules/_appdir.py` | Bevroren app schrijft config naast het programma. Op macOS is dat *in* de `.app`-bundel (breekt de handtekening, weg bij een update). Op Linux (AppImage) is die map alleen-lezen en de fallback `%LOCALAPPDATA%` bestaat niet, dan wordt het `~/HAMIOS6`. | **Moet** aangepast worden |
| `modules/sound.py`, `modules/settings_dialog.py:1749` | `winsound` bestaat niet, dus **geen meldingsgeluiden** (stil, geen crash). | Moet aangepast worden |
| `hud/window.py:392`, `modules/mainwindow.py:1088` | Start `tools/HAM_Antenna_Designer.exe`: werkt niet op macOS/Linux (nette foutmelding). | Knop verbergen of tool ook bouwen |
| `HAMIOS6.spec` → `Splash(...)` | PyInstaller-bootsplash wordt **niet ondersteund op macOS**. | Eigen spec per platform |
| `hud/v5_import.py` | Zoekt v5 alleen in `%LOCALAPPDATA%`. v5 bestond alleen op Windows. | Geen actie nodig |
| Fonts (`Segoe UI`, `Consolas`) | Qt valt terug op het systeemfont. `hud/style.py` heeft al fallbacklijsten. Oude `modules/`-dialogen kunnen andere tekstbreedtes krijgen. | Visueel testen |
| `settings_dialog.py:1935` (COM-poorten via winreg) | Alleen voor Windows bedoeld, `serial.tools.list_ports` geeft op mac/Linux `/dev/tty.*` / `/dev/ttyUSB*`. | Controleren |
| `hud/coast.py` (ctypes snelle polygonen) | Heeft al een zelftest met terugval (`_pick_poly_builder`). | Testen |
| `worldmap_eq*.jpg` | Staan in `.gitignore` maar zijn nodig voor de build, dus een CI-build vindt ze niet. | Toevoegen aan git (1,7 MB) of in CI downloaden |

Conclusie: **zo'n 95% van de code kan ongewijzigd blijven.** De nodige wijzigingen zijn klein en
per platform afgeschermd (`if sys.platform == "darwin"` …), zodat Windows exact hetzelfde blijft.

---

## 2. Wat je nodig hebt

| Nodig | Waarvoor | Kosten |
|---|---|---|
| Je Mac (heb je) | Testen op macOS, eventueel lokaal bouwen | — |
| Linux-testomgeving | VM (UTM op de Mac, Ubuntu 24.04 ARM of x86) of een oude pc | gratis |
| GitHub Actions | Automatisch bouwen voor Windows + macOS + Linux | Privé repo: 2000 gratis min/mnd, **macOS-minuten tellen ×10**, Windows ×2 (actuele tarieven nakijken). Per release ca. 10 min mac (= 100) + 10 Win (= 20) + 8 Linux, dus genoeg voor ~10–15 releases/mnd. |
| Fine-grained GitHub token (secret) | CI in privé `HAMIOS6` mag releases maken in publieke `HAMIOS` | gratis |
| *Optioneel:* Apple Developer ID | Signeren + notariseren, zodat macOS geen "kan niet worden geopend" geeft | $99/jaar |
| *Optioneel:* Windows-codesigning | SmartScreen-waarschuwing weg (los van dit plan) | €€ |
| `.icns`-icoon (mac) en `.png` 256/512 (Linux) | App-iconen | uit `HAMIOS_LOGO.png` te maken |

---

## 3. Doelresultaat per release

Eén GitHub-release `v6.x.y-beta` in `fvdijke/HAMIOS` met:

| Asset | Platform |
|---|---|
| `HAMIOS6.exe` | Windows 10/11 x64. **Naam blijft gelijk**, zodat bestaande links en de teller blijven werken. |
| `HAMIOS6-macOS-arm64.dmg` | Mac met Apple Silicon (M1–M5) |
| `HAMIOS6-macOS-intel.dmg` | Intel-Mac |
| `HAMIOS6-linux-x86_64.AppImage` | Linux 64-bit (Ubuntu 22.04+ / Fedora / Mint …) |
| `HAMIOS6-linux-arm64.AppImage` | Raspberry Pi 4/5 met 64-bit Raspberry Pi OS (Bookworm+) |

CI-runners (gratis bij een publieke repo): `macos-latest` (arm64), `macos-15-intel` (Intel; GitHub
stopt hier naar verwachting in 2027 mee, daarna Intel-build op een eigen Intel-Mac of laten
vallen), `ubuntu-22.04` (x86_64) en `ubuntu-22.04-arm` (RPi).

Let op RPi: 32-bit Raspberry Pi OS wordt **niet** ondersteund (PySide6 heeft geen 32-bit ARM-
wheels). Een Pi 3 of ouder is waarschijnlijk te traag voor de kaart. Op een Pi 4/5 testen in fase 1.

Downloadtellers: GitHub houdt al **per asset** een `download_count` bij. De website telt per
platform (filter op assetnaam) en toont het totaal = som. De bestaande `counter_beta.php` krijgt
een parameter `?platform=win|mac|linux` voor de klik-tellingen.

---

## 4. Fasen

Elke fase is los uit te voeren en af te ronden. Windows blijft in elke fase werken zoals nu.

### Fase 0: Beslissingen en voorbereiding (½ dag)
- ✅ Open vragen beantwoord (zie Besluiten).
- Python-versie en pakketversies van de Windows-build vastleggen (`py --version`, `pip freeze`).
- Geheimen-scan (`gitleaks`) en daarna de repo `HAMIOS6` publiek zetten (doe jij, in de
  GitHub-instellingen).
- Een Raspberry Pi 4/5 met 64-bit Raspberry Pi OS klaarzetten voor fase 1.
- Leg vast welke Python-versie de Windows-EXE gebruikt. CI gebruikt exact dezelfde, met gepinde
  versies van PySide6 en de andere libs (nieuw bestand `requirements-build.txt`).
- Voeg `.gitattributes` toe (`* text=auto`, `*.jpg *.png *.ico *.exe binary`), zodat Windows-CRLF en
  mac-LF niet door elkaar lopen. Belangrijk nu je op twee systemen werkt.
- **Bouwen niet vanuit de OneDrive-map.** OneDrive op de Mac zet bestandsdatums om en haalt
  bestanden op aanvraag op (git ziet nu *alle* bestanden als gewijzigd en `git diff` is erg traag).
  Werk in een kloon buiten OneDrive, bv. `~/dev/HAMIOS6`, of laat CI bouwen.

**Klaar als:** vragen beantwoord, `requirements-build.txt` en `.gitattributes` staan in de repo.

**Resultaat fase 0 (29-11-2026):**
- ✅ Geheimen-scan van alle 31 commits (alle branches en tags, kopie van GitHub, buiten
  OneDrive): **geen** API-sleutels, tokens, wachtwoorden of privésleutels gevonden. Er staan geen
  persoonlijke paden of config-/logbestanden met eigen gegevens in de geschiedenis. De
  standaard-QTH is `JO22` / 52,0 N 5,0 O, de roepnaam is leeg.
- ⚠️ Zichtbaar na publiek maken: het auteursadres `fvdijke@casema.nl` in elke commit, en
  `hamios.space/feedback.php` en `counter_beta.php` (die zitten nu ook al in de EXE).
  Liever een ander adres? Dan voor nieuwe commits een GitHub-`noreply`-adres instellen. Oude
  commits herschrijven kan, maar is ingrijpend en meestal niet de moeite.
- ✅ Regeleinden: alle tekstbestanden staan in git al met LF. `.gitattributes` toegevoegd
  (`text=auto`, scripts `.sh`/`.yml` altijd LF, `.ps1` CRLF, afbeeldingen/EXE binair). Bestaande
  bestanden veranderen daardoor niet.
- ✅ `requirements-build.txt` toegevoegd: PySide6, numpy, pyserial, websocket-client,
  timezonefinder, pyinstaller. Dat zijn alle externe imports. Nog vastpinnen met `pip freeze` van Windows.
- ✅ Windows-versies vastgelegd (Python 3.14.4, `pip freeze`) in `requirements-build.txt`.
- ⏳ Nog door Frank: repo `HAMIOS6` publiek zetten
  (Settings → General → Change visibility), en een Raspberry Pi 4/5 met 64-bit OS klaarzetten.

### Fase 1: Draait het op macOS en Linux vanuit de broncode? (1 dag, geen codewijzigingen)
- Mac: `python3 -m venv .venv && pip install -r requirements-build.txt && python HAMIOS6.py`.
- `python run_tests.py` op de Mac en in de Linux-VM (headless: `QT_QPA_PLATFORM=offscreen`).
- Alles langslopen en een lijst maken: kaart, alle zes de views, CAT via flrig/rigctld en via
  USB-serieel (`/dev/tty.usbserial-*`), rotor, geluiden, splash, taal wisselen + herstart,
  fonts/afkapping, Retina-scherpte, venster maximaliseren, sneltoetsen (Ctrl wordt ⌘ op mac).
- Linux: zowel **X11 als Wayland** testen. Splash-positionering (`place_like_boot`) en het
  verplaatsen van frameless vensters werken onder Wayland anders.

**Klaar als:** er een lijst met bevindingen in `BACKLOG.md` staat. Dat is de invoer voor fase 2.

**Resultaat fase 1, macOS (29-11-2026):** zie `BACKLOG.md` (M1–M13) en `docs/fase1-macos/`.
- ✅ HAMIOS draait op macOS (Intel), alle 294 tests slagen, alle views werken, scherp op Retina.
- ❌ Bevestigd voor fase 2: geen geluid, app-map, Antenna Designer.
- ⚠️ Kleine lay-outpunten bij 1440×900 (Banden-tabel, Console-invoer, EiBi-filters, Grafieken-tabs).
  Eerst op Windows bij dezelfde venstergrootte vergelijken: waarschijnlijk geen mac-probleem.
- ✅ Python: eerst **3.11** (getest op macOS), daarna herzien naar **3.14** voor alle platformen (29-11-2026).
- ⏳ Linux x86_64 en Raspberry Pi: nog te doen (VM of Pi). De tests op Linux draaien in elk
  geval automatisch zodra CI (fase 4) staat.

### Fase 2: Minimale platform-aanpassingen (1–2 dagen)
Alleen wat echt nodig is. Elke wijziging is afgeschermd zodat Windows-gedrag gelijk blijft:
1. `modules/_appdir.py`: bevroren op macOS `~/Library/Application Support/HAMIOS6`, op Linux
   `$XDG_DATA_HOME/HAMIOS6` (standaard `~/.local/share/HAMIOS6`). De Windows-tak blijft ongewijzigd.
2. `modules/sound.py`: als `winsound` ontbreekt, dezelfde WAV (`_tone_wav` bestaat al) afspelen
   via Qt (`QSoundEffect` uit QtMultimedia) of `afplay`/`paplay`. `settings_dialog.py:1749` laten
   doorverwijzen naar `play_beep`.
3. Antenna Designer: knop alleen tonen als het programma voor dit platform bestaat. Later
   eventueel ook voor mac/Linux bouwen (`ham-antenna-designer` is een eigen publieke repo).
4. Bevindingen uit fase 1 (fonts, poorten, Wayland).
5. Tests: platform-specifieke tests markeren met `skipUnless(sys.platform == "win32")`.

**Klaar als:** `run_tests.py` op alle drie de platformen groen is en de app op mac + Linux
vanuit de broncode goed draait.

**Resultaat fase 2 (29-11-2026):** zie `BACKLOG.md` (M3–M6, M11–M13).
- ✅ App-map per systeem (`modules/_appdir.py`), geluid op mac/Linux (`modules/sound.py`,
  `modules/settings_dialog.py`), Antenna Designer-menu alleen als die er is, ⌘K-hint,
  poortvoorbeeld per systeem. Nieuwe helper `hud/osinfo.py`, tests in `tests/test_multiplatform.py`.
- ✅ Elke wijziging is afgeschermd: op Windows blijft het gedrag gelijk (ook getest).
- ⚠️ Niet gedaan: font-zoektijd (M6, geaccepteerd) en de lay-outpunten M7–M10. Die eerst
  op Windows bij 1440×900 vergelijken.
- ✅ Linux getest in CI (fase 4) en op 30-11 in WSL2/WSLg (BACKLOG M22). Windows: graag één keer de suite draaien
  (`py -3.14 run_tests.py`) en de app starten. ✅ Gedaan op Windows met Python 3.14 (29-11-2026).

### Fase 3: Packaging per platform, náást de Windows-spec (1–2 dagen)
Nieuwe bestanden; `HAMIOS6.spec` blijft onaangeroerd:
```
packaging/
  macos/HAMIOS6-macos.spec     # BUNDLE → HAMIOS6.app, geen Tk-splash, icon .icns, Info.plist
  macos/hamios.icns
  macos/make_dmg.sh            # create-dmg / hdiutil → HAMIOS6-macOS-arm64.dmg
  linux/HAMIOS6-linux.spec     # onedir-build (snellere start dan onefile)
  linux/hamios6.desktop
  linux/hamios6.png
  linux/make_appimage.sh       # appimagetool → HAMIOS6-linux-x86_64.AppImage
```
- mac: `Info.plist` met `NSHighResolutionCapable`, versie uit `modules/version.py`. Splash: de
  Qt-splash van HAMIOS zelf komt direct (een `.app` hoeft niet uit te pakken zoals de onefile-EXE).
- Linux: bouwen op **Ubuntu 22.04** (oude glibc = draait op meer distributies). Qt-xcb-plugins
  meenemen (`libxcb-cursor0` is een bekende ontbrekende).
- `tools/HAM_Antenna_Designer.exe` alleen in de Windows-build.

**Klaar als:** je lokaal op de Mac een `.app`/`.dmg` kunt bouwen die op een *andere* Mac start,
en een AppImage die in de Linux-VM start.

**Resultaat fase 3 (29-11-2026):**
- ✅ `packaging/macos/` (spec, `build_macos.sh`) en `packaging/linux/` (spec, `.desktop`,
  `build_appimage.sh`). `HAMIOS6.spec` (Windows) is niet aangeraakt.
- ✅ Lokaal op deze Mac (Intel) gebouwd: `HAMIOS6.app` + `HAMIOS6-macOS-intel.dmg`, ad-hoc
  ondertekend, versie 6.0.7 in Info.plist. Start, gebruikt `~/Library/Application Support/HAMIOS6`.
- ❗ Gevonden en opgelost: in de gebouwde app mislukte elke HTTPS-download
  (`CERTIFICATE_VERIFY_FAILED`): Python op macOS heeft geen eigen root-certificaten. Oplossing
  zonder HAMIOS-code te wijzigen: runtime hook `packaging/rthook_ssl_certs.py` + `certifi`.
- ⚠️ Nog niet getest op een *andere* Mac (Gatekeeper-melding bij downloaden) en niet in een
  Linux-VM; de AppImage start wel in CI (fase 4).
- Kleinigheid: `pyi_splash` print bij de mac-start een (onschuldige) traceback in stderr.

### Fase 4: CI. Eén commit, alle platformen (1–2 dagen)
Nieuw: `.github/workflows/ci.yml` en `.github/workflows/release.yml` in `fvdijke/HAMIOS6`.
- **Bij elke push naar `main`:** tests op `windows-latest`, `macos-latest` en `ubuntu-22.04`.
  Wat op één platform breekt zie je meteen.
- **Bij een tag `v6.*-beta`** (je huidige werkwijze): matrix-build van alle platformen, dan één
  job die alle assets uploadt naar een release in `fvdijke/HAMIOS` (`gh release create/upload`
  met het token-secret `HAMIOS_RELEASE_TOKEN`).
- Een check dat tag, `modules/version.py` en `version.json` gelijk zijn (zoals `test_version.py`).
- `worldmap_eq*.jpg` in git opnemen (uit `.gitignore`), anders kan CI niet bouwen.
- `version.json` op hamios.space pas bijwerken **nadat** alle assets er staan, anders meldt de
  app een update die nog niet te downloaden is. Kan als laatste CI-stap, als de website te
  scripten is, of blijft een handmatige stap.

**Release-werkwijze daarna (besluit 3: Windows lokaal):**
```
1. versie ophogen in modules/version.py + version.json
2. git commit && git tag v6.0.8-beta && git push --tags
3. CI bouwt macOS arm64 + Intel, Linux x86_64 + arm64 → (concept)release in fvdijke/HAMIOS
4. op de Windows-pc: EXE bouwen zoals nu, dan packaging\windows\release_windows.ps1 uploadt HAMIOS6.exe
   naar dezelfde release en zet hem op "gepubliceerd"
5. version.json op hamios.space bijwerken
```
De release staat als **concept** tot de Windows-EXE erbij komt. Zo ziet niemand een release
zonder Windows-versie, en de update-melding komt pas als alles er is.

**Klaar als:** een testtag (bv. `v6.0.8-rc1`, als pre-release) volledig automatisch drie
werkende downloads oplevert.

**Release 6.0.8 (30-11-2026), eerste keer volgens deze werkwijze:**
- ✅ Versie 6.0.8 in `modules/version.py`, `version.json` en `splash_boot.png` (`make_boot_splash.py`),
  310 tests groen, tag `v6.0.8-beta` op `main` = `multiplatform` (`fef839d`).
- ✅ CI: vier mac/Linux-builds groen (2–5 min), conceptrelease vanzelf.
- ✅ Windows-EXE gebouwd uit een schone `git archive` van de tag (112 MB), korte proefstart, daarna
  `release_windows.ps1` met de release notes: release vanzelf gepubliceerd toen alle vijf er stonden.
- ✅ Website: `HAMIOS6_TAG` + Windows-link naar `v6.0.8-beta`, Ubuntu-pakketten bij de Linux-uitleg,
  `version.json` als laatste geüpload. Live gecontroleerd.
- Les: `release_windows.ps1` werkte niet in Windows PowerShell 5.1 (een `—` in het bestand zonder BOM
  werd een aanhalingsteken, en stderr van `gh` brak het script af). Opgelost in `9928056`: het script
  is nu ASCII-only. Scripts voor Windows PowerShell altijd ASCII houden.
- Testbuilds vooraf (`v6.0.7-test4`, `-test5`, verwijderd) gebruikt voor de Linux-test in WSL2.

**Resultaat fase 4 (29-11-2026):**
- ✅ `ci.yml`: tests op Windows, macOS arm64 + Intel, Linux x86_64 + arm64 bij elke push naar
  `main`/`multiplatform` en bij pull requests. Alle vijf groen.
- ✅ `release.yml`: bij tag `v6.*` versiecheck, vier builds met starttest (25 s, geen
  certificaatfouten), concept-release in `fvdijke/HAMIOS`, publiceren zodra alle vijf de
  bestanden er zijn. Tags met `test` in de naam bouwen alleen (testtags daarna verwijderen).
- ✅ `packaging/windows/release_windows.ps1`: lokale `HAMIOS6.exe` aan dezelfde release toevoegen
  (maakt het concept als CI nog niet klaar is; wie als laatste klaar is, publiceert).
- ✅ Wereldkaarten staan nu in git (nodig voor CI).
- ✅ Testbuild `v6.0.7-test1`: macOS Intel (92 MB), macOS arm64 (87 MB), Linux x86_64 (127 MB)
  gebouwd en gestart.
- ❗ Linux arm64: PySide6 6.12 voor arm64 vraagt glibc 2.39+, dus de build draait op
  **Ubuntu 24.04-arm** en de AppImage werkt alleen op **Raspberry Pi OS 13 "Trixie" 64-bit** (of
  nieuwer, en andere distributies met glibc ≥ 2.39). Pi OS 12 "Bookworm" (glibc 2.36) wordt niet
  ondersteund. Linux x86_64 vraagt glibc ≥ 2.35 (Ubuntu 22.04+, Debian 12+, Fedora 36+).
- ✅ De Windows-testjob (en later ook macOS Intel) faalde af en toe zonder melding. Oorzaak: crash in achtergrondthreads (QThread) die verdwenen terwijl ze nog liepen; Qt brak dan het proces af (Windows: access violation, macOS: segfault/abort). Twee varianten: (1) een thread met een widget als Qt-ouder werd met die widget mee verwijderd (azimutale kaart, Doppler, passages, mijn signaal, propagatiekaart, EiBi- en TLE-download); (2) een thread zonder ouder werd alleen door zijn eigenaar in Python vastgehouden (DX, PSK, grafieken, kaart inkleuren, Core: TLE/EiBi/weer, scherpe-kaartdownloads, kaartstijl/kustlijnen/detailtegels). In de tests gebeurde dat steeds bij het opruimen van testvensters; lokaal elke keer na te bootsen. Opgelost (30-11-2026) in twee stappen: eerst DX/PSK (`dac7f8c`), daarna op alle 21 plekken (`54c8bc8`), nadat de CI op `main` nog in de azimutale kaart crashte. `modules/qthreads.keep_thread_alive()` maakt de thread los van zijn ouder en houdt hem vast tot hij klaar is; een te laat antwoord voor een opgeruimde laag wordt genegeerd; in de tests (`HAMIOS_OFFLINE`) gaan DX en PSK niet meer naar buiten. Vaste test: `tests/test_threads.py` (beide varianten). CI groen op alle vijf de platformen. In de app kon het in theorie ook bij het sluiten van een venster of paneel tijdens het ophalen; nu afgedekt.
- ✅ Repo publiek (29-11-2026) en secret `HAMIOS_RELEASE_TOKEN` gezet (30-11-2026; fine-grained
  token, alleen Contents read/write op `fvdijke/HAMIOS`, verloopt na de gekozen termijn: dan
  vernieuwen). Wordt voor het eerst echt gebruikt bij de volgende versie-tag.

`gh` heeft voor het pushen van workflow-bestanden het recht `workflow` nodig:
`gh auth refresh -h github.com -s workflow` (eenmalig).

### Fase 5: Website en downloadtellers (½–1 dag, repo `Hamios-Website`)
- Downloadsectie HAMIOS6: drie knoppen (Windows / macOS / Linux), eventueel automatische
  OS-detectie via `navigator.userAgent` met de juiste knop voorop.
- Teller per platform = `download_count` van de assets met die naam (filter
  `.exe` / `-macOS-` / `-linux-`) over alle `v6`-releases, plus kliks uit
  `counter_beta.php?platform=…`. **Totaal = som** van de drie.
- Huidige filter `name.startsWith('HAMIOS6') && name.endsWith('.exe')` blijft geldig voor Windows,
  dus de historische tellingen blijven kloppen.
- Per platform een korte installatie-uitleg (zie valkuilen: Gatekeeper, `chmod +x`, dialout-groep).

**Klaar als:** de site toont 3 tellers + totaal en elke knop wijst naar de nieuwste asset.

**Resultaat fase 5 (29-11-2026):** branch `hamios6-multiplatform` in `fvdijke/Hamios-Website`
(commit `6c53523`, gepusht, **nog niet gemerged en niet live**).
- ✅ Pop-up HAMIOS 6: per systeem een blok (Windows; macOS Apple Silicon / Intel; Linux PC /
  Raspberry Pi), **elke download een eigen teller** (5) plus het **totaal**.
- ✅ Teller per bestand = GitHub `download_count` over alle v6-releases + klikken op de site via
  `counter_beta.php?p=win|mac-arm64|mac-intel|linux-x86_64|linux-arm64`. Windows houdt het bestaande
  `counter_beta.txt` (historie blijft). GET zonder `p` geeft alle tellingen + totaal.
- ✅ Een knop verschijnt pas als het bestand in de release staat, dus de site is nu al veilig te
  uploaden (tot de eerste multiplatform-release alleen Windows zichtbaar).
- ✅ Per release nog maar één regel aanpassen: `HAMIOS6_TAG` in `index.html`.
- ✅ "Jouw systeem"-markering, installatie-uitleg macOS/Linux/RPi in EN en NL. Getest in de browser
  (huidige stand + gesimuleerde release met vijf bestanden, EN en NL).
- ⚠️ `counter_beta.php` niet uitgevoerd (geen PHP op de Mac): na het uploaden controleren dat de
  Windows-teller nog klopt.
- ⏳ Door Frank: branch mergen en uploaden met `upload_to_strato.py`.

**Live (29-11-2026):**
- ✅ `HAMIOS6` publiek; `multiplatform` in `main` gemerged.
- ✅ Release `v6.0.7-beta` in `fvdijke/HAMIOS` heeft nu alle vijf de downloads (EXE, 2 DMG's,
  2 AppImages; de mac/Linux-builds uit CI vanaf `main`), met een extra stuk in de release notes.
- ✅ Website-branch gemerged en geüpload (`index.html`, `style.css`, `counter_beta.php`). Live
  gecontroleerd: vijf knoppen met elk een eigen teller, totaal 32, links werken; `counter_beta.php`
  geeft alle tellingen, Windows-klikken (10) zijn behouden.
- ✅ macOS-build: `hdiutil` probeert het tot 5 keer (faalde één keer op een CI-runner).
- ✅ `HAMIOS_RELEASE_TOKEN` staat erin (30-11-2026): CI maakt voortaan zelf de release. Bij de
  volgende versie op de site alleen `HAMIOS6_TAG` aanpassen.

Volgorde (besluit 7): fase 5 zou als allerlaatste; op 29-11-2026 toch vóór fase 6 gedaan (fase 6 heeft geen prio).

### Fase 6 (geen prio): Afwerking
- Antenna Designer (`fvdijke/ham-antenna-designer`) porten en meebouwen voor mac/Linux/RPi.
- Update-melding per platform naar de juiste download laten wijzen.
- Later, als je van gedachten verandert: Apple Developer ID voor notariseren.

**Uitvoeringsvolgorde:** 0 → 1 → 2 → 3 → 4 → (6) → 5.

**Resultaat fase 6 (29-11-2026):**
- ✅ HAM Antenna Designer (Tkinter, al bijna platformonafhankelijk) wordt per mac/Linux-build gemaakt
  door `packaging/build_antenna_designer.sh` (vaste versie v3.0.1 uit `fvdijke/ham-antenna-designer`)
  en als `tools/HAM_Antenna_Designer` meegenomen (mac: mee ondertekend). Het menu-item verschijnt dan
  vanzelf (`hud/osinfo.py`). CI faalt als hij ontbreekt (`HAMIOS_REQUIRE_ANTENNA=1`).
- ✅ Lokaal getest (macOS Intel: handtekening geldig, Designer start) en in CI (testtag
  `v6.0.7-test3`, verwijderd): alle vier de builds OK, 12–27 MB groter.
- ✅ Update-melding per platform: niets nodig. De Update-knop opent hamios.space/#hamios6, en die
  markeert het systeem van de bezoeker.
- ✅ De vier mac/Linux-downloads in `v6.0.7-beta` vervangen door de builds mét Antenna Designer
  (release notes bijgewerkt). Op deze Mac geïnstalleerd uit de nieuwe DMG: start, Designer opent via
  het tandwielmenu (door Frank getest).
- Niet gedaan (besluit 2): Apple Developer ID.


---

## 5. Valkuilen

| Valkuil | Gevolg | Aanpak |
|---|---|---|
| **macOS Gatekeeper** zonder Developer ID | "HAMIOS6 kan niet worden geopend". Sinds macOS 15 werkt rechtsklik → Open niet meer, gebruikers moeten via Systeeminstellingen → Privacy en beveiliging → "Toch openen". | Uitleg op de site, of $99/jr notariseren (fase 6) |
| Config in de `.app` / alleen-lezen AppImage | Instellingen weg of niet op te slaan | Fase 2, punt 1 |
| PyInstaller bouwt **niet cross-platform** | Een mac-build kan alleen op een Mac | CI-runners per OS |
| PyInstaller-splash niet op macOS | Build faalt met de huidige spec | Aparte mac-spec |
| Apple Silicon vs Intel | arm64-build draait op Intel-Mac niet | Twee builds, of alleen arm64 |
| Linux glibc | Gebouwd op nieuwe Ubuntu draait niet op oudere distro's | Bouwen op 22.04 |
| Linux seriële poort | `Permission denied` op `/dev/ttyUSB0` | Uitleg: `sudo usermod -aG dialout $USER` |
| Linux Wayland | Venster-/splash-positie wordt genegeerd | Testen; eventueel `QT_QPA_PLATFORM=xcb` als fallback |
| macOS seriële poort | `/dev/tty.*` vs `/dev/cu.*`: `cu.` is de juiste voor uitgaand | Hint in placeholder/tooltip |
| Geen geluid (winsound) | Meldingen stil | Fase 2, punt 2 |
| GitHub Actions-minuten (privé repo) | macOS ×10 dus snel op | Alleen bouwen bij tags; tests op push. Of mac lokaal bouwen |
| OneDrive-werkmap | Trage git, valse wijzigingen, half-gesynchroniseerde builds | Kloon buiten OneDrive |
| Fonts | Tekst kan afgekapt worden in oude `modules/`-dialogen | Visueel testen in fase 1 |
| Twee bronnen van waarheid voor versie | Tag ≠ `version.py` ≠ `version.json` | CI-check |
| Update-melding vóór de assets er staan | Gebruikers klikken op een lege release | `version.json` als laatste bijwerken |

## 6. Voordelen

- Groter publiek: veel zendamateurs gebruiken macOS of Linux (o.a. Raspberry Pi in de shack).
- Vrijwel geen extra onderhoud: één codebasis, Qt doet het platformwerk.
- CI test elke commit op drie systemen, dus ook Windows-bugs worden eerder gevonden.
- Releases worden reproduceerbaar (schone build in CI, in plaats van "op mijn pc").
- Downloadtellers per platform laten zien waar je gebruikers zitten.

---

## 7. Open vragen (beantwoord, zie "Besluiten" bovenaan)

1. **Welke platformen precies?** Voorstel: macOS Apple Silicon + Linux x86_64 eerst. Intel-Mac en
   Raspberry Pi (Linux ARM64) later of nooit?
2. **Apple Developer ID ($99/jr)?** Zonder krijgt elke mac-gebruiker een beveiligingswaarschuwing.
3. **Windows-EXE ook via CI bouwen**, of lokaal blijven bouwen op je Windows-pc en alleen
   mac/Linux via CI? (CI-build eerst naast de lokale testen.)
4. **Mag de code-repo publiek worden?** Dan zijn Actions-minuten onbeperkt gratis en vervalt het
   token. Anders blijven we binnen de gratis minuten van een privé repo.
5. **Linux-formaat:** alleen AppImage (aanrader: één bestand, overal te gebruiken), of ook
   `.deb`/Flatpak?
6. **Antenna Designer** op mac/Linux: verbergen (voorstel) of ook porten?
7. **Website** (`counter_beta.php`, downloadsectie): pas ik dat aan in de repo `Hamios-Website`,
   of doe je dat zelf?
8. Met welke **Python-versie** bouw je nu de Windows-EXE? (Op de Mac staat 3.14.2.)
