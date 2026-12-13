# Wissenschaft und Lizenzen

## Geprüfte Implementierungen

| Quelle | Lizenz und Entscheidung |
|---|---|
| [Shiu und Spiller, Drosophila brain model](https://github.com/philshiu/Drosophila_brain_model/tree/91bdd1e7dcf193f3e7ca5a8933497fcef63b7960) | MIT für den Modellcode. Die ursprüngliche Brian2-Implementierung führt Versuchsserien mit vorgegebenen Reizen aus. Das MVP übernimmt ihre Gleichungen, Parameter, Gewichtungsregel und die bereitgestellten v783-Eingabedateien in eine schrittweise NumPy-Laufzeit. Der [MIT-Text](SHIU-MIT.txt) liegt bei. |
| [FlyWire](https://flywire.ai/guidelines) und [Zenodo v783](https://zenodo.org/records/10676866) | FlyWire nennt für die öffentliche Freigabe CC BY-NC 4.0. Der separate Zenodo-Datensatz nennt CC BY 4.0. Das Programm lädt die Shiu-Dateien und Schlegel-Annotationen separat. Die MIT-Lizenz dieses Projekts gilt für seinen Code. |
| [Schlegel et al., Annotationen](https://github.com/flyconnectome/flywire_annotations/tree/a83b2776d60d5764cef36b927f5f9679c16c47a2) | Festgelegter Atlasstand für Zelltypen, Seite und sensorische Klassen. Das GitHub-Repository weist keine eigene Codelizenz aus. Für diese Daten greifen wir auf die FlyWire-Angaben zurück. |
| [FlyGym / NeuroMechFly v2](https://github.com/NeLy-EPFL/flygym) | Apache-2.0 für den Repository-Code. Für biologisch detaillierte Fliegenbiomechanik eine mögliche Folgestufe. Im MVP laufen beide prozeduralen Körper mit demselben MuJoCo-Adapter. |
| [MuJoCo](https://github.com/google-deepmind/mujoco), [Three.js](https://github.com/mrdoob/three.js/tree/r180) | Apache-2.0 bzw. MIT. MuJoCo berechnet Starrkörperdynamik und Kontakt. Three.js rendert die Geometrien und MuJoCo-Transformationen lokal über WebGL. |

## Anatomische und experimentelle Grundlage

Der v783-Graph stammt aus dem FlyWire-Konnektom einer erwachsenen weiblichen Drosophila. Die veröffentlichte Vorverarbeitung liefert signierte Verbindungsgewichte. Jedes Gewicht spielt die Rolle von 0,275 mV pro signiertem Synapsenzähler. Das LIF-Modell verwendet −52 mV Ruhepotential, −45 mV Schwelle, 20 ms Membran- und 5 ms synaptische Zeitkonstante, 2,2 ms Refraktärzeit, 1,8 ms Kantenverzögerung und 0,1 ms Simulationsschritte. Für konstanten Zustand zwischen Ereignissen verwendet es die analytische lineare Aktualisierung. Zielzellen sensorischer Reize erhalten Poisson-Spannungsimpulse. Deren Zufallssequenzen sind pro Individuum reproduzierbar. [Dorkenwald et al., Nature](https://doi.org/10.1038/s41586-024-07558-y) · [Shiu et al., Nature](https://doi.org/10.1038/s41586-024-07763-9)

Shiu et al. berichten experimentelle Bestätigungen ausgewählter Vorhersagen. Das MVP prüft einen qualitativen MN9-Readout nach Zuckerreizung und DNp01-Aktivität nach Reizung von LC4/LPLC2. Es verwendet Materialisierung v783, während die Versuche der Publikation v630 verwenden. Eine quantitative Brian2-Übereinstimmung und eine Validierung des geschlossenen Verhaltens stehen aus. Die Zuckergruppe verwendet die v783-Korrektur des Upstream-Autors. [Zuordnung v630 zu v783](https://github.com/philshiu/Drosophila_brain_model/issues/7) · [Ache et al., Looming und Giant Fiber](https://pubmed.ncbi.nlm.nih.gov/30827912/)

## Vereinfachung und künstliche Kopplung

| Signal oder Mechanik | Umsetzung im MVP |
|---|---|
| Zucker und Wasser | Distanzfelder und Bedarf skalieren Reizung gustatorischer Zielgruppen. Nahbereichsfelder abstrahieren den eigentlichen Rezeptorkontakt. |
| Licht und Annäherung | Tageslicht moduliert den aus Relativgeschwindigkeit und Blockgröße berechneten visuellen Annäherungsreiz. Die beiden Hemisphären reizen LC4/LPLC2. Der Renderer visualisiert Helligkeit. Eine Retina und optische Bildverarbeitung sind spätere Schritte. |
| Temperatur und Berührung | Raumtemperatur und Tageslicht speisen kalte bzw. warme annotierte Zellen. Kontaktpaare sowie der Bedienreiz speisen annotierte Kopfborsten-Neuronen. |
| Grobmotorik | Die Frequenzen von DNp09, DNa02 und DNp01 werden in Kraft, Giermoment und Sprungschub übersetzt. Die stabilisierten Starrkörper repräsentieren Form, Trägheit, Gravitation und Kollision. Beinbewegung, Balance, Fliegenflug und Ventralnervenstrang sind weiterführende Modelle. Die humanoide Zuordnung ist künstlich. |
| Aufnahme und Bedarf | MN9 aktiviert Aufnahme bei erreichbarer Ressource. Dasselbe Lesesignal für Wasser sowie Sättigung, Durst, Ausdauer und deren Energiekosten sind Versuchsannahmen. |
| Plastizität | Standardmäßig aus. Ein künstliches positives Signal bei Aufnahme und negatives Signal bei Berührung ändern begrenzt die ausgehende Verstärkung gerade aktiver präsynaptischer Zellen des jeweiligen Individuums. Das ist eine experimentelle Regel auf Neuronenebene, ohne lerntheoretische oder biologische Validierung. |
| Duftlernen | Die Eingabe reizt je nach Duft ORN_DM1 oder ORN_DM2. Die gemessene Aktivitätsdifferenz der Rezeptorpopulationen bildet zwei konkurrierende Merkmale. Eine lineare Auslese korrigiert im Training ihre zwei Gewichte pro Tier anhand der Abweichung von der beobachteten Belohnung. Die Aktivität der nachgeschalteten Projektionszellen DM1_lPN und DM2_lPN wird separat mitprotokolliert. |

Die Baseline beginnt im Ruhezustand. Die Entscheidungsvariable für die Motorik ist die gemessene Aktivität des LIF-Netzes. Eine künstliche Kopplung bestimmt die Umsetzung als Kraft. Ein ruhiges oder kaum mobiles Tier ist bei ausbleibender Aktivität erwartbar.

Das Duftprotokoll misst 4 Vorher-Durchläufe, 12 Trainingsdurchläufe und 6 Nachtests. In jedem Durchlauf erfasst es das Fresssignal vor dem Zeitpunkt der möglichen Zuckergabe. Die Zuckerreizung erfolgt im Training zeitversetzt und nur für den gepaarten Duft. Die Vorhermessung und Nachtests verändern die Gewichte nicht. Während des Versuchs werden andere Sensorreize und Nahrungsaufnahme des ausgewählten Tiers ausgeblendet. Die trainierte Auslese ergänzt anschließend den Motordecoder um ein Fresssignal. Die Auslese und ihre Lernregel sind künstliche Modellteile. Eine Nachbildung von Pilzkörper-Plastizität ist dafür ein separates Forschungsziel.

## Leistung und Messwerte

Der Graph wird einmal als kompakte unveränderliche Adjazenzstruktur geteilt. Nur aktive präsynaptische Zellen verteilen Synapsenereignisse. Der native CPU-Kern aktualisiert die Zustände in Float32 und setzt abgeklungene synaptische Terme unter 10⁻²⁰ mV auf null. Die Release-Builds verwenden auf x86-64 bei Unterstützung den AVX2-Pfad. Die 3D-Ansicht verwendet WebGL und rendert bei Änderung von Kamera oder Szene. Der Browser zeigt das gemessene Tempo. Die Rastergrafik zeigt eine Stichprobe nach simulierter Zeit und verteilt die Root-IDs ohne anatomische Achse. CSV enthält Zustände, Eingabe- und Ausgaberaten sowie kumulierte Spikes. Die Lern-CSV enthält die Einzelversuche.
