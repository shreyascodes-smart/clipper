"""Shared look catalogue for the preview and automatic exports."""
import re


FONTS = {
    "condensed": ("Impact", "impact.ttf", 102),
    "franklin": ("Franklin Gothic Demi Cond", "FRADMCN.TTF", 94),
    "bodoni": ("Bodoni MT", "BOD_B.TTF", 98),
    "heavy": ("Arial Black", "ariblk.ttf", 86),
    "grotesk": ("Bahnschrift", "bahnschrift.ttf", 85),
    "italic": ("Georgia", "georgiai.ttf", 86),
    "book": ("Baskerville Old Face", "BASKVILL.TTF", 84),
    "classic": ("Garamond", "GARABD.TTF", 84),
    "modern": ("Gill Sans MT", "GIL_____.TTF", 73),
    "hindi": ("Nirmala UI", "Nirmala.ttc", 82),
}


def look(name, typeface, graphic, zoom, tint, layout="center"):
    return dict(name=name,typeface=typeface,graphic=graphic,zoom=zoom,tint=tint,layout=layout)


LOOKS = {
    "podcast": look("Podcast", "condensed", "still", "off", "#FFFFFF"),
    "gold": look("Gold line", "franklin", "line", "glide", "#FFDA68"),
    "portrait": look("Portrait", "bodoni", "rise", "soft", "#FFF0CF", "lower"),
    "drive": look("Drive", "heavy", "snap", "punch", "#FFFFFF"),
    "pulse": look("Pulse", "grotesk", "track", "off", "#A4F7D5"),
    "inset": look("Cinema inset","bodoni","editorial","off","#FFF0CF","preset"),
    "journal": look("Journal", "italic", "frame", "drift", "#FFD5B0", "lower"),
}


def shortlist(value):
    return list(dict.fromkeys(k for k in str(value or "").split(",") if k in LOOKS))


def select_look(pool,text,duration,explanation=""):
    """Prefer steady shots for interviews, faster beats for concise commands."""
    words = text.split()
    rate = len(words)/max(1,duration)
    question = "question and response" in explanation or "?" in text[:160] or "？" in text[:160]
    command = bool(re.match(r"^(stop|don't|start|never|imagine|go|get|listen|कभी|मत)\b",text,re.I))
    personal = bool(re.search(r"\b(remember|childhood|father|mother|lost|fear|afraid|family|alone|pain|बचपन|डर)\b",text,re.I))
    contrast = bool(re.search(r"\b(more than|instead|winning|lesson|realized|learned|never|without|जीत|सीखा)\b",text,re.I))
    scores = {
        "podcast": 3+5*question,
        "gold": 2+4*contrast+3*question,
        "portrait": 2+4*personal+2*(rate<2.2),
        "drive": 1+5*command+3*(duration<=17)-4*question,
        "pulse": 2+4*(rate>3.15)+2*bool(re.search(r"\d",text)),
        "journal": 2+3*(duration>37)+2*personal-2*(rate>3),
    }
    scores["inset"]=2+3*personal
    return max(pool or LOOKS,key=scores.get)


def resolve(options,text,duration,explanation=""):
    """Resolve match fields once. Preserve explicit overrides and legacy clips."""
    if not options.get("looks"):
        return options
    key = select_look(shortlist(options["looks"]),text,duration,explanation)
    preset = LOOKS[key]
    result = {**options,"look_name":preset["name"],"looks":key,"tint":preset["tint"]}
    if result.get("depth","match")=="match":
        result["depth"]="serif" if key=="inset" else "off"
    for field in ("typeface","graphic","zoom","layout"):
        if options.get(field,"match")=="match":
            result[field] = preset[field]
    return result


def catalogue():
    return {"looks":LOOKS,"fonts":{key:{"family":v[0],"size":v[2]} for key,v in FONTS.items()}}
