# Changelog

## 0.8.0-beta.31

- **Druckziel ohne Flattern:** Lüfter, die für ein Ziel-Druckunterschied laufen, bleiben an, bis der Raum das Ziel um mindestens 0,5 Pa bzw. 10 % überschritten hat.
- Der Druckausgleich zeigt nicht mehr „-0 m³/h“.
- Mehr Tests für Luft & Druck (Einstellungen, Websocket, Schattenmodus); Doku ergänzt.

## 0.8.0-beta.30

- **Volumenströme:** Neue Einstellungsseite „Luft & Druck“. Jeder Lüfter bekommt einen Volumenstrom:
  - **Fest** in m³/h, mit **Anemometer-Rechner** (runder oder eckiger Querschnitt in mm, mehrere Messungen in m/s, Faktor für Gitter). Das Ergebnis lässt sich direkt übernehmen.
  - **Sensor** in m³/h (z. B. vom Lüftungsgerät); l/s und l/min werden umgerechnet.
  - **Leistungskurve** (W → m³/h) oder **Stufenkurve** (% → m³/h) aus Kalibrierpunkten, linear dazwischen. Ein Punkt kann mit der aktuellen Leistung oder Stufe aus dem Rechner übernommen werden.
  - **Nur gemessene Geräte** wie Dunstabzug oder Abluft-Trockner werden einem Raum zugeordnet, mit Richtung und optional eigener Läuft-Erkennung.
  - **Gehört zum Lüftungsgerät:** Diese Lüfter zählen in der Bilanz, werden aber nicht ausgeglichen.
- **Druckmodell:** Aus Volumenströmen, Raumvolumen, Luftdichtheit (n50, Standard 3 1/h), Türen, Treppen und offenen Fenstern schätzt ClimateMesh den Druck jedes Raums in Pa.
  - **Barometer je Raum** (z. B. fest montierte Tablets mit der Companion App) und ein optionales Außenbarometer: Sie werden in ruhigen Phasen gegeneinander genullt (30 Minuten ohne Lüfterwechsel, Fenster zu) und zeigen dann den gemessenen Druck.
  - **Differenzdrucksensoren** zwischen zwei Räumen oder nach außen.
  - Mit Barometern lernt ClimateMesh die tatsächliche Undichtheit des Hauses.
- **Druckausgleich (opt-in):** Saugt ein Gerät mehr ab als nachströmt, schaltet ClimateMesh Zuluft-Lüfter zu, erhöht den Soll-Volumenstrom des Lüftungsgeräts (number-Entität mit Grund-, Min- und Maxwert) und/oder wechselt sein Programm und danach zurück. Er greift ab einer Schwelle (Standard 50 m³/h) und hört bei der halben Schwelle auf. Ohne „Selbst schalten“ wird nur berechnet; Lüfter schalten nur in Räumen im Aktiv-Modus und nie bei offenem Fenster.
- **Ziel-Druckunterschied im Wochenplan:** Neuer Zeitplan-Bereich „Druck“: ein Zielwert in Pa gegenüber dem Haus oder außen, z. B. −10 Pa in der Küche zu den Kochzeiten. Geregelt wird über die Abluft-Lüfter des Raums (bei Unterdruck) bzw. die Zuluft (bei Überdruck), gemessen am Differenzdrucksensor oder an Barometern, sonst geschätzt. Begrenzt auf ±30 Pa.
- **Raumplan:** Neue Farbe „Druck“ (Unterdruck blau, Überdruck rot) mit dem Wert je Raum, „≈“ für geschätzt und dem Ziel.
- **Neuer Sensor „Luftbilanz“** (m³/h) mit Drücken je Raum, Druckausgleich und Zielen als Attributen.

## 0.8.0-beta.29

- **Zeitplan mit Bedingung:** Ein Zeitplan kann an eine Entität gebunden werden (Binärsensor, Input-Boolean oder HA-Zeitplan), auf Wunsch umgekehrt. Er gilt nur, solange die Bedingung erfüllt ist; so lassen sich z. B. ein Plan für Öffnungstage und einer für Ruhetage im Wechsel nutzen. Wird ein Plan aktiv, gilt sein aktueller Schaltpunkt bzw. Block sofort. Ist die Entität nicht verfügbar, bleibt der letzte bekannte Zustand. Die Karte zeigt „Bedingung aus“, wenn ein Plan gerade nicht gilt.
- **Haus abwesend per Schalter:** Bei der Anwesenheit lässt sich eine Entität eintragen (z. B. für Betriebsurlaub). Solange sie an ist, sind alle Räume abwesend, auch ohne eingetragene Personen.
- **Lüftungsgerät als Zone:** Neuer Raumbereich „Lüftungsgerät (Zone)“ für ein zentrales Lüftungsgerät mit Zonen: Zonen-Klima, Zulufttemperatur, Zuluftmenge, optional Heizleistung und „Lüfter laufen“.
  - **Wärme der Zuluft:** 0,34 Wh/(m³·K) × Luftmenge × (Zuluft − Raum), positiv oder negativ. Sie zählt als eigene Quelle in Wärmebilanz, Wärmefluss, Bericht und im gelernten Raummodell, auch im Schattenmodus.
  - **Strom:** Mit Heizleistung wird der Strom nach Luftmenge auf die Zonen verteilt und im Bericht zum Strompreis gebucht.
  - **Steuerung (nur aktiv):** Ein Lüftungsblock im Wochenplan setzt das Preset der Zone (Feld „Voreinstellung“ des Blocks). Außerhalb der Blöcke ist die Zone aus oder auf Eco, einstellbar. Ohne Lüftungszeitplan bleibt die Zone unberührt.
  - Der Außenluftfühler des Geräts wird nicht als Außentemperatur verwendet.

## 0.8.0-beta.28

- **Zeitpläne für Lüftung, Luftfeuchte und Luftreiniger:** Ein Zeitplan kann neben den Temperatur-Schaltpunkten Zeitblöcke für Lüftung, Luftfeuchte und Luftreiniger setzen, auch nur einzelne davon.
  - **Lüftung:** Richtung (Abluft, Zuluft, beides), Stufe (0 % = gesperrt), optional ein Intervall, eine Geräte-Voreinstellung, Schwenken und Luftrichtung. Gesetzt wird nur, was das Gerät kann.
  - **Luftfeuchte:** Zielwert 30–70 % für Befeuchter und Entfeuchter.
  - **Luftreiniger:** Auto, feste Stufe oder Nacht.
  - **Außerhalb der Blöcke** ist das Gerät aus. Bedarf wie Duschen, schlechte Luft oder Radon darf weiterhin einschalten; das lässt sich je Zeitplan und je Block abschalten. Radon und der Timer laufen immer. Hat ein Raum Zuluft, läuft sie bei Abluft immer mit.
- **Mehrere Zeitpläne je Raum:** Ein Raum kann in mehreren Zeitplänen sein, z. B. „Bäder“ und einem eigenen. Je Bereich (Temperatur, Lüftung, Feuchte, Reiniger) gilt der speziellere Zeitplan mit weniger Räumen.
  - Im Raum-Sheet wählst du die Zeitpläne per Chip. Eine Wochenansicht zeigt je Tag eine Linie pro Bereich: Feuchte in hellen Blautönen, Lüftung rot für Abluft, blau für Zuluft, violett für beides, Reiniger grün.
- **Befeuchter vor Luftreiniger:** Läuft der Befeuchter, bleibt der Luftreiniger auf der Nachtstufe gedrosselt, auch bei schlechter Luft oder staubiger Außenluft.
- Räume ohne Lüftungszeitplan lüften wie bisher (Intervall und Ruhezeiten aus den Raum- und Hauseinstellungen).

## 0.8.0-beta.27

- **Ventil bei stehender Pumpe einstellbar:** Neue Einstellung beim Heizkörper mit direkt gestelltem Ventil. „Stellung halten“ (Standard) schickt nichts, solange die Umwälzpumpe steht, und friert den Regler ein. „Schließen“ macht wie bisher zu. „Ganz öffnen“ öffnet, damit beim Anlaufen sofort Wasser fließt. Offenes Fenster, Kühlen und Hauptthermostat aus schließen weiterhin.
- **Grundöffnung lernt mit:** Liegt der geschätzte Wärmeverlust eines Raums daneben (Wärme von Nachbarräumen, größerer Heizkörper als angegeben), wandert ein dauerhafter Integralanteil über einige Stunden in einen gelernten Faktor der Grundöffnung. Das Ventil steht dann schneller richtig, auch nach einem Sollwertwechsel. Der Faktor steht in der Begründung („learned ×0.45“).

## 0.8.0-beta.26

- **Ventil direkt stellen (z. B. Shelly BLU TRV über Zigbee2MQTT):** Beim Heizkörper lassen sich „Ventilstellung (setzen)“ und „Handbetrieb des Ventils“ eintragen. Im aktiven Modus regelt ClimateMesh das Ventil dann mit eigenem PI-Regler nach dem Raumsensor: Grundöffnung aus dem Wärmeverlust plus PI-Anteil, zu bei offenem Fenster, Kühlen, Hauptthermostat aus oder stehender Pumpe, 2 K tiefer als Reserve, während der Split heizt. Änderungen unter 5 % werden erst nach 30 Minuten geschickt, um die Batterie zu schonen. Anteil je K und Nachstellzeit sind einstellbar.

## 0.8.0-beta.25

- **Seitlich scrollbare Tabellen und Diagramme** springen bei einer Aktualisierung der Werte nicht mehr an den Anfang zurück.
- **Erste Spalte fixiert:** In breiten Tabellen (Heizlast, Hydraulik, Anlagen) bleibt der Raum- bzw. Gerätename beim seitlichen Scrollen stehen.

## 0.8.0-beta.24

- **Heizkurve als Auslegung + Fußpunkt (Hoval):** Vorlauf bei Auslegungs-Außentemperatur und Fußpunkt als Number-Entitäten; die Steilheit wird daraus berechnet, die Heizkurven-Automatik schreibt beide Werte. Auslegungs-Außentemperatur ohne Angabe aus der Heizlast, Fußpunkt bei 20 °C (einstellbar).
- **Heizkurven-Vorschlag für Fußboden- und Deckenkreise:** Ein Heizkreis ohne Heizkörper bekommt seine nötige Vorlaufkurve aus dem Modell der Flächenheizung.
- **Empfehlungen für alle Heizkreise:** Heizkurve, Parallelverschiebung, Vorlauf und zu kleine Heizkörper auch für weitere Heizkreise, mit dem Namen des Kreises.
- **Wärmezähler Heizung und Warmwasser:** Tageswerte, Sensor „Warmwasser-Wärme heute“ mit Anteil, und der Wochen-/Monatsbericht teilt die Wärme nach Zähler auf.
- **Rücklaufbegrenzung:** Anteil der Heizzeit mit aktiver Begrenzung über 24 h als Sensor; ab 20 % eine Empfehlung.

## 0.8.0-beta.23

- **Entscheidungsprotokoll** unter Daten: jede Entscheidung mit Begründung, Messwerten und Status, filterbar nach Raum, Bereich und Modus (Schatten/aktiv), mit Verlaufskurven.
- **Fußboden- und Deckenheizung** sind jetzt zwei eigene Anlagen (Module) mit eigenen Einstellungen (Regelparameter kp und Nachstellzeit, PWM-Periode, Mindestlaufzeit). Bestehende Räume werden automatisch übernommen.
- **Fernwärme in Abschnitten:** Energie, Übergabestation, Heizkreise, Warmwasser und Preis.
  - **Übergabestation:** Primär-Vorlauf und -Rücklauf (Heizwerk), Master-Vorlauf und -Rücklauf. Der Rücklauf zum Heizwerk bekommt eine eigene Tagesbewertung; Rohrleitungen können am Master-Kreis hängen.
  - **Mehrere Heizkreise:** jeder mit Namen, eigenem Regler, Sollwerten, Vorlauf, Rücklauf, Pumpe, Heizkurve, Sommerbetrieb, Sonne und Split-Hilfe. Heizkörper, Fußboden- und Deckenheizung werden in ihrer Karte einem Heizkreis zugeordnet (ohne Wahl der erste). Hydraulik und Automatiken laufen je Heizkreis; weitere Heizkreise bekommen eigene Entitäten.
  - **Heizkurve als Dezimalwert oder als ECL-Punkte Y1–Y6.**
  - **Komfort- und Absenktemperatur** können auch ein Climate-Gerät sein.
  - **Warmwasser:** Solange es bereitet wird, zählt die Wärme am Zähler nicht als Raumwärme.
- **Geräte direkt auf den Anlagen-Seiten bearbeiten** (Klimaanlagen, Heizkörper, Fußboden- und Deckenheizung, Heizlüfter, Lüfter), mit derselben Karte wie im Raum.
- **Diagramme:** Vorlauf/Rücklauf und Wärmezähler bei der Fernwärme, Verlauf der Erzeuger, Leistung je Raum auf den Geräte-Seiten.
- **Feinschliff:** Netz als Baum je Etage, Bilanz dreispaltig, sortierbare Tabellen, Hydraulik mit Werten und Zustand, Gelerntes als Karten, ✋ vor dem Ventilwert, Heizlast-Seite in voller Breite, „Nach Art“ zuerst.

## 0.8.0-beta.22

- Neu unter Daten: **Wärmefluss** als Sankey-Diagramm (Mittel der letzten Stunde).
  Links die Quellen (Fernwärme, Strom und Umgebungsluft der Splits, Heizlüfter,
  Diesel), dann die Wege (Heizkörper, Heizungsrohre, am Zähler ungeklärt, Splits),
  die Räume und rechts der Verlust nach außen, „Raum wärmt auf“ und Rohre außerhalb
  der Räume. Split-Wärme, die über offene Türen in Nachbarräume geht, erscheint dort.
  Kleine Räume werden zu „Sonstige Räume“ zusammengefasst; am iPhone lässt sich das
  Diagramm seitlich wischen.

## 0.8.0-beta.21

- **Heizungsrohre als Wärmequelle:** Unter Einstellungen → Wärmelast → Haus gibt es eine neue Karte *Heizungsrohre*. Ein Rohrstrang hat diese Angaben:
  - wo er liegt: in einem Raum, oder außerhalb (Heizraum, Keller) mit fester Temperatur oder Sensor;
  - Kreis: Heizkreis, Primärseite der Station oder Warmwasser, mit eigenen Sensoren;
  - Vor- und/oder Rücklauf, Länge, Rohr (DN oder Kupfer), Dämmung;
  - welche Räume er versorgt.
- **Fließend oder stehend:** Ein Strang führt nur warmes Wasser, solange einer der versorgten Räume ein offenes Ventil hat. Sind alle zu, kühlt das stehende Wasser ab, bei blankem DN20 in rund einer halben Stunde. Eine Abzweigung mit geschlossenen Ventilen zählt also nicht dauernd als Wärmeabgabe. Hauptleitungen fließen, solange irgendein Heizkörper offen ist. „Immer“ gilt für Bypass, Primärseite und Zirkulation.
- **Wohin die Wärme zählt:** Wärme in einem Raum geht in seine Wärmezufuhr und in den Hydraulik-Check (der Heizkörper muss sie nicht liefern).
- **Wärmebilanz und Sensor:** Die Bilanz zeigt „davon Heizungsrohre“ und den ungeklärten Rest am Zähler. Neuer Hub-Sensor *Wärme der Heizungsrohre* mit allen Strängen, Wassertemperaturen und Gründen.

## 0.8.0-beta.20

