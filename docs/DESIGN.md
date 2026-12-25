# ClimateMesh – Design

## Ziel

Pro Raum gibt es **einen** Master-Thermostat und **einen** Master-Hygrostat.
ClimateMesh nutzt alle Geräte, die den Raum erreichen, um diese Ziele mit den
geringsten Kosten zu halten – und begründet jede Entscheidung.

## Architektur

```
custom_components/climate_mesh/
├── core/            reine Python-Modelle, ohne Home-Assistant-Importe
│   ├── psychro.py      Taupunkt, absolute Feuchte, Wandoberfläche, Schimmel
│   ├── radiator.py     Heizkörperleistung (EN 442, Zähleranteil)
│   ├── heat_pump.py    COP-Modell der Split-Klima
│   ├── air_quality.py  CO₂, PM2.5, VOC, Radon → Stufen, Lüftungsempfehlung
│   ├── hvac_mode.py    Heizen / Kühlen / Nichts (mit Hysterese)
│   ├── economy.py      Tarife, Grenzkosten des Stroms (PV-Überschuss)
│   └── dispatch.py     Quellenwahl nach Kosten mit Strafen
├── coordinator.py   Hub + RoomController: liest Zustände, ruft core auf
├── config_flow.py   Haus-Eintrag + Subentry „Raum“
└── climate/humidifier/sensor/binary_sensor.py
```

* **Push-basiert**: Zustandsänderungen aller konfigurierten Entitäten lösen
  eine Neubewertung aus; zusätzlich ein Takt pro Minute (Ruhezeiten, veraltete
  Sensoren).
* **Veraltete Sensoren**: ein Wert, der länger als 3 h nicht gemeldet wurde
  (`last_reported`), gilt als fehlend; dann greifen Ersatzsensoren.
* **Schatten / Aktiv** pro Raum (`select`, Standard Schatten). Jeder Raum
  plant immer (`core/actuation.py`, reine Funktionen); nur im Aktivmodus
  bringt der Ausführer (`control.py`) die Geräte dorthin. Ein Test sichert ab,
  dass ein Raum im Schattenmodus keinen Dienst aufruft.
* **Ausführer**: vergleicht Plan und Ist, sendet nur Unterschiede, Ein/Aus
  höchstens alle 10 min (außer Fenster offen / Master aus). Eine fremde
  Änderung an einem gesteuerten Feld (Benutzer-Kontext, oder später als 2 min
  nach dem eigenen Befehl) pausiert das Gerät 60 min.

## Modelle

### Heizkörper (aus `configuration_pack_radiators.yaml` weiterentwickelt)

Bisher: Gewicht = Nennleistung × Ventilöffnung; die Zählerleistung wird nach
Gewicht verteilt. Das stimmt nur, wenn alle Heizkörper bekannt sind.

Jetzt, wenn Vor- und Rücklauf des Heizkreises bekannt sind (ECL310):

    Q = Ventil · Q_n · (ΔT_log / ΔT_log,n)^n,  n ≈ 1,3, Normpunkt 75/65/20 °C

Die Summe aller Räume im Verhältnis zum Wärmezähler („Abdeckung“) zeigt, wie
gut das Modell passt bzw. welcher Anteil auf Warmwasser, Verteilverluste und
noch nicht konfigurierte Räume entfällt. Daraus wird später ein
Kalibrierfaktor gelernt.

### Split-Klima

COP nach Carnot-Anteil (η = 0,45, Kondensation Raum + 15 K, Verdampfung
außen − 8 K), begrenzt auf 1–6. Wärmeleistung = elektrische Leistung × COP,
sobald mehr als 30 W (Standby) gemessen werden. Wird später durch eine aus
Messungen gelernte COP-Kurve ersetzt.

### Split im Nachbarraum

Heizt der Split eines Nachbarraums einen Raum durch offene Türen, wartet der
Heizkörper dort als Reserve 2 K unter dem Sollwert. `core/assist.py` prüft,
ob das reicht: ankommende Wärme = Austausch der Verbindung (W/K) ×
Temperaturunterschied. Der Austausch kommt aus dem gelernten Wert der
Verbindung, sonst aus dem Raummodell (nur bei einer einzigen offenen
Verbindung), sonst aus dem angenommenen Durchlass. Bleibt die ankommende
Wärme unter 90 % des Wärmeverlusts beim Sollwert, oder liegt der Raum eine
Stunde mehr als 0,3 K unter dem Sollwert, heizt der Heizkörper auf den
vollen Sollwert mit; der Split bleibt an. Solange der Nachbar-Split
einbläst, lernt nur die Verbindung, nicht das Raummodell.

