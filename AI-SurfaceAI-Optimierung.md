# AI SurfaceAI Optimierung

Arbeitsnotiz aus der Überlegung, einen SurfaceAI-Datensatz für ganz Berlin zu erzeugen, ohne dafür alle Mapillary-Fotos herunterzuladen.

## Ziel

Für möglichst viele Straßenabschnitte eine Bewertung mit hoher Qualität aus möglichst aktuellen Fotos. Die teure Stufe ist der Download plus die CNN-Klassifikation. Metadaten (Id, Fotostrecke, Zeitpunkt, Koordinate) sind vergleichsweise billig und dürfen großzügiger geladen werden.

Ein Lauf über ganz Berlin ist das Ziel. Der erste Schritt beschränkt sich auf Strecken, auf denen TILDA Radinfrastruktur führt, inklusive der Gehwege entlang dieser Strecken. Neukölln ist der erste Prüfraum, sobald die Auswahl der Fotos im Code steht.

## Was die Pipeline heute tut

Der Ablauf in `src/main.py` ist ein einziger Durchgang über die Bounding Box der Area of Interest:

1. Mapillary-Kacheln (Zoom 14) liefern **alle** Bildmetadaten in der Box. Panoramen fallen weg (`use_pano` ist standardmäßig aus).
2. Optional, nur wenn die Config es setzt: `min_captured_at` löscht ältere Metadaten, `max_images` behält die N neuesten Fotos **der ganzen Box**. Beides steht nicht in `configs/00_global_config.json`. Die Smoke-Configs `gruener_weg` und `smoke_block` setzen ein Datum (ab 2025-03-23) und ein hartes Limit (1500 bzw. 2000). `configs/neukoelln.json` setzt keins von beidem.
3. Jedes verbleibende Foto wird der nächsten OSM-Linie zugeordnet, wenn sie höchstens `dist_from_road` (10 m) entfernt liegt. `sequence_id` (die Fotostrecke) liegt dabei schon in den Metadaten.
4. **Alle** so zugeordneten Fotos werden heruntergeladen und klassifiziert: Straßentyp, Belag, Qualität.
5. Die Aggregation schneidet die Linie in 20-m-Teilstücke (`segment_length`) und bildet daraus die Bewertung. Eine Bewertung bleibt nur stehen, wenn mindestens zwei Drittel der Teilstücke belegt sind, der häufigste Belag auf mindestens der Hälfte der belegten Teilstücke liegt und insgesamt mindestens drei Fotos eingehen (`src/sql/aggregation_alg3.sql`).

`segment_length` von 20 m ist die Aggregationslänge, keine Download-Abtastung. Eine vorbereitete Auswahl „neuestes Foto je Teilstück“ liegt in `src/sql/img_selection.sql`, ist im Ablauf aber nicht angeschlossen.

Die Zuordnung zur Infrastruktur passiert in zwei Stufen, und die GPS-Position entscheidet nur die erste:

- Die Koordinate hängt das Foto an die nächste Linie. Sie unterscheidet Fahrbahn, Radweg und Gehweg nicht zuverlässig.
- Erst die Modellvorhersage `road_type` (`road`, `footway`, `bike_lane`, `cycleway`, `path`) entscheidet, welche Partition das Foto bewerten darf. Liegt das Foto an mehreren Linien oder hat die Linie mehrere Partitionen, zählt es nur, wenn der vorhergesagte Straßentyp zur Partition passt.

Partitionen kommen heute ausschließlich aus OSM-Tags (`src/sql/separate_road_types.sql`, `src/sql/way_selection.sql`):

| part_id | Quelle | Ergebnis |
| --- | --- | --- |
| 1 | `highway` der Linie | Fahrbahn, bzw. die Linie selbst (footway, cycleway, path, …) |
| 2 / 3 | `sidewalk` rechts / links / both, oder `sidewalk:right` / `sidewalk:left` = yes | Gehweg, 5 m versetzt |
| 4 / 5 | `cycleway:*` = lane | Radfahrstreifen, 2 m versetzt |
| 6 / 7 | `cycleway:*` = track | Radweg, 3,5 m versetzt |

Ein fehlendes `sidewalk`-Tag erzeugt keinen Gehweg. `sidewalk=no` und `sidewalk=separate` ebenfalls nicht. TILDA wird nicht gelesen.

## Bewertung der Idee

