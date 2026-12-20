# Berlin-Lauf: machbar und nützlich?

Einschätzung nach dem Test in Neukölln (siehe `AI-SurfaceAI-Optimierung.md`). Stand 2026-10-02.

## Kurzfassung

- **Radnetz (TILDA) für ganz Berlin: machbar**, aber nicht in ein paar Nächten. Geschätzt 12 bis 35 Nächte zu je acht Stunden auf dem Mac. Fotos werden nicht gespeichert, die interne Platte reicht; eine externe Platte braucht es nur, wenn die Fotos aufbewahrt werden sollen.
- **Alle Straßen und Wege Berlins: so nicht sinnvoll.** Grob das Zwei- bis Vierfache an Fotos, also ein bis viereinhalb Monate Nächte, und die Regeln für erwartete Infrastruktur gelten außerhalb des TILDA-Raums nicht.
- **Nutzen für OSM:** Der Belag der Linie selbst ist in Berlin schon fast überall erfasst; dort hilft der Datensatz nur zum Prüfen. Die Lücken liegen bei `smoothness` und bei Belag und Zustand der Radwege, die an der Straße getaggt sind. Dort lohnt eine MapRoulette-Challenge, mit Prüfung durch Menschen.
- **Alle Zahlen für Berlin sind hochgerechnet** aus einem Testausschnitt von 89 Linien und einem Metadaten-Lauf über Neukölln. Der nächste Schritt ist deshalb ein echter Lauf über Neukölln in einer Nacht.

## Womit gerechnet wurde

Gemessen:

| | Wert |
| --- | --- |
| Neukölln-Box (20 km²): Fotos in den Kacheln | 509.464 normale, 124.148 360°-Fotos |
| davon an TILDA-Linien (10 m) | 239.208 normale, 56.349 360°-Fotos, an 1.505 Linien |
| Testausschnitt: dünn geladene Fotos je Linie | 22,5 (2.006 Fotos, 89 Linien) |
| Zeit je Foto, laden und klassifizieren | 0,4 s normal, etwa 0,65 s 360° |
| Datenmenge je Foto | etwa 130 KB normal, etwa 300 KB 360° |
| Kacheln laden | 12 Kacheln, 47 MB, 112 s |
| Foto-Details von der API | 9.282 Fotos in etwa einer Minute |
| Metadaten-Tabelle | 187 MB für 239.208 Fotos |

TILDA-Radinfrastruktur in der Berlin-Box (13,088–13,761 E, 52,338–52,675 N, mit etwas Umland): 32.201 OSM-Linien, 3.683 km. Neukölln-Box: 1.451 Linien, 118 km. Berlin ist also das 22-fache nach Linien, das 31-fache nach Länge. Außenbezirke haben weniger Fotos je Linie als Neukölln; die Hochrechnung ist eher eine Obergrenze.

## Radnetz Berlin

**Fotos.** Zwei Rechenwege: 22,5 Fotos je Linie ergeben etwa 0,7 Mio. Fotos. Der erste Durchgang über Neukölln (5.169 Fotos) mal dem Verhältnis aller Durchgänge zum ersten im Testausschnitt (13) mal Berlin-Faktor ergibt 1,5 bis 2 Mio. Spanne: **0,7 bis 2 Mio. Fotos.**

**Zeit.** Bei 0,5 s je Foto 100 bis 280 Stunden, also **12 bis 35 Nächte** zu acht Stunden. Dazu einmalig etwa zwei Stunden für 832 Kacheln und etwa sechs Stunden für die Foto-Details (rund 3,3 Mio. Fotos im 25-m-Umkreis der Linien).

**Datenverkehr.** 140 bis 400 GB für die Fotos, etwa 3 GB für die Kacheln. Mapillary hat im Test sporadisch mit Fehler 500 geantwortet; ob bei dieser Menge Limits greifen, ist nicht getestet.

