# ClimateMesh

Raumklima-Orchestrierung für Home Assistant. ClimateMesh steuert pro Raum alle
vorhandenen Geräte – Split-Klima, Fernwärme-Heizkörper, Lüfter, Be- und
Entfeuchter, Luftreiniger – so, dass der Raum möglichst effizient die Werte
eines einzigen **Master-Thermostats** und **Master-Hygrostats** erreicht.

> **Status:** Die stabile Version ist 0.6.0, neue Funktionen kommen zuerst
> als Beta (Beta-Versionen in HACS einblenden). Jeder Raum startet im
> **Schattenmodus**: ClimateMesh
> rechnet und zeigt, was es tun würde, steuert aber kein Gerät. Erst mit
> *Steuerung → Aktiv* werden die Geräte des Raums angesteuert.

## Installation (HACS)

1. HACS → Integrationen → ⋮ → *Benutzerdefinierte Repositories* →
   `https://github.com/Taumi007/ha-climate-mesh`, Kategorie *Integration*.
2. *ClimateMesh* herunterladen, Home Assistant neu starten. Wer neue Funktionen
   früher möchte, blendet in HACS die Beta-Versionen ein.
3. Einstellungen → Geräte & Dienste → *Integration hinzufügen* → *ClimateMesh*.
4. Beim Eintrag *ClimateMesh* mit **Raum hinzufügen** jeden Raum anlegen.

## Konfiguration

Alles lässt sich wahlweise unter *Einstellungen → Geräte & Dienste* oder im
Panel unter dem **Zahnrad** (Reiter *Einstellungen*) einrichten – dort auch
Etagen, Bereiche, Räume und Verbindungen anlegen und löschen.

**Haus** (einmal): Außentemperatur, optional Außenfeuchte, Feinstaub außen,
Wettervorhersage, Sonneneinstrahlung; Fernwärme (Leistung des Wärmezählers, Heizkreispumpe, Vor-
und Rücklauftemperatur); Netz- und PV-Leistung; Strompreis, Einspeisevergütung,
Fernwärmepreis.

**Raum** (je Raum): Temperatur und Feuchte (je plus Ersatzsensoren), CO₂, PM2.5,
VOC, Radon; Fenster, Außentüren, Innentüren; Split-Klima mit Leistungsmessung;
Heizkörperthermostat mit Ventilöffnung und Nennleistung; Befeuchter,
Luftreiniger, Lüfter; Ruhezeiten. Ein Heizkörper ohne Thermostat bekommt nur
die Nennleistung und die Art „Handventil“ oder „Thermostatkopf“; Öffnung bzw.
Stufe stellst du an der Entität des Raums oder im Raumblatt der Oberfläche
ein, wo ClimateMesh auch eine Einstellung empfiehlt.

## Entitäten pro Raum

| Entität | Bedeutung |
|---|---|
| Thermostat (`climate`) | Master-Thermostat: Aus / Heizen / Kühlen / Auto, Presets Komfort, Eco, Schlafen, Abwesend, Boost, eigene Presets und Manuell; Sollwerte je Raum und Preset im Panel unter *Einstellungen → Presets*, Wochenzeitpläne je Raumgruppe unter *Einstellungen → Zeitpläne*. `hvac_action` zeigt die Entscheidung. |
| Hygrostat (`humidifier`) | Ziel-Luftfeuchte; Aktion befeuchten / entfeuchten |
| Temperatur, Luftfeuchtigkeit | Fusionierter Messwert (Attribut `source`) |
| Taupunkt, Absolute Luftfeuchtigkeit | Psychrometrie |
| Feuchte an der Wandoberfläche, Schimmelrisiko | Oberflächenfeuchte der kältesten Außenwand (f<sub>Rsi</sub> = 0,7) |
| Maximale Feuchte für Wände | Höchste Raumfeuchte, bei der die Wand unter 75 % bleibt – begrenzt den Hygrostaten |
| Wärmeleistung Split-Klima, COP, Wärmekosten | Elektrische Leistung × geschätzter COP; Grenzkosten inkl. PV-Überschuss |
| Wärmeleistung Heizkörper | EN 442 aus Vor-/Rücklauf, sonst Anteil am Wärmezähler |
| Wärmezufuhr | Summe aller Quellen |
| Wärmeverlust | Berechneter Verlust jetzt (Heizlast-Editor), Attribute: Heizlast bei Norm-Außentemperatur, Verlust nach außen in W/K, Deckung durch die Wärmezufuhr |
| Bedarf | Heizen / Kühlen / Keiner, mit Begründung |
| Empfohlene Quelle | Günstigste verfügbare Quelle, mit Begründung und allen Optionen |
| Luftqualität, Lüften empfohlen | CO₂, PM2.5, VOC, Radon |
| Fenster offen | Fenster oder Außentür offen |