Mehrere Durchgänge mit Abbruch bei schon guter Bewertung sind der richtige Hebel. Drei feste Durchläufe über die ganze Stadt sind es nicht: Die Schleife soll pro Straßenabschnitt und pro Infrastrukturart enden, sobald die Qualitätsgrenze erreicht ist oder keine weiteren Kandidaten mehr da sind.

`max_images` als globales Limit der neuesten Fotos ist dafür der falsche Schnitt. Die neuesten Strecken liegen oft gebündelt auf wenigen Straßen; der Rest der Box bleibt leer. Die Auswahl muss pro Linie und pro Teilstück passieren.

„Alle 20 m ein Foto“ trifft die bestehende Aggregationsregel ziemlich genau. Dünner (etwa alle 40 m) scheitert an der Zwei-Drittel-Belegung der 20-m-Teilstücke, und die Bewertung wird verworfen. Die erste Stichprobe sollte also etwa ein Foto pro 20-m-Teilstück sein, nicht drei Fotos irgendwo auf der ganzen Linie.

Die zwei aktuellsten Fotostrecken dürfen nicht stadtweit gewählt werden. Dieselbe Strecke bedeckt selten eine ganze Linie, und die zwei neuesten Strecken der Box können auf derselben Straße liegen. Pro Linie: die neueste Strecke, die sie berührt; Lücken auf den Teilstücken füllt die nächste Strecke, die genau dort liegt.

Ältere Fotos und weitere Strecken sind der Nachzug, und nur für das, was noch fehlt: unbelegte Teilstücke oder eine Infrastrukturart ohne brauchbare Bewertung. Liegt für eine Art schon eine gute, aktuelle Bewertung vor, endet die Suche für diese Art.

## Vorgeschlagener Ablauf

**Schritt 0, nur Metadaten.** Kacheln für die Box laden, Panoramen verwerfen, `sequence_id` und `captured_at` behalten. Noch nichts herunterladen und alte Metadaten noch nicht löschen. Die späteren Durchgänge brauchen sie als Vorrat.

**Schritt 1, dünne aktuelle Stichprobe.** Nur Linien, auf denen TILDA Radinfrastruktur führt. Punkte an die nächste dieser Linien schnappen (wie heute, 10 m). Pro Linie die neueste Fotostrecke nehmen und daraus höchstens ein Foto pro 20-m-Teilstück wählen, das der Linie am nächsten liegt. Teilstücke ohne Foto aus dieser Strecke aus der zweitneuesten Strecke auffüllen, die dieses Teilstück trifft. Diese Menge herunterladen und klassifizieren.

**Schritt 2, Qualität je Infrastrukturart lesen.** Die Klassifikation verteilt die Fotos auf die erwarteten Arten (siehe unten). Eine Art gilt als erledigt, wenn zugleich gilt:

- mindestens drei Fotos dieser Art auf der Linie,
- mindestens zwei Drittel der Teilstücke dieser Art belegt,
- der häufigste Belag auf mindestens der Hälfte der belegten Teilstücke,
- das neueste verwendete Foto liegt in einem noch festzulegenden Aktualitätsfenster, oder es gibt auf dieser Linie keine neuere Strecke mehr.

Der bestehende `conf_score` (Anteil stimmiger Teilstücke mal Anteil stimmiger Fotos) kann als zusätzliche Schwelle dienen. Ein Zahlenwert dafür ist noch offen.

**Schritt 3, nur Lücken nachziehen.** Für jede Art, die Schritt 2 nicht erfüllt:

- unbelegte Teilstücke aus der nächsten älteren oder räumlich anderen Fotostrecke,
- fehlt die Art ganz, obwohl sie erwartet wird: weitere Fotos an derselben Station, auch solche, die die GPS-Lage einer Nachbarlinie zugeordnet hat. Die Modellvorhersage, nicht die Koordinate, entscheidet die Art.

Danach neu aggregieren und wieder bei Schritt 2 prüfen. Ende pro Linie, wenn jede erwartete Art erledigt ist oder die Kandidaten aufgebraucht sind.

Klassifikationen gehören in einen gemeinsamen Cache. Ein Foto, das in Neukölln schon klassifiziert wurde, wird bei einem späteren Berlin-Lauf nicht erneut geladen.

## Infrastruktur

Die erwarteten Arten stehen vor dem Download fest. Ob ein Foto sie wirklich zeigt, steht erst danach.

