"""Layout container: a named set of components with YAML persistence."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

from pnp_simlab.model.components import Component


class Layout(BaseModel):
    """A complete SimLab layout."""

    name: str = "layout"
    seed: int = 1
    camera_render: Literal["2d", "3d"] = "2d"
    components: list[Component] = Field(default_factory=list)

    def save(self, path: Path) -> None:
        """Write the layout as YAML."""
        path.parent.mkdir(parents=True, exist_ok=True)
        text = yaml.safe_dump(self.model_dump(), allow_unicode=True, sort_keys=False)
        path.write_text(text, encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> Layout:
        """Read a layout from YAML."""
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return cls.model_validate(data)

    def by_kind(self, kind: str) -> list[Component]:
        """Return every component of the given kind."""
        return [component for component in self.components if component.kind == kind]

    def first(self, kind: str) -> Component | None:
        """Return the first component of the given kind, or None."""
        for component in self.components:
            if component.kind == kind:
                return component
        return None

    def get(self, component_id: str) -> Component | None:
        """Return the component with the given id, or None."""
        for component in self.components:
            if component.id == component_id:
                return component
        return None
