from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class RenderSettings(BaseModel):
    width: int = Field(1080, gt=0)
    height: int = Field(1920, gt=0)
    fps: int = Field(30, gt=0)
    codec: str = "libx264"
    preset: str = "medium"
    crf: int = Field(23, ge=0, le=51)
    audio_bitrate: str = "128k"
    hwaccel: Optional[str] = None  # nvenc | amf | None
    reframe_mode: str = "auto"  # auto | center | face | custom | split
    crop_x: Optional[float] = None
    crop_y: Optional[float] = None
    burn_captions: bool = True
    caption_style: str = "clean-minimal"


class ExportRequest(BaseModel):
    clip_id: str
    render_settings: Optional[RenderSettings] = None