**Raum des ersten Schritts.** Nur dort, wo TILDA Radinfrastruktur führt. Straßen ohne TILDA-Radinfrastruktur bleiben draußen, auch wenn OSM dort einen Radweg oder einen Gehweg taggt. TILDA ist damit die führende Quelle für die Radinfrastruktur (Schutzstreifen, Radfahrstreifen, baulicher Radweg, Seitenlage), auch wo sie von den OSM-Tags abweicht. Das Repo liest TILDA heute nicht; der Anschluss ist Teil dieses ersten Schritts.

**Gehwege entlang dieser Strecken.** Auf genau diesen Linien gilt: Gehweg ist erwartet, solange OSM kein explizites Nein sagt. Die Fotomenge bleibt an das TILDA-Netz gebunden.

- `sidewalk=no` oder `foot=no`: kein Gehweg.
- `sidewalk=separate`: der Gehweg ist eine eigene OSM-Linie (`highway=footway`). Keine zweite, versetzte Geometrie auf der Fahrbahn.
- Tag fehlt, oder `sidewalk=yes|left|right|both`, oder `sidewalk:left|right=yes`: Gehweg ist erwartet.

**Fahrbahn.** Die Fahrbahn derselben Linie bleibt mit im Ziel, weil die Fotos sie oft mitzeigen und die Klassifikation sie von Radweg und Gehweg trennt. `highway=service` und Baustellen bleiben ausgeschlossen, wie in `way_selection.sql`.

Die Schleife sucht pro erwarteter Art eine Bewertung. Arten außerhalb dieses TILDA-Raums erzeugen kein Nachladen.

## Neukölln als Test

`configs/neukoelln.json` beschreibt den Bezirk (etwa 13.406–13.479 E, 52.459–52.496 N), ohne Datumsfilter und ohne Fotolimit, und ohne `osm_region: berlin`. Ein Lauf der heutigen Pipeline darüber lädt alle Nicht-Panorama-Fotos in der Box. Das ist der Zustand, den diese Notiz vermeiden will, und deshalb hier nicht gestartet.

Der Test wird sinnvoll, sobald Schritt 0 bis 2 als Auswahl vor dem Download existieren. Raum ist die TILDA-Radinfrastruktur im bestehenden Neukölln-Ausschnitt, mit `osm_region: berlin`:

1. Nur Metadaten entlang dieser Linien: Anzahl Fotos, Anzahl Fotostrecken, Altersverteilung.
2. Dieselben Linien mit der 20-m-Stichprobe aus den zwei aktuellsten Strecken je Linie: wie viele Fotos würden wirklich heruntergeladen, welcher Anteil der Linien erreicht die Aggregationsgrenze, welche erwarteten Infrastrukturarten (Radinfrastruktur, Gehweg, Fahrbahn) bleiben leer.
3. Erst danach einen kleinen Klassifikationslauf auf dieser reduzierten Menge, um zu sehen, ob die Qualitätsgrenze in der Praxis greift.

Die bestehende Smoke-Box (`configs/smoke_block.json`, `configs/gruener_weg.json`) bleibt der Ort für einen kurzen technischen Lauf. Neukölln ist der Ort für die Mengenfrage.

## Offene Entscheidungen

- Aktualitätsfenster: ab wann ist eine Bewertung „alt genug“, um eine neuere Strecke trotzdem zu laden (Vorschlag zum Diskutieren: 24 Monate).
- Schwelle auf `conf_score`, zusätzlich zu den drei harten Aggregationsregeln.
- Ob links und rechts dieselbe Art sind oder getrennte Ziele bleiben. Heute sind sie getrennte Partitionen. Für „eine hochwertige Bewertung pro Art“ reicht oft eine Seite; für einen vollständigen Datensatz sind es zwei Ziele.
- Straßen ohne TILDA-Radinfrastruktur bleiben für einen späteren Schritt. Dort gilt die Gehweg-Annahme dieses ersten Schritts nicht.

## Stand der Umsetzung und erster Test (2026-10-02)

Umgesetzt sind Schritt 0 bis 3 als Config-Schalter. `tilda_scope_path` beschränkt den Lauf auf TILDA-Linien und setzt die erwarteten Arten (CSV aus `scripts/export_tilda_scope.py`, braucht `TILDA_API_KEY` in `.env`). `selection: "thin"` wählt die Fotos in Durchgängen (`src/sql/thin_select_initial.sql`, `src/sql/thin_select_gaps.sql`). `classification_cache` teilt Klassifikationen zwischen Läufen in derselben Datenbank. `--dry_run` zählt nur, was der erste Durchgang laden würde. Jeder Lauf schreibt `data/output/<name>_<run>_run_stats.json`; `scripts/compare_runs.sh` vergleicht zwei Läufe.

