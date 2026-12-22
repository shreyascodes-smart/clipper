"""Optional local asset setup. Run from the repository root with the project venv."""
from pathlib import Path
import shutil
import subprocess
from urllib.request import urlretrieve
from huggingface_hub import hf_hub_download
from app.core.config import get_settings


def main():
    folder = Path(get_settings().DATA_DIR)/"cinema"
    folder.mkdir(parents=True,exist_ok=True)
    urls = {f"{key}.mp4":f"https://videos.pexels.com/video-files/{key}/{key}-hd_1920_1080_25fps.mp4"
            for key in ("4859452","4920823","9489831")}
    urls["air.mp3"] = "https://cdn.freesound.org/previews/351/351256_2247456-hq.mp3"
    for name,url in urls.items():
        target = folder/name
        if not target.exists():
            partial = target.with_suffix(".part")
            urlretrieve(url,partial)
            partial.replace(target)
    hf_hub_download("Xenova/modnet","onnx/model_quantized.onnx")
    if not (folder/"impact.wav").exists() and shutil.which("uv"):
        subprocess.run(["uv","tool","run","--from",
                        "earshot @ git+https://github.com/Leonxlnx/earshot@613c86743cc912c1dbbbf7a8c54ac472184b5b05",
                        "earshot","make","cinematic deep bass impact","-o",str(folder/"impact.wav")],check=True)


if __name__ == "__main__":
    main()
