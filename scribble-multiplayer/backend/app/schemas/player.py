from pydantic import BaseModel, Field
from typing import Literal


class PlayerResponse(BaseModel):
    display_name: str = Field(min_length=2, max_length=20)
    status: Literal["connected", "disconnected", "left"]
    is_host: bool = False