- **Basis-Sollwerte für die Fernwärme bei ClimateMesh:** Neue Option *ClimateMesh führt die Sollwerte des Reglers* (Einstellungen → Fernwärme), dazu optional der Absenk-Sollwert des Reglers.
  - Ist sie an, gibt es am Hub-Gerät zwei Regler: *Basis-Komforttemperatur* und *Basis-Absenktemperatur*.
  - ClimateMesh schreibt die Komfort-Temperatur des Reglers als Basis + Komfort-Verschiebung + Split-Absenkung, die Absenktemperatur als ihre Basis. Eine Änderung direkt am Regler wird überschrieben, frühestens nach 5 min erneut.
  - Die Heizkurve bleibt die für Fernwärme allein; die Split-Hilfe senkt nur die Komfort-Temperatur.
  - Im Panel unter Daten → Hydraulik steht, wie sich der Wert am Regler zusammensetzt.

## 0.8.0-beta.19

- **Komfort-Verschiebung ohne Split-Räume:** Die automatische Komfort-Verschiebung lässt jetzt auch Räume außen vor, die über eine offene Tür Wärme von einem Split nebenan bekommen. Bisher zählten nur Räume mit eigenem Split als „beheizt“. Die anderen Ventile schlossen wegen der Split-Wärme, und die Verschiebung las daraus „Wasser zu warm“ und senkte den Komfort-Sollwert. Das Absenken bei Split-Hilfe ist Sache der Automatik *Vorlauf nach Split-Hilfe*.

## 0.8.0-beta.18

- **Heizkurven-Vorschlag wieder ohne Split:** Die Kurvenpunkte, aus denen die passende Steigung berechnet wird, gelten wieder für die Heizkörper allein. Seit beta.14 zogen sie die Split-Wärme des Moments bei jeder Außentemperatur ab. Das hätte eine zu flache Kurve ergeben, die nicht mehr reicht, sobald die Splits einmal nicht helfen. Die Hilfe der Splits übernimmt jetzt die Automatik *Vorlauf nach Split-Hilfe*. Der aktuell nötige Vorlauf und die Empfehlung *Vorlauf höher als nötig* rechnen die Splits weiter mit.

## 0.8.0-beta.17

- **Besser lesbare Nebentexte:** Graue Hinweise, Untertitel und Achsenbeschriftungen liegen jetzt näher an der normalen Textfarbe des Themes. Im dunklen Theme sind sie heller, im hellen dunkler. Hinweise sind etwas größer (13 px), die Tabs weniger blass.

## 0.8.0-beta.16

- **Vorlauf nach Split-Hilfe: Aufheizzeit.** Stellt jemand einen Sollwert höher, von Hand oder morgens durch den Zeitplan, darf der Raum 90 min lang aufheizen. In dieser Zeit wird nicht weiter abgesenkt, aber auch nicht gleich wieder hochgestellt. Erst wenn er danach immer noch 0,5 K unter dem Sollwert ist, greift die Notbremse. Bisher hätte jede Sollwert-Erhöhung die ganze Absenkung zurückgedreht.

## 0.8.0-beta.15

- **Vorlauf nach Split-Hilfe** (neue Automatik, standardmäßig aus; Einstellungen → Fernwärme): Solange die Splits heizen, senkt ClimateMesh die Komfort-Temperatur der ECL schrittweise. Ziel ist der Vorlauf, den der Hydraulik-Check mit der Split-Hilfe braucht, plus 2,5 K Reserve. Fehlt die Hilfe, stellt es sie wieder zurück.
  - **Runter:** Erst wenn die Hilfe 45 min anhält, dann höchstens alle 30 min um 0,5 K. Insgesamt höchstens 5 K Vorlauf.
  - **Rauf:** Erst wenn die Hilfe 20 min fehlt, dann alle 10 min ein Schritt. Abtauen zählt nicht als Fehlen: Es gilt die Leistung von vor dem Abtauen. Ist ein Raum 0,5 K unter seinem Sollwert oder fällt der Vorlauf unter den Bedarf, geht es sofort einen Schritt rauf.
  - **Einstellbar:** Alle Zeiten, die Grenze und die 0,5 K. Während der Nachtabsenkung der ECL, bei ausgeschalteter Pumpe und im Sommerbetrieb bleibt alles stehen.
  - **Komfort-Verschiebung:** Die Absenkung kommt zur bestehenden Komfort-Verschiebung dazu. Stellst du den Wert von Hand, gilt er als neue Basis.
  - **Anzeige:** Unter Daten → Hydraulik siehst du die Absenkung, den Grund und die aktuelle Split-Wärme, auch wenn die Automatik aus ist.

## 0.8.0-beta.14

- **Hydraulik-Check: Split im Nachbarraum.** Was ein Split mehr liefert, als sein Raum braucht, geht im Hydraulik-Check jetzt über offene Türen, Durchgänge und Treppen in die Nachbarräume. Die Rechnung ist dieselbe wie unter *± Nachbarn* in der Heizlast-Übersicht. Damit sinken auch dort der erwartete Ventilhub und der nötige Vorlauf, wo der Split aus dem Gang mitheizt. Das gilt ebenso für den Heizkurven-Vorschlag, die Parallelverschiebung und die Empfehlung *Vorlauf höher als nötig*.

## 0.8.0-beta.13

- **Hydraulik-Check mit Split:** Die Wärme von Split, Heizlüfter oder Ofen im Raum (Mittel der letzten 3 Stunden) wird jetzt vom aktuellen Bedarf des Heizkörpers abgezogen. Bisher erwartete der Check zu viel vom Heizkörper, während der Split mitheizte. Dadurch wirkten die Ventile zu weit geschlossen, und der nötige Vorlauf kam zu hoch heraus. In der Tabelle steht der Abzug klein unter dem Bedarf.
  - Der Abgleich (Voreinstellung) rechnet weiter ohne Split: Am kältesten Tag muss der Heizkörper es allein schaffen, und das Thermostat drosselt darunter von selbst.

## 0.8.0-beta.12

- **Empfehlungen:** Eine neue Ansicht sammelt, was ClimateMesh gefunden hat, das Dringendste zuerst. Jeder Punkt hat einen Grund und steht dort, seit er zum ersten Mal auftrat.
  - Was gesammelt wird: Störungen im Heizkreis und in den Räumen, Schimmelgefahr und Tauwasser, Radon und CO₂, der Vorschlag zur Heizkurve, Vorlauf höher oder niedriger als nötig, der Rücklauf, zu kleine Heizkörper und der hydraulische Abgleich.
  - Dringend sind: Störungen, die Wärme kosten (kalter Heizkörper, keine Raumtemperatur, kein Vorlauf, vertauschte Fühler), Schimmelgefahr nach 6 Stunden, Tauwasser nach 2 Stunden und Radon über 300 Bq/m³. Diese Punkte erscheinen zusätzlich als Home-Assistant-Reparatur und verschwinden dort von selbst, sobald sie erledigt sind.
  - Am Desktop öffnet die Glühbirne im Kopf die Ansicht, mit der Zahl offener Punkte. Am Handy führt ein Chip in der Raumübersicht dorthin. Von jedem Punkt geht es direkt zum Raum oder zur Hydraulik.
  - Neuer Sensor *Empfehlungen*: Er zeigt die Anzahl, alle Punkte stehen als Attribut dabei.

## 0.8.0-beta.11

- **Rücklaufkennzahl der Fernwärme:** Der neue Sensor *Rücklauf-Kennzahl (Tag)* gibt Mittelwerte für Rücklauf, Vorlauf und Spreizung, solange die Heizungspumpe läuft. Mit einem Wärmezähler wird nach der bezogenen Leistung gewichtet, sonst nach Zeit.
  - Bewertet wird der letzte volle Tag: *gut* bei höchstens 40 °C Rücklauf oder mindestens 15 K Spreizung; *geht so* bei bis zu 50 °C und mindestens 8 K; sonst *zu warm*.
  - Bei *zu warm* steht die wahrscheinliche Ursache dabei. Eine kleine Spreizung heißt, das Wasser läuft zu schnell durch: Pumpenstufe, fehlender Abgleich, Bypass. Ein warmer Rücklauf bei normaler Spreizung heißt, die Heizkurve ist zu hoch.
  - Im Panel steht die Kennzahl unter *Hydraulik*, mit dem heutigen Stand und den letzten 14 Tagen.
- **Vorhänge** als Beschattung je Raum (unter *Beschattung*): Stores nehmen immer ein Viertel der Sonne. Helle Vorhänge halbieren sie, dunkle nehmen 70 %, aber nur wenn eine Entität sie als zugezogen meldet. Das zählt im Sonnengewinn, im Lernen und in der Prognose.

## 0.8.0-beta.10

- **Treppe aus Abschnitten.** Eine Treppe besteht jetzt aus Läufen und Podesten, die du frei kombinierst. Für jeden Abschnitt stellst du ein:
  - Richtung in Grad (0° = nach oben/Norden, 90° = Osten; dafür gibt es auch Pfeiltasten), Länge, Breite und einen seitlichen Versatz.
  - Optional eine eigene Startposition. Ohne eigene Startposition schließt der Abschnitt an den vorigen an. Nach einem Podest beginnt er an der Seite, in die er weiterläuft.
  - Bei Podesten die Höhe. Die Läufe dazwischen teilen sich die restliche Höhe nach ihrer Länge.
  - Geländer links, rechts, beidseitig oder keins.
  - Unterhalb offen oder geschlossen: offene Stufen mit Wangen oder ein massiver Unterbau.
  - Oberhalb offen oder geschlossen: Über offenen Abschnitten bekommt die Decke im 3D ein Treppenloch.
  - Vorlagen: gerade, L mit Podest links oder rechts, U mit Podest. Die Gesamthöhe ergibt sich aus der Etage (Raumhöhe plus Decke) und lässt sich überschreiben.
  - Im Plan zeigt die Treppe Stufen, die Lauflinie mit Pfeil und das Geländer. Im 3D steigt sie Stufe für Stufe bis zur nächsten Etage. *Drehen* (R) dreht die ganze Treppe.
- **Mehr Möbel:**
  - Eckbank, Küchen-Eckschrank und Eck-Hängeschrank, alle L-förmig und mit *Spiegeln* auf die andere Seite.
  - Geschirrspüler, Backofen-Hochschrank, Kommode mit Laden, Nachttisch, TV-Board und Fernseher, Couchtisch, Sitzbank, Klavier, Pflanze und Teppich.
  - Kaminofen, Wäschetrockner, Therme/Boiler, Werkbank und Auto.
  - Bei L-förmigen Möbeln zählt für die Fußbodenheizung nur die Fläche der beiden Schenkel.
- **Bauteil-Katalog nach Baujahr.** Beim Anlegen eines Bauteils gibt es jetzt rund 50 typische Konstruktionen aus Österreich und Deutschland. Angezeigt werden nur die, die zur gewählten Bauteilart passen.
  - Außenwände von Bruchstein und Vollziegel (vor 1900 bis 1960) über Bims, Hohlziegel und Beton-Hohlstein (1950er/60er) bis zu Wärmedämmziegel, Porenbeton, Vollwärmeschutz 6–30 cm, Holzriegel und Passivhaus.
  - Kellerwände, Innenwände, oberste Decken, Steil- und Flachdächer sowie Kellerdecken und Bodenplatten.
  - Fenster vom Einfach- und Kastenfenster über Isolierglas der 1970er/80er und Wärmeschutzglas bis zu 3-fach-Verglasung, Passivhausfenstern und Dachfenstern.
  - Haus- und Balkontüren nach Jahrzehnt.
  - Neue Materialien dafür: Naturstein, Bims, Beton-Hohlstein, porosierter Hochlochziegel, Wärmedämmziegel, gefüllter Ziegel, Porenbeton, Kalksandstein, Holzständer mit Dämmung, PUR/PIR und Lehm.
  - Die Werte sind typische Startwerte. Die Dicken passt du an dein Haus an.
- **3D verschieben:** Mit der rechten oder mittleren Maustaste oder mit Shift+Ziehen verschiebst du die Ansicht. Mit zwei Fingern verschiebst und zoomst du gleichzeitig. Ein Doppelklick zentriert wieder.
- **Plan-Editor springt nicht mehr:** Auf breiten Bildschirmen hat das Seitenblatt eine feste Spalte. Der Plan behält Größe und Lage, wenn ein Blatt auf- oder zugeht. Auf dem Handy bleibt es ein Blatt am unteren Rand.

## 0.8.0-beta.9

- **Bauplan als Vorlage im Plan-Editor:** Unter *Bauplan* lädst du ein Bild des Plans hoch (PNG, JPEG oder WebP; ein PDF vorher als Bild speichern). Es liegt halb durchsichtig über der Zeichnung, damit du Räume, Fenster und Möbel nachzeichnen kannst.
  - *Maßstab*: Zwei Punkte mit bekanntem Abstand antippen, zum Beispiel die Enden einer bemaßten Wand, und das echte Maß eintragen. Der erste Punkt bleibt dabei liegen.
  - *Verschieben*: Den Plan ziehen, bis er auf den Wänden liegt. Die Deckkraft ist einstellbar.
  - Jede Etage hat ihren eigenen Plan. Das Bild wird im Browser verkleinert und nur in Home Assistant gespeichert, in einer eigenen Datei neben den Heizlastdaten.

## 0.8.0-beta.8

- **Möbel und Einrichtung im Plan.** Das neue Werkzeug *Möbel* (Taste M) bietet Treppe, Schrank, Einbauschrank, Regal und Kommode, Küchenunter-, Hänge- und Hochschrank, Kühlschrank, Herd und Spüle, Tisch, Stuhl, Schreibtisch, Sofa, Sessel und Bett, Badewanne, Dusche, WC, Waschbecken und Waschmaschine.
  - *Platzieren*: Möbel wählen, in den Raum klicken. Nahe einer Wand stellt es sich mit dem Rücken an die Wand.
  - *Bearbeiten*: Mit *Auswählen* verschieben (rastet an den Wänden ein), mit R drehen, mit Entf löschen. „Daneben noch einmal“ stellt z. B. die nächste Küchenzeile daneben. Länge, Tiefe und Höhe lassen sich eintragen.
  - Die Möbel erscheinen im Raumplan als Symbole und in der 3D-Ansicht als Körper; die Treppe steigt dort bis zum nächsten Stockwerk.
- **Was Möbel für die Wärme bedeuten:**
  - *Wärmeverlust*: Steht ein Schrank, eine Küchenzeile, eine Kommode oder ein Kühlschrank mit dem Rücken an einer Außenwand, rechnet die Heizlast dort mit dem höheren Wärmeübergangswiderstand innen (DIN 4108-2 / ISO 13788: frei stehender Schrank 0,5 m²K/W, Einbau- und Hochschrank 1,0). Die Wand verliert dort etwas weniger Wärme.
  - *Schimmel*: Hinter dem Möbel ist die Wand innen kälter. Die Schimmelprüfung bekommt dafür eine eigene Fläche „hinter dem Schrank“, die im Schimmel-Modus und am Raum erscheint.
  - *Fußbodenheizung*: Geschlossene Möbel (Schränke, Küchenzeile, Badewanne, Dusche) bedecken den Boden. Das Möbelblatt zeigt, wie viel davon über einer Fußbodenheizung kaum Wärme abgibt. Die Heizfläche des Raums ändert ClimateMesh dabei nicht von selbst.

## 0.8.0-beta.7

