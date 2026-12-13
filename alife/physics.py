"""MuJoCo world and two mechanically stabilized experimental avatars."""

import math
from xml.etree import ElementTree as ET

import mujoco as mj
import numpy as np

DT = 0.01
LIMIT = 16
SLOTS = 6
OBSTACLES = [(-5, -2, 1.0, 0.7, 0.85), (3, 5, 1.6, 0.52, 1.24),
             (7, -4, 0.7, 1.65, 1.0), (-8, 7, 1.1, 0.9, 0.62),
             (0, -7, 1.1, 0.55, 1.3), (9, 8, 0.68, 0.68, 1.75)]
PALETTE = ("0.31 0.94 0.75 1", "1 0.66 0.32 1", "0.61 0.65 1 1",
           "1 0.46 0.58 1", "0.65 0.95 0.42 1", "0.91 0.7 0.95 1")


def element(parent, tag, **attrs):
    return ET.SubElement(parent, tag, {key: str(value) for key, value in attrs.items()})


def decorative(parent, name, color, kind="ellipsoid", **shape):
    return element(parent, "geom", name=name, type=kind, rgba=color, mass="0",
                   contype="0", conaffinity="0", **shape)


def avatar_shapes(body, prefix, kind, color):
    black = "0.075 0.12 0.14 1"
    if kind == "fly":
        decorative(body, prefix + "-thorax", color, pos="0 0 .11", size=".48 .30 .25")
        decorative(body, prefix + "-abdomen", black, pos="-.49 0 .10", size=".46 .26 .21")
        decorative(body, prefix + "-head", color, pos=".45 0 .17", size=".25 .25 .23")
        for side in (-1, 1):
            decorative(body, f"{prefix}-eye{side}", ".80 .24 .17 1",
                       pos=f".51 {side * .19} .23", size=".12 .09 .125")
            decorative(body, f"{prefix}-wing{side}", ".48 .77 .91 .56", pos=f"-.35 {side * .32} .29",
                       euler=f"{side * .17} 0 {-side * .36}", size=".54 .16 .028")
            for leg, x in enumerate((-.30, 0, .30)):
                decorative(body, f"{prefix}-leg{side}-{leg}", black, "capsule",
                           fromto=f"{x} {side*.15} .07 {x*1.7} {side*.60} -.27", size=".041")
    else:
        decorative(body, prefix + "-torso", color, pos="0 0 .11", size=".25 .31 .39")
        decorative(body, prefix + "-head", color, pos=".025 0 .68", size=".19 .205 .22")
        decorative(body, prefix + "-visor", black, pos=".18 0 .703", size=".073 .17 .085")
        for side in (-1, 1):
            decorative(body, f"{prefix}-arm{side}", color, "capsule",
                       fromto=f"0 {side*.28} .32 .06 {side*.41} -.15", size=".084")
            decorative(body, f"{prefix}-leg{side}", black, "capsule",
                       fromto=f"0 {side*.135} -.15 .026 {side*.155} -.75", size=".105")
            decorative(body, f"{prefix}-foot{side}", color,
                       pos=f".08 {side*.155} -.78", size=".16 .11 .075")


