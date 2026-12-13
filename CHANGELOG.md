# Changelog

## 0.1.0-beta.3

- Geräteinfos werden in einem Schritt erzeugt; Home Assistant 2026.12 meldet
  keine Warnung mehr zu `DeviceInfo` (seit 2026.12 eine Datenklasse).

## 0.1.0-beta.2

- Keine Deprecation-Warnungen mehr unter Home Assistant 2026.12: Thermostat
  nutzt `native_*`-Temperaturen, Raum-Geräte verweisen per `via_device_id`
  auf das Haus-Gerät, Gerätesuche per `async_get_device_by_identifier`.
  Ältere Versionen werden weiter unterstützt.
- CI testet zusätzlich gegen das aktuelle Home Assistant (Python 3.14).

## 0.1.0-beta.1

Erste Beta im **Schattenmodus**: ClimateMesh rechnet und entscheidet, steuert
aber noch kein Gerät.

- Haus-Eintrag (Außen, Fernwärme, Energie und Tarife) und ein Subentry pro Raum
- Master-Thermostat (Aus/Heizen/Kühlen/Auto, Presets) und Master-Hygrostat
- Taupunkt, absolute Feuchte, Feuchte an der Wandoberfläche, Schimmelrisiko,
  maximale Raumfeuchte für die Wände
- Split-Klima: COP-Schätzung, Wärmeleistung, Grenzkosten inkl. PV-Überschuss
- Heizkörperleistung nach EN 442 aus Vor- und Rücklauf (sonst Anteil am
  Wärmezähler); Abdeckung des Heizkörpermodells am Haus-Gerät
- Luftqualität (CO₂, PM2.5, VOC, Radon) und Lüftungsempfehlung
- Heizen/Kühlen/Nichts nach Innen- und Außentemperatur, Quellenwahl nach
  Kosten mit Ruhezeiten-Strafe; jede Entscheidung mit Begründung
