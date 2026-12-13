# Changelog

## 0.2.0-beta.5

- **Befeuchter-Tröpfchen**: Solange der Befeuchter läuft und 15 min danach
  wird PM2.5 ignoriert (Luftreiniger, Luftqualität, Lüftungsempfehlung); VOC
  zählt weiter. Attribut `pm25_ignored_humidifier` an der Luftqualität.
- Neue Entität **Luftreiniger max. Stufe nachts** (1–10, Standard 2): begrenzt
  den Luftreiniger in den Ruhezeiten.

## 0.2.0-beta.4

- Ein abgelehnter Befehl startet keine Mindestlaufzeit mehr; das Gerät wird
  nach dem Fehler-Abstand sofort geschaltet.

## 0.2.0-beta.3

- Neue Raum-Option **Befeuchter Wassermangel** (Binärsensor): bei leerem Tank
  bleibt der Befeuchter aus, Begründung „water tank empty“.
- Ein Gerät, das einen Befehl ablehnt, wird erst nach 15 min erneut versucht
  (Status zeigt Fehler und Uhrzeit des nächsten Versuchs).

## 0.2.0-beta.2

- Die Sollwert-Korrektur der Split-Klima reicht jetzt bis ±6 K (vorher ±3 K)
  und lernt schneller: Der eigene Sensor der Klima liegt meist 3–4 K daneben.
  Seine Temperatur wird weiterhin nirgends verwendet.

## 0.2.0-beta.1

**Aktive Steuerung** – pro Raum umschaltbar, Standard bleibt der Schattenmodus.

- Neue Entität **Steuerung** (Schatten / Aktiv) mit Plan, Begründung und Status
  je Gerät.
- Split-Klima: Modus, Sollwert mit gelernter Korrektur, **automatische
  Lüfterstufe** (nach Abstand zum Sollwert, nachts leise, bei PV-Einspeisung
  stärker), Weiterlaufen statt Takten, Trocknen bei hoher Feuchte.
- Neue Raum-Option **Umschalttemperatur außen**: darunter heizt die Fernwärme
  statt der Klima.
- Heizkörper (Tado): Sollwert oder Reserve 2 K darunter, solange die Klima heizt.
- Befeuchter und Luftreiniger nach Hygrostat und Luftqualität.
- Schutz: nur Änderungen senden, Ein/Aus höchstens alle 10 min, offenes Fenster
  sofort, manuelle Änderung am Gerät hat 60 min Vorrang.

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
