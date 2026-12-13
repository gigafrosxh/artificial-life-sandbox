# Modularer Implementierungsplan

| Phase | Modul | Abnahmekriterium und Stand |
|---|---|---|
| 1 | Quellen und Lizenzen | Upstream-Modell, v783-Dateien, Atlas sowie FlyGym, MuJoCo und Three.js geprüft. Download mit festem Commit und SHA-256 umgesetzt. |
| 2 | Gehirn | Gemeinsamer Graph, unabhängige LIF-Zustände, festes Zeitraster, synaptische Verzögerung und abschaltbare experimentelle Plastizität implementiert. Tests für Nullaktivität, Verzögerung, Isolation, MN9 und DNp01. |
| 3 | Verkörperung | Sensorik und Motordecoder koppeln zwei stabilisierte MuJoCo-Körper mit derselben Gehirnklasse. Arena, Ressourcen, Kontakt, Temperatur und Tageslicht laufen in festem Physikschritt. |
| 4 | Bedienung und Datenerfassung | Lokales WebGL-Dashboard mit Kamera, Spieler, Reizen, Mehrfachinstanzen und Zustandssicherung. Replay-Test prüft Physik, Gehirnzustand und exportierte Zeitreihe. |
| 5 | Bereitstellung | Native, versionierte PyInstaller-Archive für Windows x64, macOS Apple Silicon und macOS Intel. Die Release-Pipeline führt Paket-Selbsttests aus und veröffentlicht Prüfsummen. |
| 6 | Quantitativer Modellvergleich | Für v630, v783 und jede Reizgruppe reproduzierbare Referenzversuche mit Brian2, identische Spike-Eingaben und numerische Toleranzen für Zeit, Frequenz und Latenz. |
| 7 | Performance und Biomechanik | CPU und CUDA-Backend anhand identischer Referenztraces messen. Vergleich bei einem und mehreren Individuen auf Ryzen 7 7700X / RTX 4070 SUPER. Danach FlyGym/VNC-Kopplung und biologisch detailliertere Organsteuerung erproben. |

Die Kopplungsrichtung verläuft von Weltzustand über Reizraten und Spike-Zustand zu gemessenen Motorzellen und anschließend zur MuJoCo-Kraft. Der Zustands- und HTTP-Layer stellt diese Daten für die Oberfläche bereit. Die Ereignisdynamik lässt sich direkt ohne Renderer testen.
