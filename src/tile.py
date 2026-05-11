from dataclasses import dataclass
from typing import Optional


@dataclass
class Tile:
    """
    Represents one hex tile on the Catan board.

    terrain:
        brick, lumber, wool, grain, ore, desert

    number:
        Dice number for production.
        Desert has no number, so it uses None.
    """

    id: int
    q: int
    r: int
    terrain: str
    number: Optional[int]
    has_robber: bool = False

    def __str__(self) -> str:
        number_text = "-" if self.number is None else str(self.number)
        robber_text = " R" if self.has_robber else ""
        return f"Tile {self.id:02d}: ({self.q:2d}, {self.r:2d}) {self.terrain:7s} {number_text:>2s}{robber_text}"