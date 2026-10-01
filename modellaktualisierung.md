# Modellaktualisierung SurfaceAI

Plan, Stand Oktober 2026. Lesbar ohne Vorkenntnisse im Training. Gleichzeitig die Arbeitsanweisung, falls das Paket abgearbeitet wird.

## Kurzantwort

Eine Aktualisierung ist auf einem privaten Laptop in ein paar Tagen realistisch, aber nur in einer engen Form.

Die Gewichte von 2024 sind bereits ein Fine-Tuning eines offenen Bildmodells (EfficientNetV2-S, vortrainiert auf ImageNet) auf dem offenen Datensatz StreetSurfaceVis. Neuere offene Modelle kennen Oberflächentyp und Belagqualität nicht von selbst. Sie sind bessere Startpunkte. Ob sie hier besser sind, zeigt nur ein Vergleich auf denselben Testdildern, die 2024 schon verwendet wurden.

Der passende Teil der Software-Metapher: einzelne Gewichtsdateien austauschen, den Rest der Pipeline stehen lassen, und die neue Datei nur behalten, wenn sie die alte auf einem festgelegten Test schlägt. Ein Versionsbump „das KI-Modell von v1 auf v2“ ohne diesen Test gibt es nicht.

Der größte messbare Verlust sitzt heute nicht im Bildmodell. Auf Einzelbildern liegt die Typ-Genauigkeit bei 91 Prozent, nach der Zusammenfassung auf Straßenabschnitte in Berlin bleibt die Qualität deutlich dahinter (Spearman 0,53 statt 0,72). Ein besseres Netz hebt diese Lücke nicht automatisch. Deshalb hat das Paket zwei getrennte Versuche: zuerst die Gewichte, und nur wenn die sich nicht lohnen, die Zusammenfassung der Bilder auf die Straße.

## Was heute im Projekt steckt

Dieses Repository klassifiziert. Es trainiert nicht. Der Ablauf steht in `src/main.py`:

1. Mapillary-Bilder im Ausschnitt holen.
2. OSM-Straßen (oder ein eigenes Netz) in 20-Meter-Stücke schneiden.
3. Bilder der nächsten Straße zuordnen, höchstens 10 Meter daneben.
4. Jedes Bild durch mehrere Netze schicken.
5. Die Einzelurteile per Mehrheitsvotum und Mittelwert auf die Straße legen (`src/sql/aggregation_alg*.sql`).
6. Ein Shapefile schreiben.

Die Modelle laden `src/modules/Models.py`. Es gibt sieben Gewichtsdateien, alle Architektur `efficientNetV2SLinear`, abgelegt als `.pt` und bezogen von Hugging Face (`SurfaceAI/models`, in der Config `hf_model_repo`):

| Datei | Aufgabe | Ausgabe |
| --- | --- | --- |
| `v1/surface_type_v1.pt` | Oberflächentyp | asphalt, concrete, paving_stones, sett, unpaved |
| `v1/surface_quality_*_v1.pt` (fünf Dateien) | Qualität, je ein Netz pro Typ | Zahl, 1 = excellent … 5 = very bad |
| `v1/road_type_v1.pt` | Was ist im Bild zu sehen | Fahrbahn, Radweg, Gehweg, Pfad, kein klarer Fokus; danach vereinfacht |

Bildausschnitt vor dem Netz: für Oberfläche die untere mittlere Hälfte, für den Straßentyp die untere Hälfte, dann auf 384×384 Pixel. Die Farbnormierung ist die des Trainingsdatensatzes (`NORM_MEAN` / `NORM_SD` in `src/constants.py`), nicht die von ImageNet.

