# Übergabe – Stand 0.6.0-beta.11 (Dezember 2026)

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
    radiator.py, heat_pump.py, economy.py, dispatch.py, schedule.py …
  coordinator.py   Hub + RoomController: Snapshot je Raum, Entscheidung, Pläne
  control.py       führt Pläne aus – nur im Modus Aktiv
  sensor.py …      Entitäten (Wärmezufuhr, Wärmeverlust, Auslastung, …)
  heat_load.py, measurement.py, presets.py, schedules.py
                   .storage-Stores (ohne Reload gespeichert)
  ws_config.py     Einstellungen-API (gleiche Schemas wie Config-Flow)
  ws_heat_load.py  Heizlast-/Mess-API, Übersicht (_results)
  websocket.py     climate_mesh/get, Presets, Zeitpläne
  frontend/        Panel, ES-Module ohne Build-Schritt
    climate-mesh-panel.js  Hauptansicht (Räume, Netz), Kopfzeile
    sheet.js       Raumblatt
    settings.js    Einstellungen (Kategorien, Räume, Geräte, Verschieben,
                   Bereichs-Warnung, Seitenleiste/Tableiste)
    heat-load.js   Heizlast-Editor + Übersicht + Messung
    presets.js, schedules.js, net.js, radiator-assistant.js, i18n.js, style.js
```

Konfiguration: ein Hub-Config-Entry mit Subentries `room` und `connection`.
Jede Änderung über die Einstellungen-API lädt die Integration neu (Update-Listener).
Websocket-Befehle (alle Admin): `climate_mesh/get`, `config/{get,hub,room,
room/remove,connection,connection/remove,move_device}`,
`heat_load/{get,house,room,preview}`, `measurement/{start,stop,dismiss}`,
`preset/{add,remove,set}`, `schedule/{save,remove}` (jeweils mit Präfix
`climate_mesh/`).

## Prüfen

```bash
pip install -r requirements_test.txt ruff
ruff check . && ruff format --check . && pytest -q tests/ -p no:logging
for f in custom_components/climate_mesh/frontend/*.js; do node --check "$f"; done
```

Stand beta.11: 138 Tests grün (HA 2026.2.x und Python 3.14).

UI-Prüfung: Ein Playwright-Harness lag nur im alten Container (nicht im
Repo). Neu aufbauen: `index.html`, die `frontend/` lädt, `climate-mesh-panel`
anlegt und ein Mock-`hass` mit `states`, `entities`, `callWS` (Antworten für
`climate_mesh/get`, `config/get`, `heat_load/get`, Area-/Floor-Registry,
`history/history_during_period`) setzt; dann Screenshots Desktop 1400–1600 px
und iPhone 14. Chromium + Playwright sind in Cloud-Containern vorinstalliert.

## Release

1. Version in `custom_components/climate_mesh/manifest.json` erhöhen
   (`0.6.0-beta.N`), Eintrag oben in `CHANGELOG.md`.
2. Commit, `git push origin main`. Die Action *Release* erstellt für jede neue
   Version einen GitHub-Release (Pre-Release bei `-beta`), *Validate* prüft
   hassfest/HACS. Status: `gh api "repos/Taumi007/ha-climate-mesh/actions/runs?head_sha=SHA"`.
3. Installation über den HA-MCP-Server des Nutzers: HACS
   `update_information` und `download` (Repository-ID `1494523671`,
   Version `v0.6.0-beta.N`), dann `ha_restart(confirm=True)`, warten,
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
- **Übersicht** nebeneinander: Fläche · Heizlast Norm (−12/Auslegung) ·
  heute außen/Auslegung innen · heute außen/Soll · Zufuhr Ø 1 h (Recorder) ·
  Abweichung W/% · W/K berechnet/gemessen/Abweichung; nach Etage gruppiert
  oder alphabetisch, Summen inkl. Wohnfläche.
- **Einstellungen**: Seitenleiste oder Tableiste (Automatisch < 1180 px),
  pro Gerät in `localStorage`.
- **Gerät verschieben** (⇄ in der Gerätekarte) – `config/move_device`.
- **Bereichs-Warnung**, wenn eine Entität in HA in einem anderen Bereich liegt.

## Offene Frage / nächster Schritt: Wärme aus Nachbarräumen

Die **Zufuhr** in der Übersicht ist nur die Wärme der eigenen Geräte des Raums
(`heat_supply` = Split thermisch + Heizkörper + Heizlüfter). Wärme, die z. B.
der Split im Gang EG in Wohnzimmer/Bad/OG schiebt, steht beim Gang (zu hoch)
und fehlt bei den Nachbarn (zu niedrig).

Vorhanden: `snapshot.neighbour_heat` (Attribut `neighbour` des
Wärmezufuhr-Sensors) = Split-Leistung × Reichweite über den Graphen. Das ist
ein **Reichweitemaß, keine Energiebilanz** – die Anteile eines Splits summieren
sich über alle Nachbarn auf über 100 %, darf also nicht einfach addiert werden.

Vorgeschlagener Weg (mit dem Nutzer abstimmen):

1. **Zonenbilanz** als robuste Basis: Räume, die über offene Verbindungen
   (Durchgang, Treppe, offene Tür) verbunden sind, bilden eine Zone; in der
   Übersicht Zufuhr und Bedarf je Zone vergleichen. Physikalisch sauber, keine
   Annahmen.
2. **Umverteilung je Raum** innerhalb der Zone: Überschuss eines Raums
   (Zufuhr − Bedarf bei Ist-Temperatur) auf die Nachbarn verteilen, gewichtet
   mit Bedarf × Durchlass (`transfer` der Verbindung) bzw. normierter
   Reichweite. Spalten „Zufuhr eigen“, „+/− Nachbarn“, „Zufuhr netto“.
3. Später (Phase 5, RC-Modell): Kopplung je Verbindung in W/K aus den
   Messdaten lernen; dann ersetzt die gelernte Kopplung den Durchlass.

## Fahrplan (Rest)

Siehe `docs/DESIGN.md` → Fahrplan. Offen: Phase 5 Lernen (RC-Modell, COP-Kurve,
Abtauen, Bivalenzpunkt, Tado-Offsets), 6 Fernwärme ECL310 per Modbus
(braucht erst Modbus-Zugang), 7 Lüftung/Radon/Luftreiniger nach Feinstaub
außen, 8 Free Cooling/Markise/Wetterprognose, 9 PID + Autotune für Heizlüfter,
10 Grundriss-Karte. Empfehlung war Phase 5 als nächstes.
