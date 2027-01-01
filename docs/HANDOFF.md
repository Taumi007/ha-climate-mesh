# Übergabe – Stand 0.6.0-beta.23 (Dezember 2026)

Zum Weitermachen in einer neuen Sitzung (anderes Konto, neuer Container).
Zuerst lesen: `CLAUDE.md` (Regeln), dann diese Datei, dann bei Bedarf
`docs/DESIGN.md` (Konzept, Fahrplan, Gerätebestand) und `CHANGELOG.md`.

## Was ClimateMesh ist

Home-Assistant-Integration (Domain `climate_mesh`, per HACS installiert), die je
Raum alle Klimageräte so steuert, dass ein Master-Thermostat/-Hygrostat
möglichst günstig erreicht wird: Split-Klima (Wärmepumpe), Fernwärme-Heizkörper
(Tado oder Handventil), Heizlüfter, Be-/Entfeuchter, Luftreiniger, Lüfter.
Jeder Raum startet im **Schattenmodus** (rechnet, steuert nichts).

## Arbeitsweise, die der Nutzer erwartet

- Antworten auf **Deutsch**; Code, Kommentare, Commits auf Englisch,
  UI-Texte DE/EN (`frontend/i18n.js`; `strings.json`, `translations/en.json`,
  `translations/de.json` synchron halten).
- Ist eine Beta fertig: Release, per HACS installieren, HA neu starten
  („Update und Neustart“), danach Log prüfen.
- Panel muss in der **HA-iPhone-App** gehen (Bottom-Sheet, 44 px Touchziele);
  der Heizlast-Editor ist nur für Desktop.
- Design wie das Repo `ha-power-tree` des Nutzers (nur HA-Theme-Variablen).
- **Nie der Temperatur des Split-Klimas trauen** – immer Raumsensor.
- Keine persönlichen Daten (E-Mail, HA-URL o. ä.) in öffentliche Dateien
  oder externe Anfragen – das Repo ist öffentlich.
- Vor größeren Umbauten kurz rückfragen, wenn die Absicht unklar ist; der
  Nutzer formuliert knapp und präzisiert gern nach.

## Aufbau

```
custom_components/climate_mesh/
  core/            reine Python-Modelle, keine HA-Imports (testbar)
    actuation.py   Gerätepläne als reine Funktionen
    heat_load.py   Heizlast nach vereinfachter EN 12831, U-Werte EN ISO 6946,
                   Materialien + Vorlagen (Ziegel/Heraklith, Verbundfenster 1960 …)
    calibration.py Co-Heating-Messung (Phasen, Hysterese, Auswertung)
    graph.py       Raum-Netz (Türen, Durchgänge, Treppen, Reichweite, Durchzug)
    heat_share.py  Zonenbilanz + Umverteilung der Zufuhr zwischen Räumen
    rc_model.py    gelerntes RC-Modell je Raum (UA, C, τ, Gewinne), RLS
    radiator.py, heat_pump.py, economy.py, dispatch.py, schedule.py …
  coordinator.py   Hub + RoomController: Snapshot je Raum, Entscheidung, Pläne
  control.py       führt Pläne aus – nur im Modus Aktiv
  sensor.py …      Entitäten (Wärmezufuhr, Wärmeverlust, Auslastung, …)
  heat_load.py, measurement.py, learning.py, presets.py, schedules.py
                   .storage-Stores (ohne Reload gespeichert)
  ws_config.py     Einstellungen-API (gleiche Schemas wie Config-Flow)
  ws_heat_load.py  Heizlast-/Mess-API, Übersicht (_results)
  websocket.py     climate_mesh/get, Presets, Zeitpläne
  frontend/        Panel, ES-Module ohne Build-Schritt
    climate-mesh-panel.js  Hauptansicht (Räume, Zeitpläne, Netz, Raumplan,
                   Daten), Kopfzeile
    data.js        Tab „Daten“: erbt SettingsView (gleiches Layout), Kategorien
                   Übersicht, Wärmebedarf 24 h, Hydraulik, Gelernt und
                   gemessen; nutzt die Karten aus heat-load.js
    floorplan.js, house3d.js, section.js, particles.js, plan.js
                   Raumplan: 2D, 3D, Schnitt, Partikel
    sheet.js       Raumblatt
    settings.js    Einstellungen (Kategorien, Räume, Geräte, Verschieben,
                   Bereichs-Warnung, Seitenleiste/Tableiste)
    heat-load.js   Heizlast-Editor (Grundlagen, Bauteile, Räume), Plan-Seite
                   (Editor + Etagen/Dach) und die Daten-Karten (Übersicht,
                   Vorhersage, Lernen, Messung)
    presets.js, schedules.js, net.js, radiator-assistant.js, i18n.js, style.js
```

Konfiguration: ein Hub-Config-Entry mit Subentries `room` und `connection`.
Jede Änderung über die Einstellungen-API lädt die Integration neu (Update-Listener).
Websocket-Befehle (alle Admin): `climate_mesh/get`, `config/{get,hub,room,
room/remove,connection,connection/remove,move_device}`,
`heat_load/{get,house,room,preview,share}`, `measurement/{start,stop,dismiss}`,
`learning/reset`,
`preset/{add,remove,set}`, `schedule/{save,remove}` (jeweils mit Präfix
`climate_mesh/`).

## Prüfen

HA 2026.2 braucht **Python 3.14**; im Container ist 3.13 Standard, also
eine eigene Umgebung mit uv anlegen:

```bash
uv venv -p 3.14 .venv && . .venv/bin/activate
uv pip install -r requirements_test.txt ruff
ruff check . && ruff format --check . && pytest -q tests/ -p no:logging
for f in custom_components/climate_mesh/frontend/*.js; do node --input-type=module --check < "$f" || echo "FAIL $f"; done
```

Achtung: einfaches `node --check datei.js` meldet Syntaxfehler in diesen
ES-Modulen **nicht** (in beta.12 so aufgefallen) – immer als Modul prüfen.

Die reine Plan-Geometrie (`frontend/layout-edit.js`) hat Node-Tests:
`node --test tests/js/*.test.mjs` (läuft auch in CI, Job „frontend“).

Stand beta.27: 203 Python-Tests grün (+1 übersprungen: UI-Dump), 9 JS-Tests.

UI-Prüfung mit dem Harness in `tests/ui/`:

```bash
CLIMATE_MESH_UI_DUMP=1 pytest -q tests/test_ui_dump.py -p no:logging   # echte WS-Antworten -> tests/ui/data.json
python3 -m http.server 8765 --bind 127.0.0.1 &                         # im Repo-Wurzelverzeichnis
node tests/ui/shot.js /tmp                                              # Screenshots 1400/1600 px + iPhone 14
```

`test_ui_dump.py` baut eine HA-Testinstanz (Gang EG mit Split, Bad EG mit
Heizkörper, Wohnzimmer, Gang OG; Tür/Durchgang/Treppe; Gebäudehülle) und
schreibt die Antworten von `climate_mesh/get`, `config/get`,
`heat_load/get`, `heat_load/share` und alle States. `index.html` gibt sie
dem Panel als Mock-`hass`. Kategorie erst wählen, wenn die Einstellungen
geladen sind (sonst fehlt `floors` – nur ein Harness-Effekt).

## Release

1. Version in `custom_components/climate_mesh/manifest.json` erhöhen
   (`0.8.0-beta.N`), Eintrag oben in `CHANGELOG.md`. 0.6.0 ist die erste
   stabile Version (18.12.2026), 0.7.0 die zweite (22.12.2026); seitdem
   läuft der Beta-Zyklus 0.8.0.
   Am Ende eines Zyklus: Version ohne `-beta`, Sammeleintrag im
   Changelog, README-Status prüfen.
2. Commit, `git push origin main`. Die Action *Release* erstellt für jede neue
   Version einen GitHub-Release (Pre-Release bei `-beta`), *Validate* prüft
   hassfest/HACS. Status: `gh api "repos/Taumi007/ha-climate-mesh/actions/runs?head_sha=SHA"`.
3. Installation über den HA-MCP-Server des Nutzers: HACS
   `update_information` und `download` (Repository-ID `1494523671`,
   Version `v0.8.0-beta.N`), dann `ha_restart(confirm=True)`, warten,
   `ha_get_logs(source="system", search="climate_mesh")`.
   Der MCP-Server braucht nach dem Neustart 1–2 Minuten.
   Hat das neue Konto keinen Zugang zum MCP-Server: Nutzer installiert in HACS
   selbst (Beta-Versionen einblenden) und startet HA neu.

## Zuletzt gebaut (beta.9 – beta.11)

- **Heizlast-Editor** (Einstellungen → Heizlast, Desktop): Bauteile mit
  Schichten, Räume mit Wänden/Fenstern/Türen; Fenster/Türen/Glasbausteine unter
  ihrer Wand (Wand als Bruttofläche, Raumhöhe übernommen).
- **Wärmeverlust-Messung** mit Heizlüfter (Co-Heating), übersteht Neustarts,
  nur im Modus Aktiv; Ergebnis W/K, Vergleich mit Rechnung, Luftwechsel-Vorschlag.
  Optional danach Auskühlen (Phase `cool_down`, Heizung aus): Wärmespeicher
  = Σ Verlust ÷ Temperaturabfall ab Stunde 2, Zeitkonstante = C ÷ UA; beides
  Startwert des Raummodells (`rc.new(..., capacity_prior)`).
- **Übersicht** nebeneinander: Fläche · Heizlast Norm (−12/Auslegung) ·
  heute außen/Auslegung innen · heute außen/Soll · Zufuhr Ø 1 h (Recorder) ·
  Abweichung W/% · W/K berechnet/gemessen/Abweichung; nach Etage gruppiert
  oder alphabetisch, Summen inkl. Wohnfläche.
- **Einstellungen**: Seitenleiste oder Tableiste (Automatisch < 1180 px),
  pro Gerät in `localStorage`.
- **Gerät verschieben** (⇄ in der Gerätekarte) – `config/move_device`.
- **Bereichs-Warnung**, wenn eine Entität in HA in einem anderen Bereich liegt.

## Wärme aus Nachbarräumen (beta.12, mit dem Nutzer abgestimmt)

Umgesetzt wie vorgeschlagen, Schritt 1 + 2:

- `core/heat_share.py`: **Zonen** = `RoomGraph.components()` (offene
  Verbindungen); Zufuhr, Wärmeverlust bei Ist-Temperatur und Bilanz je Zone.
- **Umverteilung**: Überschuss (eigene Zufuhr − `snapshot.heat_loss`) geht an
  Räume mit Defizit, Gewicht = Defizit × Reichweite (`graph.reach`, also
  Durchlass-Produkt, max. 3 Schritte, ≥ 20 %). Empfänger höchstens bis zum
  Defizit, mehrere Runden für Reste; Summe bleibt gleich. Räume ohne Hülle
  geben und nehmen nichts (Zone ohne Bedarf, „ohne Gebäudehülle“).
  Vorzeichen funktionieren auch beim Kühlen.
- Die Zufuhr-Mittelwerte (1 h) rechnet weiter das Panel aus dem Recorder und
  schickt sie an `climate_mesh/heat_load/share`; Netz = Zustand jetzt
  (Türkontakte).
- Übersicht: Spalten Eigen · ± Nachbarn (Tooltip: von/an) · Netto;
  Abweichung mit Netto; darunter Tabelle „Zonen“ (nur Zonen mit > 1 Raum).

Noch offen: Schritt 3 (Phase 5, RC-Modell) – Kopplung je Verbindung in W/K
aus Messdaten lernen; dann ersetzt die gelernte Kopplung den Durchlass.
`snapshot.neighbour_heat` (Reichweitemaß, keine Energiebilanz) bleibt für
Messung/Dispatch unverändert.

## Phase 5 Lernen – Stand beta.15

Erledigt: **RC-Modell je Raum** (`core/rc_model.py`, Store `learning.py`,
`_learning_pass` im Hub). dT/dt = a·(T_a − T) + b·Q + c mit RLS
(Vergessensfaktor 0,998 je Halbstunden-Probe), Startwert aus der
berechneten Heizlast (UA) und Fläche × 0,06 kWh/(K·m²) (C). Q = eigene
Zufuhr + Leitung durch Innenwände (h_rooms × ΔT). Seit beta.14 vierter
Parameter d: Luftaustausch über offene Verbindungen, Regressor
Σ_offen (T_n − T); Startwert 30 W/K. Grund: im Haus des Nutzers stehen fast
alle Innentüren offen (Kontakte melden offen) – mit „Tür zu“ als Bedingung
hätte kaum ein Raum gelernt. Proben nur nachts (`sun.sun`), Fenster zu,
kein Nachbar-Split, keine Messung; |T−T_a| ≥ 3 K.
„Gelernt“ ab 24 Proben (12 h) und ±30 % Streuung auf UA. Solange noch
keine Probe gelernt ist, folgt der Startwert der Heizlast-Erfassung.
Simulation (Test): UA und C auf ~5 % genau, auch mit Thermostatbetrieb.
Nur Anzeige, steuert nichts.