| Steuerung (`select`) | **Schatten** (nur anzeigen) oder **Aktiv**. Attribute je Gerät: Plan, Begründung, Status (gesendet, synchron, Mindestlaufzeit, manuell übersteuert bis …) und die gelernte Sollwert-Korrektur der Klima |

### Aktive Steuerung

* **Split-Klima**: Heizen oder Kühlen, wenn sie die günstigste Quelle ist. Der
  Sollwert der Klima ist der Raum-Sollwert plus eine langsam gelernte Korrektur
  (bis ±6 K). Die Temperaturanzeige der Klima wird **nie** verwendet – sie
  misst unter der Decke und liegt meist 3–4 K daneben. Die **Lüfterstufe** folgt dem Abstand zum
  Sollwert (quiet → low → medium → high), ist in den Ruhezeiten immer *quiet*
  und läuft bei PV-Einspeisung eine Stufe höher. Ist der Sollwert erreicht,
  läuft sie leise weiter, statt zu takten, bis der Raum 1 K darüber liegt.
  Trocknen, wenn es zu feucht ist und außen über 12 °C hat. Unter der
  **Umschalttemperatur außen** heizt sie nicht.
* **Heizkörper (Tado)**: Raum-Sollwert, wenn die Fernwärme heizt; 2 K darunter
  als Reserve, solange die Klima heizt; aus bei offenem Fenster oder Kühlen.
* **Befeuchter**: an unter dem Ziel (begrenzt durch die Wände), Schlafmodus in
  den Ruhezeiten.
* **Luftreiniger**: an bei erhöhtem PM2.5 oder VOC (Auto); nachts höchstens
  die Stufe aus **Luftreiniger max. Stufe nachts** (Standard 2). Solange der
  Befeuchter läuft und 15 min danach gilt PM2.5 als wahrscheinlich
  Tröpfchen: der Luftreiniger bleibt dann auf die Nachtstufe gedrosselt, und
  Luftqualität und Lüftungserinnerung ignorieren PM2.5. Ist die Außenluft
  staubig (Außen-PM2.5 über 25 µg/m³, aus unter 15), filtert er vorbeugend
  auf 20 % (nachts höchstens die Nachtstufe), auch ohne eigenen Raumsensor.
* **Lüfter** (nur Ein/Aus), je Raum mit Zweck: *Feuchte* – über der
  Feuchte-Grenze (Standard 60 %, niedriger wenn kalte Wände es brauchen) und
  nur, wenn die Außenluft absolut mindestens 1 g/m³ trockener ist;
  *Anwesenheit* – solange jemand im Raum ist plus Nachlauf (Standard 10 min);
  *Luftqualität* – CO₂ oder VOC schlecht; *Radon* – Radon im Raum oder in
  einem Nachbarraum, dessen Tür offen ist. Feuchte und Luftqualität warten,
  solange der Raum mehr als 1 K unter dem Heiz-Sollwert liegt (keine
  Wärmerückgewinnung). **Zuluft-Lüfter** laufen immer mit der Abluft; fehlt
  einer, bleibt auch die Abluft aus (Unterdruck saugt Radon an). Eine
  **Radon-Absaugung** läuft dauernd. *Intervall*: feste Laufzeit alle paar
  Stunden (Standard 2 h / 15 min). Bei staubiger Außenluft (PM2.5 über
  25 µg/m³) fallen Intervall- und Luftqualitäts-Läufe aus; Feuchte und Radon
  lüften trotzdem. **Timer**: Aktion
  `climate_mesh.fan_timer` (`entity_id` eines Lüfters, `duration` in min,
  `toggle: true` für einen Taster) oder die Knöpfe im Raum-Sheet – alle
  Lüfter des Raums laufen so lange, auch bei offenem Fenster.
* **Luftentfeuchter** (ein Befeuchter mit Geräteklasse *dehumidifier*): hält
  die Feuchte-Grenze; trocknet der Lüfter mit trockenerer Außenluft, wartet
  er, außer der Raum ist mehr als 10 % zu feucht.