### Kosten

Grenzkosten je kWh Wärme: Split = Strompreis / COP, wobei Strom aus aktuellem
PV-Überschuss nur die entgangene Einspeisevergütung kostet; Fernwärme =
Arbeitspreis. In Ruhezeiten wird die Split mit Faktor 1,5 bestraft; unter
COP 1,8 ist sie zum Heizen gesperrt.

### Heizen / Kühlen / Nichts

* kalt innen → heizen
* zu warm innen, außen kühler → nichts (die Hülle kühlt kostenlos)
* zu warm innen und außen → kühlen
* Hysterese 0,3 K; Totband zwischen Heiz- und Kühlsollwert ≥ 1 K

### Feuchte

Die Wandoberfläche wird mit T_si = T_a + 0,7 · (T_i − T_a) geschätzt. Der
Hygrostat begrenzt sein Ziel so, dass dort höchstens 75 % entstehen, und
arbeitet mit ±5 % Band.

## Fahrplan

| Phase | Inhalt | Stand |
|---|---|---|
| 1 | Gerüst, Haus + Räume, Schattenmodus, Modelle, Schlafzimmer | **Beta** |
| 2 | Aktive Steuerung Schlafzimmer: Split (Modus, Sollwert, Lüfterstufe, Nacht leise), Tado-Sollwert, Levoit, Dyson; Schalter Schatten/Aktiv pro Raum; Mindestlaufzeiten | **Beta** |
| 3 | Zeitpläne mit bevorzugten Quellen; PV-Bonus; Sommer-Niedertarif; Lüftungserinnerung als Benachrichtigung | **Beta** |
| 4 | Raum-Netz: Kanten (Tür, offen, Treppe), Reichweite der Splits über offene Türen, Durchzug, vertikale Kopplung EG↔OG | **Beta** (Decke als Wärmekopplung folgt mit dem RC-Modell in Phase 5) |
| 5 | Lernen: RC-Modell je Raum (UA, C) aus Auskühlkurven; Personenwärme (Belegung aus CO₂/Präsenzmelder); COP-Kurve und Abtauerkennung aus Shelly-Messung; Bivalenzpunkt; Tado-Offset für Gang EG, Klo EG, Bad OG | **Beta** RC-Modell je Raum mit Personenwärme (nur Anzeige), COP-Kurve (gelerntes η der Splits), Abtauerkennung (beta.19); Bivalenzpunkt (Anzeige) und Tado-Offset ins Ventil nur ohne Funk-Raumthermostat (0.7.0-beta.22); gelernter Luftaustausch je Verbindung in W/K aus dem Rest der Raumbilanz (0.7.0-beta.26) |
| 6 | Fernwärme: ECL310 per Modbus – Heizkurvenüberwachung mit Repair-Vorschlägen, optional automatisch; Sommerbetrieb (nur Warmwasser); Rücklaufkennzahl | **Beta** Rücklaufkennzahl (0.8.0-beta.11); Steigungsvorschlag, Sommerbetrieb (0.7.0-beta.17); Parallelverschiebung über die Komforttemperatur aus den Ventilöffnungen, ohne unterdimensionierte Heizkörper (0.7.0-beta.22) |
| 7 | Lüftung & Luft: Einzellüfter (Zu-/Abluft, Paare), Radon im Keller (keine reine Abluft!), Luftreiniger bei Feinstaub außen, Differenzdruck | **Beta** Lüftungssteuerung mit Zuluft-Paaren und Radon (0.7.0-beta.16/17); Differenzdruck offen |
| 8 | Free Cooling, Markise/Rollläden als Solar-Stellglied, Wetterprognose (Vorheizen, Gebäudemasse als PV-Speicher) | **Beta** Wärmebedarf der nächsten 24 h aus der stündlichen Vorhersage (Anzeige); Vorheizen mit gelernter Aufheizgeschwindigkeit (0.7.0-beta.18); freie Kühlung über Lüfter und Beschattung mit Jalousien/Markisen (0.7.0-beta.19); Gebäudemasse als PV-Speicher über den PV-Bonus |
| 9 | Heizlüfter mit PID + Autotune (Relais-Methode), Co-Heating-Test zur Wärmebedarfsmessung | **Beta** Co-Heating-Messung (Heizlüfter mit Hysterese); PID mit SlowPWM/SigmaDelta und Relais-Autotune (0.7.0-beta.20) |
| 10 | Heizlast nach EN 12831 aus Hüllflächen als Startwert; Grundriss-Karte | **Beta** Heizlast-Editor; Grundriss-Karte als Tab „Raumplan“ (2D mit Wärmekarte und Strömen, 3D, Plan-Editor, seit 0.6.0-beta.23) |
| 11 | Hydraulik-Check (auch mit mehreren Heizkörpern je Raum am selben Ventil, 0.7.0-beta.27): reicht die Vorlauftemperatur (zu hoch / passt / zu niedrig, aus Ventilöffnungen und Raumbilanz), welche Heizkörper sind unterdimensioniert (nötige Leistung bei Auslegung gegen EN-442-Leistung bei aktuellem Vorlauf) – Vorschlag für die Heizkurve | **Beta** (0.6.0-beta.18): Urteil, Engpass, unterdimensioniert, Heizkurve aus Raummodellen; Vorschlag an den ECL folgt mit Phase 6 |
| 12 | Weitere Wärmeabgabe: Fußbodenheizung (träge, Estrich als Speicher, Vorlauf/Rücklauf je Kreis, Stellantriebe), Deckenheizung/-kühlung | **Beta** (0.7.0-beta.28): EN 1264 mit Belag und Oberflächengrenze, Estrich als Verzögerung, PI + Vorsteuerung, SlowPWM in HA oder Prozent an einen ESP, Kühlen mit Taupunktschutz |
| 13 | Weitere Erzeuger: zentrale Wärmepumpe (Luft/Wasser, Sole/Wasser; COP über Vorlauf und Quelle, Sperrzeiten, Warmwasser-Vorrang), Pufferspeicher (Ladezustand aus Schichtfühlern, PV-Überschuss einspeichern), Solarthermie (Ertrag, Vorrang vor anderen Quellen) | **Beta** (0.7.0-beta.29): COP-Modell mit gelerntem Gütegrad, EVU-Sperre und Warmwasser-Vorrang, Wärmepreis statt Fernwärmepreis; Pufferladung aus Schichtfühlern, PV-Überschuss (Sollwert nur opt-in); Solarertrag und Vorrang (Anzeige) |
| UI | Panel in der Seitenleiste im Stil von ha-power-tree: Räume je Stockwerk, Raumblatt, Raumnetz; für die HA-App am iPhone | **Beta** inkl. Raumplan (2D/3D) |