Beobachten: ob „Split eines Nachbarraums läuft“ in der Praxis zu oft
ausschließt (Split Gang EG nachts an → Nachbarn lernen nicht). Falls ja:
den Ausschluss fallen lassen, der Austausch-Term deckt den Wärmetransport
über die Temperaturdifferenz teilweise ab.

Bekannte Grenzen: Split-Zufuhr ist bis zum gelernten Raummodell die
Carnot-Schätzung (geht so in UA/C ein); Heizkörper ohne Ventil/Vorlauf-Daten = unbekannte Zufuhr → keine
Proben (außer Thermostat „Aus“ = 0 W).

**COP-Kurve (beta.15)**: `core/cop_model.py`. Sobald das RC-Modell
„learned“ ist, wird eine Halbstunden-Paarprobe mit eigenem Split
(Ø Strom ≥ 100 W) nicht mehr ins RLS gegeben, sondern als COP-Probe
ausgewertet: Q_split = (y − a·ΔT − c − d·o)/b − (Q − Q_split,geschätzt).
Gelernt wird η = Σ Q_split / Σ P_el·COP_Carnot (energiegewichtet,
Vergessensfaktor 0,995), dazu gemessener COP je 5-K-Außenband. „Gelernt“ ab
12 Proben, ±15 % Streuung, η in 0,15…0,8; dann nutzt der Raum
`HeatPumpModel.with_efficiency(η)` (COP, Wärmeleistung, Wärmepreis,
Dispatch). Gespeichert getrennt (`learning.cop`), „Neu lernen“ des
Raummodells behält es. Vor „learned“ geht Split-Wärme wie bisher mit
geschätztem COP ins RC-Modell. Proben-Rauschen: ~0,15 K/h ≈ 100–200 W je
Probe, daher nur η (1 Parameter) statt freier Kurve; die Bänder zeigen, ob
die Kurve von Carnot abweicht.

Live-Test (Dez. 2026): Splits Gang EG, Schlafzimmer, Gang OG für ~4 Nächte
per „Umschalttemperatur außen“ = 20 °C gesperrt, damit die Raummodelle ohne
Split-Schätzung lernen. Originalwerte: Gang EG −7, Schlafzimmer −7,
Gang OG −2 °C. Danach zurückstellen; ab dann lernt der COP.

**Belegung (beta.17)**: `core/occupancy.py` – Präsenzmelder (Feld
`sensors.presence`) oder CO₂: Steigung (EMA, τ 15 min) ≥ 25 ppm/h, oder
≥ 670 ppm und nicht < −40 ppm/h. RC-Modell hat jetzt 5 Parameter
(e = Personenwärme/C, Regressor Belegungsanteil, Startwert 90 W);
`rc.upgrade` erweitert 4-Parameter-Zustände ohne Verlust. Messung pausiert
bei Belegung (`pause: occupied`). Live haben nur Schlafzimmer und
Gang Keller CO₂ – andere Räume ohne Signal lernen e nicht (bleibt beim
Startwert, schadet nicht).

**Wettervorhersage (beta.17)**: `core/forecast.py`, Hub holt
`weather.get_forecasts` (hourly) alle 30 min, `_forecast_pass` rechnet je
Raum UA·(Soll − T_a) − Gewinne. Sensor `heat_demand_forecast` mit
Stundenwerten. Noch ohne Sonne/Zeitpläne; Grundlage für Vorheizen (Phase 8).

**Hydraulik-Check (beta.18)**: `core/hydraulics.py`. Je Raum mit
Heizkörper-Nennleistung und Wärmeverlust (gelernt, sonst Hülle;
`RoomController.heat_loss_coefficient`) Bedarf = UA·(Soll − T_a) − Gewinne;
EN 442 umgekehrt (Bisektion) → nötiger Vorlauf bei ganz offenem Ventil,
Rücklauf = Vorlauf − gemessene Spreizung (3–25 K, sonst 10 K). Index-Raum =
höchster Bedarf; Urteil zu niedrig (< nötig − 2 K) / passt / zu hoch
(> nötig + 5 K). Bei Norm-Außentemperatur: unterdimensioniert, wenn > 70 °C
nötig; Engpass, wenn ≥ 5 K über dem nächsten Raum. Heizkurve −15…15 °C.
Hub-Sensor `required_flow_temperature`, Karte unter Einstellungen →
Fernwärme. Annahme: Heizkörper heizt allein (Split senkt den Bedarf).
Ideen dazu: Heizkurve am ECL vorschlagen (Phase 6), Spreizung je
Last lernen, Split-Anteil abziehen.

**Abtauerkennung (beta.19)**: `core/defrost.py`, Zustandsautomat auf jedem
Leistungswert des Splits (Shelly, ~6 s). Muster aus echten Messungen
(Gang EG, 11.12.2026, 1,6 °C; `tests/core/data/split_defrost_trace.csv`):
Stopp ~1 min (<100 W) → umgekehrter Kreislauf 2–4 min bei ~50 % Leistung →
Stopp ~1 min (~5 W) → Hochlauf; Dauer ~5,6 min, alle ~70–90 min. Nur das
Paar mit kurzer, gemäßigter Mitte (≤ 300 s, ≤ 85 % der Laufleistung) und
schnellem Wiederanlauf zählt; Thermostat-Stopps und kurze Takte nicht
(geprüft am 14.12. 17–20 Uhr). Während des Abtauens Wärmeleistung = 0.
Statistik je 2-K-Außenband im Lernspeicher (`learning.defrost`); ab 3
Abtauungen und 2 h Laufzeit senkt der Zeitanteil den geschätzten COP
(nicht, wenn η gelernt ist). Entitäten: `binary_sensor.*_taut_ab`,
`sensor.*_abtauungen_24_h`; Karte im Heizlast-Raumblatt.