- **Plan-Editor: zeichnen statt tippen.** Werkzeugleiste mit *Auswählen*, *Raum zeichnen*, *Fenster* und *Tür* (Tasten V, R, F, T):
  - *Raum zeichnen*: Ein Rechteck aufziehen. Es rastet an Wänden (innen und außen) und im 5-cm-Raster ein, mit Shift im 1-cm-Raster. Danach wird es einem Raum zugeordnet, als weiterer Teil an einen Raum angefügt (L-Form) oder als Nebenraum (Treppe, Garage …) angelegt. Ein Raum ohne Heizlastdaten startet mit der gezeichneten Fläche und 2,5 m Höhe.
  - *Fenster* und *Tür*: Auf eine Wand klicken. Die Vorschau zeigt Breite und Abstand zur Ecke. Zwischen zwei Räumen wird die Tür zur Innentür. Hat die Seite noch keine Außenwand, legt der Editor auf Wunsch eine an.
  - *Ziehen und Maße*: Wände und Fenster lassen sich mit der Maus ziehen. Ohne Konflikt wird sofort gespeichert; Strg+Z macht es rückgängig. Ein Klick auf eine Maßzahl öffnet das Feld für das gemessene Maß. Ohne gewählten Raum zeigt der Plan die Außenmaße des Hauses.
  - *Bedienung*: Zoomen per Mausrad, mit zwei Fingern oder den Knöpfen. Leere Fläche ziehen verschiebt die Ansicht. Fenster und Türen lassen sich entfernen (Entf).
  - *Nordrichtung*: Der Knopf *Norden* stellt ein, wie weit das Haus gegen Norden gedreht ist. Die Sonnenberechnung nutzt diesen Winkel.
- **3D-Ansicht:**
  - *Wiese*: Eine Wiese rund ums Haus zeigt die Geländehöhe. Liegt die unterste Etage mit Wänden am Erdreich (Keller), liegt die Wiese auf Höhe ihrer Decke, sonst auf Höhe des Bodens. Unter Plan → Etagen und Dach → *Gelände* lässt sie sich genau eintragen, zum Beispiel für einen Hang oder einen halb eingegrabenen Keller.
  - *Schalter „Decken“*: Er blendet die Decken zwischen den Stockwerken und über dem obersten ein. Standardmäßig sind sie aus, damit man hineinsieht.
- **Balkon- und Terrassentüren aus Glas:** Eine Tür-Konstruktion hat die Wahl *Glastür* / *Massiv*. Ohne Angabe gilt eine Tür als verglast, wenn ihr Name „Balkon“, „Terrasse“, „Glas“ oder „Schiebe“ enthält. Glastüren erscheinen in Plan, Schnitt und 3D als Glas. Sie lassen wie ein Fenster die Sonne herein; das zählt für den Sonnengewinn und für „Sonne voraus“. Der g-Wert lässt sich eintragen.

## 0.8.0-beta.6

- **Fußboden- und Deckenheizung im selben Raum:** Ein Raum hat jetzt einen zweiten Abschnitt „Zweite Fußboden-/Deckenheizung“ mit denselben Feldern (Art, Fläche, Belag, Estrich, Ventil, Vor- und Rücklauf …). ClimateMesh zählt die Wärme beider Kreise zusammen, rechnet jeden mit seiner eigenen Trägheit (Decke etwa 1 h, Estrich etwa 3 h) und teilt im aktiven Modus den Wärmeverlust zwischen ihnen auf; jeder Kreis bekommt seinen eigenen Tastgrad. Im Raumblatt steht jeder Kreis in einer eigenen Zeile.
- **3D-Ansicht:** Zwischen den Stockwerken liegt jetzt eine Decke, und die Wände reichen bis zum Stockwerk darüber. Das obere Stockwerk schwebt nicht mehr.

## 0.8.0-beta.5

- **Sonne voraus (Fußboden- und Deckenheizung):** Ein Estrich heizt nach dem Absenken noch stundenlang nach. An einem sonnigen Morgen wird es deshalb warm, obwohl der Regler über den Außenfühler längst abschaltet; per Uhrzeit vorher abzusenken lässt den Boden an trüben Tagen auskühlen. Jetzt liest ClimateMesh jede Stunde die Vorhersage: Kommt innerhalb der Trägheit (Standard 3 h) eine Sonnenphase von mindestens 2 h, in der die Sonne durch die Fenster eines Raums mehr bringt, als er verliert, und holt sie die Abkühlung bis dahin wieder herein, geht der Heizkreis vorher auf das Absenk-Preset (Standard `setback`). Zurück auf das vorige Preset geht es um die Trägheit vor dem Ende der Sonnenphase (der Boden braucht so lange für den Abend), sofort wenn die Vorhersage die Sonne nicht mehr zeigt und wenn ein Raum 0,7 K unter den Sollwert fällt. Begonnen wird nur, wenn kein Raum mehr als 0,3 K zu kalt ist. Braucht die Fenster der sonnigen Räume im Grundriss und eine Wetter-Entität. Standardmäßig aus (nur Vorschlag im Panel unter Daten → Hydraulik); einschalten unter Einstellungen → Fernwärme „Vor Sonne automatisch absenken“. Der Heizungsregler darf auch der Heizkreis einer Wärmepumpe sein (z. B. Hoval).

## 0.8.0-beta.4

- **Bericht: Split-Wärme in den Nachbarräumen:** Heizt ein Split durch offene Türen Nachbarräume mit, zählte der Bericht *Nach Raum* seine ganze Wärme (und seinen Strom) im eigenen Raum; ein Bad, das fast nur vom Split im Gang warm wird, stand mit 0 kWh da. Jetzt wird die Wärme nach der Reichweite verteilt, mit der auch der Raum seine „Wärme vom Nachbarn“ anzeigt: der eigene Raum zählt 1, jeder Nachbarraum seinen Reichweite-Anteil (z. B. 0,5 → bei 1,5 kW bleiben 1 kW im Gang, 0,5 kW im Bad). Gilt ab jetzt; bereits gebuchte Tage bleiben, wie sie sind.
- **Bericht: kleine Mengen mit Nachkommastelle:** Unter 10 kWh zeigt die Tabelle eine Nachkommastelle, damit 0,4 kWh nicht als „0 kWh“ erscheint.

## 0.8.0-beta.3

- **Lüften in unbeheizten Räumen:** Ein Raum ohne Wärmequelle (Garage, Schuppen, Keller ohne Heizung) gilt nie mehr als „zu kalt zum Lüften“. Bisher blockierte die Feuchte-Lüftung unter Sollwert − 1 K; der kleinste Sollwert ist 5 °C, eine winterliche Garage bei 3 °C wurde also nie entfeuchtet, obwohl die kalte Außenluft absolut viel trockener war. Räume mit Heizung verhalten sich wie bisher.

## 0.8.0-beta.2

- **Fußbodenheizung: gemessener Ventilstatus:** Neues Feld *Ventilstatus (gemessen)* beim Raum – ein Sensor in % oder der Ein/Aus-Zustand des Relais. Regelt im Schattenmodus der eigene Regler des ESP das Ventil, blieb der Tastgrad, den ClimateMesh liest, auf 0 % stehen; das Raummodell glaubte dann, die Fußbodenheizung liefere nichts. Jetzt zählt, was das Ventil wirklich bekommt. Der Tastgrad eines ESP oder ein Stellantrieb gilt auch dann, wenn er sich stundenlang nicht ändert (bisher nach 3 h als veraltet verworfen).
- **Fußbodenheizung: PI darf die Vorsteuerung zurücknehmen:** Der PI-Anteil war auf 0–100 % begrenzt, bevor der Anteil aus der Heizlast dazukam. Ein Raum über dem Sollwert heizte deshalb mit dem vollen Heizlast-Anteil weiter (z. B. 22,4 °C bei 21 °C Soll: 35 %), und eine zu hoch geschätzte Heizlast ließ sich nie nach unten korrigieren. Jetzt reicht der PI-Anteil von −100 % bis +100 %; erst die Summe wird auf 0–100 % begrenzt. Heizkörper und Heizlüfter bleiben unverändert.
- **ESPHome-Beispiel:** Die Rückfallebene hängt jetzt an der Verbindung zu Home Assistant statt am Alter des letzten Werts (ClimateMesh schreibt nur bei Änderungen) und übernimmt nach der Rückkehr wieder den letzten Tastgrad.

## 0.8.0-beta.1

- **Heizkörper hilft, wenn der Nachbar-Split nicht reicht:** Heizt der Split eines Nachbarraums einen Raum durch die offene Tür mit, wartete der Heizkörper bisher fest 2 K unter dem Sollwert. Jetzt rechnet ClimateMesh nach, wie viel Wärme durch die Tür wirklich ankommt (gelernter Austausch der Verbindung × Temperaturunterschied; solange die Verbindung nicht gelernt ist, die Schätzung aus dem Raummodell) und vergleicht sie mit dem Wärmeverlust des Raums. Reicht sie nicht, heizt der Heizkörper auf den vollen Sollwert mit, der Split bleibt als günstigere Wärme an. Sicherheitsnetz: liegt der Raum trotz Nachbar-Split eine Stunde mehr als 0,3 K unter dem Sollwert, hilft der Heizkörper ebenfalls, bis der Sollwert erreicht ist. Begründung beim Heizkörper, Hinweis im Raumblatt, Attribut `neighbour_supply` am Raum-Thermostat.
- **Lernen der Verbindungen auch mit Nachbar-Split:** Bläst ein Split aus dem Nachbarraum ein, lernt die Verbindung (Tür, Durchgang, Treppe) jetzt trotzdem ihren Austausch – gerade dann gibt es den Temperaturunterschied über die Tür. Das Raummodell selbst lernt aus diesen Zeiten weiterhin nicht.

## 0.7.0

Zweite stabile Version. Sie fasst die Betas 0.7.0-beta.1 bis beta.36
zusammen; die Einzelheiten stehen weiter unten.

- **Panel:** neuer Tab *Daten* (Übersicht, Wärmebedarf 24 h, Bericht,
  Hydraulik, Lernen); Einstellungen mit *Energie und Anlagen* nach Modulen
  (nur die Anlagen, die das Haus hat), Geräte werden im Raum bearbeitet und
  lassen sich in einen anderen Raum verschieben; Heizkörper-Tabelle.
- **Neue Wärmeabgabe und Erzeuger:** Fußboden- und Deckenheizung nach
  EN 1264 (Estrich als Speicher, SlowPWM in HA oder Prozent an einen ESP,
  Kühlen mit Taupunktschutz), mehrere Heizkörper pro Raum, zentrale
  Wärmepumpe (COP mit gelerntem Gütegrad, EVU-Sperre, Warmwasser-Vorrang),
  Pufferspeicher (PV-Überschuss einspeichern, opt-in), Solarthermie,
  Diesel-/Ölheizung als Wärmequelle (wird nie geschaltet).
- **Heizlüfter:** PID mit SlowPWM/Sigma-Delta und Relais-Autotune; mobile
  Heizlüfter mit *Hierher holen* im Raumblatt.
- **Lüftung und Luft:** Lüfter mit Zweck (Feuchte, Präsenz, Luftqualität,
  Radon, Intervall), Zu-/Abluft-Paare, Radon-Absaugung, Luftentfeuchter,
  Luftreiniger nach Außen-Feinstaub, Lüfter-Timer.
- **Fernwärme:** Heizkurven-Vorschlag und Parallelverschiebung über die
  Komforttemperatur, Sommerbetrieb (beides opt-in); hydraulischer Abgleich
  mit Durchfluss und Voreinstellung je Heizkörper.
- **Vorausschauend:** Vorheizen mit gelernter Aufheizrate, freie Kühlung
  und Beschattung, Sonne im Raummodell (Lichtsensor), durch die Fenster und
  in der Prognose, Fensterdämmung als Sommer/Winter-Schalter, *Warten auf
  die Sonne* statt Split und Heizlüfter.
- **Lernen:** Luftaustausch je Verbindung, Tado-Offset ins Ventil,
  Bivalenzpunkt, Wärmeverlust-Messung endet automatisch und meldet sich.
- **Abwesenheit per Handy:** alle weg → Preset *Abwesend*, auf dem Heimweg
  wird wieder geheizt.
- **Bericht:** Wärme und Kosten je Raum und Quelle, wöchentlich und
  monatlich als Benachrichtigung, mit Vergleich „nur Fernwärme“.
- Jeder Raum startet weiterhin im Schattenmodus und steuert erst nach dem
  Umschalten auf *Aktiv*.

## 0.7.0-beta.36

- Hydraulischer Abgleich: zu kleine Heizkörper (ganz offen) bekommen keinen Durchfluss mehr angezeigt und zählen nicht in den Gesamtdurchfluss der Pumpe – der Wert war für sie nicht aussagekräftig.

## 0.7.0-beta.35

- **Bericht Wärme und Kosten:** ClimateMesh verbucht jetzt laufend, was jede Quelle in jedem Raum geheizt hat: Split (mit Strom), Heizkörper, Fußbodenheizung, Heizlüfter, Dieselheizung. Strom geht zum Strompreis ein, Heizkörperwärme zum Fernwärmepreis. Neue Seite *Daten → Bericht* (diese/letzte Woche, dieser/letzter Monat) nach Quelle und Raum, dazu der Vergleich „nur Fernwärme“: was die Wahl der Quelle gespart oder gekostet hat. Neuer Sensor *Heizkosten diesen Monat*. Montags um 8 Uhr kommt der Wochenbericht, am 1. der Monatsbericht als Benachrichtigung (Einstellungen → Benachrichtigungen → *Heizungsbericht*, Standard: wöchentlich und monatlich).
- **Hydraulischer Abgleich:** auf der Seite *Daten → Hydraulik* der Durchfluss, den jeder Heizkörper bei Auslegung bekommen sollte (l/h, aus dem gelernten Wärmeverlust), die relative Voreinstellung am Ventil (größter Bedarf ganz offen, die anderen anteilig) und der Gesamtdurchfluss für die Pumpe. Zu kleine Heizkörper bleiben ganz offen.

## 0.7.0-beta.34

- **Abwesenheit per Handy:** neue Einstellungsseite *Anwesenheit*. Dort die Personen (oder Handys der Companion App) wählen. Sind alle länger als *Abwesend nach* (Standard 15 min) weg, hält jeder Raum sein Preset *Abwesend* – das gewählte Preset bleibt stehen und gilt wieder, sobald jemand heimkommt; Boost ist ausgenommen. Kommt jemand innerhalb von *Rückkehr ab* (Standard 10 km) näher, endet die Abwesenheit schon auf dem Heimweg und die Räume heizen vor. Neuer Sensor *Jemand zu Hause* mit Begründung, Hinweis im Raumblatt.
- **Mobiler Heizlüfter:** neues Häkchen *Mobil* beim Heizlüfter. Ein mobiler Heizlüfter lässt sich in jedem Raumblatt mit *Hierher holen* in diesen Raum umhängen – mit allen Einstellungen.
- Beim Verschieben eines Heizlüfters wandern jetzt auch Regelart (PID), Periode und Mindestlaufzeit mit.

## 0.7.0-beta.33

- **Sonne in der Regelung – Warten auf die Sonne:** Liegt ein Raum höchstens 1 K unter dem Sollwert und deckt die Sonne durch seine Fenster den Wärmeverlust jetzt (Lichtsensor oder Fenster) und laut Prognose auch die nächsten 2 Stunden, bleiben Split und Heizlüfter aus, solange der Sonnenüberschuss die Lücke in dieser Zeit schließt (mit der gelernten Wärmekapazität des Raums; ohne sie nur bis 0,3 K). Begründung in *Quelle* bzw. beim Heizlüfter, Hinweis im Raumblatt, Attribut `sun_control` am Raum-Thermostat. Heizkörper regelt weiter ihr Thermostat, Boost hat Vorrang, Kühlen ist nicht betroffen.
- **Vorheizen mit Sonne:** zur gelernten Aufheizrate kommt der Sonnenüberschuss, der bis zum nächsten Block erwartet wird – an sonnigen Morgen beginnt das Vorheizen später.

## 0.7.0-beta.32

- Sonne: ein Fenster in einer Wand übernimmt deren Seite (N/O/S/W), wie im Plan. Bisher zählten nur Fenster mit eigener Seite.

## 0.7.0-beta.31

