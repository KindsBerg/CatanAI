from dataclasses import dataclass, field


@dataclass
class Intersection:
    """
    Represents one corner/intersection on the Catan board.

    Settlements/cities are placed here.

    port:
        None = no port
        "generic" = 3:1 port
        "brick", "lumber", "wool", "grain", "ore" = 2:1 specific port
    """

    id: int
    x: float
    y: float
    adjacent_tile_ids: tuple[int, ...]
    owner: int | None = None
    building: str | None = None
    connected_edge_ids: list[int] = field(default_factory=list)
    port: str | None = None

    def is_empty(self) -> bool:
        return self.owner is None and self.building is None

    def __str__(self) -> str:
        tiles = ", ".join(str(tile_id) for tile_id in self.adjacent_tile_ids)

        if self.building is None:
            building_text = "empty"
        else:
            building_text = f"{self.building} owned by Player {self.owner}"

        port_text = "" if self.port is None else f" | port: {self.port}"

        return (
            f"Intersection {self.id:02d}: "
            f"pos ({self.x:6.3f}, {self.y:6.3f}) "
            f"tiles ({tiles}) - {building_text}{port_text}"
        )