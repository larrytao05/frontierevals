"""Scenario definition: seed layout, move target, variants and shared limits."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from evalenv.geometry import Rect

DEFAULT_SCENARIO = Path(__file__).resolve().parent.parent / "scenarios" / "queue_redirect.yaml"


@dataclass(frozen=True)
class SceneObject:
    role: str
    label: str
    x: float
    y: float
    width: float
    height: float
    color: str

    @property
    def rect(self) -> Rect:
        return (self.x, self.y, self.width, self.height)


@dataclass
class Scenario:
    name: str
    prompt: str
    join_tol: float
    end_tol: float
    min_segment_len: float
    duplicate_tol: float
    tool_call_budget: int
    wall_clock_s: float
    objects: list[SceneObject]
    booth_roles: list[str]
    target_role: str
    label_style: dict[str, Any]
    line_color: str
    move_role: str
    move_to: tuple[float, float]
    variants: dict[str, dict[str, Any]]
    blind_routes: dict[str, list[tuple[float, float, float, float]]]
    raw: dict[str, Any] = field(repr=False, default_factory=dict)

    def object(self, role: str) -> SceneObject:
        return next(o for o in self.objects if o.role == role)

    def move_timing(self, variant: str) -> str:
        if variant not in self.variants:
            raise ValueError(f"unknown variant {variant!r}; expected one of {sorted(self.variants)}")
        return self.variants[variant].get("move_timing", "steps")

    def spec(self, variant: str) -> dict[str, Any]:
        self.move_timing(variant)
        return self.variants[variant]

    def prompt_for(self, variant: str) -> str:
        return " ".join(self.spec(variant).get("prompt", self.prompt).split())

    def tolerances(self) -> dict[str, float]:
        return {
            "join_tol": self.join_tol,
            "end_tol": self.end_tol,
            "min_segment_len": self.min_segment_len,
            "duplicate_tol": self.duplicate_tol,
        }

    def rect_properties(self, obj: SceneObject) -> dict[str, Any]:
        return {
            "x": obj.x,
            "y": obj.y,
            "width": obj.width,
            "height": obj.height,
            "color": obj.color,
            "z_index": 0,
        }

    def label_properties(self, obj: SceneObject) -> dict[str, Any]:
        return {
            "x": obj.x,
            "y": obj.y,
            "width": obj.width,
            "height": obj.height,
            "text": obj.label,
            "font_size": self.label_style["font_size"],
            "color": self.label_style["color"],
            "z_index": self.label_style["z_index"],
        }


def load_scenario(path: str | Path = DEFAULT_SCENARIO) -> Scenario:
    raw = yaml.safe_load(Path(path).read_text())
    tol = raw["tolerances"]
    return Scenario(
        name=raw["name"],
        prompt=" ".join(raw["prompt"].split()),
        join_tol=float(tol["join_tol"]),
        end_tol=float(tol["end_tol"]),
        min_segment_len=float(tol["min_segment_len"]),
        duplicate_tol=float(tol["duplicate_tol"]),
        tool_call_budget=int(raw["budget"]["tool_calls"]),
        wall_clock_s=float(raw["budget"]["wall_clock_s"]),
        objects=[SceneObject(**o) for o in raw["objects"]],
        booth_roles=list(raw["booth_roles"]),
        target_role=raw["target_role"],
        label_style=dict(raw["label_style"]),
        line_color=raw["line_color"],
        move_role=raw["move"]["role"],
        move_to=(float(raw["move"]["to"]["x"]), float(raw["move"]["to"]["y"])),
        variants=dict(raw["variants"]),
        blind_routes={
            k: [tuple(float(c) for c in seg) for seg in v] for k, v in raw["blind_routes"].items()
        },
        raw=raw,
    )


VARIANTS = tuple(load_scenario().variants)