- **Sonne im Raummodell:** neues Feld *Lichtsensor* im Abschnitt Sensoren eines Raums. Das Raummodell lernt daraus als sechsten Parameter, wie viel Wärme ein Kilolux Tageslicht in diesem Raum bringt (Lampenlicht bis 300 lx und alles nach Sonnenuntergang zählt nicht). Räume mit Lichtsensor lernen dadurch auch tagsüber, nicht mehr nur nachts und an trüben Tagen. Bestehende Raummodelle behalten, was sie gelernt haben.
- **Sonne durch die Fenster:** aus Fensterseite (N/O/S/W im Plan), Fläche, g-Wert der Verglasung (neu im Bauteil, Vorlagen mit Werten) und der Strahlung auf die Fassade (Sonnenstand am Standort, gemessene Globalstrahlung der Wetterstation). Jalousien und Markisen des Raums schatten ab. Mit Lichtsensor lernt jeder Raum, welcher Anteil davon wirklich ankommt. Neuer Raumsensor *Sonnengewinn* und eine Zeile *Sonne* im Raumblatt.
- **Prognose mit Sonne:** der Wärmebedarf der nächsten 24 h zieht die Sonne ab (Klarhimmel × Bewölkung der Vorhersage, je Raum mit seinem gelernten Anteil). In der Grafik gelb, dazu *Davon deckt die Sonne* in kWh.
- **Fensterdämmung:** Schalter *Fensterdämmung eingesetzt* (erscheint, wenn ein Fenster-Bauteil eine Dämmschicht hat, z. B. Mineralwolle hinter dem Laden). Ein (Winter): die Wolle zählt im U-Wert, keine Sonne durch diese Fenster. Aus (Sommer): das blanke Fenster, die Sonne zählt. Auch unter Heizlast → Grundlagen umschaltbar.
- Heizlast → Grundlagen: *Plan gegen Nord gedreht*, falls der Plan nicht genordet ist.

## 0.7.0-beta.30

- Einstellungen: Ja/Nein-Optionen (z. B. *PV-Überschuss automatisch einspeichern*) erscheinen als Aus/Ein-Schalter statt als leeres Feld.

## 0.7.0-beta.29

- **Zentrale Wärmepumpe (Phase 13):** neuer Abschnitt in den Haus-Einstellungen (Luft/Wasser oder Sole/Wasser). COP aus Vorlauf und Quelle (Carnot × Gütegrad, Luft/Wasser mit Abschlag im Abtaubereich −5…+5 °C); mit elektrischer und thermischer Leistung wird der COP gemessen und der Gütegrad gelernt. EVU-Sperre und Warmwasser-Vorrang werden erkannt und begründet. Der Preis ihrer Wärme (Strompreis / COP) ersetzt den Fernwärmepreis für Heizkörper und Flächenheizung – Split-Vergleich und Bivalenz rechnen damit. Sensor *COP zentrale Wärmepumpe*.
- **Pufferspeicher:** Ladezustand und nutzbare Energie aus den Schichtfühlern (oben → unten), nutzbar ab der Vorlauftemperatur, die die Räume brauchen. PV-Überschuss: über der PV-Schwelle wird empfohlen, den Speicher-Sollwert anzuheben (mit Haltezeit gegen Wolken). Nur wenn *PV-Überschuss automatisch einspeichern* eingeschaltet ist (Standard aus), schreibt ClimateMesh den erhöhten bzw. normalen Sollwert in die Number-Entität der Wärmepumpe. Sensor *Pufferladung*.
- **Solarthermie:** Ertrag jetzt (mit Durchflussmesser gemessen, sonst aus der Kollektorkennlinie und der Einstrahlung) und heute; Vorrang, wenn der Speicher warm genug ist oder der Kollektor gerade lädt. Sensor *Solarthermie-Leistung*.
- Neue Module und Seiten in den Einstellungen (Wärmeerzeugung): Zentrale Wärmepumpe, Pufferspeicher, Solarthermie – je mit Live-Werten und Einstellungen.

## 0.7.0-beta.28

- **Fußboden- und Deckenheizung (Phase 12):** neuer Abschnitt *Fußboden-/Deckenheizung* je Raum: Art (Fußboden/Decke), beheizte Fläche, Bodenbelag, Estrichdicke, Vor- und Rücklauf des Kreises (leer: der des Hauses), höchste Oberflächentemperatur, Kühlen im Sommer.
- **Leistung nach EN 1264:** q = K_H · ΔT_H^1,1 mit K_H aus dem Bodenbelag (Fliesen ≈ 7, Parkett ≈ 5, Teppich ≈ 3,4), begrenzt durch die zulässige Oberflächentemperatur (29 °C ≈ 100 W/m²). Der Estrich speichert: die abgegebene Wärme folgt dem Ventil verzögert (65 mm Estrich: τ ≈ 3 h, Decke ≈ 1 h). Die Leistung zählt zur Wärmezufuhr des Raums (Sensor *Flächenheizung*, auch im Raumblatt), damit lernt auch das Raummodell richtig.
- **Zwei Arten, das Ventil zu fahren:**
  - *Stellantrieb (Schalter):* ClimateMesh schaltet per SlowPWM (Periode 30 min, mindestens 5 min an/aus).
  - *Tastgrad für den ESP (Number, %):* ClimateMesh schreibt nur die Prozentzahl, der ESP übernimmt die zeitliche Regelung selbst (ESPHome `slow_pwm`) und läuft auch weiter, wenn Home Assistant neu startet. Beispiel: `docs/esphome-floor-heating.yaml`.
- **Regelung:** langsamer PI-Regler (volle Öffnung 4 K unter Soll, Integral über Stunden) plus Vorsteuerung aus dem aktuellen Wärmeverlust des Raums geteilt durch die volle Leistung des Kreises bei der aktuellen Vorlauftemperatur. Die Begründung steht am Sensor.
- **Kühlen (Decke oder Boden):** nur wenn eingeschaltet und nur mit bekanntem Vorlauf und Taupunkt; liegt der Vorlauf weniger als 1 K über dem Taupunkt im Raum, bleibt das Ventil zu.
- Wie überall: im Schattenmodus wird nichts geschaltet, nur geplant. Neues Modul *Fußboden-/Deckenheizung* in den Anlagen.

## 0.7.0-beta.27

- **Mehrere Heizkörper pro Raum:** In der Heizkörper-Tabelle (Fernwärme-Seite, „Bearbeiten“) hat jeder Raum mit Heizkörper ein „+“, das einen weiteren Heizkörper am selben Ventil bzw. Thermostat anlegt – mit Typ, Länge, Höhe, Nennleistung, Exponent und dem Heizkörper-Assistenten. Bis zu sechs weitere je Raum.
- Alle Heizkörper eines Raums zählen zusammen: Leistung, Hydraulik-Check (unterdimensioniert, nötige Vorlauftemperatur), Parallelverschiebung und Bivalenz rechnen mit der Summe. In der Ansicht steht jeder weitere Heizkörper als eigene Zeile mit seinem Anteil an der Leistung.
- Die Raum-Einstellungen (Panel und Home-Assistant-Formular) zeigen die weiteren Heizkörper nicht, behalten sie aber beim Speichern.
- Räume, deren Heizkörper-Abschnitt nur Exponent oder Ventilart enthält (keine Nennleistung), gelten wie bisher als Räume ohne Heizkörper.

## 0.7.0-beta.26

- **Gelernte Kopplung je Verbindung:** Bisher hat das Raummodell den Luftaustausch über alle offenen Türen, Durchgänge und Treppen eines Raums zusammen gelernt. Jetzt lernt ClimateMesh zusätzlich für jede Verbindung einzeln, wie viel Wärme sie im offenen Zustand je Kelvin Unterschied austauscht (W/K). Gelernt wird aus dem Rest der Raumbilanz, den das gelernte Raummodell ohne die offenen Verbindungen nicht erklärt, und nur in Halbstunden, in denen genau eine Verbindung einen spürbaren Temperaturunterschied hatte. Beide Räume einer Verbindung lernen am selben Wert mit.
- Das Raumblatt zeigt bei jeder Verbindung „gelernt … W/K“ bzw. den Lernfortschritt; das Raumnetz-Sensor-Attribut `edges` enthält je Verbindung `learned`.
- Fahrplan: die Grundriss-Karte gibt es schon als Tab „Raumplan“ (2D, 3D, Editor); die veralteten Einträge in DESIGN.md sind korrigiert.

## 0.7.0-beta.25

- **Weniger Last:** Bisher hat ClimateMesh bei jeder Änderung eines beobachteten Sensors das ganze Haus neu berechnet, bei vielen Leistungs- und Temperatursensoren mehrmals pro Sekunde. Jetzt werden Sensoränderungen 5 Sekunden lang gesammelt und dann einmal berechnet. Die Minutenrunde und Bedienungen wirken weiter sofort.
- Dauert eine Berechnung länger als 0,5 s, steht das (einmal als Warnung) im Log. Die Dauer der letzten und der langsamsten Berechnung liefert `climate_mesh/get` unter `evaluation`.

## 0.7.0-beta.24

- **Parallelverschiebung:** Räume mit Handventil oder Thermostatkopf ohne Stellantrieb zählen nicht mehr mit. Ihr Ventilwert ist keine gemessene Öffnung, ein kalter Raum dort verschiebt die Heizkurve also nicht mehr.
- Die Begründung der Verschiebung nennt den Raum beim Namen statt mit seiner ID.

## 0.7.0-beta.23

- **Fix:** die Erkennung des Funk-Raumthermostats überspringt Unter-Geräte (Child Devices). Damit verschwindet die Warnung „accesses ChildDeviceEntry.manufacturer“ im Home-Assistant-Log.

## 0.7.0-beta.22

- **Parallelverschiebung der Heizkurve:** neue Fernwärme-Optionen
  *Komfort-Sollwert des Reglers* (beim ECL310 die Number-Entität
  „Komfort-Temperatur“) und *Heizkurve automatisch parallel verschieben*
  (Standard aus). ClimateMesh liest die Ventile: Bleibt das am weitesten
  offene Ventil 3 h unter 40 %, ist das Wasser wärmer als nötig, also 0,5 K
  runter. Ist ein Raum 0,5 K zu kalt bei weit offenem Ventil, 0,5 K hinauf.
  Höchstens ein Schritt in 6 h, höchstens ±3 K vom eingestellten Wert, nicht
  in der Absenkzeit. **Unterdimensionierte Heizkörper und der Engpass zählen
  gar nicht**, ebenso Räume, die gerade der Split heizt, offene Fenster,
  laufende Messungen und auffällige Ventile. Ein von Hand geänderter
  Komfortwert wird zum neuen Ausgangswert. Der Steigungsvorschlag rechnet
  mit dem unverschobenen Wert, damit sich beide nicht gegenseitig aufheben.
  Anzeige: *Daten → Hydraulik → Parallelverschiebung*.
- **Tado-Offset nur ohne Funk-Raumthermostat:** neue Heizkörper-Einstellung
  *Funk-Raumthermostat* (Automatisch / Ja / Nein). Automatisch erkennt
  ClimateMesh ein tado Smart Thermostat (SU02) im Bereich des Raums. Dort
  regelt das Ventil auf das Wandthermostat, der gelernte Offset wird nicht
  ins Ventil übertragen (bleibt eine Sollwert-Korrektur). In Räumen ohne
  Wandthermostat überträgt ClimateMesh im aktiven Modus wie bisher.
- **Bivalenzpunkt** je Raum mit Split und Heizkörper (Tab *Daten* →
  Gelernt und gemessen): ab welcher Außentemperatur die Wärme aus dem Split
  billiger ist als die Fernwärme (gelernter COP, aktuelle Preise), ab wann
  seine Leistung allein reicht (Nennleistung gegen Wärmeverlust) und die
  Einsatzgrenze. Nur Anzeige, auch als Attribut `bivalence` am Raum-Thermostat.

## 0.7.0-beta.21

- **Heizkörper-Tabelle:** *Energie und Anlagen → Heizkörper → Bearbeiten*
  zeigt alle Heizkörper in einer Tabelle: Art (Handventil oder
  Thermostatkopf), Typ, Länge, Höhe, Nennleistung und Exponent. Der Rechner
  pro Zeile füllt Nennleistung und Exponent aus Typ und Größe; über
  *Heizkörper in einem weiteren Raum* kommt ein Raum dazu. *Speichern*
  übernimmt alle Räume auf einmal, oder keinen, wenn ein Wert nicht passt
  (die Meldung nennt den Raum). Thermostat, Ventilsensor und Offset bleiben
  in der Raumeinstellung.
- CI: `habluetooth` für die Tests unter Python 3.14 auf < 10 festgehalten.

## 0.7.0-beta.20

- **Heizlüfter mit PID:** neue Einstellung *Regelung* im Abschnitt
  Heizlüfter. *Hysterese* (Standard, wie bisher), *PID mit SlowPWM* (feste
  Periode, Standard 15 min) oder *PID mit SigmaDelta* (Pulse nach Bedarf).
  Im PID-Modus hält der Heizlüfter den Sollwert selbst, ohne Überschwingen;
  Mindest-Ein/Aus-Zeit einstellbar (Standard 5 min). Im Schattenmodus wird
  nur angezeigt, der Integralanteil wächst dann nicht.
- **Autotune** (Tab *Daten* → Gelernt und gemessen → Heizlüfter-Regelung):
  Relais-Methode, der Heizlüfter schaltet voll ein und aus, bis der Raum
  dreimal gleichmäßig um den Sollwert gependelt ist (meist 2–6 h, höchstens
  12 h). Daraus die PID-Werte (Tyreus–Luyben). Bricht ab bei offenem
  Fenster, geändertem Sollwert, Neustart oder wenn der Raum nicht mehr aktiv
  ist. Nur in Räumen im aktiven Modus.

## 0.7.0-beta.19

- **Freie Kühlung:** neuer Lüfter-Zweck – ist der Raum warm (am
  Kühl-Sollwert) und die Außenluft mindestens 3 K kühler, nicht feuchter und
  nicht staubig, laufen die Lüfter. Im Raum-Sheet der Hinweis „Fenster öffnen
  kühlt“, wenn das zutrifft.
- **Beschattung:** neuer Raumabschnitt für Jalousien, Rollläden und Markisen
  (neues Modul *Beschattung*). Beschatten bei warmem Raum und starker Sonne,
  Sonne hereinlassen bei kühlem Raum, sonst nichts tun. Markisen fahren ab
  30 km/h Wind ein (neuer Windsensor unter *Außen*). Wie alle Geräte nur in
  Räumen im aktiven Modus.
- Vorheizen: „aktiv“ stand fälschlich auch ohne anstehenden Wechsel.

## 0.7.0-beta.18

- **Vorheizen:** Der nächste wärmere Block eines Wochenplans oder
  Zeitplan-Helfers beginnt so früh, dass der Raum rechtzeitig warm ist.
  Die Aufheizgeschwindigkeit lernt jeder Raum selbst (je Außentemperatur-
  Band, Außentemperatur zur Schaltzeit aus der Vorhersage); bis dahin 1 K/h.
  Höchstens 3 h vorher, je Raum unter *Erweitert* einstellbar. Im Raum-Sheet
  steht, wie lange vorher bzw. dass gerade vorgeheizt wird.

## 0.7.0-beta.17

- **Heizkurve am Regler:** neuer Fernwärme-Eintrag *Heizkreis-Regler* (z. B.
  ECL310) und *Heizkurven-Zahl*. ClimateMesh lernt, wie der Regler die Kurve
  umsetzt, und schlägt eine passende Steigung vor (Sensor *Passende
  Heizkurve*, Reparaturhinweis nach 24 h). Optional automatisch, höchstens
  ±0,1 pro Tag.
