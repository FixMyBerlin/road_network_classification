# Hinweise für Agents

Fork von [SurfaceAI/road_network_classification](https://github.com/SurfaceAI/road_network_classification) bei [FixMyBerlin](https://github.com/FixMyBerlin/road_network_classification). Die Pipeline klassifiziert Belag und Zustand von Straßen aus Mapillary-Fotos. FixMyBerlin hat sie 2026 für Berlin getestet.

## Stand

Im Dezember 2026 entschieden: **kein Berlin-Lauf mit Klassifikation.** Die Vorhersage ist nur auf Asphalt-Fahrbahnen verlässlich, und `smoothness` liegt zu oft eine Klasse daneben. Stattdessen bekommen Mapper eine gefilterte Oberfläche mit ausgewählten Fotos. Begründung in `AI-SurfaceAI-Berlin-Lauf.md`, Abschnitt „Entscheidung“.

## Was wo liegt

| Pfad | Inhalt |
| --- | --- |
| `AI-SurfaceAI-Optimierung.md` | Idee der dünnen Auswahl, was gebaut wurde, Testergebnisse, Befunde zu Position, Bildqualität, 360°-Fotos und Mapillary-API |
| `AI-SurfaceAI-Berlin-Lauf.md` | Aufwand eines Berlin-Laufs, Nutzen für OSM, Entscheidung |
| `modellaktualisierung.md` | Notiz zur Aktualisierung der Modelle |
| `results/2026-10-neukoelln/` | Endergebnisse des Vergleichs in Neukölln, mit eigenem README |
| `configs/nk_thin.json`, `configs/nk_full.json`, `configs/neukoelln_thin.json` | Configs der Testläufe; alle Optionen der dünnen Auswahl sind dort eingeschaltet |
| `scripts/export_tilda_scope.py` | TILDA-Radinfrastruktur einer Box als CSV |
| `scripts/compare_runs.sh` | Vergleicht die Bewertungen zweier Läufe in derselben Datenbank |
| `src/sql/thin_select_*.sql`, `src/modules/pano.py` | Dünne Auswahl und Zuschnitt der 360°-Fotos |

Alles liegt auf `main`. Die Arbeit von FixMyBerlin sind die Commits nach `0d26a31` (Merge des letzten Upstream-PRs). Upstream hat einen nicht gemergten Branch `pano_imgs` zu 360°-Fotos; er wurde hier nicht genutzt.

## Remotes

- `origin`: Fork bei FixMyBerlin. Hierhin pushen.
- `upstream`: SurfaceAI. Nur lesen.

## Lokal laufen lassen

- Python-Umgebung in `.venv` (Python 3.14, PyTorch mit Apple-GPU).
- Datenbank: `docker compose up -d`, PostGIS auf Port 5433. Läuft im Normalfall nicht und ist leer; der erste Lauf mit `osm_region: berlin` importiert OSM neu.
- Modelle: `models/` ist nicht eingecheckt. Fehlende Modelle lädt die Pipeline beim ersten Lauf von Hugging Face (`hf_model_repo` in der Config).
- Geheimnisse nur in `.env` und `configs/02_credentials.json`, beide nicht eingecheckt. Vorlage: `.env.example`. `TILDA_API_KEY` ist derselbe Wert wie `ATLAS_API_KEY` in `tilda-geo/.env` und gehört nur für einen Export kurz in `.env`.
- `data/` ist Arbeitsordner für Läufe und nicht eingecheckt.