## Ideen für später (vom Nutzer vorgemerkt)

* ~~**Personen im Raum verzerren die Heizlast.**~~ Umgesetzt in
  0.6.0-beta.17: Belegung aus Präsenzmelder oder CO₂-Anstieg, Personenwärme
  als fünfter Parameter im Raummodell, Co-Heating-Messung pausiert.
* ~~**Vorlauftemperatur und Heizkörper bewerten**~~ (Phase 11, umgesetzt in 0.6.0-beta.18). Aus Heizlast, Nennleistung,
  Exponent, Ventilöffnung und Raumtemperatur je Raum die nötige
  Übertemperatur bzw. Vorlauftemperatur rückrechnen. Daraus: Vorlauf
  ausreichend / zu hoch (alle Ventile weit zu) / zu niedrig (Räume mit
  offenem Ventil erreichen den Sollwert nicht); **unterdimensionierte
  Heizkörper** als die Räume, die beim nötigen Vorlauf auch voll offen zu
  wenig liefern; Vorschlag für die Heizkurve (passt zu Phase 6, ECL310).
* **Weitere Wärmequellen** (Phasen 12–13; für befreundete Nutzer mit anderen Anlagen):
  * **Fußbodenheizung**: träge, niedriger Vorlauf, Selbstregeleffekt;
    Leistung je m² nach EN 1264 (q ≈ K·ΔT^1,1), Estrich als Speicher im
    Modell, Stellantriebe/Raumthermostate als Ventil.
  * **Deckenheizung** (seltener): wie Fußbodenheizung, aber geringere
    Leistung je m² und anderer Strahlungsanteil.
  * **Zentrale Wärmepumpe** (Luft/Wasser, Sole/Wasser): COP abhängig von
    Vorlauf- und Quellentemperatur, Taktung, Abtauen, Sperrzeiten des
    Netzbetreibers, PV-Überschuss, Warmwasser-Vorrang; Heizkreise statt
    Einzelgerät je Raum.
  * **Pufferspeicher**: Ladezustand aus mehreren Temperaturfühlern, als
    Speicher für günstigen Strom/PV und als Quelle für die Heizkreise.
  * **Solarthermie**: Kollektorertrag (Kollektor-, Speicher-,
    Außentemperatur, Pumpe), Vorrang vor anderen Quellen, Speicher laden.
  Dafür braucht es ein allgemeineres Quellenmodell (Wärmeerzeuger → Speicher →
  Heizkreis → Raum-Übergabe) statt der heutigen festen Gerätearten je Raum.