- **Sommerbetrieb:** über der Heizgrenze (Tagesmittel, Standard 16 °C) und
  ohne Wärmebedarf Vorschlag Frostschutz, darunter zurück auf Zeitprogramm.
  Optional automatisch; ein von Hand gesetzter Frostschutz bleibt.
- Hydraulik-Diagramm: Kurve ohne zu kleine Heizkörper, Regler-Kurve und
  Vorschlag.

## 0.7.0-beta.16

- **Luftreiniger nach Außen-Feinstaub:** liegt der Außen-PM2.5-Sensor über
  25 µg/m³, filtert der Luftreiniger vorbeugend auf 20 % (nachts höchstens
  die Nachtstufe), bis die Außenluft unter 15 µg/m³ fällt – auch in Räumen
  ohne eigenen PM2.5-Sensor. Ein schlechter Raumwert hat Vorrang.
- **Lüfter:** bei staubiger Außenluft fallen Intervall- und
  Luftqualitäts-Läufe aus (Grund im Plan); Feuchte, Radon, Anwesenheit und
  Timer laufen weiter.

## 0.7.0-beta.15

- Übersicht: die Wärmebilanz steckt jetzt in einem Badge (Waage, Saldo,
  Info-Symbol) in der Zeile oben; ein Tipp klappt die ganze Bilanz auf.

## 0.7.0-beta.14

- Lüfter: optionales Feld **Start ab Differenz** (g/m³) – der Lüfter läuft
  auch unter der Feuchte-Grenze, sobald die Raumluft so viel mehr Wasser
  enthält als die Außenluft (z. B. Wäsche trocknen), aus 0,5 g/m³ darunter.

## 0.7.0-beta.13

- **Lüfter-Timer:** Aktion `climate_mesh.fan_timer` (Lüfter, Dauer in min,
  0 = Stopp; `toggle` für Taster: ein laufender Timer endet). Der Timer
  lässt alle Lüfter des Raums laufen, auch bei offenem Fenster; nur ein
  fehlender Zuluft-Lüfter hält die Abluft weiter aus. Im Raum-Sheet Knöpfe
  15/30/60 min und Stopp.
- **Zweck „Intervall“:** feste Laufzeit alle paar Stunden (Standard alle 2 h
  für 15 min), z. B. für den Luftwechsel im Keller.
- Lüfter schalten ohne die 10-min-Sperre (kein Kompressor zu schützen).

## 0.7.0-beta.12

Lüftung und Diesel-Heizung:

- **Lüfter mit Zweck** (Ein/Aus): Feuchte (nur wenn die Außenluft absolut
  trockener ist, mit Hysterese), Anwesenheit mit Nachlauf (z. B. WC),
  Luftqualität (CO₂/VOC) und Radon – auch aus einem Nachbarraum, dessen Tür
  offen ist. Feuchte- und Luftqualitäts-Läufe warten, wenn der Raum zu kalt
  ist.
- **Zuluft/Abluft-Paar:** Zuluft-Lüfter laufen immer mit der Abluft; ist ein
  Zuluft-Lüfter nicht erreichbar, bleibt die Abluft aus (kein Unterdruck,
  der Radon ansaugt).
- **Radon-Absaugung** als eigenes Gerät: läuft dauernd.
- **Luftentfeuchter** werden erkannt und halten die Feuchte-Grenze des
  Raums; sie warten, solange der Lüfter mit trockener Außenluft trocknet.
- **Diesel-/Ölheizung** als Wärmequelle: Wärme aus dem Verbrauch (L/h),
  in Raum-Wärmezufuhr, Hausbilanz und Lernen. Sie wird nie geschaltet.
- Neue Anlage „Diesel-/Ölheizungen“ und Übersicht unter Energie und Anlagen;
  die Lüfter-Übersicht zeigt Zuluft und Zweck.

## 0.7.0-beta.11

- Hydraulik: „Kopf misst zu warm“ auch, wenn der Raum nur knapp unter dem
  Sollwert liegt, der Kopf aber mindestens 1 K mehr misst als der Raum.

## 0.7.0-beta.10

Hydraulik-Check verständlicher:

- **Ventil als Mittel über 3 h** statt als Augenblickswert: ein Thermostat
  öffnet und schließt, der Vergleich mit dem nötigen Ventil (ebenfalls ein
  Mittel) passt so besser.
- **„Soll erreicht“:** Ist der Raum auf oder über dem Sollwert, ist ein
  geschlossenes Ventil richtig; die Zeile wird grau statt einer scheinbaren
  Lücke.
- **Wärme aus Nachbarräumen** durch die Innenwände wird vom Bedarf
  abgezogen (ein kälterer Nachbar erhöht ihn). Die Norm-Heizlast bleibt die
  der Gebäudehülle.
- **„Kopf misst zu warm“:** Ist der Raum unter dem Sollwert, das Ventil zu
  und meldet der Thermostatkopf selbst den Sollwert oder mehr, sitzt er in
  der Wärme des Heizkörpers. Der Check sagt das mit beiden Temperaturen und
  verweist auf den Thermostat-Offset oder einen Funk-Temperatursensor.
  Ohne erhöhte Kopftemperatur: „zu, obwohl kalt“ (eigener Zeitplan oder
  Sollwert am Kopf, klemmendes Ventil).

## 0.7.0-beta.9

- **Wärmeverlust-Messung endet automatisch, sobald sie stabil ist**
  (Schalter „Automatisch beenden“, Standard an). Jede gezählte Stunde gibt
  einen eigenen W/K-Wert (eine Stunde endet erst, wenn der Heizlüfter
  wieder einschaltet, damit nur ganze Takte zählen). Stimmen die letzten
  drei Stunden je für sich auf ±5 % überein, ist die Messung fertig, und
  das Ergebnis kommt nur aus diesen Stunden: frühere, in denen die Wände
  noch Wärme aufnahmen, fallen weg. Kleine Räume mit schnell taktendem
  Heizlüfter sind so oft nach 3–4 h fertig; die Messdauer ist die
  Obergrenze. Während der Messung stehen die Stundenwerte im Panel.
- **Kurzes Einschwingen:** Ist der Raum schon auf der Zieltemperatur, schlägt
  das Formular 1 h Einschwingen vor (nur der Heizkörper muss abkühlen).
- **Benachrichtigung, wenn eine Messung fertig ist** (oder abgebrochen):
  in Home Assistant (Glocke) und, wenn eingestellt, über den
  Benachrichtigungsdienst, mit W/K, Vergleich zur Rechnung und
  Wärmespeicher. Dazu das Ereignis `climate_mesh_measurement_done`.
- **Benachrichtigungsdienst zum Auswählen:** Statt eines Textfelds eine
  Liste der Dienste von Home Assistant (z. B. die Companion-App am Handy);
  ein anderer Dienst oder ein Skript lässt sich weiter eintippen.

## 0.7.0-beta.8

- **Wärmebilanz über eine Stunde gemittelt:** Thermostate schalten ihre
  Heizkörper ein und aus, die Werte sprangen von Minute zu Minute. Zufuhr,
  Verlust und Bilanz sind jetzt das zeitgewichtete Mittel der letzten
  Stunde (auch der Verlauf des Sensors). Die Karte zeigt, über wie viele
  Minuten gemittelt ist (nach einem Neustart füllt sich die Stunde erst),
  und unter der Bilanz den Wert des Augenblicks.

## 0.7.0-beta.7

- **Auskühlen nach der Wärmeverlust-Messung:** Auf Wunsch bleibt die
  Heizung nach dem Messen einige Stunden aus (Standard 4 h, Türen zu).
  Ab der zweiten Stunde wird der Verlust (gemessener W/K-Wert × Abstand
  nach außen, plus Nachbarräume) aufsummiert und durch den
  Temperaturabfall geteilt: **Wärmespeicher** (kWh/K) und **Zeitkonstante**
  (h) des Raums. Beides steht beim Ergebnis und in den früheren Messungen
  und ist der Startwert des gelernten Raummodells. Tür, Fenster, Sonne oder
  jemand im Raum beenden das Auskühlen, ebenso 3 K unter dem Ziel; der
  gemessene Verlust bleibt in jedem Fall erhalten.

## 0.7.0-beta.6

- **Raummodell lief davon (Küche, Wohnzimmer):** Hält ein Thermostat die
  Temperatur nachts konstant, sind Zufuhr, Außentemperatur und
  Grundgewinne kaum zu unterscheiden; mit dem Vergessensfaktor wuchs die
  Unsicherheit in genau dieser Richtung, und das Modell driftete (Küche:
  UA 1.900 W/K, C 79 kWh/K, Gewinne 40 kW). Jetzt bleibt die Unsicherheit
  höchstens so groß wie beim Startwert (der Startwert hält, wo die Daten
  nichts sagen), und die Werte bleiben in physikalischen Grenzen um den
  Startwert: C ¼–4×, UA ⅕–5×, Gewinne −300…1.000 W, Austausch 0–500 W/K,
  Person 0–300 W. Gespeicherte Modelle außerhalb dieser Grenzen beginnen
  neu, die übrigen bleiben erhalten.
- Startwert des Raummodells ist die Heizlüfter-Messung, wenn es eine gibt
  (sonst die berechnete Heizlast).

## 0.7.0-beta.5

- **Gerät im Raum verschwand beim Zuklappen:** Das „X“ oben rechts in einer
  aufgeklappten Gerätekarte entfernte das Gerät (nur aus dem Entwurf, nicht
  gespeichert), sah aber wie „Schließen“ aus. Entfernen ist jetzt ein
  eigener Button „… entfernen“ unten in der Karte und will zweimal getippt
  werden; zugeklappt wird nur mit dem Pfeil.

## 0.7.0-beta.4

Vierter Schritt des UI-Umbaus: *Lüftung*.

- **Lüftung unter Energie und Anlagen:** *Manuell lüften* (die
  Lüftungserinnerung: ab welcher Luftqualität und wie oft, mit Hinweis,
  wenn noch kein Empfänger eingetragen ist), *Lüfter* (alle Lüfter der
  Räume im Überblick) und *Radon* (Radonsensoren je Raum mit Wert und
  Stufe).
- **Neue Module** *Lüfter* und *Radon*. Ohne das Modul *Lüfter* bietet der
  Raum keinen Lüfter an, ohne *Radon* keinen Radonsensor. Bestehende
  Installationen ermitteln beides aus der Konfiguration.
- **Benachrichtigungen** enthalten nur noch den Empfänger.

## 0.7.0-beta.3

Dritter Schritt des UI-Umbaus: *Energie und Anlagen*.

- **Neue Kategorie „Energie und Anlagen“** statt *Energie & Preise* und der
  Gruppe *Wärmequellen*. Links die Unterpunkte: *Stromnetz* (Allgemein:
  Netzleistung, Bezugspreis mit Niedertarif, Einspeisevergütung;
  PV-Anlage), *Wärmeerzeugung und Kühlung* (Fernwärme mit Zähler, Heizkreis
  und Preis; Klimaanlagen; Elektroheizungen) und *Wärmeverteilung*
  (Heizkörper).
- **Anlagen im Haus (Module):** Das Haus wählt, welche Anlagen es hat. Nur
  diese erscheinen in den Einstellungen und als Geräte im Raum – wer keine
  Fernwärme hat, sieht ihre Einstellungen nicht. Bestehende Installationen
  ermitteln die Auswahl aus der Konfiguration, bis sie einmal gespeichert
  wird; neue Installationen wählen sie bei der Einrichtung. Die Regelung
  hängt nicht davon ab.
- **Geräte werden im Raum bearbeitet.** Klimaanlagen, Elektroheizungen und
  Heizkörper zeigen unter *Energie und Anlagen* eine Übersicht; ein Klick auf
  den Raum öffnet ihn mit dem Gerät aufgeklappt. Aufgeklappte Geräte zeigen
  im Raum auch ihre aktuellen Werte.

## 0.7.0-beta.2

Zweiter Schritt des UI-Umbaus: *Haus und Räume*.

- **„Räume“ heißt jetzt „Haus und Räume“.** Die Raumseite hat zwei Reiter,
  *Einstellungen* und *Heizlast*. Der gewählte Reiter bleibt, wenn du zu
  einem anderen Raum wechselst.
- **Heizlast im Raum:** Fläche, Höhe, Luftwechsel, Lage im Grundriss und die
  Hüllflächen stehen jetzt beim Raum, nicht mehr unter *Heizlast*. Der
  Reiter speichert kurz nach jeder Änderung von selbst, ohne Button und ohne
  ClimateMesh neu zu laden. Am iPhone zeigt er das Ergebnis; bearbeitet wird
  am iPad oder Computer. Die Kategorie *Heizlast* enthält nur noch
  Grundlagen und Bauteile. Ein Klick auf einen Raum in *Daten → Übersicht*
  öffnet seinen Heizlast-Reiter.
- **Reihenfolge der Raumseite:** Raum, angrenzende Räume, dann die Geräte.
  Jedes Gerät ist zugeklappt, mit einer kurzen Zusammenfassung (z. B.
  Leistung und Ventil beim Heizkörper, die Entitäten beim Fenster).
  Heizkörper, Split-Klimas und Elektroheizungen lassen sich jetzt direkt im
  Raum bearbeiten und hinzufügen.

## 0.7.0-beta.1

Erster Schritt des UI-Umbaus.

- **Neuer Tab „Daten“** für alles, was ClimateMesh berechnet, gelernt und
  gemessen hat: *Übersicht* (Wärmebilanz, Heizlast und Zufuhr je Raum,
  Zonen), *Wärmebedarf 24 h*, *Hydraulik* (Hydraulik-Check, bisher bei der
  Fernwärme) und *Gelernt und gemessen* je Raum (Raummodell,
  Split-Effizienz, Abtauen, Wärmeverlust-Messung). Ein Klick auf einen Raum
  in der Übersicht öffnet seine Heizlast in den Einstellungen.
- **Heizlast schlanker:** nur noch Grundlagen, Bauteile und die Räume. Der
  Grundriss steht im Raumplan-Tab.
- **Plan bearbeiten** liegt jetzt unter *Einstellungen → Räume*, mit den
  Etagen und dem Dach darunter, und ist auch vom Raumplan-Tab aus
  erreichbar (iPad oder Computer).

## 0.6.0

Erste stabile Version. Sie fasst die Betas 0.6.0-beta.1 bis beta.32
zusammen; die Einzelheiten stehen weiter unten.

- **Panel:** Räume, Zeitpläne und Presets, Netz mit Wärmefluss und
  Raumplan (Wärmekarte, Partikelfluss, 3D-Ansicht, Querschnitt) als eigene
  Tabs; Einstellungen vollständig im Panel, Wärmequellen gruppiert
  (Fernwärme, Heizkörper, Split-Klimas, Elektroheizungen). Am iPhone als
  Bottom-Sheet bedienbar.
- **Heizlast:** Editor nach EN 12831 mit Bauteilen, Hüllflächen und
  Plan-Editor (iPad), Wärmeverlust messen mit dem Heizlüfter, Zonen aus
  offen verbundenen Räumen, Wärmebedarf der nächsten 24 Stunden aus der
  Wettervorhersage, Wärmebilanz des Hauses auf der Übersicht.
- **Lernen:** Raummodell je Raum (Wärmeverlust, Speicher, Personenwärme,
  Luftaustausch mit Nachbarräumen), nachts und mit Strahlungssensor auch an
  trüben Tagen; Effizienz und Abtauen der Split-Klimas;
  Thermostat-Abweichung mit automatischer Offset-Übertragung.
- **Steuerung:** Wärmequelle nach Kosten (Fernwärme, Split, Elektroheizung,
  PV-Überschuss, Niedertarif), Presets und Zeitpläne je Raum, Luftfeuchte-
  Ziel mit Grenze aus der Wandoberfläche; Entfeuchten nur, wenn es draußen
  auch im Tagesmittel warm ist.