class Physics:
    def __init__(self):
        root = ET.Element("mujoco", model="FlyWire field station")
        element(root, "compiler", angle="radian")
        element(root, "option", timestep=DT, gravity="0 0 -9.81", integrator="implicitfast")
        world = element(root, "worldbody")
        element(world, "geom", name="floor", type="plane", size="18 18 .1", rgba=".11 .17 .19 1")
        for label, x, y, sx, sy in (("N", 0, LIMIT, LIMIT, .25), ("S", 0, -LIMIT, LIMIT, .25),
                                     ("E", LIMIT, 0, .25, LIMIT), ("W", -LIMIT, 0, .25, LIMIT)):
            element(world, "geom", name="wall-" + label, type="box", pos=f"{x} {y} .32",
                    size=f"{sx} {sy} .32", rgba=".17 .28 .3 1")
        for i, (x, y, sx, sy, sz) in enumerate(OBSTACLES):
            body = element(world, "body", name=f"obstacle-{i}", pos=f"{x} {y} {sz}")
            self.slide(body, "x", "1 0 0", damping=35)
            self.slide(body, "y", "0 1 0", damping=35)
            element(body, "geom", name=f"block-{i}", type="box", size=f"{sx} {sy} {sz}",
                    mass=28, rgba=".25 .38 .41 1")
        self.names = [f"{kind}-{i}" for i in range(SLOTS) for kind in ("fly", "humanoid")] + ["player"]
        for name in self.names:
            kind = name.split("-")[0]
            i = int(name.split("-")[-1]) if kind != "player" else 0
            body = element(world, "body", name=name)
            self.slide(body, "x", "1 0 0", damping=1.1)
            self.slide(body, "y", "0 1 0", damping=1.1)
            self.slide(body, "z", "0 0 1", damping=.7)
            element(body, "joint", name=name + "-yaw", type="hinge", axis="0 0 1", damping=.85)
            if kind == "fly":
                element(body, "geom", name=name + "-contact", type="ellipsoid", size=".64 .35 .30",
                        mass=1.15, friction=".34 .003 .001", contype="0", conaffinity="0", rgba="0 0 0 0")
            else:
                element(body, "geom", name=name + "-contact", type="capsule", size=".29 .58",
                        mass=3.0, friction=".42 .003 .001", contype="0", conaffinity="0", rgba="0 0 0 0")
            avatar_shapes(body, name, kind, ".81 .84 .93 1" if name == "player" else PALETTE[i])
        self.model = mj.MjModel.from_xml_string(ET.tostring(root, encoding="unicode"))
        self.data = mj.MjData(self.model)
        self.drawables = []
        self.active = set()
        for i in range(self.model.ngeom):
            geom = self.model.geom(i)
            if geom.rgba[3] <= 0 or geom.name == "floor":
                continue
            owner = self.model.body(int(self.model.geom_bodyid[i])).name
            self.drawables.append((i, owner if owner in self.names else "",
                                   {"id": i, "name": geom.name, "owner": owner,
                                    "kind": mj.mjtGeom(int(self.model.geom_type[i])).name[7:].lower(),
                                    "size": geom.size.tolist(), "rgba": geom.rgba.tolist()}))
        mj.mj_forward(self.model, self.data)

    @staticmethod
    def slide(body, suffix, axis, damping):
        element(body, "joint", name=body.attrib["name"] + "-" + suffix, type="slide", axis=axis, damping=damping)

    def state(self, name):
        joint = self.model.joint(name + "-x")
        qpos, qvel = int(joint.qposadr[0]), int(joint.dofadr[0])
        return self.data.qpos[qpos:qpos + 4], self.data.qvel[qvel:qvel + 4], self.data.qfrc_applied[qvel:qvel + 4]

    def activate(self, name, x, y):
        if name in self.active:
            return
        self.active.add(name)
        geom = self.model.geom(name + "-contact")
        geom.contype[:] = 1
        geom.conaffinity[:] = 1
        self.model.body_contype[self.model.body(name).id] = 1
        self.model.body_conaffinity[self.model.body(name).id] = 1
        q, dq, _ = self.state(name)
        q[:] = (x, y, .33 if name.startswith("fly") else .90, 0)
        dq[:] = 0
        mj.mj_forward(self.model, self.data)

    def deactivate(self, name):
        self.active.discard(name)
        geom = self.model.geom(name + "-contact")
        geom.contype[:] = 0
        geom.conaffinity[:] = 0
        self.model.body_contype[self.model.body(name).id] = 0
        self.model.body_conaffinity[self.model.body(name).id] = 0
        mj.mj_forward(self.model, self.data)

    def drive(self, name, forward, steer, jump):
        q, dq, force = self.state(name)
        force[:] = (0, 0, 0, 0)
        flying = name.startswith("fly")
        amplitude = (8 if flying else 22) * forward
        force[:2] = (amplitude * math.cos(q[3]), amplitude * math.sin(q[3]))
        force[3] = 4 * steer - 1.5 * dq[3]
        if q[2] <= (.35 if flying else .91):
            force[:2] += (np.array((math.cos(q[3]), math.sin(q[3]))) *
                          (9 if flying else 22) * jump)
            force[2] = (48 if flying else 120) * jump

    def control_player(self, x, y):
        if "player" in self.active:
            _, dq, force = self.state("player")
            force[:2] = (np.array((x, y)) * 3.5 - dq[:2]) * 19
            if x or y:
                q, _, _ = self.state("player")
                error = (math.atan2(y, x) - q[3] + math.pi) % (2 * math.pi) - math.pi
                force[3] = error * 12 - dq[3] * 4
            else:
                force[3] = -dq[3] * 4

    def move_obstacle(self, index, x, y):
        name = f"obstacle-{index}"
        origin = OBSTACLES[index]
        for suffix, value in (("x", x - origin[0]), ("y", y - origin[1])):
            joint = self.model.joint(f"{name}-{suffix}")
            self.data.qpos[joint.qposadr[0]] = value
            self.data.qvel[joint.dofadr[0]] = 0
        mj.mj_forward(self.model, self.data)

    def obstacle_positions(self):
        return [self.data.xpos[self.model.body(f"obstacle-{i}").id, :2] for i in range(len(OBSTACLES))]

    def advance(self):
        for name in self.names:
            if name in self.active:
                continue
            q, dq, force = self.state(name)
            q[:] = (0, 0, -10, 0)
            dq[:] = 0
            force[:] = (0, 0, 9.81 * self.model.body(name).mass[0], 0)
        mj.mj_step(self.model, self.data)
        mj.mj_kinematics(self.model, self.data)

    def geometry(self):
        return [dict(meta, position=self.data.geom_xpos[i].tolist(),
                     matrix=self.data.geom_xmat[i].tolist())
                for i, owner, meta in self.drawables if not owner or owner in self.active]