**Gerätetyp (beta.20)**: `heat_pump.kind` = `split` (Standard) oder
`cool_only`. Live: Gang EG, Gang OG, Schlafzimmer = Split; Dachboden und
Keller Papa = mobile Geräte, nur kühlen (Dachboden-Entität bietet trotzdem
„heat“ an; Keller Papa meist ausgesteckt). `RoomController.heat_pump_heats`
sperrt Heizen in Dispatch, Assist, PV-Bonus, Befehlen, Abtauung und COP.
`__init__._remove_dropped_entities` räumt bedingte Entitäten weg.

**SCOP (beta.21)**: `heat_pump.scop` → `HeatPumpModel.with_scop` (η = SCOP /
Carnot bei 20 °C/+5 °C, begrenzt 0,25–0,7) als Startwert,
`RoomController.heat_pump_prior`; gelerntes η ersetzt ihn. Live-Geräte:
Splits = BE COOL T-PRO 12.000 BTU (BCP12SK2401QW, Schuss Home; Midea-
Protokoll über ESPHome): SCOP 4,0, max. 3.420 W Heizen, 1,5–10 A. Dachboden =
Comfee Smart Cool 7000-1 (~2 kW Kühlen), Keller Papa = Enviracaire
Coolmaster 75 (keine Daten gefunden); beide nur kühlen. Live eingestellt
(17.12.): Splits capacity 3420 W + scop 4.0 (COP-Quelle „datasheet“);
Dachboden + Keller Papa kind cool_only. Keller Papa hatte die Klima-Steckdose
als Elektroheizung eingetragen – jetzt als heat_pump (nur power) geführt.
beta.22: cool_only → `PORTABLE_EFFICIENCY` 0,28 (EER ≈ 2,6 bei 35/27 °C),
COP-Sensor zeigt bei ihnen immer den Kühlwert; `cop_cooling` nimmt die
wärmere von Raum- und Außenluft als Kondensatorseite.

beta.23:
- Thermostat-Offset (`core/thermostat_offset.py`, gespeichert in learning
  unter „thermostat“): nur wenn der Raumsensor die Temperaturquelle ist,
  kein Fenster offen, Thermostat an. `plan_radiator(offset=…)` verschiebt
  den Sollwert. Live-Abweichungen am 17.12.: Gang EG +0,4, Klo EG +0,5,
  Bad OG −0,8 K.
- Grundriss (`frontend/plan.js`, gezeichnet nach dem privaten Raumplan des
  Nutzers): Daten in der Heizlast – `house.floors[]` (id, name, wall,
  spaces[]), `room.layout` (floor, rects [x, y, b, t], x Ost, y Süd),
  Element `side` (N/E/S/W) und `at` (Mitte ab West-/Nordkante der
  Raum-Bounding-Box). Pfeile aus `results.now.elements[].loss`; Raum↔Raum
  einmal je Paar (Mittel aus beiden Seiten, ab 5 W). Der Name „plan“ ist
  schon für Wochenpläne vergeben, daher „layout“.
- Import der Hausgeometrie: einmalig aus `raumplan.html` (privates Repo,
  Objekt `F`) per WS `heat_load/house` + `heat_load/room` in den Speicher
  des Nutzers – die Maße gehören NICHT ins öffentliche Repo. Zuordnung
  über Raumnamen, Treppe → Gang, nicht zugeordnete Räume → spaces; Wand-
  seiten aus den Wandnamen (Nord/Ost/Süd/West), Fenster/Türen über
  Seite + Art + Breite. Ohne Seite blieben die Treppenverkleidungen und die
  Wand „Abstellraum“ im Gang Dachboden.

beta.24:
- Haupt-Tab „Raumplan“ (`frontend/floorplan.js`): 2D (plan.js) oder 3D
  (`frontend/house3d.js`, WebGL ohne Bibliothek, Ansatz wie `draw3D` im
  privaten Raumplan: Wände als Rasterzellen innerhalb der um die
  Wandstärke vergrößerten Rechtecke und außerhalb aller Räume, Fenster/
  Türen schneiden die Zellen, Läufe über Zeilen zusammengefasst). Etagen
  gestapelt mit Raumhöhe + 0,25 m Decke; `floor.height` = Wandhöhe in 3D
  (Kniestock unter dem Dach). Raumnamen als HTML-Labels (projiziert),
  keine Auswahl in 3D. Daten von `heat_load/get` (Admin, `@require_admin`),
  Auffrischung jede Minute; Zustandsänderungen bauen den Tab nicht neu
  (`sync()`).
- Wärmefluss als Partikel (`frontend/particles.js`): `plan.heatFlows()`
  liefert die Flüsse einer Etage (out, room, up, down), 2D als
  SVG-Kreise, 3D als GL_POINTS. Schalter in localStorage
  `climate_mesh_pl_particles`, Standard aus bei prefers-reduced-motion.
- Daten: `spaces[].openings[{kind window|door, side, width, height, at}]`,
  `spaces[].height`, `floors[].height`, `house.roof {axis NS|EW, ridge,
  top, pitch, overhang, rect?}` (Satteldach über der obersten Etage, nur
  Darstellung). Die Hausdaten des Nutzers dazu liegen nur in seinem
  Speicher (per WS geschrieben), nicht im Repo.

beta.25:
- Querschnitt (`frontend/section.js`, Ansicht „Schnitt“ im Raumplan-Tab):
  Ebene y = pos (Blick von Süden, x nach rechts) oder x = pos (Blick von
  Westen, Norden links). Je Etage (Stapel aus `house3d.stack`) die
  geschnittenen Rechtecke als Intervalle; Wände = Umriss (um die
  Wandstärke vergrößert) minus Räume, zwischen zwei Räumen so hoch wie der
  höhere, außen `floor.height`. Fenster/Türen, deren Kasten die Ebene
  schneidet. Dach: Giebelprofil, wenn der First quer zur Ebene liegt,
  sonst eine Linie auf `rh(pos)`. Flüsse: seitliche aus `heatFlows`,
  senkrechte je Raum und Decke/Boden zusammengefasst. „Durchlauf“ fährt
  die Ebene in ~10 s durchs Haus. Position je Richtung in localStorage
  `climate_mesh_fp_cut_{x,y}`.
- `heatFlows` setzt bei senkrechten Flüssen `at` (Decke "up" / Boden
  "down") und meldet ein Raumpaar über zwei Etagen nur einmal.

