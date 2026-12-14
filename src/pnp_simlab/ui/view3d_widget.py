"""3D view tab of the SimLab window.

This is the only module that imports PyQt6 and pyvistaqt for the 3D view; the
scene graph, animator and collision checker stay Qt free.

Features: view presets, layer visibility, transparent cover, section plane,
distance measurement, nozzle trails, vacuum status lights, fps counter and
automatic level of detail.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pyvista as pv
import vtk
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)
from pyvistaqt import QtInteractor

from pnp_simlab.engine.world import World
from pnp_simlab.model.layout import Layout
from pnp_simlab.view3d.animator import Animator, Snapshot
from pnp_simlab.view3d.builder import build_scene
from pnp_simlab.view3d.collision import CollisionChecker, obstacles_from_graph
from pnp_simlab.view3d.materials import material_kwargs
from pnp_simlab.view3d.recorder import Recorder
from pnp_simlab.view3d.scene import Layer

VIEW_PRESETS = (
    ("Trước", "front"),
    ("Trên", "top"),
    ("Phải", "right"),
    ("Iso", "iso"),
    ("Bám đầu máy", "follow"),
    ("Camera trên", "cam_top"),
    ("Camera dưới", "cam_bottom"),
)

LAYER_LABELS = (
    (Layer.FRAME, "Khung"),
    (Layer.MOTION, "Chuyển động"),
    (Layer.HEAD, "Đầu máy"),
    (Layer.FEEDER, "Feeder"),
    (Layer.PCB, "PCB"),
    (Layer.COVER, "Vỏ"),
    (Layer.HELPERS, "Trợ giúp"),
)

COVER_OPACITY = 0.25
TRAIL_MAX_POINTS = 500
FPS_LOW = 20.0
FPS_HIGH = 40.0
SECTION_AXES = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}


def snapshot_from_world(world: World) -> Snapshot:
    """Read the engine state into a 3D snapshot."""
    nozzle_parts = {
        index: nozzle.part for index, nozzle in enumerate(world.nozzles.values())
    }
    return Snapshot(
        axes=dict(world.axes),
        actuators=dict(world.actuators),
        nozzle_parts=nozzle_parts,
        feeder_advance={},
        placements=list(world.placements),
        sim_time=world.clock.sim_time,
    )


def measure_distance(p1: tuple[float, float, float], p2: tuple[float, float, float]) -> float:
    """Distance between two points in millimetres."""
    return float(np.linalg.norm(np.array(p2) - np.array(p1)))


class View3DWidget(QWidget):
    """The 3D tab: embedded VTK view with interaction helpers."""

    component_selected = pyqtSignal(str)

    def __init__(self, layout: Layout, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.plotter = QtInteractor(self)
        self.graph = build_scene(layout)
        self.animator = Animator(self.graph)
        self.checker = CollisionChecker(obstacles_from_graph(self.graph))
        self._actors: dict[str, list[object]] = {}
        self._selected: str | None = None
        self._section_enabled = False
        self._section_axis = "Z"
        self._section_fraction = 0.5
        self._measure_points: list[tuple[float, float, float]] = []
        self._trails: dict[int, list[tuple[float, float, float]]] = {1: [], 2: []}
        self._trail_actors: dict[int, object] = {}
        self._status_actors: dict[int, object] = {}
        self._last_update_time = time.perf_counter()
        self.fps = 0.0
        self.lod = 2
        self._build_ui()
        self.rebuild(layout)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        for label, preset in VIEW_PRESETS:
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, p=preset: self.set_view(p))
            bar.addWidget(button)
        bar.addStretch(1)
        for layer, label in LAYER_LABELS:
            box = QCheckBox(label)
            box.setChecked(True)
            box.toggled.connect(lambda checked, layer=layer: self.set_layer_visible(layer, checked))
            bar.addWidget(box)
        layout.addLayout(bar)

        tools = QHBoxLayout()
        self.cover_box = QCheckBox("Vỏ trong suốt")
        self.cover_box.toggled.connect(self.set_cover_transparent)
        tools.addWidget(self.cover_box)
        self.section_box = QCheckBox("Mặt cắt")
        self.section_box.toggled.connect(self.set_section_enabled)
        tools.addWidget(self.section_box)
        self.section_axis = QComboBox()
        self.section_axis.addItems(list(SECTION_AXES))
        self.section_axis.currentTextChanged.connect(self.set_section_axis)
        tools.addWidget(self.section_axis)
        self.section_slider = QSlider(Qt.Orientation.Horizontal)
        self.section_slider.setRange(0, 100)
        self.section_slider.setValue(50)
        self.section_slider.valueChanged.connect(self.set_section_fraction)
        tools.addWidget(self.section_slider)
        self.measure_button = QPushButton("Đo")
        self.measure_button.setCheckable(True)
        self.measure_button.toggled.connect(self.set_measure_mode)
        tools.addWidget(self.measure_button)
        self.measure_label = QLabel("Đo: chưa có")
        tools.addWidget(self.measure_label)
        self.trail_box = QCheckBox("Vệt đường đi")
        self.trail_box.setChecked(True)
        tools.addWidget(self.trail_box)
        self.capture_button = QPushButton("Chụp ảnh")
        self.capture_button.clicked.connect(self.capture_png)
        tools.addWidget(self.capture_button)
        self.record_button = QPushButton("Quay video")
        self.record_button.setCheckable(True)
        self.record_button.toggled.connect(self.toggle_recording)
        tools.addWidget(self.record_button)
        self.record_label = QLabel("")
        tools.addWidget(self.record_label)
        self.fps_label = QLabel("fps: --")
        tools.addWidget(self.fps_label)
        layout.addLayout(tools)
        layout.addWidget(self.plotter.interactor)

    def rebuild(self, layout: Layout) -> None:
        """Rebuild the scene graph and actors from a layout."""
        self.plotter.clear()
        self._actors.clear()
        self._trail_actors.clear()
        self._status_actors.clear()
        self._selected = None
        self.graph = build_scene(layout)
        self.animator = Animator(self.graph)
        self.checker = CollisionChecker(obstacles_from_graph(self.graph))
        for node in self.graph.nodes():
            if not node.meshes or not node.visible:
                continue
            world = self.graph.world_matrix(node.name)
            for mesh, material in node.meshes:
                actor = self.plotter.add_mesh(
                    mesh,
                    name=node.name,
                    pickable=True,
                    **material_kwargs(material),
                )
                actor.user_matrix = world
                self._actors.setdefault(node.name, []).append(actor)
        self.plotter.set_background(color="#20242c", top="#3a4250")
        self._create_status_lights()
        self.set_view("iso")

    def _create_status_lights(self) -> None:
        for index in (1, 2):
            sphere = pv.Sphere(radius=3.0)
            actor = self.plotter.add_mesh(sphere, name=f"status_{index}", color="red")
            actor.user_matrix = self.graph.world_matrix(f"nozzle_tip_{index}")
            self._status_actors[index] = actor

    def set_view(self, preset: str) -> None:
        """Move the camera to a named preset."""
        bounds = np.array(self.plotter.bounds)
        center = (bounds[1::2] + bounds[0::2]) / 2.0
        size = float(np.max(bounds[1::2] - bounds[0::2]))
        distance = max(size * 1.5, 100.0)
        camera = self.plotter.camera
        if preset == "front":
            camera.position = (center[0], center[1] - distance, center[2])
            camera.up = (0.0, 0.0, 1.0)
            camera.focal_point = tuple(center)
        elif preset == "top":
            camera.position = (center[0], center[1], center[2] + distance)
            camera.up = (0.0, 1.0, 0.0)
            camera.focal_point = tuple(center)
        elif preset == "right":
            camera.position = (center[0] + distance, center[1], center[2])
            camera.up = (0.0, 0.0, 1.0)
            camera.focal_point = tuple(center)
        elif preset == "iso":
            camera.position = (
                center[0] + distance * 0.7,
                center[1] - distance * 0.7,
                center[2] + distance * 0.6,
            )
            camera.up = (0.0, 0.0, 1.0)
            camera.focal_point = tuple(center)
        elif preset == "follow":
            head = self.graph.world_matrix("head")[:3, 3]
            camera.position = (head[0], head[1] - 300.0, head[2] + 200.0)
            camera.up = (0.0, 0.0, 1.0)
            camera.focal_point = tuple(head)
        elif preset == "cam_top":
            if "cam_top" in self.graph:
                position = self.graph.world_matrix("cam_top")[:3, 3]
            else:
                position = np.array([center[0], center[1], 300.0])
            camera.position = tuple(position)
            camera.up = (0.0, 1.0, 0.0)
            camera.focal_point = (position[0], position[1], 0.0)
        elif preset == "cam_bottom":
            if "cam_bottom" in self.graph:
                position = self.graph.world_matrix("cam_bottom")[:3, 3]
            else:
                position = np.array([center[0], center[1], 0.0])
            camera.position = tuple(position)
            camera.up = (0.0, 1.0, 0.0)
            camera.focal_point = (position[0], position[1], 300.0)
        self.plotter.render()

    def set_layer_visible(self, layer: Layer, visible: bool) -> None:
        """Show or hide every actor of a display layer."""
        for node in self.graph.nodes_in_layer(layer):
            for actor in self._actors.get(node.name, []):
                actor.visibility = visible
        self.plotter.render()

    def set_cover_transparent(self, transparent: bool) -> int:
        """Make cover layer actors transparent; returns the affected count."""
        count = 0
        for node in self.graph.nodes_in_layer(Layer.COVER):
            for actor in self._actors.get(node.name, []):
                actor.prop.opacity = COVER_OPACITY if transparent else 1.0
                count += 1
        self.plotter.render()
        return count

    def set_section_enabled(self, enabled: bool) -> None:
        """Enable or disable the section clipping plane."""
        self._section_enabled = enabled
        self._apply_section()

    def set_section_axis(self, axis: str) -> None:
        """Choose the section plane normal axis."""
        self._section_axis = axis
        self._apply_section()

    def set_section_fraction(self, value: int) -> None:
        """Move the section plane along its axis (0..100 %)."""
        self._section_fraction = value / 100.0
        self._apply_section()

    def _apply_section(self) -> None:
        bounds = np.array(self.plotter.bounds)
        normal = SECTION_AXES[self._section_axis]
        axis_index = "XYZ".index(self._section_axis)
        low = bounds[axis_index * 2]
        high = bounds[axis_index * 2 + 1]
        origin = low + (high - low) * self._section_fraction
        origin_point = [0.0, 0.0, 0.0]
        origin_point[axis_index] = origin
        for actors in self._actors.values():
            for actor in actors:
                mapper = actor.mapper
                mapper.RemoveAllClippingPlanes()
                if self._section_enabled:
                    plane = vtk.vtkPlane()
                    plane.SetNormal(*normal)
                    plane.SetOrigin(*origin_point)
                    mapper.AddClippingPlane(plane)
        self.plotter.render()

    def set_measure_mode(self, enabled: bool) -> None:
        """Toggle click-to-measure mode."""
        if enabled:
            self.plotter.enable_point_picking(callback=self._on_measure_point, show_message=False)
        else:
            self.plotter.disable_picking()

    def _on_measure_point(self, point: tuple[float, float, float]) -> None:
        self._measure_points.append(tuple(float(value) for value in point))
        if len(self._measure_points) >= 2:
            distance = measure_distance(self._measure_points[-2], self._measure_points[-1])
            self.measure_label.setText(f"Đo: {distance:.3f} mm")
            self._measure_points = []

    def add_trail_point(self, nozzle: int, x: float, y: float, z: float) -> None:
        """Append one head position to a nozzle trail."""
        trail = self._trails.setdefault(nozzle, [])
        trail.append((x, y, z))
        if len(trail) > TRAIL_MAX_POINTS:
            del trail[0]
        self._update_trail_actor(nozzle)

    def clear_trails(self) -> None:
        """Drop every trail point."""
        for nozzle in self._trails:
            self._trails[nozzle] = []
            self._update_trail_actor(nozzle)

    def _update_trail_actor(self, nozzle: int) -> None:
        trail = self._trails.get(nozzle, [])
        actor = self._trail_actors.pop(nozzle, None)
        if actor is not None:
            self.plotter.remove_actor(actor)
        if len(trail) < 2 or not self.trail_box.isChecked():
            return
        line = pv.lines_from_points(np.array(trail))
        self._trail_actors[nozzle] = self.plotter.add_mesh(
            line, name=f"trail_{nozzle}", color="orange", line_width=2
        )

    def set_lod(self, level: int) -> None:
        """Set the level of detail: 0 simple, 1 standard, 2 detailed."""
        self.lod = max(0, min(2, level))
        if self.lod >= 2:
            self.plotter.enable_anti_aliasing("ssaa")
        else:
            self.plotter.disable_anti_aliasing()
        for actors in self._actors.values():
            for actor in actors:
                actor.prop.show_edges = self.lod >= 2
        self.plotter.render()

    def _auto_lod(self) -> None:
        if self.fps and self.fps < FPS_LOW and self.lod > 0:
            self.set_lod(0)
        elif self.fps > FPS_HIGH and self.lod < 2:
            self.set_lod(2)

    def capture_png(self) -> None:
        """Save one screenshot of the 3D view."""
        recorder = Recorder(Path("captures"))
        path = recorder.capture_png(self.plotter)
        self.record_label.setText(f"Đã chụp {path}")

    def toggle_recording(self, enabled: bool) -> None:
        """Start or stop a PNG sequence recording."""
        if not hasattr(self, "_recorder"):
            self._recorder = Recorder(Path("captures"))
        if enabled:
            self._recorder.start_sequence()
            self.record_label.setText("Đang quay...")
        else:
            _mp4, message = self._recorder.stop_sequence()
            self.record_label.setText(message)

    def record_frame(self) -> None:
        """Capture one frame while recording is active."""
        if self.record_button.isChecked():
            self._recorder.capture_frame(self.plotter)

    def select_component(self, name: str | None) -> None:
        """Highlight one component (or clear the highlight)."""
        if self._selected is not None:
            for actor in self._actors.get(self._selected, []):
                actor.prop.show_edges = False
        self._selected = name
        if name is not None:
            for actor in self._actors.get(name, []):
                actor.prop.show_edges = True
                actor.prop.edge_color = (1.0, 0.9, 0.2)
        self.plotter.render()

    def update_from_world(self, world: World) -> None:
        """Animate the scene from the engine state."""
        now = time.perf_counter()
        delta = now - self._last_update_time
        self._last_update_time = now
        if delta > 0.0:
            self.fps = 1.0 / delta
            self.fps_label.setText(f"fps: {self.fps:.0f}")
        self._auto_lod()
        self.animator.update(snapshot_from_world(world))
        for node in self.graph.nodes():
            world_matrix = self.graph.world_matrix(node.name)
            for actor in self._actors.get(node.name, []):
                actor.user_matrix = world_matrix
                actor.visibility = node.visible
        head = self.graph.world_matrix("head")[:3, 3]
        self.add_trail_point(1, float(head[0]), float(head[1]), float(head[2]))
        for index, actor in self._status_actors.items():
            part = self.graph.node(f"component_{index}").visible
            actor.prop.color = "green" if part else "red"
            actor.user_matrix = self.graph.world_matrix(f"nozzle_tip_{index}")
        self.plotter.render()

    def close(self) -> None:
        """Release the VTK window."""
        self.plotter.close()
        super().close()