* **Freie Kühlung**: Lüfter-Zweck *Freie Kühlung* – ist der Raum an seinem
  Kühl-Sollwert und die Außenluft mindestens 3 K kühler, nicht feuchter
  (1 g/m³ Spielraum) und nicht staubig, laufen die Lüfter (aus unter 1,5 K
  Unterschied oder 1 K unter dem Sollwert). Ohne Lüfter zeigt das Raum-Sheet
  den Hinweis *Fenster öffnen kühlt*.
* **Beschattung** (Abschnitt *Beschattung*: Jalousien/Rollläden, Markisen,
  Position beim Beschatten): beschattet, wenn der Raum 1 K unter dem
  Kühl-Sollwert oder wärmer ist (oder ein heißer Tag ≥ 26 °C kommt) und die
  Sonne ≥ 250 W/m² scheint; lässt die Sonne herein, wenn der Raum kühl ist
  und es draußen unter 18 °C hat. Sonst bleibt alles, wie es ist (Nacht,
  Sichtschutz, eigene Automationen). Markisen fahren ab 30 km/h Wind ein
  (Windsensor unter *Außen*). Braucht die Sonneneinstrahlung.
* **Diesel-/Ölheizung**: wird **nie geschaltet**, ihre Wärme (Verbrauch in
  L/h × 8,9 kW) zählt aber zur Wärmezufuhr des Raums, zur Hausbilanz und zum
  Lernen.
* **Schutz**: nur Änderungen werden gesendet; Ein/Aus höchstens alle 10 min
  (offenes Fenster schaltet sofort); wer ein Gerät selbst verstellt, hat für
  60 min Vorrang.

### Heizkurve und Sommerbetrieb (Fernwärme-Regler)

* Unter *Fernwärme* den **Heizkreis-Regler** (Klima-Entität, z. B. ECL310)
  und optional die **Heizkurven-Zahl** wählen. ClimateMesh lernt aus Vorlauf,
  Außen- und Raumtemperatur, wie der Regler die Kurve umsetzt, und vergleicht
  sie mit der Kurve aus den Raummodellen (zu kleine Heizkörper ausgenommen).
* Passt eine andere Steigung 24 h lang, erscheint ein **Reparaturhinweis**;
  mit *Heizkurve automatisch* stellt ClimateMesh höchstens einmal am Tag um
  ±0,1 nach.
* **Sommerbetrieb**: liegt das Tagesmittel draußen über der Heizgrenze und
  braucht kein Raum Wärme, wird Frostschutz vorgeschlagen (oder mit
  *Sommerbetrieb automatisch* gesetzt); unter Heizgrenze − 2 K oder bei
  Wärmebedarf zurück auf Zeitprogramm. Ein von Hand gesetzter Frostschutz
  bleibt.
* Beide Automatiken sind standardmäßig aus.

### Zeitpläne, PV und Tarife

* **Zeitplan** je Raum: ein Zeitplan-Helfer (oder `input_boolean`). An =
  Komfort, aus = Absenk-Preset. In einem Zeitplan-Block lassen sich unter
  *Erweiterte Einstellungen → Daten* zusätzlich angeben:
  ```yaml
  preset: boost        # statt Komfort
  source: radiator     # bevorzugte Wärmequelle (heat_pump oder radiator)
  ```
  Ein von Hand gewähltes Preset gilt bis zum nächsten Wechsel des Zeitplans.
* **Vorheizen**: Wird der nächste Block wärmer, beginnt ClimateMesh ihn so
  früh, dass der Raum rechtzeitig warm ist: Abstand zum Ziel ÷ gelernte
  Aufheizgeschwindigkeit (je 5-K-Band der Außentemperatur, aus der
  Vorhersage für die Schaltzeit) + 15 min, höchstens 3 h (je Raum unter
  *Erweitert* einstellbar oder abschaltbar). Gilt für Wochenpläne und
  Zeitplan-Helfer.
* **PV-Bonus**: Wird mehr als die Schwelle eingespeist, heizt die Klima um den
  Bonus wärmer (oder kühlt kälter) – das Gebäude speichert den eigenen Strom.
* **Niedertarif**: Preis, Uhrzeit und Monate (z. B. Sommer-Nachmittag); oder
  eine Entität mit dem aktuellen Strompreis.
* **Lüftungserinnerung**: Dienst z. B. `script.benachrichtigung_senden`,
  zusätzliche Daten z. B.
  ```yaml
  interruption_level: active
  person: [person.ich]
  ```
  Zusätzlich wird immer das Event `climate_mesh_ventilation_reminder` (Raum,
  Stufe, Schadstoffe) ausgelöst – für eigene Automationen.

### Raumnetz

