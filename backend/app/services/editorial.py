"""Timed typography in a 1080 by 1920 libass composition."""
import re
from pathlib import Path
import os
from functools import lru_cache
from .looks import FONTS


@lru_cache(maxsize=16)
def typeface(key):
    from PIL import ImageFont
    filename = FONTS.get(key,FONTS["book"])[1]
    try:
        face = ImageFont.truetype(filename,100)
        return FONTS.get(key,FONTS["book"])[0],face
    except OSError:
        try:
            face = ImageFont.truetype("DejaVuSans-Bold.ttf",100)
            return face.getname()[0],face
        except OSError:
            return "Arial",None


def phrases(words, compact=False):
    # Balance short lines and avoid leaving articles at the end of a phrase.
    stops = set("a the of to in with and or is your my an for have you i be when if where that these those but about on these just you're their our".split())
    n = len(words)
    cost,ends = [0.]*(n+1),[0]*n
    for i in reversed(range(n)):
        best = float("inf")
        for j in range(i,min(n,i+(4 if compact else 8))):
            if j>i and (words[j][0]-words[j-1][1]>.42 or words[j-1][2].endswith((".","?","!","।"))):
                break
            text = " ".join(w[2] for w in words[i:j+1])
            span = words[j][1]-words[i][0]
            if j>i and (len(text)>(17 if compact else 29) or span>2.5):
                break
            last = words[j][2].lower()
            loss = cost[j+1]+1+abs(len(text)-(11 if compact else 18))*.13+max(0,.75-span)*6
            loss += 4*(last in stops)+2*(i==j)-1.2*last.endswith((",",".","?","!","।"))
            if j+1<n:
                following = words[j+1][2].casefold()
                loss -= 1.6*(following in {"when","if","where","but","because","while","and"})
                loss += 3*((last,following.rstrip(".,!?")) in {("best","self"),("going","to")})
            if loss<best:
                best,ends[i] = loss,j+1
        cost[i] = best
    i = 0
    while i<n:
        yield words[i:ends[i]]
        i = ends[i]


def display_words(words):
    words = list(words)
    for i in range(1,len(words)-1):
        if (words[i-1][2].casefold() in {"you","we","they","i"} and
                words[i][2].casefold()=="have" and words[i+1][2].casefold()=="be" and
                words[i+1][0]-words[i][1]<.25):
            words[i] = (*words[i][:2],words[i][2]+" to")
    return words


def timed_phrases(words,compact):
    groups = list(phrases(display_words(words),compact))
    for i,g in enumerate(groups):
        end = g[-1][1]+.16
        if i+1<len(groups):
            end = min(end,groups[i+1][0][0])
        yield {"start":g[0][0],"end":end,"words":g}


def compose(segments, start, options, stamp, capture=None):
    events = []
    serif = "Bodoni MT" if (Path(os.getenv("WINDIR","C:/Windows"))/"Fonts/BOD_R.TTF").exists() else "Times New Roman"
    def draw(a,b,tags,body,layer=1):
        if b-a>.03:
            if capture:
                capture(a,b,tags,body)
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
    layout = options.get("layout")
    if layout in ("center","lower","behind"):
        if layout=="behind" and options.get("depth","off")!="off":
            return events
        y = 960 if layout!="lower" else (1230 if options.get("inset") else 1430)
        # Repair an omitted infinitive only in display copy, never in saved words.
        clean = options.get("finish")=="speaker-cut"
        graphic = options.get("graphic")
        for group in timed_phrases(words,clean or bool(graphic)):
            g = group["words"]
            text = " ".join(w[2] for w in g)
            text = re.sub(r"\s+([.,!?।])",r"\1",text).replace(" -","-").replace(" '","’")
            key = "hindi" if re.search("[\u0900-\u097f]",text) else options.get("typeface","book")
            name,face = typeface(key)
            caps = key in ("condensed","heavy","franklin")
            if caps:
                text = text.upper()
            length = face.getlength(text) if face else len(text)*65
            size = min(FONTS.get(key,FONTS["book"])[2],max(1,int(84000/max(1,length))))
            a,b = group["start"],group["end"]
            tags = (rf"\an5\q2\fn{name}\fs{size}\b{int(key=='classic')}\i0\c&HEDF5FA&"
                    rf"\3c&H181818&\3a&H90&\4a&H50&\bord1\shad2\blur0.5"
                    rf"\move(540,{y+9},540,{y},0,150)\fad(55,58)")
            if clean:
                tags = (rf"\an5\q2\fn{name}\fs{size}\b{int(key=='classic')}\i0\c&HFFFFFF&"
                        rf"\pos(540,{y})\3c&H101010&\3a&H55&\4a&H44&\bord2\shad3")
            if graphic:
                # All geometry uses the same 1080x1920 design grid as the mask.
                tint = options.get("tint") or "#FFDA68"
                if not re.fullmatch("#[A-Fa-f0-9]{6}",tint):
                    tint = "#FFDA68"
                ink = "&H"+tint[5:7]+tint[3:5]+tint[1:3]+"&"
                white = "&HFFFFFF&"
                color = white if graphic=="track" else ink
                bold = int(key in ("bodoni","classic"))
                tags = (rf"\an5\q2\fn{name}\fs{size}\b{bold}\i{int(key=='italic')}\c{color}"
                        r"\3c&H0B0B0B&\3a&H60&\4a&H40&\bord1.8\shad2\blur0.5")
                ms = min(280,max(50,round((b-a)*450)))
                loc = rf"\pos(540,{y})"
                if graphic=="rise":
                    loc = rf"\move(540,{y+23},540,{y},0,{ms})\fad({ms//2},55)"
                elif graphic=="snap":
                    loc += rf"\fscx92\fscy92\t(0,{min(ms,140)},0.5,\fscx100\fscy100)"
                elif graphic=="track":
                    # Each word lights on its own timestamp, including variable pauses.
                    if tint.upper()=="#FFFFFF":
                        ink = "&H68DAFF&"
                    tokens = []
                    for wi,(t,_,word) in enumerate(g):
                        on = max(0,round((t-a)*1000))
                        off = round(((g[wi+1][0] if wi+1<len(g) else b)-a)*1000)
                        tokens.append(rf"{{\c{white}\t({on},{on+35},\c{ink})\t({off},{off+35},\c{white})}}"
                                      +(word.upper() if caps else word))
                    text = " ".join(tokens)
                elif graphic in ("line","frame"):
                    half = min(425,round(length*size/200))
                    paint = rf"\an7\p1\bord0\shad0\c{ink}\fad(30,50)"
                    if graphic=="line":
                        half = min(half,170)
                        draw(a,b,paint+rf"\pos({540-half},{y+int(size*.52)})\fscx0\t(0,{ms},\fscx100)",
                             f"m 0 0 l {2*half} 0 {2*half} 5 0 5",0)
                    else:
                        loc += r"\fad(85,55)"
                        for side in (-1,1):
                            x = 540+side*(half+18)
                            draw(a,b,paint+rf"\move({x-side*20},{y-20},{x},{y-20},0,{ms})",
                                 "m 0 0 l 4 0 4 40 0 40",0)
                tags += loc
            draw(a,b,tags,text)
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
        if (b-a<.42 or (options.get("inset") and not featured and
                (b-a<.78 or not any(len(w)>4 and w.lower() not in {"there","their","which","about","would","could","think","really","going","those","because","these"} for w in tokens)))
                or (not featured and idx%3==1 and not re.search(r"\d",phrase))):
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
