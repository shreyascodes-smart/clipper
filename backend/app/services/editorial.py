"""Timed typography in a 1080 by 1920 libass composition."""
import re
from pathlib import Path
import os


def compose(segments, start, options, stamp):
    events = []
    serif = "Bodoni MT" if (Path(os.getenv("WINDIR","C:/Windows"))/"Fonts/BOD_R.TTF").exists() else "Times New Roman"
    def draw(a,b,tags,body,layer=1):
        if b-a>.03:
            events.append(f"Dialogue: {layer},{stamp(a)},{stamp(b)},Default,,0,0,0,,{{{tags}}}{body}\n")

    if options.get("inset"):
        window = ("m 116 538 l 964 538 b 1006 538 1040 572 1040 614 "
                  "l 1040 1306 b 1040 1348 1006 1382 964 1382 "
                  "l 116 1382 b 74 1382 40 1348 40 1306 "
                  "l 40 614 b 40 572 74 538 116 538")
        draw(0,options["duration"],rf"\an7\pos(0,0)\iclip({window})\p1\bord0\shad0\c&H000000&",
             "m 0 0 l 1080 0 1080 1920 0 1920",0)
    words = []
    for s in segments:
        for w in s.get("words",[]):
            text = re.sub(r"[{}\\\r\n]","",w["word"]).strip()
            if text and w["end"]>start:
                words.append((max(0,w["start"]-start),w["end"]-start,text))
    if not words:
        return events
    quote = options.get("emphasis","").strip().split()
    begin = next((i for i in range(len(words)) if 4<=len(quote)<=15 and
                  [w[2] for w in words[i:i+len(quote)]]==quote and
                  not quote[-1].endswith("?")),-1)
    groups = []
    for i,w in enumerate(words):
        if (not groups or i in (begin,begin+len(quote) if begin>=0 else -1)
                or len(groups[-1])>=5 or w[0]-words[i-1][1]>.38
                or words[i-1][2].endswith((".",",","?","!","।"))
                or sum(len(t[2])+1 for t in groups[-1])+len(w[2])>24):
            groups.append([])
        groups[-1].append(w)

    def line(a,b,text,y,font,size,kind="",spacing=0):
        if not text:
            return
        # Fit wide capitals before the reveal, including narrow portrait margins.
        units = sum(.36 if c in " Iil.,'!" else .99 if c in "MW" else .72 for c in text)
        size = min(size,int((920-spacing*len(text))/max(1,units)))
        if re.search("[\u0900-\u097f]",text):
            font = "Nirmala UI"
        ms = min(245,max(60,int((b-a)*370)))
        tags = (rf"\an5\fn{font}\fs{size}\b0\i0{kind}\fsp{spacing}\bord0\shad2\4a&H60&"
                rf"\c&HFBF9F4&\move(540,{y+30},540,{y},0,{ms})\fad(48,65)"
                rf"\blur4\fscx96\fscy96\t(0,{ms},\blur0.25\fscx100\fscy100)")
        draw(a,b,tags,text)

    for idx,g in enumerate(groups):
        a = g[0][0]
        b = min(g[-1][1]+.18,groups[idx+1][0][0] if idx+1<len(groups) else g[-1][1]+.18)
        featured = begin>=0 and words[begin][0]<=a<words[begin+len(quote)-1][1]
        tokens = [w[2].strip(" ,.") or w[2] for w in g]
        phrase = " ".join(tokens)
        if b-a<.42 or (not featured and idx%3==1 and not re.search(r"\d",phrase)):
            line(a,b,phrase.upper(),1100,"Arial Black",66,r"\b1",2)
            continue
        def weight(k):
            token = tokens[k]
            return (12*bool(re.search(r"\d",token))+len(token)
                    -10*(token.lower() in "that have there because their with just this when what would about from your let's they're we're it's".split()))
        k = max(range(len(g)),key=weight)
        lead,hero,tail = " ".join(tokens[:k]),tokens[k]," ".join(tokens[k+1:])
        reveal = min(g[k][0],a+.24)
        if featured:
            draw(a,b,r"\an5\pos(540,1234)\p1\bord0\shad0\c&HACD8EF&\fscx0\t(0,280,\fscx100)\fad(60,90)",
                 "m 0 0 l 144 0 144 3 0 3")
        line(a,b,lead.upper(),913,"Arial Black",60,r"\b1",3)
        number = re.fullmatch(r"(\d{1,4})(%?)",hero)
        cinema = options.get("finish") in ("cinema","cinema-dry")
        if cinema and number and b-reveal>.6 and int(number[1])>4:
            for tick in range(8):
                value = round(int(number[1])*(1-(1-tick/7)**3))
                draw(reveal+tick*.05,reveal+(tick+1)*.05,
                     rf"\an5\pos(540,1034)\fn{serif}\fs205\b0\bord0\shad2",str(value)+number[2])
            reveal += .4
        line(reveal,b,hero.upper(),1034,serif,234 if featured else 194)
        if cinema and featured and b-a>.5:
            draw(a,b,r"\an7\pos(322,1210)\p1\bord0\shad0\c&HA9DAFF&\clip(320,1180,321,1250)\t(0,380,\clip(320,1180,780,1250))\fad(20,85)",
                 "m 0 18 b 115 -2 299 -4 436 9 b 285 4 145 7 0 25 l 0 18")
        line(min(a+.34,g[k+1][0]) if tail else a,b,tail,1154,"Times New Roman",99,r"\i1")
    return events