beta.26 (Plan-Editor, Wunsch Nutzer: „IRL messen, Maß eintippen, Tür
rutscht an die richtige Stelle, Bestätigtes ist in Stein gemeißelt“):
- Seite „Plan bearbeiten“ im Heizlast-Editor (`sel.kind = "plan"`,
  `frontend/plan-editor.js`), fürs iPad gebaut (Querformat: Blatt rechts,
  Hochformat: unten; 44-px-Ziele; Maßzahlen behalten ihre Bildschirm-
  größe). Raum antippen → Ausschnitt mit Maßlinien (Breite/Tiefe je
  Rechteck, Abstand jeder Öffnung zu ihrer Ecke) + Liste darunter.
- Geometrie rein in `frontend/layout-edit.js` (Node-Tests): gemessene
  Größe bewegt die Kante gegenüber der Bezugswand; mit wandern (BFS über
  Kanten) dieselbe gerade Wand (gleiche Linie, Abstand < 0,5 m =
  durchgehende Außenwand), Nähte im Raum, die gegenüberliegende Kante des
  Nachbarn hinter einer Wand ≤ 0,5 m (Nachbar wird kleiner) und bei
  bestätigter Größe die Gegenkante (Nachbar verschiebt sich). Konflikte
  (feste Wand, bestätigtes Maß/Öffnung, Bezugswand läuft mit, Widerspruch,
  < 5 cm, außerhalb) werden angezeigt, „Trotzdem übernehmen“ geht.
  Öffnungen mit `ref` behalten den Abstand zu ihrer Ecke, ungemessene
  bleiben absolut stehen. Flächenänderung je Raum als Häkchen (vorbelegt,
  wenn die eingetragene Fläche bisher zum Plan passte).
- Daten: `layout.fixed` / `spaces[].fixed` = Liste aus „<Rechteck><N|E|S|W>“
  (feste Wand) und „<Rechteck>w|d“ (bestätigte Breite/Tiefe); Elemente und
  Flächen-Öffnungen `ref` (start|end) und `fixed`. Speichern über
  `climate_mesh/heat_load/layout {rooms: {id: {layout, elements: {eid: {at,
  ref, fixed}}, area}}, floors?}` (Admin, alles oder nichts).
  „Rückgängig“ schickt den umgekehrten Patch (bis 20 Schritte, nur im
  offenen Panel).
- Nur Rechtecke; Breite von Fenstern/Türen ändert der Editor nicht (das
  ist ein Bauteil der Heizlast).

Nächste Schritte (Vorschlag):
1. DG-Raumhöhen nachmessen (Nutzer), dann im Plan-Editor bestätigen.
2. **Fernwärme (Phase 6)**: Die ECL-Integration des Nutzers gibt es schon
   (eigenes Repo `ha-ecl-modbus`, auf seinem HA installiert) – deren
   Entitäten lesen statt selbst Modbus zu sprechen.
3. **Weitere Datenblattwerte** (falls je verfügbar): COP und Heizleistung
   bei −7 °C, kleinste Leistung. Für die Splits des Nutzers nicht
   veröffentlicht.
4. Vorheizen mit τ und der Vorhersage (Phase 8), Sonne in der Prognose,
   Kopplung je Verbindung (heat_share Schritt 3).
5. Später (Wunsch Nutzer, für weitere Nutzer): Fußboden-/Deckenheizung,
   zentrale Wärmepumpe, Pufferspeicher, Solarthermie (Phasen 12–13).


beta.27 (Tado-Offset automatisch, Wunsch Nutzer: „Automatisch“):
- Neues Raumfeld `radiator.offset_entity` (Number-Entität des Thermostat-
  Offsets). Beim Nutzer: Tado V3+ – Climate über HomeKit Controller, Offset
  über tado_hijack (`number.<raum>_heizungsthermostat_temperatur_offset`),
  zwei verschiedene Geräte; daher nicht automatisch gesucht (im Bereich
  gibt es auch Offsets von Klimasensoren).
- Split-Sperre fürs Lernen: min_outdoor_temperature der drei Splits steht
  bis zur Erinnerung am 20.12. auf 20 °C (Originalwerte −7/−7/−2 °C).
- `core/thermostat_offset.plan_transfer`: ab 12 h Lernzeit bei offenem
  Ventil und |Abweichung| ≥ 0,5 K → neuer Wert = Einstellung − Abweichung
  (begrenzt auf ±3 K, Grenzen/Schritt der Entität), höchstens einmal je
  24 h. Danach wird das Lernen zurückgesetzt, 30 min Messungen übersprungen
  (SETTLE_S). Steht nach dem nächsten Lernen noch ≥ 70 % der übertragenen
  Abweichung in gleicher Richtung da, wirkt die Einstellung nicht (Climate-
  Temperatur ohne Offset): Wert zurück, nie wieder (`blocked`).
- Ausführung nur im aktiven Modus (`controls["radiator_offset"]`,
  `number_calls` → `number.set_value`); im Schatten nur Begründung mit
  „(only in active mode)“. Speicher: learning `offset_transfer[room]`
  (value, at, amount, blocked). Ändert jemand anderes die Einstellung
  (Tado-App, tado_hijack-Kalibrierung), wird sie übernommen und neu gelernt
  (eigene Änderungen gelten 15 min als unbestätigt, Tado bestätigt über die
  Cloud spät).
- Sensor „Thermostat-Abweichung“: neue Attribute `setting`, `transfer`
  (Begründung), `setting_changed`.
- Bei Nutzer offen: offset_entity je Raum eintragen (nach Installation),
  die Kalibrier-Buttons/Automatik von tado_hijack nicht mehr verwenden.

beta.28 (Schimmel je Bauteil, Rücklauf, Störungen):
- `core/mould.py`: Temperaturfaktor f = 1 − U·Rsi (Rsi 0,25 Wand, 0,13
  Fenster), Ecken/Kanten Temperaturabfall ×1,5; Oberflächenfeuchte aus der
  absoluten Feuchte des Raums. Ersetzt den festen f_Rsi = 0,7 in
  `mould_risk`/`max_humidity` (Rückfall, wenn keine Hülle eingetragen).
  Grundriss-Modus „mould“ (`plan.js` `mouldMarks`), WS `heat_load/get` →
  `mould`.