Mit **Verbindung hinzufügen** (am ClimateMesh-Eintrag) werden Räume
verbunden: Tür (mit Kontakt, sonst gilt sie als zu), offener Durchgang oder
Treppe – auch nach *draußen*. Die Stockwerke der HA-Bereiche sagen, was oben
liegt. Daraus folgt:

* **Reichweite**: wie viel einer Klima in welchem Raum ankommt (Tür 50 %,
  Durchgang 70 %, Treppe heizend aufwärts 60 %, abwärts 25 %; kühlend
  umgekehrt – Kälte sinkt). Je Verbindung lässt sich der **Durchlass** in %
  selbst setzen, z. B. 20 % für eine Tür, durch die kaum Luft kommt. Ein Raum ohne eigene Klima kann über *Klima im
  Nachbarraum* mitversorgt werden; ist die Tür zu, heizt die Fernwärme.
* **Durchzug**: hängen über offene Verbindungen zwei Räume mit offenem
  Fenster zusammen. Eine Klima heizt nicht durch ein offenes Fenster in einem
  Raum, den sie gut erreicht.
* Entitäten: **Versorgt durch**, **Durchzug** je Raum; **Raumnetz** am
  Haus-Gerät mit Knoten und Kanten.

Am Haus-Gerät: **Heizkörpermodell Summe** und **Abdeckung** – wie viel der vom
Wärmezähler gemessenen Leistung die modellierten Heizkörper erklären.

### Oberfläche

In der Seitenleiste erscheint **ClimateMesh** (auch in der HA-App am Handy):

* **Räume** – je Stockwerk eine Kachel pro Raum. Antippen öffnet das
  Raumblatt: Betrieb, Solltemperaturen, Profil, Schatten/Aktiv, warum
  ClimateMesh was tut, Geräte, Messwerte und Verbindungen.
* **Netz** – die Räume mit ihren Verbindungen; offene Türen durchgezogen,
  geschlossene gestrichelt. Optional **Wärmefluss zeigen**: Punkte wandern
  von einer laufenden Klima die Linien entlang in die Räume, die sie erreicht
  (orange heizen, blau kühlen; je blasser, desto weniger kommt an).
* **Einstellungen** (Zahnrad ganz rechts) – links die Kategorien Allgemein,
  Energie und Anlagen, Haus und Räume, Heizlast und Benachrichtigungen.
  Unter *Energie und Anlagen → Anlagen im Haus* wählst du, was das Haus hat
  (PV, Fernwärme, Klimaanlagen, Elektroheizungen, Heizkörper, Lüfter,
  Radon); nur diese Anlagen erscheinen in den Einstellungen und im Raum.
  Die Lüftungserinnerung steht unter *Energie und Anlagen → Lüftung →
  Manuell lüften*, der Empfänger unter *Benachrichtigungen*. Für Heizkörper gibt es einen Assistenten, der die Normleistung
  aus Bauform und Maßen oder aus einem Datenblattwert berechnet. Unter *Haus
  und Räume* die Etagen mit ihren Räumen und den angrenzenden Räumen mit
  Durchlass. Jeder Raum hat die Reiter *Einstellungen* und *Heizlast*. Geräte
  eines Raums (Heizkörper, Split-Klima, Elektroheizung, Befeuchter, …)
  erscheinen erst, wenn sie hinzugefügt sind, und sind zugeklappt mit einer
  kurzen Zusammenfassung. Entitäten wählst
  du aus einer gefilterten Liste, die des Raum-Bereichs zuerst. Speichern lädt
  ClimateMesh neu (einige Sekunden); das Panel weist vorher darauf hin.
  Das Raumblatt zeigt die Wärmezufuhr je Quelle (Anteil) und bei den Geräten
  ihre Auslastung; Kacheln und Netz-Knoten die gesamte Wärmezufuhr.
* **Heizlast** – vereinfacht nach EN 12831. Unter *Einstellungen → Heizlast*
  (Desktop) einmal die Bauteile des Hauses anlegen (Schichten mit Dicke und λ, oder ein
  bekannter U-Wert wie beim Fenster, auch mit Zusatzschichten wie Dämmung im
  Fensterladen; Vorlagen helfen), dann im Reiter *Heizlast* jedes Raums Fläche, Höhe, Luftwechsel und
  die Hüllflächen mit ihrem Nachbarn (Außenluft, Erdreich, unbeheizt, feste
  Temperatur oder ein anderer Raum). Wände mit Bruttofläche (ohne Höhe gilt
  die Raumhöhe); Fenster, Türen, Balkontüren und Glasbausteine direkt unter
  ihrer Wand anlegen, ihre Fläche wird abgezogen. Das Ergebnis: Heizlast bei
  Norm-Außentemperatur, Verlust jetzt und Verlust nach außen in W/K.
  Der Reiter speichert von selbst, ohne Neuladen; am iPhone zeigt er nur das
  Ergebnis. Die Übersicht aller Räume und der Wärmebedarf
  der nächsten 24 Stunden stehen im Tab **Daten**, der Plan-Editor mit Etagen
  und Dach unter *Einstellungen → Haus und Räume → Plan bearbeiten* (iPad oder
  Computer).