**Speicher.** Die Fotos bleiben im Arbeitsspeicher und werden verworfen. Die Datenbank wächst auf geschätzt 10 bis 20 GB (Metadaten aller Fotos, OSM-Import liegt schon bei 0,6 GB). Das passt auf die interne Platte (65 GB frei), liegt aber im Docker-Image. Eine externe Platte braucht es nur, wenn die geladenen Fotos zum Nachprüfen aufbewahrt werden sollen: 140 bis 400 GB.

**Rechner.** Im Test etwa eine halbe CPU für Python und eine halbe für Docker, Last 3 von 10 Kernen. Der Mac bleibt nebenher benutzbar.

**Was noch fehlt.**

- Lauf in Teilgebieten. Ein Lauf über ganz Berlin am Stück ist nicht getestet; Zuordnung und Aggregation laufen in jedem Durchgang über das ganze Gebiet. Sinnvoll sind Boxen in Neukölln-Größe, eine dichte Box je Nacht. Das Skript dafür gibt es nicht.
- Linien am Rand einer Box werden heute abgeschnitten. Teilgebiete brauchen eine Regel, zu welcher Box eine Linie gehört.
- Abbrechen und Fortsetzen: Klassifikationen und Foto-Details liegen in gemeinsamen Tabellen, ein neu gestarteter Lauf lädt nichts doppelt. Die Auswahl der Durchgänge beginnt aber von vorn.
- Tempo: Die Modelle werden für jeden Stapel neu von der Platte geladen, bei 16 Fotos je Stapel. Größere Stapel und geladene Modelle dürften die Zeit deutlich drücken. Nicht gemessen.

## Ganz Berlin

In der OSM-Datenbank liegen 349.642 Linien ohne `service`: 97.861 Straßen, 251.781 Wege. In der Neukölln-Box sind es 16.098 Linien gegenüber 1.505 im TILDA-Raum, aber nur gut doppelt so viele Fotos (633.612 in der Box gegenüber 295.557 an TILDA-Linien). Die meisten zusätzlichen Linien sind getrennt erfasste Gehwege mit wenigen eigenen Fotos.

Schätzung: das Zwei- bis Vierfache des Radnetz-Laufs, **1,5 bis 8 Mio. Fotos, 200 bis 1.100 Stunden**. Das sind ein bis viereinhalb Monate Nächte auf dem Mac.

Dazu kommen inhaltliche Lücken:

- Die Annahme „Gehweg erwartet, solange OSM nicht nein sagt“ gilt nur im TILDA-Raum.
- Getrennt erfasste Gehwege und Radwege bekommen wenige Fotos, weil die Position der Fotos auf der Fahrbahn liegt. Im Testausschnitt blieben 8 von 21 eigenständigen Radwegen ohne Bewertung.

Empfehlung: erst das Radnetz. Danach höchstens die Hauptstraßen dazu. Ganz Berlin erst, wenn der Lauf deutlich schneller ist oder ein Rechner mit Grafikkarte bereitsteht.

## Nutzen für OSM

**Wo OSM Lücken hat** (Berlin-Import vom September 2026):

| | `surface` | `smoothness` |
| --- | --- | --- |
| Straßen (97.861) | 93 % | 59 % |
| Wege (251.781) | 77 % | 32 % |
| Radinfrastruktur an der Straße getaggt, Neukölln (679 Linien) | 36 % | 6 % |

**Was der Testausschnitt zeigt** (alle Fotos, 56 bewertete Linien mit eigenem OSM-Belag):

- Belag: 51 gleich, 5 anders als in OSM (9 %). Zwei der fünf sind eigenständige Radwege, die OSM als Pflaster führt und der Lauf mit `conf_score` unter 0,5 als Asphalt bewertet; die dünne Auswahl kam dort auf Pflaster. Eine Abweichung ist also kein Beleg für einen Fehler in OSM.
- Zustand: Von 55 Linien mit `smoothness` in OSM trifft die Vorhersage bei 38 dieselbe Klasse (69 %), fast alle übrigen liegen eine Klasse daneben.
- 39 Bewertungen betreffen Radfahrstreifen an der Straße, für die OSM meist weder Belag noch Zustand hat.

