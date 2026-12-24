"""Optional local asset setup. Run from the repository root with the project venv."""
from pathlib import Path
import shutil
import subprocess
from urllib.request import urlretrieve
from app.core.config import get_settings


def main():
    from huggingface_hub import hf_hub_download
    hf_hub_download("Xenova/modnet","onnx/model.onnx")
    folder = Path(get_settings().DATA_DIR)/"cinema"
    folder.mkdir(parents=True,exist_ok=True)
    target = folder/"air.mp3"
    if not target.exists():
        partial = target.with_suffix(".part")
        urlretrieve("https://cdn.freesound.org/previews/351/351256_2247456-hq.mp3",partial)
        partial.replace(target)
    if not (folder/"impact.wav").exists() and shutil.which("uv"):
        subprocess.run(["uv","tool","run","--from",
                        "earshot @ git+https://github.com/Leonxlnx/earshot@613c86743cc912c1dbbbf7a8c54ac472184b5b05",
                        "earshot","make","cinematic deep bass impact","-o",str(folder/"impact.wav")],check=True)


if __name__ == "__main__":
    main()