- `core/hydraulics.return_check`: idealer Mischrücklauf (jeder Heizkörper
  auf seinen Bedarf gedrosselt, EN-442-Umkehrung), Abweichung > 5 K →
  too_high. Physik-Hinweis: ein niedrigerer Vorlauf hebt den idealen
  Rücklauf (Ventile öffnen weiter); Rücklauftreiber sind kleine
  Heizkörper. Zählerleistung → Durchfluss gegen den idealen.
- `core/faults.py`: Raum (cold_radiator, fast_cooling, fallback_sensor,
  no_temperature) und Haus (no_heat_supply, sensors_swapped), Proben je
  Minute für 3 h im Speicher (nicht persistiert, nach Neustart lernt es
  90 min). Entitäten `binary_sensor.<raum>_fault` und
  `binary_sensor.climatemesh_heating_fault` (nur mit Vor-/Rücklauffühler).
  Keine Benachrichtigung: CLAUDE.md erlaubt nur die Lüftungserinnerung –
  bei Wunsch den Nutzer fragen und die Regel anpassen.
- beta.29: Schimmel mit `HubSnapshot.outdoor_slow` (EMA τ = 24 h,
  gespeichert in learning `house.outdoor_slow`), Türen wie Fenster nur
  Kondensat (`mould.GLAZING`). Grund: beta.28 meldete nachts in sechs
  Räumen Risiko (Ecken, Haustür, Balkontür).
- Sonne mit Jalousien/Vorhängen/Mineralwolle: nur notiert
  (`docs/DESIGN.md` → Ideen für später), nicht gebaut.

beta.30: `core/balance.py`, Hub-Sensor `heat_balance`, Karte auf der
Übersicht (`balanceCard` in climate-mesh-panel.js).

beta.32: Entfeuchten (`actuation._warm_enough_to_dry`) braucht außen jetzt
und `outdoor_slow` ≥ 12 °C – beta.31 hatte das Schlafzimmer an einem
Föhn-Mittag (kurz 12,0 °C) entfeuchtet und um 1 K abgekühlt. Neue
Hausoption `outdoor.solar_radiation` (W/m²): `rc_model.daylight_skip`
lässt Tageswerte zu, wenn < 40 W/m² und seit 1 h nicht darüber
(`hub.bright_at`, beim Start = jetzt). Skip-Gründe: `day` (kein Sensor),
`sun`. Die Wetterstation des Nutzers liegt eher schattig: sonnige
Mittage um 80–150 W/m², trübe um 30 W/m² – Schwelle 40 passt dazu.

0.7.0-beta.6 (Raummodell begrenzt): `rc_model._cap` (Varianz ≤ Prior,
„bounded-covariance forgetting“) und `_project` (C ¼–4×, UA ⅕–5× des
Priors, Gewinne −300…1000 W, Austausch ≤ 500 W/K, Person ≤ 300 W).
Anlass: Küche/Wohnzimmer liefen bei vom Thermostat gehaltener Temperatur
davon (Küche UA 1897, C 79, Gewinne 40 kW; Test
`test_a_held_temperature_does_not_drift_off` bildet das nach). Alte
Zustände ohne `p0`: plausibel → behalten, sonst neu. Prior = Heizlüfter-
Messung, falls vorhanden. Erkenntnis 19.12.: nach ~2,5 Nächten ist noch
kein Raum „learned“; Messung Dachboden 29,9 W/K gegen Rechnung 85,5 (35 %),
Wohnzimmer 23,8 gegen 31,9 (75 %), Computerraum 25,5 gegen 25 (102 %) –
die Dachbodenhülle ist zu pessimistisch eingetragen.

### Nächste Sitzung: UI aufräumen (Wunsch Nutzer)

Der Reihe nach alle UI-Elemente durchgehen und anpassen. Vorgaben:
- Einstellungen sollen nur das Gebäude betreffen; sie wuchern.
- Fernwärme unter einen Punkt „Wärmequellen“ einordnen.
- Heizkörper: Einstellungen liegen auf mehreren Seiten verteilt →
  zusammenführen.
- Eigene Seite für die Split-Klimas.
- Zeitpläne und Presets sind keine Einstellungen: eigener Hauptbereich
  oder in die Raum-Detailseite; auch normale Nutzer sollen sie verstellen.
- Erledigt: Wärmequellen-Summe, Hausverlust und Bilanz auf der Übersicht.
- Erledigt in beta.31 (Nutzer: Zeitpläne „Beides“, Geräte „Unter
  Wärmequellen“): `settings.js` CATS mit `group: "sources"` und `part`
  (radiators/splits/heaters: `deviceTree`, `devicePage`, `sourceOverview`,
  `partCard`; Raumseite `sourceLink`). Haupttab `plans`
  (`plansView`, Segment Zeitpläne/Presets), Raum-Sheet `plans()` (Plan
  zuweisen, Preset-Werte per `cellEditor`). Bilanz-Verlust = UA ×
  (T − außen) aus `heat_loss_coefficient` (gelernt oder Hülle).
- Noch offen beim Aufräumen: Rest der UI der Reihe nach mit dem Nutzer
  durchgehen (Raum-Sheet, Netz, Raumplan, Heizlast-Editor).

### UI-Umbau 0.7.0 (mit dem Nutzer abgestimmt, Pakete 1–4 gebaut)

Ziel: modular, je nachdem welche Anlagen ein Haus hat.

- **Neuer Haupt-Tab „Daten“:** Übersicht (Heizlast-Tabelle, Zonen) und
  Wärmebedarf 24 h aus Heizlast → Haus & Grundlagen; außerdem alles
  Gelernte und Gemessene (Raummodell, Split-Effizienz, Abtauen,
  Wärmeverlust-Messung, Hydraulik-Check, Bilanz), dort strukturiert.
