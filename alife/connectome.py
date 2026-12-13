"""Pinned data preparation and immutable, shared presynaptic adjacency."""

import csv
import hashlib
import shutil
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

SHIU = "https://raw.githubusercontent.com/philshiu/Drosophila_brain_model/91bdd1e7dcf193f3e7ca5a8933497fcef63b7960/"
ANNOTATIONS = "https://raw.githubusercontent.com/flyconnectome/flywire_annotations/a83b2776d60d5764cef36b927f5f9679c16c47a2/supplemental_files/Supplemental_file1_neuron_annotations.tsv"
FILES = {
    "Completeness_783.csv": (SHIU + "Completeness_783.csv", "bbb847a4cc2caaa7a16349722d220c087317b946d148d4d592d94d250617a311"),
    "Connectivity_783.parquet": (SHIU + "Connectivity_783.parquet", "efeb23fb99098e9c390f6869969b2a121a2ee92c833cfc45ecb2c1d8e1af0347"),
    "annotations.tsv": (ANNOTATIONS, "b214970b55d2fbe0853bba536fdcb9e28730f4eb7ab06f600491df795da683cd"),
}
SUGAR = {
    720575940624963786, 720575940630233916, 720575940637568838, 720575940638202345,
    720575940617000768, 720575940630797113, 720575940632889389, 720575940621754367,
    720575940621502051, 720575940640649691, 720575940639332736, 720575940616885538,
    720575940639198653, 720575940639259967, 720575940617937543, 720575940632425919,
    720575940633143833, 720575940612670570, 720575940628853239, 720575940629176663,
    720575940611875570,
}
MN9 = 720575940660219265
INPUTS = ("sugar", "water", "loom_left", "loom_right", "touch", "warm", "cold", "odor_a", "odor_b")
OUTPUTS = ("feed", "walk", "left", "right", "escape")
PROJECTIONS = ("dm1", "dm2")


@dataclass(frozen=True)
class Connectome:
    roots: np.ndarray
    offsets: np.ndarray
    targets: np.ndarray
    weights: np.ndarray
    ports: dict


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare(directory: Path, progress=print):
    directory.mkdir(parents=True, exist_ok=True)
    for name, (url, checksum) in FILES.items():
        target = directory / name
        if target.is_file() and digest(target) == checksum:
            continue
        progress(f"{name} wird geladen …")
        temp = tempfile.NamedTemporaryFile(dir=directory, delete=False)
        candidate = Path(temp.name)
        try:
            with temp, urllib.request.urlopen(url, timeout=60) as response:
                shutil.copyfileobj(response, temp)
            if digest(candidate) != checksum:
                raise ValueError(f"Checksum mismatch: {name}")
            candidate.replace(target)
        finally:
            candidate.unlink(missing_ok=True)


def load(directory: Path):
    for name, (_, checksum) in FILES.items():
        path = directory / name
        if not path.is_file() or digest(path) != checksum:
            raise ValueError(f"Missing or invalid FlyWire file: {path}. Run the data setup.")
    with (directory / "Completeness_783.csv").open(newline="", encoding="utf-8-sig") as file:
        rows = csv.reader(file)
        next(rows)
        roots = np.fromiter((int(row[0]) for row in rows), dtype=np.int64)
    index = {int(root): i for i, root in enumerate(roots)}
    ports = {name: [] for name in (*INPUTS, *OUTPUTS, *PROJECTIONS)}
    ports["sugar"] = [index[root] for root in sorted(SUGAR & index.keys())]
    ports["feed"] = [index[MN9]]
    with (directory / "annotations.tsv").open(newline="", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file, delimiter="\t"):
            neuron = index.get(int(row["root_id"]))
            if neuron is None:
                continue
            kind, side = row["cell_type"], row["side"]
            if kind in {"LC4", "LPLC2"} and side in {"left", "right"}:
                ports[f"loom_{side}"].append(neuron)
            if kind == "DNa02" and side in {"left", "right"}:
                ports[side].append(neuron)
            if kind == "DNp09":
                ports["walk"].append(neuron)
            if kind == "DNp01":
                ports["escape"].append(neuron)
            odor = {"ORN_DM1": "odor_a", "ORN_DM2": "odor_b", "DM1_lPN": "dm1", "DM2_lPN": "dm2"}.get(kind)
            if odor:
                ports[odor].append(neuron)
            if row["cell_class"] == "gustatory" and row["cell_sub_class"] == "water":
                ports["water"].append(neuron)
            if row["cell_class"] == "mechanosensory" and row["cell_sub_class"] == "head bristle":
                ports["touch"].append(neuron)
            if row["cell_class"] == "thermosensory" and row["cell_sub_class"] == "heating":
                ports["warm"].append(neuron)
            if row["cell_class"] == "thermosensory" and row["cell_sub_class"] == "cold":
                ports["cold"].append(neuron)
    if missing := [name for name, group in ports.items() if not group]:
        raise ValueError(f"No mapped FlyWire neurons for {', '.join(missing)}")
    ports = {name: np.array(sorted(set(group)), dtype=np.int32) for name, group in ports.items()}
    columns = ["Presynaptic_Index", "Postsynaptic_Index", "Excitatory x Connectivity"]
    # A Python file handle avoids Arrow's Windows path/ACL probing in frozen builds.
    with (directory / "Connectivity_783.parquet").open("rb") as stream:
        table = pq.ParquetFile(stream).read(columns=columns)
    pre = np.asarray(table[columns[0]], dtype=np.int32)
    post = np.asarray(table[columns[1]], dtype=np.int32)
    signed = np.asarray(table[columns[2]], dtype=np.float32)
    if min(pre.min(), post.min()) < 0 or max(pre.max(), post.max()) >= len(roots) or not np.isfinite(signed).all():
        raise ValueError("Invalid connectivity indices or synapse counts")
    counts = np.bincount(pre, minlength=len(roots))
    offsets = np.concatenate(([0], np.cumsum(counts))).astype(np.int32)
    if np.any(pre[1:] < pre[:-1]):
        order = np.argsort(pre, kind="stable")
        post, signed = post[order], signed[order]
    weights = signed * np.float32(0.275)
    for array in (roots, offsets, post, weights, *ports.values()):
        array.flags.writeable = False
    return Connectome(roots, offsets, post, weights, ports)