* **Parallelverschiebung der Heizkurve** (Einstellungen → Fernwärme →
  *Komfort-Sollwert des Reglers*): ClimateMesh liest die Ventile der
  Heizkörper und schlägt vor, die Komforttemperatur des Reglers in Schritten
  von 0,5 K zu senken (alle Ventile drosseln) oder zu heben (ein Raum zu kalt
  bei offenem Ventil); automatisch nur mit *Heizkurve automatisch parallel
  verschieben*. Unterdimensionierte Heizkörper und der Engpass zählen nicht.
* **Bivalenzpunkt** (Tab *Daten*, Räume mit Split und Heizkörper): ab welcher
  Außentemperatur der Split billiger heizt als die Fernwärme und ab wann
  seine Leistung allein reicht.
* **Heizlüfter-Regelung** (Raum → Heizlüfter → *Regelung*): *Hysterese*
  schaltet den Heizlüfter als teures Extra nur ein, wenn der Raum deutlich
  hinterher ist, und aus, sobald der Sollwert erreicht ist. Mit *PID* hält
  der Heizlüfter den Sollwert selbst. Ein PID-Regler berechnet den
  Leistungsanteil, *SlowPWM* setzt ihn in eine feste Periode um (Standard
  15 min), *SigmaDelta* in Pulse nach Bedarf. Beide halten eine
  Mindest-Ein/Aus-Zeit ein (Standard 5 min). Die PID-Werte misst das
  **Autotune** im Tab *Daten* ein (Relais-Methode, meist 2–6 h, Raum auf
  *Aktiv*, Fenster zu); bis dahin gelten Standardwerte (Kp 0,5 je K,
  Ti 2 h).
* **Wärmeverlust messen** (Tab *Daten* → Gelernt und gemessen, je Raum): ein Heizlüfter hält
  den Raum auf einer Zieltemperatur, alle anderen Wärmequellen des Raums sind
  aus. Nach dem Aufheizen und Einschwingen der Wände wird gemittelt:
  zugeführte Wärme ÷ (innen − außen) = Verlust in W/K, abzüglich des Anteils
  an die Nachbarräume. Offene Fenster/Türen (mit Kontakt) pausieren, auf
  Wunsch zählt nur die Nacht. Voraussetzung: Heizlüfter mit Leistung
  (gemessen oder Nennleistung) und Raum auf *Aktiv*. Die Messung übersteht
  einen Neustart; das Ergebnis steht neben der Rechnung, mit dem Luftwechsel,
  der den Unterschied erklären würde.

  Mit **Automatisch beenden** (Standard) endet die Messung, sobald die
  letzten drei gezählten Stunden je für sich auf ±5 % übereinstimmen; das
  Ergebnis kommt dann nur aus diesen Stunden. Ist der Raum schon auf der
  Zieltemperatur, reicht 1 h Einschwingen. Ist die Messung fertig, kommt
  eine Benachrichtigung (Home Assistant und, wenn eingestellt, der
  Benachrichtigungsdienst).

  Auf Wunsch folgt ein **Auskühlen** (Standard 4 h): die Heizung bleibt aus,
  die Türen zu. Ab der zweiten Stunde wird der Verlust (gemessener W/K-Wert
  mal Abstand nach außen, plus Nachbarräume) aufsummiert und durch den
  Temperaturabfall geteilt: das ergibt den Wärmespeicher des Raums (kWh/K)
  und mit dem Verlust die Zeitkonstante (wie schnell er auskühlt, wie früh
  vorgeheizt werden muss). Beides ist der Startwert des gelernten
  Raummodells. Eine geöffnete Tür, Sonne oder jemand im Raum beendet das
  Auskühlen, ebenso 3 K unter dem Ziel; der gemessene Verlust bleibt.

## Entwicklung

```bash
pip install -r requirements_test.txt ruff
ruff check . && ruff format --check . && pytest
```

Architektur und Fahrplan: [docs/DESIGN.md](docs/DESIGN.md).
