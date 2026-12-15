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
from PyQt6.QtCore import QEvent, QObject, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)
from pyvistaqt import QtInteractor

from pnp_simlab.engine.world import World
from pnp_simlab.model.layout import Layout
from pnp_simlab.ui.canvas import MIME_TYPE
from pnp_simlab.view3d.animator import Animator, Snapshot
from pnp_simlab.view3d.builder import build_scene
from pnp_simlab.view3d.collision import (
    CollisionChecker,
    head_z_range,
    obstacles_from_graph,
    placement_obstacles,
    report_collision,
)
from pnp_simlab.view3d.materials import material_kwargs
from pnp_simlab.view3d.recorder import FRAME_RATE, Recorder
from pnp_simlab.view3d.scene import PLACED_NODE, Layer, translation

COMPACT_BAR_HEIGHT = 72  # touch-sized buttons plus the scroll bar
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
TRAIL_MIN_STEP_MM = 0.5
FPS_LOW = 20.0
FPS_HIGH = 40.0
LOD_SAMPLES = 10
LOD_COOLDOWN_S = 2.0
SECTION_AXES = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
DEFAULT_EDGE_COLOR = (0.0, 0.0, 0.0)
SELECT_EDGE_COLOR = (1.0, 0.9, 0.2)
RECORD_INTERVAL_S = 1.0 / FRAME_RATE
COLLISION_XY_EPS_MM = 0.01
PICK_CLICK_TOLERANCE_PX = 3
PICK_TOLERANCE = 0.01
COORD_RANGE_MM = 5000.0
PLANE_EPS = 1e-9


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


def ray_plane_xy(
    near: tuple[float, float, float], far: tuple[float, float, float], z_mm: float = 0.0
) -> tuple[float, float] | None:
    """X/Y where the ray from ``near`` to ``far`` crosses the plane Z=z (None if parallel)."""
    dz = far[2] - near[2]
    if abs(dz) < PLANE_EPS:
        return None
    t = (z_mm - near[2]) / dz
    return (near[0] + t * (far[0] - near[0]), near[1] + t * (far[1] - near[1]))