* **Sonne in Heizlast und Prognose** – umgesetzt in 0.7.0-beta.31: Lichtsensor je
  Raum als sechster Parameter im Raummodell (W je klx Tageslicht, lernt auch
  tagsüber), Fenstergewinn aus Seite, Fläche, g-Wert und Fassadenstrahlung
  (Sonnenstand, Erbs-Aufteilung; Prognose: Klarhimmel × Bewölkung), gelernter
  Anteil je Raum, Jalousien/Markisen als Abschattung, Schalter
  *Fensterdämmung eingesetzt* (Winter: Wolle zählt im U-Wert, keine Sonne).
  Steuerung in 0.7.0-beta.33 (`core/sun_control.py`): *Warten auf die Sonne*
  – höchstens 1 K unter dem Sollwert bleiben Split und Heizlüfter aus, wenn
  die Sonne den Wärmeverlust jetzt und laut Prognose die nächsten 2 h deckt
  und der Überschuss (über die gelernte Wärmekapazität) die Lücke in dieser
  Zeit schließt; ohne gelernte Kapazität nur bis 0,3 K. Heizkörper bleiben
  ihrem Thermostat überlassen, Boost hat Vorrang. Vorheizen rechnet zur
  gelernten Aufheizrate den Sonnenüberschuss vor dem Umschaltzeitpunkt dazu
  und startet an sonnigen Morgen später. Vorhänge seit 0.8.0-beta.11. Ursprüngliche
  Notizen:
  * Solarer Gewinn je Fenster: Fläche × g-Wert × Strahlung auf die
    Fassadenrichtung (aus Sonnenstand und Globalstrahlung der Prognose,
    Diffusanteil auch auf der Nordseite), Rahmenanteil abziehen.
  * **Jalousien/Rollläden:** wenn eine `cover`-Entität da ist, ihre
    Position als Abschattung (geschlossen ≈ 0,1–0,3 des Gewinns,
    Lamellenwinkel wenn bekannt); geschlossen nachts zusätzlich als kleiner
    Zusatzwiderstand (ΔR ≈ 0,1–0,2 m²K/W) vor dem Fenster. Ohne Entität
    ein fester Faktor je Fenster.
  * **Vorhänge:** fester Abschattungsfaktor je Fenster (hell ≈ 0,5, dunkel
    ≈ 0,3), optional über eine Eingabe/Entität „zugezogen“; als Dämmung
    vernachlässigbar.
  * **Mineralwolle hinter dem Ladenfenster:** in den Bauteilschichten schon
    als Dämmung modelliert (Vorlage „Holzfenster 1960 mit Wolle“). Dort kein
    Sonnengewinn ins Rauminnere; die Scheibe vor der Wolle wird warm,
    die Wärme bleibt aber im Zwischenraum. Also: Fenster mit Dämmschicht
    in den Schichten bekommen den Gewinn 0 (oder nur über einen kleinen
    Durchgangsanteil).
  * Lernen: der Sonnenanteil als eigener Parameter im RC-Modell
    (W je W/m² Strahlung), damit falsch angenommene g-Werte oder
    Abschattung sich selbst korrigieren.
  * Steuerung: vorhersehbare Sonne → Vorheizen früher beenden, Splits
    nicht anwerfen; im Sommer Jalousie-Empfehlung (nur Hinweis).

## Bekannte Konflikte im bestehenden Setup

Geprüft vor Phase 2 (Schlafzimmer):

* `Schlafzimmer Klimaanlage Automatik` stellt nur die Tarife der
  Energiezähler nach dem Modus der Klima um; die Zweige, die Geräte schalten,
  sind deaktiviert. Verträglich – zählt die von ClimateMesh gesetzten Modi mit.
* `Schlafzimmer Klimamodus Automatik` (aus) schaltete unter einer
  Außentemperatur-Grenze (−7 °C) von Klima auf Fernwärme. Übernommen als
  *Umschalttemperatur außen* im Abschnitt Split-Klima.
* `Schlafzimmer Luftbefeuchter - Überwachung` meldet nur den leeren Tank.
  Verträglich.
