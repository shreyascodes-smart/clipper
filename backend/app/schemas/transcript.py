from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class WordSegment(BaseModel):
    word: str
    start: float
    end: float
    speaker: Optional[str] = None
    confidence: Optional[float] = None


class TranscriptSegment(BaseModel):
    id: str
    text: str
    start: float
    end: float
    speaker: Optional[str] = None
    words: List[WordSegment] = []
    style: Optional[str] = None
    highlight: bool = False
    animation: Optional[str] = None


class TranscriptUpdate(BaseModel):
    segments: List[TranscriptSegment]
