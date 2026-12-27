from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

Source = Literal["measured", "user", "estimated"]
Wall = Literal["back", "front", "left", "right"]
Category = Literal["sofa", "bed", "table", "chair", "wardrobe", "cabinet", "shelf",
                   "lighting", "rug", "decor", "kitchen"]
ROOM_TYPES = ["living", "bedroom", "kitchen", "bathroom", "dining", "office", "children", "studio", "other"]
HEX = r"^#[0-9a-fA-F]{6}$"

class M(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

class Room(M):
    width: float = Field(4.5, ge=1.5, le=20)
    depth: float = Field(4.0, ge=1.5, le=20)
    height: float = Field(2.7, ge=2.0, le=6)
    source: Source = "estimated"

class Opening(M):
    id: str = Field(max_length=40)
    type: Literal["door", "window"]
    wall: Wall
    offset: float = Field(ge=0, le=20)
    width: float = Field(ge=0.3, le=6)
    height: float = Field(ge=0.3, le=4)
    sill: float = Field(0, ge=0, le=3)
    source: Source = "estimated"

class Item(M):
    id: str = Field(max_length=40)
    model: str = Field(max_length=40)
    name: str = Field(max_length=80)
    category: Category
    w: float = Field(gt=0.05, le=8)
    d: float = Field(gt=0.05, le=8)
    h: float = Field(gt=0.005, le=4)
    x: float = Field(ge=-5, le=25)
    z: float = Field(ge=-5, le=25)
    rot: float = Field(0, ge=-360, le=360)
    color: str = Field("#b8b0a4", pattern=HEX)
    material: str = Field("fabric", max_length=30)
    price: float | None = Field(None, ge=0)
    source: Source = "estimated"
    existing: bool = True

class Camera(M):
    name: str = Field(max_length=60)
    pos: list[float] = Field(min_length=3, max_length=3)
    target: list[float] = Field(min_length=3, max_length=3)
    fov: float = Field(55, ge=20, le=100)

class Scene(M):
    room: Room = Field(default_factory=Room)
    wall_color: str = Field("#ece8e1", pattern=HEX)
    floor_color: str = Field("#c8a57c", pattern=HEX)
    openings: list[Opening] = Field(default_factory=list, max_length=20)
    items: list[Item] = Field(default_factory=list, max_length=80)
    cameras: list[Camera] = Field(default_factory=list, max_length=30)

class Credentials(M):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: str = Field(min_length=8, max_length=128)

class ProjectIn(M):
    name: str = Field(min_length=1, max_length=100)
    room_type: str = "living"
    description: str = Field("", max_length=2000)
    scene: Scene | None = None

class ProjectPatch(M):
    name: str | None = Field(None, min_length=1, max_length=100)
    room_type: str | None = None
    description: str | None = Field(None, max_length=2000)
    scene: Scene | None = None
    revision: int | None = None

class Detection(BaseModel):
    """One furniture item as reported by a vision model."""
    name: str = Field(max_length=80)
    category: Category
    bbox: list[float] = Field(min_length=4, max_length=4, description="x1,y1,x2,y2 as 0..1")
    confidence: float = Field(ge=0, le=1)
    width: float = Field(gt=0.05, le=8)
    height: float = Field(gt=0.005, le=4)
    depth: float = Field(gt=0.05, le=8)
    x_ratio: float = Field(0.5, ge=0, le=1)
    z_ratio: float = Field(0.5, ge=0, le=1)
    rotation: float = 0
    material: str = "unknown"
    color: str = Field("#999999", pattern=HEX)

class Analysis(BaseModel):
    room_type: str = "other"
    furniture: list[Detection] = Field(default_factory=list, max_length=60)
    doors: int = 0
    windows: int = 0
    lighting: list[str] = []
    colors: list[str] = []
    materials: list[str] = []
    notes: str = ""
