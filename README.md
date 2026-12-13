# ClimateMesh

Raumklima-Orchestrierung für Home Assistant. ClimateMesh steuert pro Raum alle
vorhandenen Geräte – Split-Klima, Fernwärme-Heizkörper, Lüfter, Be- und
Entfeuchter, Luftreiniger – so, dass der Raum möglichst effizient die Werte
eines einzigen **Master-Thermostats** und **Master-Hygrostats** erreicht.

> **Status: Beta, Schattenmodus.** Die Integration rechnet, schätzt und
> entscheidet, steuert aber noch **kein** Gerät. So lassen sich die
> Entscheidungen im Alltag prüfen, bevor sie wirksam werden.

## Installation (HACS)

1. HACS → Integrationen → ⋮ → *Benutzerdefinierte Repositories* →
   `https://github.com/Taumi007/ha-climate-mesh`, Kategorie *Integration*.
2. *ClimateMesh* herunterladen (Beta-Versionen einblenden), Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → *Integration hinzufügen* → *ClimateMesh*.
4. Beim Eintrag *ClimateMesh* mit **Raum hinzufügen** jeden Raum anlegen.

## Konfiguration

**Haus** (einmal): Außentemperatur, optional Außenfeuchte, Feinstaub außen,
Wettervorhersage; Fernwärme (Leistung des Wärmezählers, Heizkreispumpe, Vor-
und Rücklauftemperatur); Netz- und PV-Leistung; Strompreis, Einspeisevergütung,
Fernwärmepreis.

**Raum** (je Raum): Temperatur (plus Ersatzsensoren), Feuchte, CO₂, PM2.5, VOC,
Radon; Fenster, Außentüren, Innentüren; Split-Klima mit Leistungsmessung;
Heizkörperthermostat mit Ventilöffnung und Nennleistung; Befeuchter,
Luftreiniger, Lüfter; Ruhezeiten.

## Entitäten pro Raum

| Entität | Bedeutung |
|---|---|
| Thermostat (`climate`) | Master-Thermostat: Aus / Heizen / Kühlen / Auto, Presets Komfort, Eco, Schlafen, Abwesend, Boost. `hvac_action` zeigt die Entscheidung. |
| Hygrostat (`humidifier`) | Ziel-Luftfeuchte; Aktion befeuchten / entfeuchten |
| Temperatur, Luftfeuchtigkeit | Fusionierter Messwert (Attribut `source`) |
| Taupunkt, Absolute Luftfeuchtigkeit | Psychrometrie |
| Feuchte an der Wandoberfläche, Schimmelrisiko | Oberflächenfeuchte der kältesten Außenwand (f<sub>Rsi</sub> = 0,7) |
| Maximale Feuchte für Wände | Höchste Raumfeuchte, bei der die Wand unter 75 % bleibt – begrenzt den Hygrostaten |
| Wärmeleistung Split-Klima, COP, Wärmekosten | Elektrische Leistung × geschätzter COP; Grenzkosten inkl. PV-Überschuss |
| Wärmeleistung Heizkörper | EN 442 aus Vor-/Rücklauf, sonst Anteil am Wärmezähler |
| Wärmezufuhr | Summe aller Quellen |
| Bedarf | Heizen / Kühlen / Keiner, mit Begründung |
| Empfohlene Quelle | Günstigste verfügbare Quelle, mit Begründung und allen Optionen |
| Luftqualität, Lüften empfohlen | CO₂, PM2.5, VOC, Radon |
| Fenster offen | Fenster oder Außentür offen |

Am Haus-Gerät: **Heizkörpermodell Summe** und **Abdeckung** – wie viel der vom
Wärmezähler gemessenen Leistung die modellierten Heizkörper erklären.

## Entwicklung

```bash
pip install -r requirements_test.txt ruff
ruff check . && ruff format --check . && pytest
```

Architektur und Fahrplan: [docs/DESIGN.md](docs/DESIGN.md).
