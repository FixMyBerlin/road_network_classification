# Ergebnisse Neukölln, Oktober 2026

Endstand des Vergleichs aus `AI-SurfaceAI-Optimierung.md`: Testausschnitt 13,424–13,434 E, 52,475–52,482 N, 89 TILDA-Linien, 113 erwartete Bewertungen. Beide Läufe mit 360°-Fotos, berechneter Position und Qualitätsfilter 0,4 (`configs/nk_full.json`, `configs/nk_thin.json`).

| Datei | Inhalt |
| --- | --- |
| `alle_fotos_lines.geojson` | 95 bewertete Linien aus allen 7.619 Fotos an den Linien |
| `duenn_lines.geojson` | 92 bewertete Linien aus der dünnen Auswahl (2.006 Fotos) |
| `alle_fotos_run_stats.json`, `duenn_run_stats.json` | Zählungen und Zeiten der beiden Läufe |
| `neukoelln_dryrun_run_stats.json` | Nur Metadaten über ganz Neukölln: Fotos in der Box, an TILDA-Linien, erster Durchgang |
| `tilda_scope_neukoelln.csv` | TILDA-Radinfrastruktur der Neukölln-Box aus `scripts/export_tilda_scope.py` |

Die GeoJSON-Dateien sind für Placemark gebaut: je Linie die Vorhersage für Belag und Zustand, die OSM-Tags daneben und einige Mapillary-Fotos entlang der Linie als Links. Die Zeiten in den Stats sind durch den Klassifikations-Cache verzerrt; die Zeiten pro Foto stehen in `AI-SurfaceAI-Berlin-Lauf.md`.

Die Datenbank der Läufe gibt es nicht mehr. Wer die Zahlen neu braucht, startet die Datenbank aus `docker-compose.yml` und lässt die beiden Configs erneut laufen.

Lizenz: Die Linien und Tags stammen aus OpenStreetMap (© OpenStreetMap-Mitwirkende, ODbL), die Foto-Ids und Links aus Mapillary (CC BY-SA 4.0), die TILDA-Kategorien aus OSM-Daten über tilda-geo.de.
