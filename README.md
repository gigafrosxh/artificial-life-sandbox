# Artificial Life Sandbox

Lokales 3D-Labor mit einem spikenden Fruchtfliegen-Gehirn auf Basis von FlyWire v783. Das MVP verwendet **138.639 Neuronen und 15.091.983 gerichtete Konnektivitätseinträge**. Fruchtfliege und Humanoid teilen Modell und Graph. Jedes Individuum hat eigene Membranpotenziale, Spike-Verzögerungen, Zufallszustände und Plastizitätsfaktoren.

## Start

1. Das passende [Release](https://github.com/gigafrosxh/artificial-life-sandbox/releases) vollständig entpacken. Unter Windows `ArtificialLifeSandbox.exe` öffnen. Unter macOS die passende Architektur wählen und im Terminal im entpackten Verzeichnis `./ArtificialLifeSandbox` starten. Die Programme sind unsigniert. Das Terminal zeigt alternativ die lokale Dashboard-Adresse an.
2. Im Dashboard **Install FlyWire data** wählen. Dabei werden rund 130 MiB von festgelegten Upstream-Commits heruntergeladen und per SHA-256 geprüft. Danach läuft die Anwendung offline. FlyWire nennt für seine öffentliche Datenfreigabe CC BY-NC 4.0. [FlyWire-Richtlinien](https://flywire.ai/guidelines)
3. **Run simulation** oder **Step 100 ms** wählen. Für einen direkten Versuch **Looming** oder **Sugar pulse** auslösen und DNp01 beziehungsweise MN9 in der motorischen Anzeige beobachten. Für die Zuckeraufnahme einen Nahrungsmarker in Reichweite platzieren. Ausbleibende Spikes oder Bewegung sind mögliche Versuchsergebnisse.

## Bedienung

- **Umsehen** per Ziehen, **verschieben** per Rechtsklick und Ziehen, **zoomen** per Mausrad. Nach Klick in die Szene bewegen WASD die freie Kamera, Q und E ändern die Höhe. **Reset view** zentriert den ausgewählten Organismus.
- **Spawn** fügt einen Organismus mit dem ausgewählten Körper hinzu. Bis zu sechs Individuen sind möglich. **Player on** setzt einen steuerbaren Avatar in die Arena. Nach Klick in die Szene steuert WASD den Avatar.
- **+ Food** und **+ Water** platzieren Ressourcen auf dem Boden. **Move block** versetzt einen angeklickten Block zum nächsten Bodenklick. **Touch**, **Looming** und **Sugar pulse** reizen das ausgewählte Individuum.
- **Target** stellt das Solltempo ein. Die Fußzeile zeigt die tatsächlich erreichte Rate. **Save** schreibt einen lokalen Checkpoint. **Restore** setzt ihn pausiert fort. **Export CSV** lädt die letzten 21.600 Telemetriezeilen herunter. Es wird alle 100 ms Simulationszeit pro aktivem Organismus protokolliert.

## Aus Quellcode ausführen

Python 3.12 verwenden. Im Repository ausführen:

```sh
python -m pip install -r requirements.txt
python launcher.py
```

`--data-dir PFAD` wählt das Daten- und Checkpoint-Verzeichnis. Standard sind `%LOCALAPPDATA%/ArtificialLifeSandbox` unter Windows, `~/Library/Application Support/ArtificialLifeSandbox` unter macOS beziehungsweise `~/.local/share/ArtificialLifeSandbox` unter Linux mit XDG-Unterstützung. `--fetch-data` lädt die geprüften Quelldaten ohne Browser.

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