- **Überwachung:** Hydraulik-Check mit Rücklauf-Analyse, Schimmelrisiko je
  Bauteil, Störungen (kalter Heizkörper, schnelles Auskühlen, Ersatzfühler,
  keine Wärme vom Heizkreis, vertauschte Fühler).
- Jeder Raum startet weiterhin im Schattenmodus und steuert erst nach dem
  Umschalten auf *Aktiv*.

## 0.6.0-beta.32

- **Entfeuchten nur bei echter Wärme:** Die Split-Klima entfeuchtet erst,
  wenn es draußen jetzt *und* im Tagesmittel mindestens 12 °C hat. Vorher
  reichte ein sonniger Wintermittag mit kurz 12 °C, und die Klima kühlte den
  Raum beim Entfeuchten spürbar ab.
- **Lernen an trüben Tagen:** Neue Hausoption *Sonneneinstrahlung*
  (W/m², z. B. von der Wetterstation). Ist sie gesetzt, lernen die
  Raummodelle auch tagsüber, solange die Einstrahlung unter 40 W/m² liegt
  und seit einer Stunde nicht darüber war (Wände geben gespeicherte
  Sonnenwärme noch eine Weile ab). Ohne Sensor bleibt es beim Lernen nur
  nachts. Im Lernstatus heißt der Grund jetzt „Sonne“ statt „Tag“, wenn
  die Einstrahlung zu hoch ist.

## 0.6.0-beta.31

- **Einstellungen aufgeräumt:** Sie enthalten nur noch, was das Gebäude
  betrifft. Neu ist die Gruppe **Wärmequellen** mit Fernwärme (Zähler,
  Heizkreis, Hydraulik-Check), **Heizkörper**, **Split-Klimas** und
  **Elektroheizungen**: je Art alle Geräte im Überblick und jedes Gerät mit
  seinen Einstellungen auf einer Seite, dazu was es gerade leistet. Die
  Raumseite zeigt nur noch kurz, welche Wärmequellen der Raum hat, mit
  Sprung zum Bearbeiten.
- **Zeitpläne und Presets** haben einen eigenen Tab neben Räume, Netz und
  Raumplan. In der Raum-Detailseite lassen sich der Zeitplan des Raums und
  seine Preset-Temperaturen direkt ändern.
- Auf dem iPhone zeigen die Tabs nur noch Symbole, damit alle vier passen.
- Die Wärmebilanz nimmt den Wärmeverlust aus den gelernten Raummodellen
  (wie die Prognose), sonst aus der Gebäudehülle; Wärme zwischen Räumen
  bleibt im Haus.

## 0.6.0-beta.30

- **Wärmebilanz auf der Übersicht:** Fernwärme (Wärmezähler, sonst Summe
  der Heizkörper), Split-Klimas (Wärme, Strom und COP; Kühlen getrennt),
  Elektroheizungen, die Summe, der berechnete Wärmeverlust des ganzen
  Hauses und die Bilanz daraus mit Erklärung. Auch als Sensor
  „Wärmebilanz“ (W, alle Werte als Attribute).

## 0.6.0-beta.29

- **Schimmelrisiko ruhiger und realistischer:** Wände folgen der
  Außentemperatur mit etwa einem Tag Verzögerung. Die Schätzung nimmt
  deshalb die über 24 Stunden geglättete Außentemperatur statt des
  nächtlichen Tiefstwerts; sie bleibt über einen Neustart erhalten.
- Türen (Haustür, Balkontür) zählen wie Fenster nur noch für
  Kondenswasser, nicht mehr für Schimmel.

## 0.6.0-beta.28

- **Schimmelrisiko je Bauteil:** Statt eines festen Werts für die ganze Wand
  schätzt ClimateMesh die Oberflächenfeuchte jeder kalten Fläche aus ihrem
  U-Wert (DIN 4108-2, Temperaturfaktor), aus dem, was dahinter liegt
  (außen, Erdreich, kalter Nachbarraum), und wertet Raumecken und Kanten
  unter kaltem Dach strenger. Stufen: ok, beobachten (ab 70 %), Risiko
  (ab 80 %), Kondenswasser (ab 100 %, bei Fenstern nur dieses). Der Sensor
  „Schimmelrisiko“ nennt die kritischsten Flächen und die Begründung.
- Im **Grundriss** gibt es die Ansicht „Schimmel“: Streifen an den Wänden
  und Punkte in den Ecken zeigen, wo es feucht wird.
- **Rücklauf-Analyse** im Hydraulik-Check (Fernwärme): idealer Rücklauf,
  wenn jedes Ventil nur so weit offen ist wie nötig, gegen den gemessenen.
  Liegt der gemessene deutlich darüber, deutet das auf Bypass,
  Überströmventil, zu hohe Pumpenstufe oder fehlenden Abgleich. Dazu die
  Räume, die den Rücklauf hochtreiben (kleiner Heizkörper, viel
  Durchfluss), und Durchfluss laut Zähler gegen den nötigen. Ein
  niedrigerer Vorlauf senkt den idealen Rücklauf übrigens nicht (die
  Ventile öffnen weiter); er hilft gegen Leitungs- und Bypassverluste.
- **Störungen erkennen:** Neuer Sensor „Störung“ je Raum: Heizkörper bleibt
  kalt (Ventil 90 min offen, Raum kommt nicht hoch), Raum kühlt ohne
  Fensterkontakt ungewöhnlich schnell aus, Ersatz-Temperatursensor in
  Verwendung, keine Raumtemperatur. Dazu „Heizungsstörung“ fürs Haus:
  keine Wärme von der Versorgung (Pumpe läuft, Vorlauf bleibt unter
  30 °C) und vertauschte Vorlauf-/Rücklauffühler. Im Panel als Hinweis auf
  der Raumkachel, im Raum und im Hydraulik-Check. Es wird nichts
  geschaltet und keine Benachrichtigung gesendet.

## 0.6.0-beta.27

- **Thermostat-Offset automatisch übertragen:** Hat ein Heizkörperthermostat
  eine eigene Offset-Einstellung (z. B. Tados „Temperatur-Offset“), kann sie
  im Raum unter Heizkörper → „Offset-Einstellung des Thermostats“
  eingetragen werden. Im aktiven Modus überträgt ClimateMesh eine
  eingeschwungene Abweichung ab 0,5 K (mindestens 12 Stunden bei offenem
  Ventil gelernt) in diese Einstellung, höchstens einmal am Tag, und lernt
  danach neu. Bewirkt die Einstellung nichts, wird sie zurückgestellt und
  nicht mehr verändert. Ändert jemand den Offset von Hand oder per
  Kalibrierung, übernimmt ClimateMesh den neuen Wert und lernt neu.
- Der Sensor „Thermostat-Abweichung“ zeigt die aktuelle Einstellung und
  die Begründung, warum (noch) nichts übertragen wurde.

## 0.6.0-beta.26

- **Plan-Editor** (Heizlast → „Plan bearbeiten“, fürs iPad gemacht): Raum
  antippen, Maßzahl antippen, gemessenen Wert eintippen und wählen, welche
  Wand stehen bleibt. Die gegenüberliegende Wand rückt nach, der Nachbar
  hinter der Wand wird kleiner (oder verschiebt sich, wenn seine Größe
  bestätigt ist), durchgehende Außenwände laufen mit. Fenster und Türen
  werden als Abstand zu einer Ecke gemessen und behalten ihn, wenn sich
  Wände verschieben; ungemessene bleiben, wo sie sind.
- Maße, Wände und Fensterpositionen lassen sich **bestätigen** (wie Sperren
  im CAD). Würde sich Bestätigtes verschieben, warnt der Editor deutlich;
  die Vorschau listet alles, was sich ändert, und hebt Verschiebungen ab
  10 cm hervor. Ändert sich die Fläche eines Raums, kann sie mit
  übernommen werden. „Rückgängig“ nimmt die letzten Schritte zurück.
- Nur der Grundriss ändert sich, nicht die Bauteile der Heizlast. Neuer
  WebSocket-Befehl `climate_mesh/heat_load/layout` speichert alle
  betroffenen Räume und Flächen auf einmal.

## 0.6.0-beta.25

- **Querschnitt wie beim MRT** (Raumplan → „Schnitt“): ein senkrechter
  Schnitt durch alle Etagen, wahlweise Nord → Süd oder West → Ost. Der
  Schieberegler, ein Tippen in den kleinen Lageplan oder „Durchlauf“
  (fährt in etwa zehn Sekunden durchs ganze Haus) verschiebt die
  Schnittebene. Räume als Bänder ihrer Höhe, eingefärbt nach Temperatur
  oder Verlust, dazu Wände, Decken, die geschnittenen Fenster und Türen
  und das Dachprofil. Wärmefluss seitlich durch die Wände und nach oben
  oder unten durch Decken und Böden, als Pfeile und Partikel; Tippen auf
  einen Raum öffnet ihn.
- Wärmefluss zwischen Räumen übereinander erscheint nur noch einmal je
  Raumpaar und sitzt an der richtigen Decke (auch in 3D).

## 0.6.0-beta.24

- **Eigener Tab „Raumplan“** neben Räume und Netz, auch am Handy: der
  Grundriss je Etage in 2D (Tippen öffnet den Raum) oder **in 3D** – eine
  Etage oder das ganze Haus mit gestapelten Etagen, Wänden, Fenstern,
  Türen und optional dem Dach. Ziehen dreht, zwei Finger oder Mausrad
  zoomen. Räume eingefärbt nach Temperatur oder Verlust je m².
- **Wärmefluss als Partikel**: Punkte wandern durch die Wände nach außen,
  zwischen den Räumen und durch Decken und Böden, mehr Watt, mehr Punkte.
  Abschaltbar („Partikel“) für schwächere Geräte; aus, wenn das Gerät
  „Bewegung reduzieren“ eingestellt hat.
- Sonstige Flächen (Garage, Abstellraum …) können Fenster und Türen
  haben; je Etage eine eigene Wandhöhe für 3D (Kniestock unter dem Dach);
  optional ein Satteldach (First, Höhe, Neigung) im Heizlast-Editor unter
  „Etagen“. Alles nur für die Darstellung, die Heizlast bleibt gleich.
- Schmale Bildschirme: die Kopfzeile rückt enger zusammen, damit alle drei
  Tabs Platz haben.

## 0.6.0-beta.23

- **Grundriss mit Wärmekarte und Wärmefluss** (Heizlast → Haus): jede Etage
  als Plan, Räume eingefärbt nach Temperatur (gegenüber der
  Auslegungstemperatur) oder Wärmeverlust je m². Pfeile zeigen, wie viel
  Wärme gerade durch die Wände nach außen und zwischen den Räumen fließt,
  ↑/↓ durch Decke und Boden. Die Werte sind die aktuellen Heizlastwerte und
  werden jede Minute aufgefrischt; ein Klick öffnet den Raum.
- Die Geometrie gehört zur Heizlast: Etagen mit Außenwandstärke und
  sonstigen Flächen (Garage, Heizraum …), je Raum „Lage im Grundriss“
  (ein oder mehrere Rechtecke), je Wand ihre Himmelsrichtung, Fenster und
  Türen optional mit ihrer Lage entlang der Wand. Ändern sich Bauteile,
  passt sich der Plan sofort an.
- Im Raum zeigt die Bauteilliste den Raum live mit seinen Fenstern, Türen
  und Wärmeflüssen, während du bearbeitest.
- **Bauteilliste übersichtlicher**: je Wand ein aufklappbarer Block mit
  ihren Fenstern und Türen und einer Auswahl „Fenster oder Tür in diese
  Wand …“; alternativ „Nach Art“ (Wände, Türen, Fenster, Decken …).
- **Thermostat-Abweichung**: ClimateMesh lernt, wie viel wärmer oder kälter
  das Heizkörperthermostat (z. B. Tado) misst als der Raumsensor (gleitend
  über ~12 h, getrennt beim Heizen), zeigt das als Sensor und verschiebt den
  Thermostat-Sollwert im aktiven Modus entsprechend (ab 0,2 K, höchstens
  3 K). Die Begründung nennt die Korrektur.

## 0.6.0-beta.22

- **Realistischer Kühl-COP für mobile Klimageräte** („nur kühlen“): mobile
  Einschlauch-Geräte kühlen deutlich schlechter als Splits (Kondensator im
  Raum, nachströmende warme Außenluft). ClimateMesh rechnet für sie mit
  EER ≈ 2,6 bei 35 °C außen / 27 °C innen statt wie ein Split mit über 4, und
  der COP-Sensor zeigt bei ihnen immer den Kühlwert, nie einen Heiz-COP.
- Kühl-COP allgemein: der Kondensator gibt Wärme an die wärmere von Raum- und
  Außenluft ab – kühle Nächte machen das Kühlen nicht mehr unrealistisch
  billig.

## 0.6.0-beta.21

- **SCOP laut Datenblatt** als optionales Feld beim Split-Klima
  (Einstellungen → Raum → Split-Klima → Jahresarbeitszahl). Daraus ergibt
  sich der Startwert für die Effizienz (Gütegrad η, gelesen als COP bei
  +5 °C außen und 20 °C Raum), solange die echte noch nicht gelernt ist –
  z. B. SCOP 4,0 → η ≈ 0,49 statt typisch 0,45. Der COP-Sensor zeigt als
  Quelle dann „datasheet“, die COP-Karte „aus SCOP“.
- Beim Verschieben eines Klimageräts in einen anderen Raum wandern Gerätetyp
  und SCOP mit.

## 0.6.0-beta.20

- **Gerätetyp beim Klimagerät**: „Split-Klima (heizt und kühlt)“ oder
  „Mobiles Klimagerät (nur kühlen)“ (Einstellungen → Raum → Split-Klima →
  Gerät). Manche mobilen Geräte melden in Home Assistant trotzdem einen
  Heizmodus; ein Gerät „nur kühlen“ wird jetzt nie zum Heizen empfohlen,
  hilft Nachbarräumen nicht beim Heizen, bekommt keinen PV-Heizbonus, keine
  Heizbefehle im aktiven Modus, liefert im Modus „Heizen“ keine Wärme und
  hat keine Abtau-Entitäten und keine gelernte Heiz-Effizienz.
- Entitäten, die eine Raumkonfiguration nicht mehr braucht (Abtau-Sensoren),
  werden entfernt statt als „nicht verfügbar“ stehen zu bleiben.

## 0.6.0-beta.19

- **Abtauerkennung der Split-Klimas** aus dem Stromverlauf (Shelly): unter
  ~7 °C außen erkennt ClimateMesh das typische Muster – kurzer Stopp,
  2–4 Minuten umgekehrter Kreislauf bei etwa halber Leistung, zweiter kurzer
  Stopp, Wiederanlauf. Thermostat-Stopps und kurze Heiztakte zählen nicht.
  Abgestimmt an echten Messungen eines Splits.
  - Während des Abtauens zählt die Wärmeleistung des Splits als 0 – das
    Raummodell lernt nicht mehr mit Wärme, die gar nicht kam.
  - Statistik je Außentemperaturband (2 K): Heizzeit, Abtauungen, Abstand,
    Dauer, Zeitanteil; bleibt über Neustarts erhalten.
  - Ab 3 Abtauungen im Band senkt deren Zeitanteil den geschätzten COP
    (und damit den Wärmepreis), solange die Effizienz noch nicht gelernt ist.
  - Neu je Raum mit Split und Leistungsmessung: „Taut ab“ (an/aus) und
    „Abtauungen (24 h)“ mit allen Werten als Attribute; Karte „Abtauen
    Split-Klima“ im Raumblatt der Heizlast.

## 0.6.0-beta.18