class View3DWidget(QWidget):
    """The 3D tab: embedded VTK view with interaction helpers."""

    component_selected = pyqtSignal(str)
    component_dropped = pyqtSignal(str, float, float)
    component_moved = pyqtSignal(str, float, float)
    coordinates_edited = pyqtSignal(str, float, float)

    def __init__(
        self, layout: Layout, parent: QWidget | None = None, compact: bool = False
    ) -> None:
        super().__init__(parent)
        self.compact = compact
        self.snap_mm = 1.0
        self._move_mode = False
        self._drag: dict[str, object] | None = None
        self._positions: dict[str, tuple[float, float]] = {}
        self.plotter = QtInteractor(self)
        self.plotter.interactor.setAcceptDrops(True)
        self.plotter.interactor.installEventFilter(self)
        self.graph = build_scene(layout)
        self.animator = Animator(self.graph)
        self.checker = CollisionChecker(obstacles_from_graph(self.graph))
        self._actors: dict[str, list[object]] = {}
        self._actor_nodes: dict[object, str] = {}
        self._actor_meshes: dict[object, pv.PolyData] = {}
        self._actor_detail: dict[object, int] = {}
        self._actor_layer: dict[object, Layer] = {}
        self._layer_visible: dict[Layer, bool] = {layer: True for layer, _label in LAYER_LABELS}
        self._selected: str | None = None
        self._measure_enabled = False
        self._section_enabled = False
        self._section_axis = "Z"
        self._section_fraction = 0.5
        self._measure_points: list[tuple[float, float, float]] = []
        self._trails: dict[int, list[tuple[float, float, float]]] = {1: [], 2: []}
        self._trail_actors: dict[int, object] = {}
        self._status_actors: dict[int, object] = {}
        self._last_update_time = time.perf_counter()
        self._last_record_time = 0.0
        self._low_fps_count = 0
        self._high_fps_count = 0
        self._last_lod_change = 0.0
        self._aa_enabled = False
        self._last_state_key: tuple[object, ...] | None = None
        self._pick_press_xy: tuple[int, int] | None = None
        self._pick_press_observer: int | None = None
        self._pick_release_observer: int | None = None
        self._last_head_xy: tuple[float, float] | None = None
        self._last_hits: frozenset[str] = frozenset()
        self._placement_count = -1
        self._last_world: World | None = None
        self._last_sim_time = 0.0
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
        if self.compact:
            # Embedded views (Run page) scroll the button row instead of widening the page.
            holder = QWidget()
            bar.setContentsMargins(0, 0, 0, 0)
            holder.setLayout(bar)
            bar_scroll = QScrollArea()
            bar_scroll.setWidget(holder)
            bar_scroll.setWidgetResizable(True)
            bar_scroll.setFrameShape(QFrame.Shape.NoFrame)
            bar_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            bar_scroll.setFixedHeight(COMPACT_BAR_HEIGHT)
            layout.addWidget(bar_scroll)
        else:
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
        self.tools_row = QWidget()
        self.tools_row.setLayout(tools)
        tools.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.tools_row)

        edit = QHBoxLayout()
        self.move_button = QPushButton("Kéo vật")
        self.move_button.setCheckable(True)
        self.move_button.setToolTip(
            "Bật để kéo linh kiện đang chọn trên mặt bàn; kéo vùng trống để xoay camera"
        )
        self.move_button.toggled.connect(self.set_move_mode)
        edit.addWidget(self.move_button)
        self.coord_label = QLabel("Chưa chọn vật")
        edit.addWidget(self.coord_label)
        self.x_spin = self._coord_spin("X (mm)")
        self.y_spin = self._coord_spin("Y (mm)")
        edit.addWidget(QLabel("X"))
        edit.addWidget(self.x_spin)
        edit.addWidget(QLabel("Y"))
        edit.addWidget(self.y_spin)
        edit.addStretch(1)
        edit.addWidget(QLabel("Kéo linh kiện từ bảng bên trái thả vào đây để thêm"))
        self.edit_row = QWidget()
        self.edit_row.setLayout(edit)
        edit.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.edit_row)
        if self.compact:
            self.tools_row.hide()
            self.edit_row.hide()
        self._sync_coord_editor()
        layout.addWidget(self.plotter.interactor)

    def _coord_spin(self, tooltip: str) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setDecimals(2)
        spin.setRange(-COORD_RANGE_MM, COORD_RANGE_MM)
        spin.setKeyboardTracking(False)
        spin.setToolTip(tooltip)
        spin.valueChanged.connect(self._on_coord_edited)
        return spin

    def rebuild(self, layout: Layout, keep_view: bool = False) -> None:
        """Rebuild the scene graph and actors from a layout.

        With ``keep_view`` the camera and the selected component survive, so an
        edit does not throw the user's viewpoint away.
        """
        saved_camera = self.plotter.camera_position if keep_view else None
        saved_selected = self._selected if keep_view else None
        self._drag = None
        self._positions = {
            component.id: (component.x_mm, component.y_mm) for component in layout.components
        }
        self.plotter.disable_picking()
        self.plotter.clear()
        self._actors.clear()
        self._actor_nodes.clear()
        self._actor_meshes.clear()
        self._actor_detail.clear()
        self._actor_layer.clear()
        self._trail_actors.clear()
        self._status_actors.clear()
        self._selected = None
        self._last_head_xy = None
        self._last_hits = frozenset()
        self._placement_count = -1
        self._last_world = None
        self._last_state_key = None
        self._low_fps_count = 0
        self._high_fps_count = 0
        self.graph = build_scene(layout)
        self.animator = Animator(self.graph)
        self.checker = CollisionChecker(obstacles_from_graph(self.graph))
        for node in self.graph.nodes():
            if not node.meshes and not node.detail_meshes:
                continue
            world = self.graph.world_matrix(node.name)
            for index, (mesh, material) in enumerate(node.meshes):
                actor = self.plotter.add_mesh(
                    mesh,
                    name=f"{node.name}#{index}",
                    pickable=True,
                    **material_kwargs(material),
                )
                actor.user_matrix = world
                self._actors.setdefault(node.name, []).append(actor)
                self._register_actor(actor, node.name, mesh, 0, node.layer)
            for index, (mesh, material) in enumerate(node.detail_meshes):
                actor = self.plotter.add_mesh(
                    mesh,
                    name=f"{node.name}#detail{index}",
                    pickable=True,
                    **material_kwargs(material),
                )
                actor.user_matrix = world
                self._actors.setdefault(node.name, []).append(actor)
                self._register_actor(actor, node.name, mesh, 2, node.layer)
        self.plotter.set_background(color="#20242c", top="#3a4250")
        self._create_status_lights()
        self.set_lod(self.lod)
        self._apply_picking_mode()
        if saved_camera is not None:
            self.plotter.camera_position = saved_camera
            if saved_selected is not None and saved_selected in self._actors:
                self._selected = saved_selected
                self._apply_selection_highlight()
        else:
            self.set_view("iso")
        self._sync_coord_editor()

    def _register_actor(
        self, actor: object, node: str, mesh: pv.PolyData, detail: int, layer: Layer
    ) -> None:
        """Remember the node, mesh, detail level and layer of one actor."""
        self._actor_nodes[actor] = node
        self._actor_meshes[actor] = mesh
        self._actor_detail[actor] = detail
        self._actor_layer[actor] = layer

    def _apply_visibility(self) -> None:
        """Combine animator visibility, layer checkboxes and the level of detail."""
        for name, actors in self._actors.items():
            node_visible = self.graph.node(name).visible if name in self.graph else True
            for actor in actors:
                layer = self._actor_layer.get(actor, Layer.FRAME)
                actor.visibility = (
                    node_visible
                    and self._layer_visible.get(layer, True)
                    and self._actor_detail.get(actor, 0) <= self.lod
                )

    def _apply_selection_highlight(self) -> None:
        """Yellow edges on the selected component, default edges otherwise."""
        for name, actors in self._actors.items():
            for actor in actors:
                if name == self._selected:
                    actor.prop.show_edges = True
                    actor.prop.edge_color = SELECT_EDGE_COLOR
                else:
                    actor.prop.show_edges = self.lod >= 2
                    actor.prop.edge_color = DEFAULT_EDGE_COLOR

    def _apply_picking_mode(self) -> None:
        """Enable point picking for measuring or click-to-select for the mesh view."""
        self._remove_pick_observers()
        self.plotter.disable_picking()
        if self.plotter.iren is None:
            return
        if self._measure_enabled:
            self.plotter.enable_point_picking(
                callback=self._on_measure_point, show_message=False, left_clicking=True
            )
        else:
            self._add_pick_observers()

    def _add_pick_observers(self) -> None:
        """Select a component on a left click that is not a rotation drag."""
        iren = self.plotter.iren
        assert iren is not None
        self._pick_press_xy = None
        self._pick_press_observer = iren.add_observer(
            "LeftButtonPressEvent", self._on_pick_press
        )
        # Release events are swallowed by the interactor, so pyvista listens on
        # the interactor style instead (pyvista issue #4976). Attach directly to
        # keep the observer id for removal.
        style = iren.style
        self._pick_release_observer = (
            style.AddObserver("LeftButtonReleaseEvent", self._on_pick_release)
            if style is not None
            else None
        )

    def _remove_pick_observers(self) -> None:
        """Drop the click-to-select observers."""
        iren = self.plotter.iren
        if iren is not None:
            if self._pick_press_observer is not None:
                iren.remove_observer(self._pick_press_observer)
                self._pick_press_observer = None
            if self._pick_release_observer is not None:
                style = iren.style
                if style is not None:
                    style.RemoveObserver(self._pick_release_observer)
                self._pick_release_observer = None
        self._pick_press_xy = None

    def _on_pick_press(self, source: object, _event: str) -> None:
        """Remember where the left button went down."""
        self._pick_press_xy = self._event_position(source)

    def _on_pick_release(self, source: object, _event: str) -> None:
        """Select the component under a left click that did not drag."""
        press = self._pick_press_xy
        self._pick_press_xy = None
        if press is None:
            return
        x, y = self._event_position(source)
        if abs(x - press[0]) > PICK_CLICK_TOLERANCE_PX or abs(y - press[1]) > PICK_CLICK_TOLERANCE_PX:
            return
        actor = self._pick_actor_at(x, y)
        if actor is not None:
            self._on_mesh_picked(actor)

    def _event_position(self, source: object) -> tuple[int, int]:
        """Mouse position of the event, from the firing object or the interactor."""
        getter = getattr(source, "GetEventPosition", None)
        if getter is not None:
            return tuple(getter())
        iren = self.plotter.iren
        assert iren is not None
        return tuple(iren.get_event_position())

    def _pick_actor_at(self, x: int, y: int) -> object | None:
        """Actor under a screen position, or None."""
        picker = vtk.vtkCellPicker()
        picker.SetTolerance(PICK_TOLERANCE)
        picker.Pick(x, y, 0, self.plotter.renderer)
        return picker.GetActor()

    def _on_mesh_picked(self, actor: object) -> None:
        """Select the component of a picked actor and notify the window."""
        name = self._actor_nodes.get(actor)
        if name is None:
            return
        self.select_component(name)
        self.component_selected.emit(name)

    def _create_status_lights(self) -> None:
        for index in (1, 2):
            name = f"nozzle_tip_{index}"
            if name not in self.graph:
                continue
            sphere = pv.Sphere(radius=3.0)
            actor = self.plotter.add_mesh(sphere, name=f"status_{index}", color="red")
            actor.user_matrix = self.graph.world_matrix(name)
            self._status_actors[index] = actor

    def set_view(self, preset: str) -> None:
        """Move the camera to a named preset."""
        bounds = np.array(self.plotter.bounds)
        center = (bounds[1::2] + bounds[0::2]) / 2.0
        size = float(np.max(bounds[1::2] - bounds[0::2]))
        camera = self.plotter.camera
        # Distance that fits the whole machine inside the default 30° view angle.
        distance = max(size / (2.0 * np.tan(np.radians(camera.view_angle / 2.0))) * 1.3, 100.0)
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
        self._layer_visible[layer] = visible
        self._apply_visibility()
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
        self._measure_enabled = enabled
        if enabled and self.move_button.isChecked():
            self.move_button.setChecked(False)
        self._apply_picking_mode()

    def _on_measure_point(self, point: tuple[float, float, float]) -> None:
        self._measure_points.append(tuple(float(value) for value in point))
        if len(self._measure_points) >= 2:
            distance = measure_distance(self._measure_points[-2], self._measure_points[-1])
            self.measure_label.setText(f"Đo: {distance:.3f} mm")
            self._measure_points = []

    def add_trail_point(self, nozzle: int, x: float, y: float, z: float) -> None:
        """Append one head position to a nozzle trail when it actually moved."""
        trail = self._trails.setdefault(nozzle, [])
        if trail:
            last = trail[-1]
            if (
                abs(x - last[0]) < TRAIL_MIN_STEP_MM
                and abs(y - last[1]) < TRAIL_MIN_STEP_MM
                and abs(z - last[2]) < TRAIL_MIN_STEP_MM
            ):
                return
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
        """Refresh the trail line in place; never remove and re-add it per frame."""
        trail = self._trails.get(nozzle, [])
        actor = self._trail_actors.get(nozzle)
        if len(trail) < 2 or not self.trail_box.isChecked():
            if actor is not None:
                self.plotter.remove_actor(actor)
                self._trail_actors.pop(nozzle, None)
            return
        line = pv.lines_from_points(np.array(trail))
        if actor is not None:
            actor.mapper.dataset = line
        else:
            self._trail_actors[nozzle] = self.plotter.add_mesh(
                line, name=f"trail_{nozzle}", color="orange", line_width=2
            )

    def set_lod(self, level: int) -> None:
        """Set the level of detail: 0 simple, 1 standard, 2 detailed."""
        self.lod = max(0, min(2, level))
        if self.plotter.render_window is not None:
            want_aa = self.lod >= 2
            if want_aa != self._aa_enabled:
                if want_aa:
                    self.plotter.enable_anti_aliasing("ssaa")
                else:
                    self.plotter.disable_anti_aliasing()
                self._aa_enabled = want_aa
        for actor, mesh in self._actor_meshes.items():
            if self._actor_detail.get(actor, 0) > 0:
                continue
            actor.mapper.dataset = pv.Box(bounds=mesh.bounds) if self.lod == 0 else mesh
        self._apply_selection_highlight()
        self._apply_visibility()
        self.plotter.render()

    def _auto_lod(self) -> None:
        """Switch the level of detail only after a stable fps trend.

        A single slow or fast frame must not flip the LOD: the model would
        flicker between bounding boxes and full detail. Require several
        consecutive samples and a cooldown after every change.
        """
        now = time.perf_counter()
        if self._last_lod_change and now - self._last_lod_change < LOD_COOLDOWN_S:
            return
        if self.fps and self.fps < FPS_LOW:
            self._low_fps_count += 1
            self._high_fps_count = 0
        elif self.fps > FPS_HIGH:
            self._high_fps_count += 1
            self._low_fps_count = 0
        else:
            self._low_fps_count = 0
            self._high_fps_count = 0
        if self._low_fps_count >= LOD_SAMPLES and self.lod > 0:
            self._last_lod_change = now
            self._low_fps_count = 0
            self.set_lod(0)
        elif self._high_fps_count >= LOD_SAMPLES and self.lod < 2:
            self._last_lod_change = now
            self._high_fps_count = 0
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
        """Capture one frame while recording is active, throttled to FRAME_RATE."""
        if not self.record_button.isChecked():
            return
        now = time.perf_counter()
        if now - self._last_record_time < RECORD_INTERVAL_S:
            return
        self._last_record_time = now
        self._recorder.capture_frame(self.plotter)

    def select_component(self, name: str | None) -> None:
        """Highlight one component (or clear the highlight)."""
        self._selected = name
        self._apply_selection_highlight()
        self._sync_coord_editor()
        self.plotter.render()

    def _sync_placed_parts(self) -> None:
        """Create or refresh the actor of the merged placed-parts mesh."""
        if PLACED_NODE not in self.graph:
            return
        node = self.graph.node(PLACED_NODE)
        if not node.meshes:
            node.visible = False
            return
        node.visible = True
        mesh, material = node.meshes[0]
        actors = self._actors.get(PLACED_NODE, [])
        if not actors:
            actor = self.plotter.add_mesh(
                mesh,
                name=f"{PLACED_NODE}#0",
                pickable=True,
                **material_kwargs(material),
            )
            actor.user_matrix = self.graph.world_matrix(PLACED_NODE)
            self._actors[PLACED_NODE] = [actor]
            self._register_actor(actor, PLACED_NODE, mesh, 0, node.layer)
            self._apply_visibility()
            return
        actor = actors[0]
        if self._actor_meshes.get(actor) is not mesh:
            self._actor_meshes[actor] = mesh
            actor.mapper.dataset = pv.Box(bounds=mesh.bounds) if self.lod == 0 else mesh

    def _check_collisions(self, world: World) -> None:
        """Sweep the head volume along the XY path and log collisions."""
        sim_time = world.clock.sim_time
        if world is not self._last_world or sim_time < self._last_sim_time:
            self._last_head_xy = None
            self._last_hits = frozenset()
            self._placement_count = -1
        self._last_world = world
        self._last_sim_time = sim_time
        placements = list(world.placements)
        if len(placements) != self._placement_count:
            self._placement_count = len(placements)
            self.checker = CollisionChecker(
                obstacles_from_graph(self.graph)
                + placement_obstacles(
                    placements, self.animator.pcb_origin_mm, self.animator.pcb_top_z_mm
                )
            )
        head = self.graph.world_matrix("head")[:3, 3]
        xy = (float(head[0]), float(head[1]))
        if self._last_head_xy is not None:
            dx = xy[0] - self._last_head_xy[0]
            dy = xy[1] - self._last_head_xy[1]
            if abs(dx) > COLLISION_XY_EPS_MM or abs(dy) > COLLISION_XY_EPS_MM:
                hits = self.checker.sweep(self._last_head_xy, xy, *head_z_range(self.graph))
                hit_set = frozenset(hits)
                if hit_set and hit_set != self._last_hits:
                    report_collision(world.events, sim_time, hits)
                self._last_hits = hit_set
        self._last_head_xy = xy

    def update_from_world(self, world: World) -> None:
        """Animate the scene from the engine state."""
        now = time.perf_counter()
        delta = now - self._last_update_time
        self._last_update_time = now
        if delta > 0.0:
            self.fps = 1.0 / delta
            self.fps_label.setText(f"fps: {self.fps:.0f}")
        self._auto_lod()
        snapshot = snapshot_from_world(world)
        key = (
            tuple(sorted(snapshot.axes.items())),
            tuple(sorted(snapshot.actuators.items())),
            tuple(sorted((index, part is not None) for index, part in snapshot.nozzle_parts.items())),
            len(snapshot.placements),
        )
        if key == self._last_state_key:
            return
        self._last_state_key = key
        self.animator.update(snapshot)
        self._sync_placed_parts()
        for node in self.graph.nodes():
            world_matrix = self.graph.world_matrix(node.name)
            for actor in self._actors.get(node.name, []):
                actor.user_matrix = world_matrix
        self._apply_visibility()
        head = self.graph.world_matrix("head")[:3, 3]
        self.add_trail_point(1, float(head[0]), float(head[1]), float(head[2]))
        for index, actor in self._status_actors.items():
            part = self.graph.node(f"component_{index}").visible
            actor.prop.color = "green" if part else "red"
            actor.user_matrix = self.graph.world_matrix(f"nozzle_tip_{index}")
        self._check_collisions(world)
        if self.isVisible():
            self.plotter.render()


    # -- move, drop and coordinates -------------------------------------------
    def set_move_mode(self, enabled: bool) -> None:
        """Toggle dragging components over the table with the left mouse button."""
        self._move_mode = enabled
        if enabled and self.measure_button.isChecked():
            self.measure_button.setChecked(False)
        if not enabled:
            self._drag = None

    def _sync_coord_editor(self) -> None:
        """Show the selected component's coordinates, or disable the boxes."""
        position = self._positions.get(self._selected) if self._selected else None
        for spin in (self.x_spin, self.y_spin):
            spin.setEnabled(position is not None)
        if position is None:
            self.coord_label.setText("Chưa chọn vật")
            return
        self.coord_label.setText(f"Vật: {self._selected}")
        self._set_spins(position)

    def _set_spins(self, position: tuple[float, float]) -> None:
        for spin, value in ((self.x_spin, position[0]), (self.y_spin, position[1])):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)

    def _on_coord_edited(self, _value: float) -> None:
        if self._selected is None or self._selected not in self._positions:
            return
        self.coordinates_edited.emit(self._selected, self.x_spin.value(), self.y_spin.value())

    def screen_to_plane(self, x: int, y: int, z_mm: float = 0.0) -> tuple[float, float] | None:
        """Table coordinates (mm) under a display position, via a ray to the plane Z=z."""
        renderer = self.plotter.renderer
        coord = vtk.vtkCoordinate()
        coord.SetCoordinateSystemToDisplay()
        coord.SetValue(float(x), float(y), 0.0)
        near = coord.GetComputedWorldValue(renderer)
        coord.SetValue(float(x), float(y), 1.0)
        far = coord.GetComputedWorldValue(renderer)
        return ray_plane_xy(near, far, z_mm)

    def _snap(self, value: float) -> float:
        if self.snap_mm <= 0.0:
            return value
        return round(value / self.snap_mm) * self.snap_mm

    def _display_position(self, x: float, y: float) -> tuple[int, int]:
        """Qt widget position -> VTK display position (origin bottom left, device pixels)."""
        widget = self.plotter.interactor
        ratio = widget.devicePixelRatioF()
        return int(x * ratio), int((widget.height() - 1 - y) * ratio)

    def begin_drag(self, x: int, y: int) -> bool:
        """Start dragging the component under a display position; False if none."""
        actor = self._pick_actor_at(x, y)
        name = self._actor_nodes.get(actor) if actor is not None else None
        if name is None or name not in self._positions:
            return False
        start = self.screen_to_plane(x, y)
        if start is None:
            return False
        self.select_component(name)
        self.component_selected.emit(name)
        self._drag = {"id": name, "start": start, "orig": self._positions[name], "pos": self._positions[name]}
        return True

    def drag_to(self, x: int, y: int) -> None:
        """Move the dragged component to follow the pointer (preview only)."""
        drag = self._drag
        if drag is None:
            return
        point = self.screen_to_plane(x, y)
        if point is None:
            return
        start = drag["start"]
        orig = drag["orig"]
        assert isinstance(start, tuple) and isinstance(orig, tuple)
        new = (self._snap(orig[0] + point[0] - start[0]), self._snap(orig[1] + point[1] - start[1]))
        drag["pos"] = new
        name = str(drag["id"])
        offset = translation(new[0] - orig[0], new[1] - orig[1], 0.0)
        base = self.graph.world_matrix(name)
        for actor in self._actors.get(name, []):
            actor.user_matrix = offset @ base
        self._set_spins(new)
        self.plotter.render()

    def end_drag(self) -> None:
        """Finish a drag and report the new coordinates when the component moved."""
        drag = self._drag
        self._drag = None
        if drag is None:
            return
        new = drag["pos"]
        assert isinstance(new, tuple)
        if new != drag["orig"]:
            self._positions[str(drag["id"])] = new
            self.component_moved.emit(str(drag["id"]), new[0], new[1])

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:
        """Handle palette drops and component dragging before VTK sees the mouse."""
        if watched is not self.plotter.interactor or event is None:
            return super().eventFilter(watched, event)
        kind = event.type()
        if kind in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
            if event.mimeData().hasFormat(MIME_TYPE):
                event.acceptProposedAction()
                return True
        elif kind == QEvent.Type.Drop:
            if event.mimeData().hasFormat(MIME_TYPE):
                self._handle_drop(event)
                return True
        elif self._move_mode and not self._measure_enabled:
            if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                point = event.position()
                return self.begin_drag(*self._display_position(point.x(), point.y()))
            if kind == QEvent.Type.MouseMove and self._drag is not None:
                point = event.position()
                self.drag_to(*self._display_position(point.x(), point.y()))
                return True
            if kind == QEvent.Type.MouseButtonRelease and self._drag is not None:
                self.end_drag()
                return True
        return super().eventFilter(watched, event)

    def _handle_drop(self, event: object) -> None:
        kind = bytes(event.mimeData().data(MIME_TYPE)).decode("utf-8")  # type: ignore[attr-defined]
        point = event.position()  # type: ignore[attr-defined]
        plane = self.screen_to_plane(*self._display_position(point.x(), point.y()))
        event.acceptProposedAction()  # type: ignore[attr-defined]
        if plane is not None:
            self.component_dropped.emit(kind, self._snap(plane[0]), self._snap(plane[1]))

    def close(self) -> None:
        """Release the VTK window."""
        self.plotter.close()
        super().close()