- **Einstellungen**, Hauptpunkte:
  - Allgemein (bleibt).
  - Energie und Anlagen: Navigation links mit Unterpunkten, rechts der
    Inhalt. Stromnetz (Allgemein: Bezugspreis + Niedertarif,
    Einspeisevergütung, Netzleistung; PV-Anlage: PV-Leistung, Überschuss-
    Schwelle, PV-Bonus). Wärmeerzeugung/Kühlung (Fernwärme mit Zähler,
    Heizkreis, Fernwärmepreis; Klimaanlagen; Elektroheizungen).
    Wärmeverteilung (Heizkörper: Übersicht + Einstellungen für alle).
    Lüftung (Manuell = Lüftungserinnerung, bisher unter Benachrichtigungen;
    Automatisch = Lüfter; Radon).
  - Haus und Räume (statt „Räume“): je Raum Reiter **Einstellungen** und
    **Heizlast**; der Heizlast-Reiter speichert ohne eigenen Button
    (Heizlast-Speicher, kein Reload), beim Raumwechsel bleibt der Reiter.
    Reihenfolge: Raum → Angrenzende Räume → Geräte je in einem anfangs
    zugeklappten Abschnitt. Eigener Punkt „Plan bearbeiten“ (iPad), Link
    vom Raumplan-Tab.
  - Heizlast: nur noch Grundlagen und Bauteil-Editor (Grundriss-Karte
    weg, steht im Raumplan-Tab).
  - Benachrichtigungen: nur der Empfänger.
- **Module:** Liste aktivierter Module in den Haus-Optionen; bestehende
  Installationen füllen sie aus der Konfiguration. Nur neue Instanzen
  wählen ihre Module aus (wer Öl hat, sieht keine Fernwärme). Nicht
  unterstützte Module (Gas, Heizöl, zentrale Wärmepumpe, Fußboden-,
  Decken-, Wandheizung, Heizleisten, Konvektoren, Luftheizung über
  Kanäle, zentrale Lüftung mit WRG) vorerst ausblenden, nur vormerken.
- **Geräte bearbeiten:** Klimaanlagen und Elektroheizungen im Raum.
  Noch offen (Nutzer unsicher): Systeme aus vielen gleichen Komponenten
  wie Heizkörper zusätzlich gesammelt auf einer Seite bearbeiten.
  Vorschlag: Heizkörper-Seite als editierbare Tabelle aller Heizkörper,
  dieselben Daten wie im Raum.
- Klimaanlagen nur unter Erzeugung/Kühlung. iPhone: Heizlast-Reiter als
  Zusammenfassung, Bearbeiten auf iPad/Desktop.
- **Erledigt in 0.7.0-beta.1 (Paket 1):** Tab „Daten“ (`data.js`),
  Heizlast nur noch Grundlagen/Bauteile/Räume (Raumseite ohne Lern- und
  Messkarten), Grundriss-Karte entfernt; Etagen und Dach jetzt unter dem
  Plan-Editor (`hl.planPage`, `floorsCard`), erreichbar unter Einstellungen →
  Räume → „Plan bearbeiten“ (nicht am iPhone) und vom Raumplan-Tab.
  Hydraulik-Check von der Fernwärme-Seite in die Daten. Links aus den Daten
  in die Einstellungen über `panel.openSettings(cat, sel)`.
- **Erledigt in 0.7.0-beta.2 (Paket 2):** „Haus und Räume“; Raumseite
  mit Reitern Einstellungen/Heizlast (`roomTab` in localStorage
  `climate_mesh_room_tab`, `sel.tab` setzt ihn). Heizlast-Reiter =
  `hl.roomCards(id)`, speichert automatisch (`hl.change` → `scheduleSave`
  → `autoSave`, `flush()` in `go()`); Hausdaten und Bauteile weiter mit
  Speicherleiste. Geräte im Raum zugeklappt (`foldPart`, `partFacts`,
  `openParts`), Wärmequellen direkt im Raum bearbeitbar (`sourceLink`
  entfernt). Heizlast-Baum ohne Räume. Harness: `heat_load/room` gemockt.
- **Erledigt in 0.7.0-beta.3 (Paket 3):** Kategorie `systems` („Energie
  und Anlagen“) mit eigenem Baum (`sysTree`, `sysPage`, `SYS`): Anlagen im
  Haus (`modulesPage`), Stromnetz Allgemein/PV, Fernwärme, Klimaanlagen,
  Elektroheizungen, Heizkörper (Übersichten, Links öffnen den Raum mit
  `sel.part`). Module: Haus-Option `modules.enabled` (Abschnitt im Config-
  und Options-Flow), `core/modules.py` (`derive`, `effective`; leer =
  ermitteln), `config/get` liefert `modules`. Raum-Leiste zeigt Geräte nur
  bei aktivem Modul (oder wenn schon vorhanden). `deviceTree`,
  `devicePage`, `addSource`, `sourceLink` entfernt. Offen: Heizkörper als
  editierbare Tabelle (Vorschlag, Nutzer noch unsicher); Lüftung (Paket 4).
- **Erledigt in 0.7.0-beta.4 (Paket 4):** Gruppe Lüftung im `SYS`-Baum:
  `airing` (Felder `reminder_level`/`reminder_interval` aus dem Abschnitt
  notifications, dort per `MOVED` ausgeblendet), `fans` (Übersicht, Modul
  `fans`, Raumteil `ventilation`), `radon` (`radonCard`, Modul `radon`,
  Radon-Extra im Sensoren-Abschnitt nur mit Modul). Zentrale Lüftung mit
  WRG weiter nur vorgemerkt.
- Reihenfolge der Releases: (1) Daten-Tab, Heizlast verschlanken,
  Plan-Editor verschieben; (2) Haus und Räume mit Reitern und
  zugeklappten Geräten; (3) Energie und Anlagen mit Modulen; (4) Lüftung.
  Dabei `settings.js` und `heat-load.js` in kleinere Module teilen.

## Plan-Editor, Möbel, Bauplan (0.8.0-beta.7 – beta.9)

- `frontend/plan-editor.js` mit Werkzeugen (Auswählen, Raum, Fenster, Tür,
  Möbel), Hilfsfunktionen in `plan-tools.js` (rein). Gespeichert wird über
  `climate_mesh/heat_load/layout` (`rooms` mit `layout`/`elements`/`add`/
  `remove`, `floors`, `north`); ohne Konflikt sofort, Strg+Z macht es rückgängig.
- Möbel: `house.floors[].furniture`, geprüft in `core/furniture.py`. Möbel an
  einer Außenwand erhöhen dort Rsi (Heizlast mischt das U, `core/mould.py`
  prüft eine Fläche „hinter dem Möbel“). `floor_covered` steht im Ergebnis;
  die Heizfläche der Fußbodenheizung bleibt unverändert, das ist Absicht.
- Bauplan als Vorlage: Bild in `plan_images.py` (eigene `.storage`-Datei,
  WS `climate_mesh/plan_image/get|set`), Lage und Maßstab als
  `floors[].underlay` {x, y, w, opacity}.