Regeln, die beim Bauen dazukamen:

- Linien, die laut Metadaten nie bewertbar sind (weniger als drei Fotos oder weniger als zwei Drittel der Teilstücke mit Foto), werden gar nicht geladen.
- Eine Fotostrecke, die auf einer Linie nach drei klassifizierten Fotos die gesuchte Art nie gezeigt hat, liefert für diese Art keine weiteren Kandidaten.
- Eine Art gilt erst als erledigt, wenn die Bewertung auf mindestens sechs Fotos beruht und `conf_score` mindestens 0,6 ist (`thin_min_imgs`, `thin_min_conf`). Darunter wird weiter nachgezogen, solange Kandidaten da sind.
- Der Nachzug endet für eine Art, sobald zwei Drittel der Teilstücke nicht mehr erreichbar sind. Spätere Durchgänge nehmen mehr Fotos pro Teilstück (1, 1, 2, 4), damit das Ende weniger Durchgänge braucht. Standard sind höchstens zehn Durchgänge.
- `min_quality_score` verwirft Fotos mit niedrigem Mapillary-`quality_score`, bevor das Bild geladen wird (Standard: aus).

TILDA-Kategorien: `cyclewayOnHighway_*` wird als `bike_lane` erwartet. `sharedBusLane*` und `cyclewayOnHighwayBetweenLanes` halten die Linie im Raum, erzeugen aber keine eigene Art, weil sie wie Fahrbahn aussehen. `crossing` und `cyclewayLink` fallen weg, `needsClarification` bleibt.

**Neukölln, nur Metadaten** (`configs/neukoelln_thin.json`, `--dry_run`): 509.464 Nicht-Panorama-Fotos in der Box, 239.208 davon an 1.505 TILDA-Linien. Der erste Durchgang wählt 5.169 Fotos (2,2 %).

**Testausschnitt** (`configs/nk_thin.json` gegen `configs/nk_full.json`, 13.424–13.434 E, 52.475–52.482 N, 89 Linien, 113 erwartete Bewertungen, 5.350 zugeordnete Fotos):

| | alle Fotos | dünn, 10 Durchgänge |
| --- | --- | --- |
| Fotos geladen | 5.350 | 1.867 (35 %) |
| Bewertungen | 83 | 83 |
| gleicher Belag wie „alle Fotos“ | – | 82 von 83 |
| mittlere Abweichung Qualität | – | 0,07 |
| Fotos je Bewertung | 39 | 14 |

Ohne die Mindestzahl Fotos waren es 1.201 Fotos (22 %) für 81 Bewertungen. Die eine Abweichung im Belag ist eine 39 m lange Fahrbahn, deren Fotos zwischen Asphalt und Beton schwanken; sie steht mit `conf_score` 0,33 im Ergebnis.

## Weitere Befunde

**Position.** Die Kacheln liefern die Original-GPS-Position, dieselbe Quelle wie iD. Die berechnete Position (`computed_geometry`) gibt es nur über die Graph-API. In 60 Stichproben lag sie im Median 3,7 m daneben, bei 38 % mehr als 5 m, bei 17 % mehr als 10 m. Bei 10 m Fangradius und 2 bis 5 m Abstand zwischen den Arten ist das relevant. Noch nicht umgestellt.

**Bildqualität.** `quality_score` (0 bis 1) kommt aus der Graph-API, auch gebündelt für 50 Ids pro Anfrage. In 400 Stichproben lagen 5 % unter 0,5; die niedrigsten waren unterbelichtet, verwackelt, Regen auf der Scheibe oder verdeckt.

**360°-Fotos.** Die Pipeline verwirft sie. In Neukölln sind es 124.148 Fotos, 56.349 davon an TILDA-Linien (zum Vergleich: 239.208 normale Fotos), überwiegend aus 2023 bis 2026. `src/modules/pano.py` schneidet normale Ansichten heraus; noch nicht im Ablauf angeschlossen. Getestet an 70 Fotos:

- Blick entlang der Linie, vorwärts und rückwärts: funktioniert. An Linien mit Radfahrstreifen sagt das Modell in 11 bzw. 13 von 16 Fällen `bike_lane`. Das rohe 360°-Foto wird meist als „keine Straße“ erkannt.
- Die Bildmitte ist nicht die Fahrtrichtung: nur bei 43 von 70 Fotos liegt sie innerhalb von 20° zur Linie. Der Kachel-Kompass ist bei 360°-Fotos oft 0. Die Blickrichtung kommt deshalb aus `computed_compass_angle` (Graph-API) und der Richtung der Linie.
- Blick zur Seite (45° und 90°, nach unten geneigt): Das Straßentyp-Modell erkennt diese Ansichten nicht, an Linien mit Hochbordradweg rechts 40 von 52 mal `other`.
- Blick gezielt auf die Fläche, die Mapillary als Gehweg oder Radweg erkannt hat: Der Ausschnitt zeigt den Belag gut, das Straßentyp-Modell sagt trotzdem 25 von 36 mal `other`. Das Belag-Modell liefert auf diesen Ausschnitten plausible Werte, das ist aber nicht gemessen.

**Mapillary-Erkennungen.** `/{image_id}/detections` liefert pro Foto Flächen mit Klasse, darunter `construction--flat--sidewalk`, `construction--flat--bike-lane`, `construction--barrier--curb`, `construction--flat--road` und Verkehrszeichen. 38 von 40 getesteten 360°-Fotos hatten diese Flächen, im Median 78 KB pro Foto. Hochbordradwege laufen dort fast immer unter `sidewalk` (nur 2 von 36 als `bike-lane`). Der Bordstein trennt also Fahrbahn und Seitenraum, aber nicht Radweg und Gehweg.

**Kacheln oder API für die Fotosuche.** Die Bildsuche der API nach Bounding Box hat keine Seiten und liefert unvollständige Antworten, auch unter dem Limit von 2.000: für eine 500-m-Box ab 2024 kamen 1.551 von 2.165 Fotos, ab 2026 590 von 623. „Box vierteln, bis weniger als 2.000 kommen“ hört deshalb zu früh auf; im Testausschnitt ab 2024 fehlten danach 477 von 5.177 Fotos. Die Kacheln bleiben die Quelle für die Suche. Das Alter steht in den Kacheln und lässt sich lokal filtern. Die API ergänzt per Id (50 pro Anfrage) `quality_score`, berechnete Position und Kompass.

**Fotos der Nachbarlinie.** Nicht umgesetzt, siehe oben. Mit der berechneten Position dürfte ein Teil dieses Problems verschwinden.

## 360°-Fotos, berechnete Position und Bildqualität im Ablauf (2026-10-02)

Drei Config-Schalter, in `nk_thin`, `nk_full` und `neukoelln_thin` eingeschaltet:

- `use_pano`: 360°-Fotos bleiben drin. Beim Laden entstehen zwei Ansichten entlang der Linie (vorwärts, rückwärts); klassifiziert werden beide, gespeichert wird die, in der das Modell eine Straße oder einen Weg sieht, sonst die sicherere.
- `use_computed_position`: Fotos werden mit der berechneten Position an die Linien gehängt. Dafür holt der Lauf nach einer ersten, 15 m weiteren Zuordnung die Details per Id von der API (`img_details_cache`, über Läufe geteilt).
- `min_quality_score` (hier 0,4): Fotos darunter fallen vor der Auswahl weg.

Kachel- und API-Anfragen werden bei Serverfehlern bis zu dreimal wiederholt.

Testausschnitt, jeweils alle Fotos klassifiziert:

| | vorher | mit 360°, berechneter Position, Qualitätsfilter |
| --- | --- | --- |
| Fotos an den Linien | 5.350 | 7.619, davon 2.375 360°-Fotos |
| wegen Qualität entfernt | – | 204 |
| Bewertungen (von 113 erwartet) | 83 | 95 |
| neuestes Foto der Bewertung aus 2026 | 12 | 71 |

15 Bewertungen kamen dazu, 3 fielen weg; von 80 gemeinsamen haben 78 denselben Belag. Die Details für 9.282 Fotos kamen in etwa einer Minute.

Dünne Auswahl mit denselben Schaltern: 2.006 Fotos (26 %) für 92 Bewertungen, 90 davon mit demselben Belag wie „alle Fotos“. Die zwei Abweichungen sind eigenständige Radwege, die dünn aus 6 und 8 Fotos als Pflaster bewertet werden, mit allen 263 und 309 Fotos als Asphalt. Sechs Fotos als Mindestzahl reichen dort nicht.