**Einschätzung.**

- Belag der Linie: wenig Neues, in Berlin fast vollständig. Als Prüfliste brauchbar, wenn nur Abweichungen mit hohem `conf_score` und vielen Fotos hineinkommen.
- `smoothness`: der größte Hebel, 41 % der Straßen und 68 % der Wege haben keinen Wert. Die Vorhersage ist ein Vorschlag, kein Messwert; eine Klasse daneben ist häufig, und Mapper streiten selbst über die Klassen.
- Radinfrastruktur an der Straße: die größte Lücke und der Zweck dieses Laufs. Die Zuordnung der Seite hängt aber am Modell, nicht an der Position; das ist der unsicherste Teil.

**MapRoulette.** Drei Challenges, jede Aufgabe mit den Mapillary-Fotos zur Linie (der GeoJSON-Export enthält die Links schon):

| Challenge | Aufgaben Berlin, grob |
| --- | --- |
| Belag weicht von OSM ab | 1.500 bis 2.500 |
| `smoothness` fehlt an der Linie, Vorschlag liegt vor | 4.000 bis 5.000 |
| Belag und Zustand für Radinfrastruktur an der Straße fehlen | etwa 10.000 |

Die Zahlen sind aus Neukölln auf 32.201 Linien hochgerechnet, bei etwa 80 % bewerteten Linien; in den Außenbezirken dürften es weniger sein. Die Änderungen dürfen nicht automatisch nach OSM; es sind Vorschläge aus einem Modell, die ein Mensch am Foto bestätigt. Mapillary erlaubt die Nutzung der Fotos für OSM.

## Nächster Schritt

Ein Lauf über die ganze Neukölln-Box in einer Nacht (`configs/neukoelln_thin.json` ohne `--dry_run`). Er liefert, was hier nur geschätzt ist: Fotos und Stunden je Box, Zeit der Datenbank-Schritte bei 300.000 Fotos, Anteil bewerteter Linien außerhalb des dichten Kerns und Abweichungen zu OSM auf 1.500 statt 56 Linien. Danach lässt sich entscheiden, ob das Radnetz in drei oder in fünf Wochen durchläuft und welche Challenge sich lohnt.

## Entscheidung (2026-12-20)

Kein Berlin-Lauf mit Klassifikation. Die Genauigkeit reicht nicht, um daraus OSM-Daten zu machen:

- **Belag:** Im Testausschnitt stimmen 51 von 56 Linien mit OSM überein. Das sind fast nur Fahrbahnen aus Asphalt, die einfachste Klasse; „immer Asphalt“ käme auf ähnliche Werte. Von den fünf Abweichungen betreffen vier Radwege, Gehwege und Wege, also genau die Linien, um die es geht. Die Stichprobe ist zu klein für eine Quote je Klasse.
- **Zustand (`smoothness`):** 38 von 55 in derselben Klasse wie OSM (69 %), der Rest meist eine Klasse daneben. Das reicht nirgends für einen Tag, nur für einen Hinweis.
- Fahrbahnen, wo das Modell gut ist, sind auch von Hand am schnellsten erfasst.

Stattdessen: eine gut gefilterte Oberfläche, in der Mapper Belag und Zustand selbst erfassen. Aus dieser Arbeit bleibt dafür nutzbar, was ohne Klassifikation auskommt:

- Auswahl der Linien über den TILDA-Raum und fehlende Tags in OSM.
- Auswahl der Fotos je Linie: neueste Fotostrecke, ein Foto je 20 m, berechnete Position, Qualitätsfilter.
- Ansichten aus 360°-Fotos entlang der Linie, vorwärts und rückwärts.
