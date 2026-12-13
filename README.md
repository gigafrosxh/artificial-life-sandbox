# Artificial Life Sandbox

Lokales 3D-Labor mit einem spikenden Fruchtfliegen-Gehirn auf Basis von FlyWire v783. Das MVP verwendet **138.639 Neuronen und 15.091.983 gerichtete Konnektivitätseinträge**. Fruchtfliege und Humanoid teilen Modell und Graph. Jedes Individuum hat eigene Membranpotenziale, Spike-Verzögerungen, Zufallszustände und Plastizitätsfaktoren.

## Start

1. Das passende [Release](https://github.com/gigafrosxh/artificial-life-sandbox/releases) vollständig entpacken. Unter Windows `ArtificialLifeSandbox.exe` öffnen. Unter macOS die passende Architektur wählen und im Terminal im entpackten Verzeichnis `./ArtificialLifeSandbox` starten. Die Programme sind unsigniert. Das Terminal zeigt alternativ die lokale Dashboard-Adresse an.
2. Im Dashboard **FlyWire-Daten laden** wählen. Dabei werden rund 130 MiB von festgelegten Upstream-Commits heruntergeladen und per SHA-256 geprüft. Danach läuft die Anwendung offline. FlyWire nennt für seine öffentliche Datenfreigabe CC BY-NC 4.0. [FlyWire-Richtlinien](https://flywire.ai/guidelines)
3. **Starten** oder **Einzelschritt** wählen. Im Bereich **Tier** können Annäherung und Zuckerreiz direkt ausgelöst werden. DNp01 und MN9 erscheinen in der neuronalen Anzeige. Ein Nahrungsmarker in Reichweite ermöglicht Aufnahme.

## Bedienung

- **Umsehen** per Ziehen, **verschieben** per Rechtsklick und Ziehen, **zoomen** per Mausrad. Nach Klick in die Szene bewegen WASD die freie Kamera, Q und E ändern die Höhe. **Tier finden** zentriert den ausgewählten Organismus. Die Leertaste startet und pausiert.
- Unter **Tier** lassen sich bis zu sechs Individuen mit dem ausgewählten Körper hinzufügen. **Spieler aus** schaltet einen steuerbaren Avatar ein. Nach Klick in die Szene steuert WASD den Avatar.
- **+ Nahrung** und **+ Wasser** platzieren Ressourcen auf dem Boden. **Block bewegen** versetzt einen angeklickten Block zum nächsten Bodenklick.
- **Tempo** stellt das Solltempo ein. Die Fußzeile zeigt die tatsächlich erreichte Rate und den verwendeten Rechenkern. Unter **Einstellungen** speichert **Speichern** einen lokalen Checkpoint. **Laden** setzt ihn pausiert fort. **Messdaten-CSV** lädt die letzten 21.600 Telemetriezeilen herunter. Es wird alle 100 ms Simulationszeit pro aktivem Organismus protokolliert.

## Duftgedächtnis

Im Bereich **Lernen** Duft A oder B als Zuckerpaar wählen und **Versuch starten** anklicken. Die Fliege erhält zunächst beide Düfte ohne Zucker, dann zwölf Trainingsdurchläufe mit Zucker für den ausgewählten Duft. Die sechs Nachtests messen beide Düfte ohne Zucker. Die Tabelle zeigt das gelernte Fresssignal vor und nach dem Training. **Lern-CSV** exportiert Einzelversuche samt Reizbedingungen und Messwerten. Nach dem Training lassen sich beide Düfte frei auslösen. Der Checkpoint speichert das Gedächtnis und den aktuellen Durchlauf pro Tier.

## Aus Quellcode ausführen

Python 3.12 verwenden. Im Repository ausführen:

```sh
python -m pip install -r requirements.txt
python launcher.py
```

`--data-dir PFAD` wählt das Daten- und Checkpoint-Verzeichnis. Standard sind `%LOCALAPPDATA%/ArtificialLifeSandbox` unter Windows, `~/Library/Application Support/ArtificialLifeSandbox` unter macOS beziehungsweise `~/.local/share/ArtificialLifeSandbox` unter Linux mit XDG-Unterstützung. `--fetch-data` lädt die geprüften Quelldaten ohne Browser.

Release-Pakete enthalten den nativen Rust-Rechenkern. Für den Checkout baut `python scripts/build_native.py` ihn mit installiertem `rustc`. Der Checkout läuft auch mit dem NumPy-Rechenkern. Unter x86-64 nutzt die native Variante AVX2, wenn der Prozessor es unterstützt. Andere Prozessoren verwenden den portablen Rust-Pfad.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python launcher.py --data-dir .data --fetch-data
```

```powershell
$env:ALIFE_TEST_DATA = ".data"
python -m pytest -q
```

In einer POSIX-Shell lautet der Testbefehl `ALIFE_TEST_DATA=.data python -m pytest -q`. Die Tests prüfen unter anderem synaptische Verzögerung, Ruhe ohne Stimulus, Plastizität, MuJoCo-Kontakte, Checkpoint-Replay und die Antwort zweier Neuronengruppen im Originalgraphen. `python launcher.py --self-test` prüft die für ein Release benötigten Module und Assets ohne Datendownload.

Herkunft, Lizenzprüfung und Grenzen stehen in [SCIENCE.md](docs/SCIENCE.md). Implementierungsphasen und Ausbau stehen in [PLAN.md](docs/PLAN.md).