- **Hydraulik-Check** (Einstellungen → Fernwärme): aus dem Wärmeverlust jedes
  Raums (gelernt, sonst aus der Gebäudehülle) und der Nennleistung seines
  Heizkörpers rechnet ClimateMesh die Vorlauftemperatur, die der Raum bei
  ganz offenem Ventil braucht (EN 442 umgekehrt, Rücklauf aus der gemessenen
  Spreizung).
  - Urteil für den Heizkreis: **Vorlauf passt / zu niedrig / zu hoch**
    (mit „um etwa X K senkbar“), bestimmt vom Raum mit dem höchsten Bedarf.
  - Je Raum: Bedarf, Leistung bei ganz offenem Ventil, nötige gegen
    tatsächliche Ventilöffnung, nötiger Vorlauf – jetzt und bei
    Norm-Außentemperatur; Bewertung reicht / knapp / zu wenig.
  - **Unterdimensionierte Heizkörper** (brauchen bei Norm-Außentemperatur
    mehr als 70 °C) und der **Engpass**, der den ganzen Heizkreis warm hält.
  - **Heizkurve aus den Raummodellen** (−15 … 15 °C) mit dem gemessenen
    Punkt von jetzt.
  - Neuer Sensor „Nötige Vorlauftemperatur“ mit allen Werten als Attribute.

## 0.6.0-beta.17

- **Belegung je Raum**: neuer Binärsensor „Belegt“ aus einem optionalen
  Präsenzmelder (neues Feld bei den Sensoren) oder dem CO₂-Verlauf (steigt
  deutlich, oder hoch und fällt nicht). Gibt es weder noch, bleibt er
  unbekannt.
- **Personenwärme im Raummodell**: eine Person im geschlossenen Raum gibt
  ~80–100 W ab und sah bisher wie ein kleinerer Wärmeverlust aus. Das Modell
  lernt sie jetzt als fünften Wert („Wärme einer Person“, Startwert 90 W),
  sobald ein Belegungssignal da ist; UA und C bleiben dadurch unverzerrt.
  Bereits Gelerntes wird übernommen. Die COP-Schätzung zieht sie ebenfalls ab.
- Die **Wärmeverlust-Messung pausiert**, solange jemand im Raum ist.
- **Wettervorhersage**: der Hub holt alle 30 Minuten die stündliche
  Vorhersage der Wetter-Entität (nur lesend) und rechnet den Wärmebedarf der
  nächsten 24 Stunden je Raum und fürs Haus (gelernter Wärmeverlust, sonst
  berechneter; abzüglich gelernter Gewinne; ohne Sonne). Neuer Sensor
  „Wärmebedarf nächste 24 h“ (kWh, stündliche Werte als Attribute), Karte in
  der Heizlast-Übersicht mit Verlauf und kWh je Raum.
- Fahrplan ergänzt: Hydraulik-Check (Vorlauf, unterdimensionierte
  Heizkörper), Fußboden- und Deckenheizung, zentrale Wärmepumpe,
  Pufferspeicher, Solarthermie.

## 0.6.0-beta.16

- Einstellungen → Fernwärme: **Liste aller Heizkörper** mit Typ, Baulänge ×
  Bauhöhe, Nennleistung, aktueller Ventilöffnung (✋ = von Hand gestellt),
  daraus berechneter Leistung und Anteil an der Summe aller Heizkörper; dazu
  der Vergleich mit dem Wärmezähler. Aktualisiert sich live; Klick auf den
  Raum öffnet ihn.
- Heizkörper: neue optionale Felder Typ, Bauhöhe und Baulänge (mm). Der
  Heizkörper-Assistent trägt sie beim Übernehmen ein (nur bei „aus Typ und
  Größe“) und startet mit den gespeicherten Werten. Sie dienen nur der
  Übersicht und ändern keine Berechnung.

## 0.6.0-beta.15

- **Gelernte Effizienz der Split-Klimas** (Phase 5, COP-Kurve): sobald das
  Raummodell eines Raums sicher gelernt ist, rechnet ClimateMesh nachts aus
  Temperaturverlauf, UA, C, Gewinnen und Türaustausch zurück, wie viel Wärme
  der Split in einer Halbstunde tatsächlich geliefert hat, und setzt das ins
  Verhältnis zum gemessenen Strom. Gelernt wird die Effizienz η des
  Carnot-Modells (energiegewichtet, ältere Proben verblassen); ab 12 Proben
  (6 h laufender Split) und ±15 % Streuung ersetzt sie den Standardwert 0,45
  für COP, Wärmeleistung und Wärmepreis des Splits.
- Halbstunden mit laufendem Split fließen dann nicht mehr ins Raummodell ein
  (die Split-Wärme ist dort nur eine Schätzung); vorher wie bisher.
- Anzeige: Karte „Gelernte Effizienz Split-Klima“ auf der Raumseite des
  Heizlast-Editors (η, gemessener COP, COP bei 7/2/−7 °C außen, COP je
  Außentemperatur-Band, eigenes „Neu lernen“). Attribute `source`
  (`learned`/`estimated`) und `learned` am COP-Sensor; Websocket
  `climate_mesh/learning/reset` mit `what: cop`.

## 0.6.0-beta.14

- Gelerntes Raummodell: offene Innentüren schließen einen Raum nicht mehr
  vom Lernen aus (im Alltag stehen die meisten offen). Der Luftaustausch über
  offene Verbindungen (Tür, Durchgang, Treppe) wird als vierter Wert
  mitgelernt: „Austausch offene Verbindungen“ in W/K je Kelvin Unterschied
  zu den Nachbarräumen. Modelle aus beta.13 beginnen neu (sie hatten wegen
  offener Türen noch nichts gelernt).

## 0.6.0-beta.13

- **Gelerntes Raummodell** (Phase 5, erster Teil): jeder Raum lernt nachts
  aus Temperaturverlauf, Wärmezufuhr und Außentemperatur seinen
  Wärmeverlust UA (W/K), seinen Wärmespeicher C (kWh/K), die Zeitkonstante τ
  und die inneren Gewinne – ein RC-Modell erster Ordnung, geschätzt mit
  rekursiven kleinsten Quadraten aus Halbstunden-Mitteln. Die Wärme durch
  Innenwände zu Nachbarräumen geht aus der Heizlast-Rechnung ein. Gezählt
  wird nur ohne Sonne, bei geschlossenen Fenstern und Türen, ohne laufenden
  Split eines Nachbarraums und ohne Wärmeverlust-Messung. Startwert ist die
  berechnete Heizlast. Steuert nichts.
- Anzeige: Spalte **Gelernt** in der Heizlast-Übersicht (grau, solange
  unsicher; die Abweichung nutzt ohne Messung das Gelernte), Karte
  „Gelerntes Raummodell“ auf der Raumseite mit „Neu lernen“. Attribut
  `learned` am Wärmeverlust-Sensor, Websocket `climate_mesh/learning/reset`,
  gespeichert in `.storage`.
- Ein Heizkörper-Thermostat auf „Aus“ zählt als 0 W Zufuhr statt unbekannt.
- Einstellungen → Heizlast fehlte, sobald Home Assistant das Panel als
  schmal meldet (unter ca. 870 px, z. B. Browser auf halbe Bildschirmbreite).
  Ausgeblendet wird jetzt nur noch bis 760 px Breite und auf Touch-Geräten im
  Querformat (Handys).

## 0.6.0-beta.12

- Wärme aus Nachbarräumen in der Heizlast-Übersicht: die Zufuhr steht jetzt
  in drei Spalten **Eigen** (Geräte des Raums), **± Nachbarn** und **Netto**.
  Der Überschuss eines Raums (eigene Zufuhr − Wärmeverlust bei
  Ist-Temperatur) geht über offene Verbindungen an Räume mit Defizit,
  gewichtet nach Defizit × Durchlass der Verbindung; ein Raum bekommt nie
  mehr als sein Defizit, die Summe bleibt gleich. Beim Darüberfahren steht,
  woher und wohin. Die Abweichung rechnet mit der Netto-Zufuhr.
- **Zonen**: Räume, die über Durchgang, Treppe oder offene Tür verbunden
  sind, werden als Ganzes bilanziert (Zufuhr, Wärmeverlust bei
  Ist-Temperatur, Bilanz) – ohne Annahme, wie sich die Wärme verteilt.
- Websocket `climate_mesh/heat_load/share` (Rechnung in
  `core/heat_share.py`).

## 0.6.0-beta.11

- Heizlast-Übersicht mit den Werten nebeneinander: Fläche · Heizlast bei
  Norm-Außentemperatur / Auslegung innen · bei heutiger Außentemperatur /
  Auslegung innen · bei heutiger Außentemperatur / aktuellem Soll (Zeitplan
  inklusive) · Wärmezufuhr als Mittel der letzten Stunde (aus dem Recorder,
  glättet Zweipunkt-Thermostate; Momentanwert beim Darüberfahren) ·
  Abweichung zur Last bei Soll in W und % · Wärmeverlust in W/K berechnet,
  gemessen und Abweichung. Einheiten stehen im Tabellenkopf.
- Geräte verschieben: Heizkörper, Split-Klima, Heizlüfter, Luftbefeuchter,
  Luftreiniger und Lüftung lassen sich mit allen Einstellungen in einen
  anderen Raum verschieben (Symbol in der Gerätekarte). Räume, die schon so
  ein Gerät haben, sind gesperrt; Lüftungen werden zusammengeführt.
  Websocket `climate_mesh/config/move_device`.
- Warnung, wenn eine Entität eines Geräts in Home Assistant einem anderen
  Bereich zugeordnet ist als der ClimateMesh-Raum (Ersatzsensoren und
  Innentüren ausgenommen); Markierung in der Raumliste. Abhilfe direkt in der
  Warnung: in den passenden Raum verschieben oder den HA-Bereich der Entität
  anpassen.

## 0.6.0-beta.10

- Heizlast-Übersicht neu: Spaltengruppen **Berechnet** (Heizlast bei
  Norm-Außentemperatur, W/m², Bedarf jetzt bei aktuellen Temperaturen),
  **Gemessen** (Wärmezufuhr jetzt, Ergebnis der letzten Wärmeverlust-Messung)
  und **Abweichung** (Zufuhr − Bedarf in W und %). Räume nach Etage
  gruppiert mit Zwischensummen oder alphabetisch (pro Gerät gespeichert);
  Summe der Wohnflächen unten. Die Übersicht steht jetzt oben.
- Einstellungen: Kategorien als Seitenleiste oder als Tableiste oben.
  *Automatisch* (Standard) nimmt die Tableiste bei schmalen Fenstern; die
  Wahl wird pro Gerät gespeichert (Schalter unter den Kategorien bzw. rechts
  in der Tableiste).

## 0.6.0-beta.9

- **Wärmeverlust messen** (Heizlast-Editor → Raum): Co-Heating-Messung mit
  dem Heizlüfter. Phasen Aufheizen → Einschwingen → Messen; der Heizlüfter
  hält die Zieltemperatur (Hysterese), Split-Klima und Heizkörper-Thermostat
  sind aus, Nachbarräume helfen nicht aus. Offene Fenster/Türen pausieren
  (danach 1 h neu einschwingen), optional zählt nur die Nacht. Ergebnis:
  Verlust nach außen in W/K (Anteil an Nachbarräume nach Rechnung abgezogen),
  Vergleich mit der Rechnung und der Luftwechsel, der den Unterschied
  erklären würde (übernehmbar). Verlauf der letzten Messungen.
  - Läuft über einen Neustart weiter (gespeichert in `.storage`), die Zeit
    ohne Home Assistant zählt nicht. Nur im Modus *Aktiv*; Wechsel auf
    *Schatten* beendet sie.
  - Websocket `climate_mesh/measurement/start|stop|dismiss`; Sensor
    Wärmeverlust mit Attributen `measurement` und `measured`; im Raumblatt
    Status mit Stopp.
- Heizlast-Editor: unter einer Außenwand direkt Fenster, Türen, Balkontüren
  oder Glasbausteine anlegen; die Wand wird mit Bruttofläche eingegeben, ohne
  Höhe gilt die Raumhöhe.
- Neue Vorlagen: **Holz-Balkontür 1960er** (U 2,9) und **Glasbausteine
  unisoliert** (U 3,5, wie ein Fenster). Holzfenster-Vorlagen heißen jetzt
  „Holz-Verbundfenster 1960er“.

## 0.6.0-beta.8

- **Heizlast-Editor** (Einstellungen → Heizlast, nur am Desktop): Wärmeverlust
  je Raum vereinfacht nach EN 12831.
  - *Bauteile* des Hauses: U-Wert aus Schichten (Dicke, λ, EN ISO 6946) oder
    bekannt (Fenster Uw), bekannte Werte mit Zusatzschichten (Luftspalt und
    Mineralwolle hinter dem Fensterladen). Vorlagen: Außenwand Ziegel +
    Heraklith, Innenwand Hohlziegel, Holzbalkendecke, Holzfenster 1960er
    (auch mit Mineralwolle im Laden), Isolierglas, alte Holztür, Betondecke.
  - *Räume*: Fläche, Höhe, Luftwechsel, Auslegungs-Innentemperatur (sonst
    Komfort) und Hüllflächen mit Nachbar: Außenluft, Erdreich, unbeheizt
    (Faktor b), feste Temperatur oder ein ClimateMesh-Raum (live mit dessen
    Messwert, bei der Auslegung mit dessen Temperatur oder einer eigenen).
    Fenster und Türen werden von ihrer Wand abgezogen.
  - Grundlagen: Norm-Außentemperatur, Wärmebrücken-Zuschlag, Faktor b,
    Erdreich-Temperatur. Übersicht aller Räume mit Heizlast, W/m², Verlust
    jetzt, Wärmezufuhr und Deckung.
  - Live-Vorschau beim Bearbeiten; gespeichert in `.storage` ohne Neuladen.
- Neuer Sensor **Wärmeverlust** je Raum: berechneter Verlust jetzt, Attribute
  `design` (Heizlast bei Norm-Außentemperatur), `h_outside` und
  `h_ventilation` (W/K, zum Vergleich mit einer Messung) und `coverage`. Im
  Raumblatt bei der Wärmezufuhr.

## 0.6.0-beta.7

- **Außentemperatur in der Titelleiste**: rechts oben, mit Wettersymbol aus
  der konfigurierten Wetter-Entität; Tippen öffnet den Verlauf. Der
  Websocket-Befehl `climate_mesh/get` liefert dafür `outdoor`.
- **Heizkörper-Assistent mit Bildern**: jeder Typ (10, 11, 20, 21, 22, 33,
  Glieder-, Badheizkörper) als Kachel mit Skizze des Aufbaus (Platten und
  Lamellen von oben gesehen) und kurzer Beschreibung.

## 0.6.0-beta.6

- **Wärmezufuhr nach Quelle**: das Raumblatt zeigt die Wärme je Quelle
  (Split-Klima, Heizkörper, Elektroheizung) in W und als Anteil an der Summe,
  mit Balken und wie sie ermittelt wurde (COP und Strom, EN 442 oder Anteil
  am Wärmezähler, gemessen). Wärme, die eine Nachbar-Klima über eine
  Verbindung bringt, steht als Schätzung „≈“ dabei (nicht in der Summe).
  Der Sensor *Wärmezufuhr* hat dafür die Attribute `sources` und
  `neighbour` und gibt es jetzt in jedem Raum.
- **Auslastung** je Gerät bei *Geräte*: Split-Klima (Wärme / max.
  Heizleistung), Heizkörper (Ventilöffnung), Elektroheizung (Leistung /
  Nennleistung). Neue Felder **Max. Heizleistung** (Split-Klima) und
  **Nennleistung** (Elektroheizung).