Trainiert wurde das 2024 mit Code außerhalb dieses Repos: [SurfaceAI/classification_models](https://github.com/SurfaceAI/classification_models). Daten: [StreetSurfaceVis](https://zenodo.org/records/11449977), 9.122 Mapillary-Bilder aus Deutschland, davon 8.346 zum Trainieren und 776 aus fünf Städten, die im Training nicht vorkommen. Der Straßentyp kommt aus einem anderen Satz (`road_scenery` in den Modellmetadaten), nicht aus derselben CSV.

Veröffentlichte Zahlen, die jede Aktualisierung schlagen muss:

- Typ, Einzelbild, fünf fremde Städte: Genauigkeit 0,91. F1 je Klasse mindestens 0,9, außer concrete. Gewichtetes F1 0,84.
- Qualität, Einzelbild: Spearman 0,72, exakte Klasse 0,63, Nachbarklasse fast immer richtig.
- Straßentyp, nur Validierung: Genauigkeit 0,88. Gehweg-F1 0,59, der schwache Punkt bei der Zuordnung Bild → OSM-Weg.
- Berlin, Radverkehrsnetz, nach Zusammenfassung: Typ 0,91, Qualität Spearman 0,53 und Genauigkeit 0,62.
- Ländliche Kommune, 214 Abschnitte: Typ 0,76, Pflaster F1 0,58. Asphalt und unbefestigt gingen gut.

Quelle: [SurfaceAI-Paper](https://arxiv.org/html/2409.18922), [StreetSurfaceVis](https://arxiv.org/html/2407.21454).

EfficientNetV2-S hat rund 20 Millionen Parameter. Eine Gewichtsdatei ist einige zehn Megabyte. Inferenz läuft in diesem Code bereits auf Apple Silicon (MPS), NVIDIA oder CPU.

## Die Metapher: Paket von Version 1 auf 2

Bei Software ersetzt ein Update Programmtext. Ein trainiertes Modell ist eine Datei voller Zahlen, die an eine feste Aufgabe angepasst sind: dieselben Klassen, derselbe Bildausschnitt, dieselbe Normierung, dieselbe Bedeutung von „1“ bis „5“.

Was sich einzeln austauschen lässt:

| Bestandteil | Entspricht bei Software | Was ein Tausch erfordert |
| --- | --- | --- |
| Letzte Schicht (der Kopf) | Eigene Anwendungslogik auf einer Bibliothek | Neu anlernen auf StreetSurfaceVis, Stunden auf einem Laptop. Der Rest des Netzes bleibt. |
| Vortrainierter Rumpf (Backbone) | Bibliothek, z. B. ein neueres ImageNet- oder DINOv2-Modell | Der Kopf muss neu angepasst werden. Die interne Darstellung ist eine andere. |
| Ganze Gewichtsdatei bei gleicher Architektur | Dieselbe Bibliothek, neu gebaut | Ein neues `.pt` im Format, das `load_model` schon liest: `model_name`, `is_regression`, `class_to_idx`, `model_state_dict`. Config-Pfad umstellen, v1-Datei behalten. |
| Zuschnitt, Normierung, Klassen, SQL-Aggregation | Konfiguration und Anwendungscode | Kein Training. Lässt sich getrennt messen. |
| Ein großes Chat- oder Vision-Language-Modell | Anderes Produkt | Liefert keine der sieben Ausgaben. Für jedes Bild in einer Stadt zu langsam für den Laptop. |

Ein offenes Modell vom Markt ist die Bibliothek, nicht das fertige Oberflächenpaket. Open Weight heißt: die Zahlen darf man laden und anpassen. Es heißt nicht: das Modell kennt `paving_stones` und OSM-`smoothness`.

## Was neuere offene Modelle bringen

Seit dem Training (Gewichte datiert 2024-09-17 und 2024-09-23) gibt es stärkere allgemeine Bildmodelle: neuere ConvNeXt- und EfficientNet-Gewichte, DINOv2, SigLIP, dazu offene Vision-Language-Modelle. Für diese Aufgabe gilt:

- Der Typ ist auf Einzelbildern schon bei 91 Prozent. Der Spielraum nach oben ist klein. Concrete und ländliches Pflaster sind die bekannten Löcher, und die entstehen aus zu wenig passenden Beispielen, nicht aus einem zu alten Netz.
- Qualität ist die weichere Aufgabe. Menschen sind sich dort selbst nicht immer einig. Ein neues Netz ändert die Skala 1–5 nicht.
- Ein Modell „befestigt / unbefestigt“ auf globalen Mapillary-Bildern (2024, ResNet / Swin / ConvNeXt) löst eine gröbere Frage und ersetzt die fünf Typen plus Qualität nicht.
- Datensätze mit feineren OSM-Oberflächen (etwa Deep Pavements, zehn Klassen) haben keine Smoothness-Skala, die zu den fünf Qualitätsnetzen passt. Sie als zusätzliches Training zu mischen, ohne die Klassen vorher zu übersetzen, verschiebt die Bedeutung der Ausgabe.
- Segmentierung (Straße im Bild freistellen, dann klassifizieren) ist ein eigener Versuch am Zuschnitt, nicht ein Gewichtetausch. Das Paper hat 2024 festgehalten, dass damalige Straßenszenen-Segmentierung auf den eigenen Bildern nicht robust war.

Der Versuch, der zur Metapher passt und auf dem Laptop endet: denselben EfficientNetV2-S-Rumpf behalten oder einen ähnlich kleinen offenen Rumpf nehmen, den Kopf auf dem bestehenden Trainings-Split neu lernen, und nur die Testdaten von 2024 zum Entscheiden benutzen.

## Was auf einem Laptop in ein paar Tagen geht

Rechnen ist hier der kleine Teil. Ein Kopf-Training auf 8.000 Bildern à 384 Pixel ist auf Apple Silicon mit 16 GB Speicher eine Sache von Stunden, auf reiner CPU eher ein Tag pro Netz. Die paar Tage gehen drauf für Daten holen, den Test der alten Gewichte, ein oder zwei Kandidaten, und den Bericht.

Sinnvolle Reihenfolge, jeweils mit Stop:

1. **Typ-Netz.** Eine Datei, klares Maß, größter Nutzen wenn es überhaupt einen gibt.
2. **Qualitätsnetze nur für die Typen, bei denen der Typ-Test hält.** Fünf kleine Regressionen, jede nur auf den Bildern ihres Typs. Concrete hat wenig Bilder; ein „Update“ kann dort leicht instabil werden.
3. **Straßentyp nicht in diesem Paket.** Anderer Datensatz, andere Klassen. StreetSurfaceVis enthält die Labels dafür nicht. Ein Update ohne diese Bilder wäre geraten.

Nicht Teil dieses Pakets:

- Neue Bilder von Hand labeln.
- Ein Netz ab 1 Milliarde Parametern als Produktionsklassifikator.
- Mapillary oder OSM austauschen.
- Die Klassennamen ändern.
- Gewichte auf Hugging Face laden. Das ist eine Veröffentlichung und braucht eine eigene Freigabe.

## Andere Teile, die sich eher lohnen als ein neues Netz

Diese Punkte stehen so ähnlich schon in Abschnitt 4 des Papers. Sie brauchen kein Training und lassen sich auf einem festen Ausschnitt vergleichen.

- **Zusammenfassung der Qualität.** Heute Mittelwert über 20-Meter-Stücke, dann über die Straße. Ein kurzes schlechtes Stück verschwindet im Schnitt. Auf dem Berliner Radnetz fällt Spearman von 0,72 (Bild) auf 0,53 (Straße). Kandidat, falls die Gewichte sich nicht verbessern: schlechtestes Stück stärker gewichten, oder ein Stück erst werten, wenn Typ und Qualität zusammenpassen. Änderung in `src/sql/aggregation_alg*.sql`, Modelle bleiben v1.
- **Zuordnung Bild → Weg.** Gehweg wird schlecht erkannt (F1 0,59). Falsch zugeordneter Straßentyp legt das Bild auf den falschen OSM-Teil (Fahrbahn, Radweg, Gehweg). Das ist ein Fehler vor der Oberfläche.
- **Fehlende Bilder.** In Berlin blieb rund ein Fünftel des Radnetzes ohne Wert, weil keine Mapillary-Bilder da waren. Daran ändert kein Modell etwas.
- **Alte oder verdeckte Aufnahmen.** Nacht, Regen, Auto im Vordergrund, Aufnahme von vor dem letzten Umbau. Ein Filter vor der Klassifikation ist eine Pipeline-Stufe, kein Gewichtsupdate.
- **Ländliches Pflaster.** Der Typ-F1 0,58 dort kommt von anderem Aussehen als in den überwiegend städtischen Trainingsbildern. Das behebt man mit mehr solchen Beispielen, nicht mit einem neueren allgemeinen Rumpf allein.

## Wie man prüft, ob es besser wurde

Zwei Ebenen, die man nicht vermischen darf.

**Ebene A, Einzelbild.** Das ist die Entscheidung über Gewichte. Dieselben 776 Testbilder, dieselben fünf Städte, dieselben Metriken wie 2024: Genauigkeit und F1 je Typ, für Qualität Spearman, exakte Trefferquote und Trefferquote der Nachbarklasse. Die Teststädte dürfen in keiner Trainings-, Validierungs- oder Abbruchentscheidung vorkommen. Wer den Test zum Steuern benutzt, misst nicht mehr, ob das Netz auf neue Orte überträgt.

**Ebene B, Straße.** Erst wenn Ebene A einen Gewinner hat. Ein fester kleiner Ausschnitt und ein fester größerer (eine der vorhandenen Configs, z. B. `gruener_weg` und eine Stadt). Vergleich mit OSM-`surface` und OSM-`smoothness` nur als Übereinstimmung, nicht als Wahrheit: OSM ist lückenhaft und an denselben Stellen falsch, an denen das Projekt überhaupt angetreten ist. Zusätzlich die Pipeline-Zahlen, die schon exportiert werden: `CONF_SCORE`, `N_IMGS`, Anteil leerer Abschnitte.

Ein Kandidat ersetzt v1 nur, wenn auf Ebene A gilt:

- Typ-Genauigkeit mindestens +2 Prozentpunkte, oder Qualität-Spearman mindestens +0,05, und
- kein Klassen-F1 fällt um mehr als 0,05, insbesondere nicht asphalt.

Sonst bleiben die Dateien unter `v1/`. Ein knappes „gefühlt besser“ auf ein paar Fotos zählt nicht.

## Arbeitsplan für den Agenten

Ziel des Pakets: ein Bericht `experiments/ergebnis.md` mit den Zahlen von v1 und höchstens zwei Kandidaten, plus entweder neue `.pt`-Dateien unter `models/v2/` oder der Satz, dass v1 bleibt. v1-Dateien nicht überschreiben.

### Voraussetzungen

- Python-Umgebung dieses Repos (`pyproject.toml`, Torch 2.14, MPS oder CPU).
- StreetSurfaceVis von Zenodo: https://zenodo.org/records/11449977 — CSV `streetSurfaceVis_v1_0.csv` und die Bilder in 1024 px Breite. Spalten, die der Lauf braucht: `mapillary_image_id`, `train` (true/false), `surface_type`, `surface_quality`.
- Die sieben v1-Gewichte über den bestehenden Hugging-Face-Download in `ModelInterface.load_model`, Repo aus `configs/00_global_config.json`.
- Kein Mapillary-Token und keine Datenbank für Ebene A. Ebene B braucht beides, wie ein normaler Pipeline-Lauf.

### Phase 0 — Auswertung bauen, bevor irgendetwas trainiert

Neues Skript, Vorschlag `experiments/eval_surface.py`. Es muss:

- Bilder so zuschneiden und normieren wie `ModelInterface` (`lower_middle_half`, Resize 384, `NORM_MEAN` / `NORM_SD`).
- `surface_type_v1.pt` und die fünf Qualitätsnetze laden, nicht neu definieren.
- Nur Zeilen mit `train == false` auswerten.
- Typ: Accuracy, F1 je Klasse, gewichtetes F1. Qualität: Spearman, Accuracy nach Runden auf 1–5, 1-off-Accuracy. Getrennt je Oberflächentyp.
- Ergebnis nach `experiments/results/v1_test.json` schreiben.

Stop, wenn die Typ-Genauigkeit nicht bei etwa 0,91 liegt (Toleranz 0,03 wegen Bildgröße 1024 statt Original und möglicher Augmentierung im Originaltraining). Dann ist der Test falsch aufgebaut. Nicht trainieren, bis die Abweichung erklärt ist.

### Phase 1 — Kopf neu lernen, gleiche Architektur

Das ist der eigentliche Paket-Tausch. Gleicher `CustomEfficientNetV2SLinear`. Rumpf einfroren, nur `classifier` trainieren (die Methode `get_optimizer_layers` markiert genau diese Schicht).

- Daten: nur `train == true`. Davon 80/20 in Train und Validierung, aufgeteilt nach Bild, nicht nach Teststadt. Seed fest ins Ergebnis schreiben.
- Typ: Cross-Entropy. Qualität: MSE, ein Lauf pro Typ, Zielwert die Zahl 1–5.
- Wenige Epochen, frühes Stoppen auf der Validierung.
- Batchgröße 16 oder 32. Die 512 aus der Config gelten für Inferenz und sprengen einen Laptop.
- Gerät: `mps` wenn vorhanden, sonst `cpu`.
- Speichern im bestehenden Dict-Format, Pfad `models/v2/`, Dateiname analog zu v1. `model_name` bleibt `efficientNetV2SLinear`.

Danach dasselbe Eval-Skript, Ausgabe `experiments/results/v2_head_test.json`. Schwelle aus dem Abschnitt oben anwenden.

### Phase 2 — kurzes Feintuning nur falls Phase 1 knapp darunter liegt

Rumpf auftauen, kleine Lernrate, höchstens ein Typ-Netz. Erneut nur der gesperrte Test als Entscheidung. Wenn auch das die Schwelle verfehlt: v1 behalten und Phase 3 starten.

Ein zweites Backbone (DINOv2-small oder ConvNeXt-Tiny, Kopf linear, Rumpf gefroren) nur, wenn Phase 1 und 2 beide scheitern und noch Zeit im Paket ist. Dafür muss `model_mapping` in `src/modules/Models.py` um eine Klasse wachsen, sonst kann die Pipeline die Datei nicht laden. Nicht mehr als ein solches Backbone.

### Phase 3 — Zusammenfassung, falls die Gewichte bleiben

Nur wenn Phase 1 und 2 v1 nicht schlagen. Modelle bleiben. Eine Alternative in der SQL-Aggregation auf einem kopierten Ausschnitt laufen lassen, deren Regel vorher im Bericht steht (zum Beispiel: Qualität eines Abschnitts = schlechtestes 20-Meter-Stück mit mindestens drei Bildern, statt Mittelwert). Vergleich über OSM-Übereinstimmung und `CONF_SCORE` auf demselben Ausschnitt, v1-Aggregation gegen die Alternative. OSM-Übereinstimmung ist ein Hinweis, keine Freigabe. Freigabe dieser Änderung braucht denselben Bericht und eine menschliche Entscheidung, weil es keine 776 Bilder mit Straßen-Wahrheit gibt.

### Phase 4 — in die Pipeline hängen, nur bei gewonnenem Test

- Config-Kopie, nicht `configs/00_global_config.json` still überschreiben: `models.surface_type` und gegebenenfalls `surface_quality.*` auf `v2/…` zeigen.
- Ein kleiner Lauf (`configs/smoke_block.json` oder `configs/gruener_weg.json`) muss durchlaufen und ein Shapefile schreiben.
- Die Ausgabespalten bleiben: `TYPE_PRED`, `TYPE_PROB`, `QUALI_PRED`, `ROADT_PRED`.
- Danach ein Stadt-Ausschnitt für Ebene B.

### Ergebnisdatei

`experiments/ergebnis.md` enthält:

- Hardware, Seed, Datenversion (Zenodo-Record), welche Phasen gelaufen sind.
- Tabelle v1 gegen Kandidat auf dem gesperrten Test, je Klasse.
- Den Satz „v2 ersetzt v1“ oder „v1 bleibt“, gemessen an der Schwelle, nicht als Eindruck.
- Falls Phase 3 lief: die Aggregationsregel und die OSM-Übereinstimmung, gekennzeichnet als Hinweis.

### Was der Agent nicht tun soll

- Teststädte zum Trainieren, frühen Stoppen oder zur Modellwahl verwenden.
- v1-Dateien überschreiben oder das Hugging-Face-Repo beschreiben.
- Den Straßentyp auf Surface-Labels nachtrainieren.
- Die Klassennamen, die Skala 1–5 oder den Bildausschnitt ändern und das dann mit v1 vergleichen. Ein anderer Ausschnitt ist ein anderes Experiment.
- Mehr als zwei Trainingskandidaten plus den optionalen Aggregationsversuch. Weitere Netze gehören in ein neues Paket.
- „Besser“ aus einzelnen Beispielbildern ableiten.

## Wann das Paket fertig ist

Fertig ist eines von beiden:

- Ein v2-Typ-Netz (und nur die Qualitätsnetze, die dieselbe Schwelle schaffen) liegt unter `models/v2/`, die Pipeline liest es über eine Config, und `experiments/ergebnis.md` zeigt den Gewinn auf dem gesperrten Test.
- Oder der Bericht zeigt, dass der Kopf und ein kurzes Feintuning die Schwelle verfehlen, v1 bleibt, und — wenn Phase 3 gelaufen ist — ob eine andere Zusammenfassung auf dem Probeausschnitt die OSM-Übereinstimmung bewegt.

Beides ist ein abgeschlossenes Paket. Ein verfehlter Test ist das erwartbare Ergebnis, wenn 91 Prozent Typ-Genauigkeit auf diesem Datensatz schon nahe an dem liegen, was die Labels hergeben.