- 3D: Wiese auf Geländehöhe (`house.terrain`, sonst aus Wänden an Erdreich),
  Schalter „Decken“; Türen mit `glazed` (oder passendem Namen) sind Glas
  und zählen für die Sonne (`core/solar.glazed`).

### beta.10: Treppen aus Abschnitten, mehr Möbel, Bauteil-Katalog

- Eine Treppe ist ein Möbelstück `type: "stairs"` mit `parts`, einer Liste aus `flight`- und `landing`-Abschnitten. Die Felder sind `dir`, `len`, `width`, `z`, `side`, `sx`/`sy` (relativ zu x/y des Stücks), `rail`, `below` und `above`. `frontend/furniture.js` legt die Abschnitte mit `stairLayout`, `fitStairs`, `stairPreset`, `stairsTurned`, `stairSolids` und `stairHoles` aus. `core/furniture.py::_parse_parts` prüft sie. Eine alte Treppe ohne `parts` bleibt ein gerader Lauf.
- L-förmige Möbel haben `arm` in KINDS und optional `flip`. Die Fläche liefert `footprint()`, im Python- und im JS-Code.
- `TEMPLATES` in `core/heat_load.py` enthält den Katalog nach Jahrzehnt. Die Labels stehen in `i18n.js` unter `hl_tpl`, die Materialien unter `hl_mat`.
- Das Seitenblatt des Plan-Editors hat auf breiten Bildschirmen eine feste Grid-Spalte. `drawing()` zieht diese Spalte immer ab, deshalb hängt der Maßstab nicht mehr davon ab, ob ein Blatt offen ist.

## Fahrplan (Rest)

Siehe `docs/DESIGN.md` → Fahrplan: alle Phasen 1–13 sind als Beta umgesetzt
(ECL310-Heizkurve mit Automatik, Free Cooling und Markise, Heizlüfter-PID mit
Autotune, Fußboden-/Deckenheizung, zentrale Wärmepumpe, Puffer, Solarthermie,
Luftreiniger nach Feinstaub außen). Seit 0.8.0-beta.11 auch Rücklaufkennzahl
der Fernwärme (`core/return_index.py`, Sensor `return_index`, Tagesmittel
leistungsgewichtet) und Vorhänge (`shading.curtain`/`curtain_drawn`,
`core/solar.curtain_factor`). Differenzdruck: seit 0.8.0-beta.30, siehe unten.

Seit 0.8.0-beta.12: Empfehlungen (`core/advice.py`, `_advice_pass` im Hub,
Sensor `advice`, Panel `frontend/advice.js`). Dringende Punkte (Urgency 3)
werden zu Reparaturen `advice_<key>` (nicht persistent, vom Hub gelöscht,
sobald weg); Übersetzungen `issues.advice_<code>` in allen drei JSONs.

Lüftung (0.7.0-beta.12): `core/ventilation.py` (`plan_fan`,
`plan_radon_suction`, `plan_dehumidifier`). Raumfelder im Abschnitt `air`:
`ventilation` (Abluft), `ventilation_supply` (Zuluft, läuft immer mit, fehlt
sie, bleibt die Abluft aus), `ventilation_purpose` (humidity, presence,
air_quality, radon; Standard humidity), `ventilation_humidity` (Grenze,
Standard 60 %), `ventilation_after_run` (min), `radon_fan`. Controls je
Entität: `fan:<id>`, `supply:<id>`, `radon_fan`. Radon ohne eigenen Sensor
kommt aus Nachbarn mit offener Tür (`Hub.radon_through_doors`). Ein
Befeuchter mit `device_class: dehumidifier` wird als Entfeuchter geplant.
Diesel-/Ölheizung: Abschnitt `fuel_heater` (`climate`, `fuel_rate` L/h,
`rated_power`), nur gelesen, kein Control – wird nie geschaltet; Wärme =
L/h × 8900 W, in `heat_supply`, Bilanz (`fuel`) und Lernen.

Vom Nutzer vorgemerkte Ideen (Personen als Wärmequelle, Vorlauf- und
Heizkörperbewertung, Fußboden-/Deckenheizung, zentrale Wärmepumpe,
Pufferspeicher, Solarthermie): `docs/DESIGN.md` → *Ideen für später*.

## Luft und Druck (0.8.0-beta.30)

- `core/airflow.py` (rein): Volumenstrom je Gerät (`fixed`, `sensor`,
  `power`- oder `level`-Kurve), Anemometer-Rechnung, Leckage-Netz je Raum
  (Hülle aus n50 mit n = 0,65, Türen/Treppen/Fenster als Öffnungen mit
  n = 0,5), Newton-Löser `solve`, Barometer-Nullung in Ruhe (`zero`),
  gelernte Undichtheit, `plan_balance` (Hysterese: Start über der Schwelle,
  Stopp unter der halben) und `pressure_goal` (Totband 0,5 Pa bzw. 10 %).
- `airflow_store.py`: eigener Store je Eintrag (Geräte, Barometer je Raum,
  Differenzdrucksensoren, Haus n50 / Außenbarometer, Druckausgleich) plus
  Lernstand. Websocket `climate_mesh/airflow/get|save|reset` in
  `websocket.py`; `heat_load/get` liefert `air` für den Raumplan.
- Hub: `_air_pass` nach `_heat_load_pass`, `snapshot.air`, Sensor
  `air_balance`. `_pressure_targets` regelt den Wochenplan-Bereich
  `pressure` (Ziel in Pa gegen Haus oder außen, ±30 Pa) über Abluft bzw.
  Zuluft des Raums. Der Raum-Wrapper `_plan_fans` erzwingt `fan:`/`supply:`
  aus `pressure_wants` und `balance_wants`, nie bei offenem Fenster; nur
  aktive Räume schalten. `_apply_balance` setzt Soll-Volumenstrom und
  Programm des Lüftungsgeräts nur mit `balance.active`.
- Panel: Einstellungen → „Luft & Druck“ (`frontend/airflow.js`), Zeitplan
  „Druck“ (`schedules.js`), Raumplan-Farbe „Druck“ (`plan.js`, `floorplan.js`).
- Offen: Pfeile der Luftströme im Raumplan; Barometer/Differenzdruck im
  echten Haus noch nicht erprobt.