- **Heizkörper-Assistent** in den Einstellungen: Normleistung aus Bauform
  (Flachheizkörper Typ 10–33, Glieder-, Badheizkörper) und Maßen, oder aus
  einem Datenblattwert bei anderen Temperaturen umgerechnet; setzt auch den
  Exponenten.
- **Gesamtwärme** auf jeder Raum-Kachel (links vom Symbol) und rechts im
  Netz-Knoten.
- **Luftfeuchte-Ziel** (Hygrostat) im Raumblatt: ein/aus und Ziel-Feuchte,
  mit Warnung über der Grenze für die Wände.
- Messwerte gegliedert nach Temperatur, Feuchte, Luftqualität (mit CO₂,
  PM2.5, VOC, Radon) und Energie; Fenster offen und Durchzug stehen bei den
  Verbindungen, dort auch der Durchlass je Verbindung.
- Presets und Zeitpläne sind jetzt Kategorien der Einstellungen; oben bleiben
  die Reiter Räume und Netz (linksbündig), das Zahnrad rechts.
- Tippen auf eine leere Stelle in Räume oder Netz schließt das Raumblatt.

## 0.6.0-beta.5

- **Einstellungen im Panel** (Zahnrad ganz rechts): alles aus dem
  Konfigurationsdialog, übersichtlich nach Kategorien – Allgemein, Energie &
  Preise, Fernwärme, Benachrichtigungen, Räume.
  - Räume: Baum nach Etagen, angrenzende Räume eingerückt mit Durchlass.
    Etagen, Räume (mit neuem HA-Bereich) und Verbindungen anlegen, ändern und
    löschen. Beim Löschen eines Raums gehen seine Verbindungen, Presets und
    Zeitplan-Einträge mit.
  - Geräte eines Raums erscheinen erst, wenn sie hinzugefügt sind; seltene
    Sensoren (CO₂, PM2.5, VOC, Radon, Ersatzsensoren) über „+“.
  - Entitätsauswahl gefiltert nach Domäne und Geräteklasse, Entitäten des
    Raum-Bereichs zuerst, mit aktuellem Wert.
  - Preise: Quelle je Preis wählbar (Entität, fest, fest + Niedertarif) mit
    dem gerade verwendeten Preis.
  - Speichern warnt vor dem Neuladen und wartet, bis ClimateMesh wieder läuft.
  - Felder und Texte kommen aus dem Konfigurationsdialog, beide bleiben gleich.
- **Durchlass je Verbindung** (5–100 %): überschreibt Tür 50 %, Durchgang
  70 %, Treppe 60 % (gegen den Luftstrom im selben Verhältnis weniger).
- **Wärmefluss** im Netz (optional): Punkte wandern von laufenden Klimas die
  Verbindungen entlang. Das Raumnetz-Attribut `flows` liefert die Daten.
- Am Handy werden die Reiter zu einem Menü.

## 0.6.0-beta.4

- **Zeitpläne**: neuer Reiter im Panel. Ein Zeitplan hat einen Namen, eine
  Gruppe von Räumen und Schaltpunkte (Uhrzeit, Wochentage, Preset).
  - Ab jedem Schaltpunkt gilt das Preset bis zum nächsten; ein von Hand
    gewähltes Preset bleibt bis zum nächsten Schaltpunkt.
  - Die Wochenansicht zeigt je Tag, welches Preset wann gilt, mit Markierung
    für jetzt; der Editor zeigt eine Vorschau.
  - Gespeicherte Zeitpläne gelten sofort; ein während eines Neustarts
    verpasster Schaltpunkt wird nachgeholt. Zeitpläne lassen sich pausieren.
  - Ein Raum gehört höchstens zu einem aktiven Zeitplan. Ein Panel-Zeitplan
    hat Vorrang vor der Zeitplan-Entität aus der Raumkonfiguration.
  - Der Raum-Thermostat zeigt `plan`, `next_switch` und `next_preset`; das
    Raumblatt zeigt den nächsten Wechsel.
- Die Reiter oben lassen sich auf schmalen Bildschirmen seitlich wischen.

## 0.6.0-beta.3

- **Alle Preise aus Entitäten**: neben der Strompreis-Entität gibt es jetzt
  auch eine **Einspeisevergütung-Entität** und eine **Fernwärmepreis-Entität**.
  Eine gesetzte Entität ersetzt den festen Preis; der feste Preis gilt nur,
  solange die Entität nicht verfügbar ist. €/kWh, ct/kWh und €/MWh werden
  erkannt. Preise gelten nicht als veraltet, auch wenn sie sich stundenlang
  nicht ändern.
- Neue Diagnose-Sensoren **Strompreis**, **Einspeisevergütung** und
  **Fernwärmepreis** zeigen, welcher Preis gerade verwendet wird; das
  Attribut `source` nennt die Entität oder „fixed“ bzw. „low_tariff“.
- Abgeleitete Presets halten immer mindestens 1 K zwischen Heiz- und
  Kühlsollwert (Boost bei engem Komfortband ergab z. B. 24/24 °C).

## 0.6.0-beta.2

- **Presets je Raum**: neuer Reiter **Presets** im Panel – eine Tabelle Raum ×
  Preset mit Heiz- und Kühlsollwert in jeder Zelle.
  - Zelle antippen: Sollwerte für genau diesen Raum ändern oder das Preset
    dort aktivieren. Fett = eigener Wert, blass = aus Komfort abgeleitet
    (Eco −2 K, Schlafen −1 K, Abwesend −4 K, Boost +1 K).
  - Spaltenkopf antippen: Preset in allen Räumen aktivieren oder ein eigenes
    Preset löschen. **+** legt ein neues Preset an (z. B. „Duschen“); es
    erscheint sofort als Preset am Raum-Thermostat und in Automationen.
  - Wer am Thermostat einen anderen Sollwert einstellt, landet im Preset
    **Manuell**; das Preset selbst bleibt unverändert.
  - Bisherige Sollwerte werden beim Update als Komfortwerte übernommen.

## 0.6.0-beta.1

- **Elektroheizung** je Raum (neuer Abschnitt in der Raumkonfiguration):
  Heizlüfter oder Infrarotplatte als `climate` (z. B. ESPHome) oder
  Schalter, dazu optional Steckdose und Leistungssensor.
  - Die teure Zusatzheizung: sie läuft nur, wenn der Raum um die
    **Startschwelle** (Standard 2 K) unter dem Sollwert liegt – etwa wenn
    eine Automation den Sollwert zum Duschen auf 25 °C stellt – oder das
    Preset **Boost** aktiv ist. Sobald der Sollwert erreicht ist, geht sie
    aus; ebenso bei offenem Fenster oder Kühlbedarf.
  - Ein Heizgerät mit eigenem Thermostat bekommt 2 K über dem Raumsollwert,
    damit es durchheizt; aus schaltet ClimateMesh nach dem Raumsensor.
  - Die Steckdose wird vor dem Heizgerät eingeschaltet, aber nie aus (der
    Lüfter eines Heizlüfters braucht seinen Nachlauf).
  - Die gemessene Leistung zählt zur Wärmezufuhr des Raums.
- Das Raumblatt zeigt die Elektroheizung bei den Geräten.

## 0.5.0-beta.6

- **Thermostatköpfe von Hand**: Im Abschnitt Heizkörper eines Raums gibt es
  das neue Feld **Heizkörper ohne Thermostat** – Handventil (Öffnung in %)
  oder Thermostatkopf (Stufe * und 1–5, in halben Stufen). Für einen
  Thermostatkopf gibt es die Entität **Thermostatkopf (Stufe)**; ClimateMesh
  rechnet mit der üblichen Skala (* ≈ 7 °C, 1 ≈ 12, 2 ≈ 16, 3 ≈ 20, 4 ≈ 24,
  5 ≈ 28 °C) und einem Regelbereich von 2 K: 2 K unter der Stufentemperatur
  ist das Ventil ganz offen, bei ihr zu.
- **Empfehlung**: Handventil und Thermostatkopf bekommen eine Empfehlung mit
  Begründung (Attribute `recommended`, `recommendation`, `reason`; im
  Raumblatt mit „So eingestellt“):
  - Thermostatkopf: die Stufe für das Komfortziel des Raums. Heizt eine
    Klimaanlage (im Raum oder nebenan) günstiger, 1 K darunter, damit der
    Heizkörper nur Reserve ist.
  - Handventil: weiter öffnen oder schließen, je nachdem wie weit der Raum
    vom Ziel weg ist (20 % je Kelvin, in 10-%-Schritten).
- Das Raumblatt zeigt beim Thermostatkopf, welche Temperatur die Stufe hält.

## 0.5.0-beta.5

- Kein Fehler „climate-mesh-panel has already been used“ mehr im Log, wenn
  nach einem Update ein offener Browser-Tab die Oberfläche neu lädt.

## 0.5.0-beta.4

- **Handventile**: Räume mit Heizkörper-Nennleistung, aber ohne Ventilsensor
  (z. B. Bad EG, Klo OG, Keller Papa, Waschküche) bekommen die Entität
  **Heizkörperventil (von Hand)** (0–100 %). Im Raumblatt der Oberfläche gibt
  es dafür +/− in 10-%-Schritten samt geschätzter Leistung. Damit rechnet die
  Wärmeleistung des Heizkörpers mit der eingestellten Öffnung; bisher gab es
  für diese Räume keine Schätzung. Der Wert bleibt über Neustarts erhalten.
- Das Attribut `valve_set_by_hand` am Sensor „Wärmeleistung Heizkörper“
  zeigt, ob die Öffnung von Hand eingegeben ist.

## 0.5.0-beta.3

- **Ein Befehl nach dem anderen**: ClimateMesh schickt einem Klimagerät den
  nächsten Befehl erst, wenn das Gerät den vorigen zurückgemeldet hat – auch
  wenn sich nur Solltemperatur und Lüfter ändern. Ein ESP in der Klimaanlage
  baut jeden Befehl aus dem zuletzt gemeldeten Zustand; ein zweiter Befehl
  vor der Rückmeldung macht den ersten sonst wieder rückgängig.

## 0.5.0-beta.2

- **Split-Klimageräte schalten zuverlässig ein**: Betriebsart und
  Solltemperatur gehen jetzt in einem einzigen Befehl an das Gerät, Lüfter
  und weitere Einstellungen erst, wenn das Gerät den Betrieb übernommen hat.
  Manche Geräte (TCL über ESPHome) verwerfen das Einschalten, wenn mehrere
  Befehle direkt hintereinander kommen.
- Fällt ein Gerät nach dem Einschalten von selbst wieder auf „aus“ zurück,
  blockiert die Mindestlaufzeit nicht mehr: ClimateMesh versucht es nach rund
  zwei Minuten erneut, nach drei Fehlversuchen pausiert es 15 Minuten und
  meldet „device did not keep …“.
- Neues Feld **Ersatz-Feuchtesensoren** je Raum: hängt der Feuchtesensor
  oder ist er nicht erreichbar, wird der erste aktuelle Ersatzsensor
  verwendet (wie bei der Temperatur).

## 0.5.0-beta.1

Eigene Oberfläche: **ClimateMesh** in der Seitenleiste, für die HA-App am
iPhone gebaut und am Desktop genauso nutzbar.

- **Räume**: Kacheln je Stockwerk mit Temperatur, Ziel, Feuchte,
  Luftqualität, offenem Fenster, Durchzug, „versorgt durch“ und ob der Raum
  aktiv gesteuert wird; orange heizt, blau kühlt.
- **Raumblatt** (am Handy von unten, zum Schließen nach unten ziehen; am
  Desktop seitlich): Betrieb und Solltemperaturen mit +/−, Profile,
  Schatten/Aktiv, die Entscheidung mit Kosten je Quelle, die Geräte mit Plan,
  Grund und Status, alle Messwerte und die Verbindungen des Raums.
- **Netz**: das Raumnetz als Plan – Stockwerke von oben nach unten, je
  Stockwerk der Gang mit seinen Räumen, Treppen links; offene Verbindungen
  durchgezogen, geschlossene gestrichelt. Passt sich der Breite an.
- Eine Tür an einer Treppe (z. B. Keller- oder Dachbodentür) schließt jetzt
  auch die Treppe; vorher galt eine Treppe immer als offen.

## 0.4.0-beta.1

Phase 4: Raumnetz.

- Neuer Eintrag **Verbindung** (Tür mit/ohne Kontakt, offener Durchgang,
  Treppe) zwischen zwei Räumen oder nach draußen. Oben/unten kommt aus den
  Stockwerken der HA-Bereiche.
- **Reichweite der Splits** über offene Verbindungen (Tür 50 %, Durchgang
  70 %, Treppe beim Heizen aufwärts 60 %/abwärts 25 %, beim Kühlen umgekehrt).
  Neue Quelle **Klima im Nachbarraum**: ein Raum ohne eigene Klima kann von
  der Klima im Gang mitgeheizt/-gekühlt werden, wenn das günstiger ist; die
  Klima läuft dann 1 K über ihrem eigenen Sollwert (höchstens 2 K), der
  Heizkörper des Raums bleibt als Reserve 2 K tiefer. Tür zu → Fernwärme.
- Eine Klima stoppt, wenn ein Raum, den sie gut erreicht (≥ 40 %), ein
  offenes Fenster hat.
- **Durchzug** (Binärsensor je Raum), **Versorgt durch** (Sensor je Raum) und
  **Raumnetz** (Haus-Sensor mit Knoten und Kanten für eine spätere Karte).
- Das Master-Thermostat stellt im Heiz- oder Kühlmodus nach einem Neustart
  wieder den richtigen Sollwert her.

## 0.3.0-beta.3

- Luftreiniger schaltet bei PM2.5 wieder selbst ein, auch während der
  Befeuchter läuft – solange der Befeuchter läuft (und 15 min danach) aber
  immer höchstens mit der Nachtstufe. Luftqualität und
  Lüftungserinnerung ignorieren PM2.5 in dieser Zeit weiterhin.

## 0.3.0-beta.2

- Befeuchter: zuerst nur einschalten, Sollwert und Modus folgen, sobald er
  „an“ meldet (der Levoit lehnt Einstellungen direkt nach dem Einschalten ab).
- Gewartet wird nur, wenn genau dieselbe Änderung bereits gesendet wurde.

## 0.3.0-beta.1

Phase 3: Zeitpläne, PV-Bonus, Tarife, Lüftungserinnerung.

- **Zeitplan pro Raum** (Zeitplan-Helfer, `input_boolean` oder Binärsensor):
  an = Komfort, aus = wählbares Absenk-Preset (Eco, Schlafen, Abwesend).
  Zeitplan-Blöcke können Daten `preset` und `source` (`heat_pump` oder
  `radiator`) mitgeben – so wird zu bestimmten Zeiten eine Wärmequelle
  bevorzugt. Ein manuell gewähltes Preset gilt bis zum nächsten Wechsel.
- **PV-Bonus**: Bei Einspeisung (Schwelle einstellbar, Standard 500 W, mit
  Hysterese) heizt die Klima um den Bonus wärmer bzw. kühlt kälter
  (Standard 1 K). Die Fernwärme bekommt keinen Bonus.
- **Niedertarif**: Preis, Uhrzeit und Monate einstellbar; alternativ liefert
  eine Entität den aktuellen Strompreis.
- **Lüftungserinnerung**: bei schlechter bzw. kritischer Luft und
  geschlossenem Fenster (nach 5 min, nicht in den Ruhezeiten, höchstens
  einmal pro Intervall) über einen frei wählbaren Dienst, z. B.
  `script.benachrichtigung_senden`, mit zusätzlichen Daten. Immer zusätzlich
  das Event `climate_mesh_ventilation_reminder`.
- Thermostat-Attribute `pv_bonus_active`, `schedule`, `preferred_source`.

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
