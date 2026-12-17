# Eastron SDM630 (Modbus) für Home Assistant

Custom-Integration für den Eastron SDM630 über **Modbus TCP** oder **Modbus RTU over TCP**
(RS485-Gateway). Alles wird in der UI eingerichtet: Verbindung, Messwerte, Abfrageintervall
und Gerätezuordnung. YAML ist nicht mehr nötig.

## Funktionen

- Config Flow: Host, Port, Protokoll, Slave-ID, Timeout, Wartezeit nach Verbindungsaufbau
  (entspricht `delay` der YAML-Konfiguration). Beim Einrichten wird einmal testweise gelesen.
- 53 Messwerte des SDM630 zur Auswahl (Spannungen, Ströme, Wirk-/Schein-/Blindleistung,
  Leistungsfaktor, Frequenz, THD, Energiezähler gesamt und je Phase).
- Gewählte Register werden zu möglichst wenigen Anfragen gebündelt (Standardauswahl: **eine**
  Anfrage pro Zyklus).
- **Gerätezuordnung**: Sensoren können einem vorhandenen Gerät zugeordnet werden, z. B. der
  Wärmepumpe aus der Luxtronik-Integration. Ohne Auswahl entsteht ein eigenes Gerät
  „Eastron SDM630“.
- **Übernahme alter YAML-Sensoren**: Die neue Entität bekommt exakt die Entity-ID des bisherigen
  YAML-Sensors, dadurch laufen Verlauf, Langzeitstatistik, Energie-Dashboard und InfluxDB ohne Bruch
  weiter.
- Optionen (Zahnrad an der Integration): Messwerte/Intervall, Gerätezuordnung, Verbindung,
  Übernahme alter Sensoren. Jede Änderung lädt die Integration neu.
- Plausibilitätsfilter: NaN/Inf werden verworfen, Zählerstände dürfen nicht sinken oder um mehr als
  1000 kWh springen (typische SDM-Lesefehler wie „0 kWh“ landen so nicht in der Statistik). Bleibt ein
  niedrigerer Wert 10 Abfragen lang stehen (Zählertausch), wird er übernommen.
- Kein pymodbus: eigener kleiner Modbus-Client, damit es keinen Versionskonflikt mit der
  eingebauten Modbus-Integration gibt.

## Installation

**Manuell:** Ordner `custom_components/eastron_sdm630` nach `/config/custom_components/` kopieren,
Home Assistant neu starten, dann *Einstellungen → Geräte & Dienste → Integration hinzufügen →
„Eastron SDM630 (Modbus)“*.

**HACS:** In HACS oben rechts *⋮ → Benutzerdefinierte Repositories* öffnen,
`https://github.com/Firetribe/ha_eastron_sdm630` mit Typ **Integration** hinzufügen, dann
„Eastron SDM630 (Modbus)“ herunterladen und HA neu starten.

## Umstieg von der YAML-Konfiguration (History erhalten)

Reihenfolge ist wichtig, sonst liefern YAML und Integration kurz parallel:

1. Notieren, welche Entity-IDs die YAML-Sensoren aktuell haben (Einstellungen → Entitäten, Filter
   „Modbus“). Zuordnung zur bisherigen `modbus_eastron.yaml`:

   | YAML `unique_id`        | Messwert in der Integration |
   |-------------------------|-----------------------------|
   | `sdm_p1_to_n` … `p3`    | L1/L2/L3 Spannung           |
   | `sdm_p1_current` … `p3` | L1/L2/L3 Strom              |
   | `sdm_p1_power` … `p3`   | L1/L2/L3 Leistung           |
   | `sdm_total_power`       | Leistung gesamt             |
   | `sdm_total_current`     | Strom Summe                 |
   | `sdm_total_consumption` | Bezug gesamt                |

2. `modbus_eastron.yaml` aus `integrations/` herausnehmen (umbenennen oder verschieben) und HA
   **neu starten**. Die alten Sensoren erscheinen danach als „nicht mehr bereitgestellt“; ihre
   Registry-Einträge und ihr Verlauf bleiben.
3. Integration hinzufügen. Im letzten Schritt **„Alte YAML-Sensoren übernehmen“** zu jedem Messwert
   den alten Sensor auswählen. Der Dialog lehnt ab, solange ein alter Sensor noch aktiv ist.
4. Fertig: Die alten Registry-Einträge werden gelöscht, die neuen Sensoren erhalten deren
   Entity-IDs. Recorder-Includes, InfluxDB, Energie-Dashboard, Automationen und Dashboards bleiben
   unverändert gültig.

Die Übernahme geht auch später über *Optionen → Alte YAML-Sensoren übernehmen*. Dann existieren
die neuen Entitäten schon unter eigener ID; ihr kurzer Verlauf unter dieser ID bleibt verwaist zurück
(wird nach `purge_keep_days` gelöscht). Deshalb besser gleich bei der Einrichtung übernehmen.

Was sich ändert: der **Anzeigename** (z. B. „Vorratsraum WP Stromzähler Bezug gesamt“ statt
„WP Total Consumption“). In InfluxDB ändert sich dadurch der Tag `friendly_name`, die Messung
(`entity_id`) bleibt dieselbe.

## Gerätezuordnung: wie und wo die Grenzen sind

Die Sensoren werden über das Feld `device_entry` an das gewählte Gerät gehängt. Das ist derselbe
Mechanismus, den die HA-eigenen Helfer (Ableitung, Integral, Template …) nutzen.

- Die Integration wird **nicht** Mitbesitzer des fremden Geräts (das Gerät bekommt keinen zweiten
  Config-Entry). Löscht man diese Integration, bleibt die Wärmepumpe unberührt; löscht man die
  Luxtronik-Integration, bleibt kein „Geister-Gerät“ übrig.
- Gerätename wird Teil neuer Entity-IDs: aus dem Gerät „Vorratsraum WP“ und dem Präfix
  „Stromzähler“ wird z. B. `sensor.vorratsraum_wp_stromzahler_l1_leistung`. Solche IDs fallen
  automatisch unter einen Recorder-Glob wie `*.vorratsraum_wp_*`. Übernommene IDs bleiben, wie sie
  waren.
- Wird das Zielgerät gelöscht oder neu angelegt (neue Geräte-ID, z. B. nach Neuinstallation der
  Luxtronik-Integration), fallen die Sensoren beim nächsten Start auf ein eigenes Gerät zurück
  (Warnung im Log). Dann in den Optionen neu zuordnen; Entity-IDs ändern sich dabei nicht.
- Auf der Geräteseite der Wärmepumpe erscheinen die Zählerwerte zusammen mit den
  Luxtronik-Sensoren. Hersteller/Modell des Geräts bleiben die der Wärmepumpe; dass die Werte vom
  SDM630 kommen, sieht man an der Integration der einzelnen Entität.
- Ein Abfrageintervall für alle Werte (die YAML hatte 5/10/60 s). Bei Standardauswahl ist es ohnehin
  nur eine Anfrage pro Zyklus.
- Direkter Anschluss per USB-RS485 (serielle Schnittstelle) wird nicht unterstützt, nur
  TCP-Gateways.

## Entwicklung

Tests laufen mit `pytest-homeassistant-custom-component` gegen einen simulierten SDM630
(Python 3.13):

```bash
python3.13 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
pytest
```

GitHub Actions prüft bei jedem Push mit *hassfest*, der HACS-Validierung und den Tests.
