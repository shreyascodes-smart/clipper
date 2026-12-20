"""Write an optional preview. Only --online sends text to Edge."""
import argparse
import asyncio
import uuid
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("text")
parser.add_argument("--output", type=Path)
parser.add_argument("--online", action="store_true")
parser.add_argument("--voice")
parser.add_argument("--rate", type=int, default=0)
parser.add_argument("--pitch", type=int, default=0)
parser.add_argument("--volume", type=int, default=100)
args = parser.parse_args()
output = args.output or Path(__file__).parent / "data" / (uuid.uuid4().hex + (".mp3" if args.online else ".wav"))
output.parent.mkdir(exist_ok=True)
if args.online:
    import edge_tts
    speech = edge_tts.Communicate(args.text, args.voice or "en-US-AriaNeural",
        rate=f"{args.rate:+d}%", volume=f"{args.volume-100:+d}%", pitch=f"{args.pitch:+d}Hz")
    asyncio.run(speech.save(str(output)))
else:
    import pyttsx3
    engine = pyttsx3.init()
    if args.voice:
        engine.setProperty("voice", args.voice)
    engine.setProperty("volume", args.volume/100)
    engine.setProperty("rate", round(170*(1+args.rate/100)))
    engine.save_to_file(args.text, str(output))
    engine.runAndWait()
if not output.exists() or output.stat().st_size < 100:
    raise RuntimeError("No narration generated. Check your voice and speech engine.")
print(output)
