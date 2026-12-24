"""Use the optional isolated GPU runtime before any consumer imports ONNX."""
import sys
from pathlib import Path

_runtime = Path(sys.prefix)/"ortgpu"
if (_runtime/"onnxruntime").is_dir():
    sys.path.insert(0,str(_runtime))
