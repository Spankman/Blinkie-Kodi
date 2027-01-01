"""Native Kodi silk renderer adapted from Monty's registered-colour parser.
No dependencies, network calls or fictional fallback artwork.
"""
import math
import re
import struct
import zlib

def _rgba(c):
    return bytes.fromhex(c.lstrip('#')) + b'\xff' if c else b'\x00'*4

class Canvas:
    def __init__(self, size, colour=None):
        self.w,self.h=size
        self.pixels=bytearray(_rgba(colour)*(self.w*self.h))
    def _set(self,x,y,c):
        if 0<=x<self.w and 0<=y<self.h:
            i=(y*self.w+x)*4
            self.pixels[i:i+4]=c
    def polygon(self, points, fill):
        c=_rgba(fill)
        for y in range(max(0,math.floor(min(p[1] for p in points))),min(self.h,math.ceil(max(p[1] for p in points))+1)):
            yy=y+.5
            xs=sorted(a[0]+(yy-a[1])*(b[0]-a[0])/(b[1]-a[1]) for a,b in zip(points,points[1:]+points[:1]) if (a[1]<=yy<b[1] or b[1]<=yy<a[1]))
            for lo,hi in zip(xs[::2],xs[1::2]):
                for x in range(max(0,math.ceil(lo-.5)),min(self.w,math.ceil(hi-.5))):
                    self._set(x,y,c)
    def rectangle(self, box, fill):
        x,y,X,Y=box
        self.polygon([(x,y),(X,y),(X,Y),(x,Y)],fill)
    def ellipse(self, box, fill):
        x,y,X,Y=box
        self.polygon([((x+X)/2+(X-x)/2*math.cos(i*math.pi/20),(y+Y)/2+(Y-y)/2*math.sin(i*math.pi/20)) for i in range(40)],fill)
    def line(self,points,fill,width):
        c=_rgba(fill)
        for a,b in zip(points,points[1:]):
            n=max(1,math.ceil(math.hypot(b[0]-a[0],b[1]-a[1])))
            for i in range(n+1):
                x=round(a[0]+(b[0]-a[0])*i/n);y=round(a[1]+(b[1]-a[1])*i/n)
                for dx in range(-width//2+1,width//2+1):
                    for dy in range(-width//2+1,width//2+1):
                        self._set(x+dx,y+dy,c)

    def png(self):
        def chunk(kind,data):
            return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
        scan=b''.join(b'\x00'+self.pixels[i:i+self.w*4] for i in range(0,len(self.pixels),self.w*4))
        return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',self.w,self.h,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(scan))+chunk(b'IEND',b'')

# ---- reading the words -------------------------------------------------------------------------------------------
COLOURS = {k: v for v, names in {
    '#1f4fc4': 'royal blue', '#14234f': 'navy blue|navy|deep navy|deep navy blue|midnight blue|dark navy|dark navy blue', '#14307a': 'dark blue|deep blue',
    '#8cc8f0': 'light blue|lt blue|baby blue|powder blue', '#a9d4f2': 'pale blue', '#6fb8ee': 'sky blue|sky', '#9fd3c7': 'cambridge blue|duck egg blue', '#14708c': 'peacock blue|petrol blue',
    '#2156c9': 'blue|medium blue|mid blue|cobalt blue|cobalt', '#3a5f8f': 'denim blue|denim|steel blue', '#35307f': 'indigo',
    '#3b7bff': 'electric blue|bright blue|fluorescent blue', '#0c4a2b': 'dark green|bottle green|forest green|british racing green|racing green',
    '#0a9a57': 'emerald green|emerald|jade', '#8fd62a': 'lime green|lime|bright green|fluorescent green|dayglo green',
    '#a8dcae': 'pale green|light green|mint green|mint|lt green', '#13803d': 'green|medium green|mid green', '#6cb52d': 'apple green',
    '#6b7a2a': 'olive green|olive', '#6f1526': 'maroon|claret|dark red|deep red', '#6b1230': 'burgundy|wine', '#d3202a': 'red|bright red|medium red|ruby red|ruby',
    '#e0281f': 'scarlet', '#a3211f': 'firebrick|brick red', '#d81e6e': 'cerise|fuchsia|fuschia', '#a50b5e': 'jazzberry jam|jazzberry|raspberry',
    '#d11a8b': 'magenta', '#9f2b46': 'amaranth|crimson', '#f58fb5': 'pink|medium pink', '#f9bfd3': 'light pink|pale pink|baby pink|lt pink',
    '#ef3f95': 'hot pink|bright pink|fluorescent pink|dayglo pink|shocking pink|dark pink', '#e0708f': 'rose|dusty pink|old rose|salmon|salmon pink|coral|watermelon',
    '#5f2a91': 'purple|dark purple|royal purple|medium purple', '#b48ad0': 'mauve|light purple|heliotrope', '#c6a5dd': 'lilac|lavender|pale purple',
    '#6b3fa0': 'violet', '#f07c1c': 'orange|dark orange|medium orange', '#ff7a1a': 'bright orange|fluorescent orange|dayglo orange|tangerine',
    '#f8b27a': 'apricot|peach|light orange|pale orange|sherbet', '#e0a92a': 'gold|old gold|dark gold|metallic gold', '#f9dc2b': 'yellow|medium yellow|dark yellow',
    '#ffc93c': 'sunglow', '#fbee7a': 'light yellow|pale yellow|lemon|primrose', '#f4ff2b': 'fluorescent yellow|dayglo yellow|bright yellow',
    '#f1efe6': 'pearl|pearl white|off white', '#f5ecc8': 'cream|ivory', '#c9a878': 'fawn|beige|sand', '#b98a56': 'tan|light brown', '#68402a': 'brown|chocolate|dark brown',
    '#a65a2a': 'copper|rust|bronze', '#bcc2c9': 'silver|sliver', '#8d9399': 'grey|gray|medium grey|medium gray|steely grey|steel grey', '#55595e': 'dark grey|dark gray|charcoal',
    '#c9cdd1': 'light grey|light gray|pale grey', '#35c6c6': 'aqua|cyan|aquamarine', '#20b5b0': 'turquoise', '#137c7c': 'teal', '#161616': 'black',
    '#ffffff': 'white'}.items() for k in names.split('|')}
COLOUR = re.compile(r'\b(' + '|'.join(sorted(map(re.escape, COLOURS), key=len, reverse=True)) + r')\b')
# first match wins; the order matters (a "diamond band" is a band, "crossed sashes" are not a sash)
PATTERNS = [(name, re.compile(rule)) for name, rule in (
    ('thirds', r'\bthirds?\b'), ('tartan', r'\btartan|harlequin|camouflage|tiger|leopard|paisley\b'),
    ('zigzag', r'\bzig ?zag'), ('inverted', r'\binverted (?:chevrons?|vee|v)\b'), ('sashes', r'\bcross(?:ed)? (?:sash(?:es)?|belts?|bands?)\b|\bsashes crossed\b'),
    ('lorraine', r'\bcross (?:of )?lorraine\b|\blorraine\b'), ('maltese', r'\bmaltese(?: cross(?:es)?)?\b'), ('southern', r'\bsouthern cross\b'),
    ('checkquarters', r'\bcheck(?:s|ed|ered)? quarter(?:s|ed)\b'),
    ('sash', r'\bsash(?:es)?\b'), ('chevrons', r'\bchevrons\b'), ('chevron', r'\bchevron\b'), ('vee', r'\bv(?:ees?)?\b'),
    ('hoops', r'\bhoop(?:s|ed)\b|\bhorizontal strip\w*'), ('diagonal', r'\bdiagonal\w* strip\w*'), ('checks', r'\bcheck(?:s|ed|ers?|ered)?\b|\bchequ\w+'),
    ('armbands', r'\b(?:armbands?|armlets?|arm bands?)\b'), ('cuffs', r'\bcuffs?\b'),
    ('band', r'\bbands?\b|\bhoop\b|\bbelt\b'), ('diamondstripe', r'\bdiamond strip\w*'), ('stripes', r'\bstrip(?:es|ed)\b|\bpinstripe\w*'), ('stripe', r'\bstripe?\b|\bpanel\b'),
    ('halves', r'\bhal(?:f|ves|ved)\b'), ('quarters', r'\bquarter(?:s|ed)?\b|\bqtd\b'), ('braces', r'\bbraces\b'),
    ('epaulettes', r'\bepaul\w+'), ('yoke', r'\byoke\b|\bshoulders\b'), ('diabolo', r'\bdiab(?:olo|lo)s?\b|\bhourglass\b'),
    ('stars', r'\bstars\b|\bstarred\b'), ('star', r'\bstar\b'), ('diamonds', r'\bdiamonds\b|\bdiamond$'), ('diamond', r'\bdiamond\b'),
    ('spots', r'\b(?:spots|spotted|dots|polka ?dots|polka|circles|discs|balls|pois)\b'), ('ball', r'\b(?:spot|disc|ball|circle|dot)\b'), ('triangle', r'\btriangles?\b'),
    ('crosses', r'\bcrosses\b'), ('cross', r'\bcross\b'),
    ('emblem', r'\b(?:logo|motif|emblem|horse|horsehead|head|heart|hearts|horseshoes?|leaf|clover|shamrocks?|crown|fleur|lightning|'
               r'bolts?|flames?|ferns?|fernleaf|club|clubs|crescent|arrows?|hexagon|feathers?|thistle|diamond frame|frame|swan|dog|dragon|wings?|'
               r'clovers|hearts|spades?|moon|boomerang|map|omega|sun|shield|anchor|initials?|letters?|crest|monogram|kangaroo|tree|flower|rose|bird|eagle|lion)\b'))]
AREAS = re.compile(r'\b(sleeves?|caps?)\b')
IGNORE = re.compile(r"\b(?:and|with|on|of|de|lys|the|a|in|to|down|front|back|body|both|large|small|big|wide|narrow|thin|thick|one|two|three|four|five|six|seven|"
                    r"eight|double|triple|single|trois|multiple|multi|right|left|centre|center|central|upper|lower|top|bottom|sleeved?|sleeves|caps?|arms?|stylised|"
                    r"stylized|solid|plain|horizontal|vertical|diagonal|large|round|lined|outlined|edged|trim|trimmed|racing|diamond|star|cross|seams?|collar|"
                    r"braid|piping|pom|poms|pompom|pom-pom|peak|tassel|all|new|f|b|\d+)\b|[^a-z]")
SKIP = re.compile(r'\b(?:seams?|collar|braid|piping|pom|pom-?pom|buttons?)\b')


def _pieces(segment):
    """Split "HOOPED SLEEVES AND CAP" but keep "RED AND WHITE QUARTERED CAP" whole."""
    out, held = [], ''
    for part in re.split(r'\s*(?:\band\b|&)\s*', segment):
        part = (held + ' ' + part).strip()
        held = ''
        if part and not AREAS.search(part) and not _pattern(part) and COLOUR.sub('', part).strip() == '':
            held = part
            continue
        if part:
            out.append(part)
    return out + ([held] if held else [])


def _pattern(text):
    return next((name for name, rule in PATTERNS if rule.search(COLOUR.sub(' ', text))), None)


def _logo(found):
    lead = re.match(r'\s*(?:' + COLOUR.pattern + r'\s*(?:and|&)?\s*)+', found[2])
    return f"{found[1]} {' '.join(COLOUR.findall(lead[0])[:1]) if lead else ''} logo"


def read(words):
    """{'body','sleeve','cap','peak', '<area>_marks': [(pattern, colour)]} or None when the words cannot be drawn honestly."""
    text = re.sub(r'\([^)]*\)', ' ', str(words or '').lower()).replace('.', ' ').replace(';', ',')
    # A named logo ("BLACK BRISBOURNE RACING LOGO"): only its leading colour matters for the small emblem drawn.
    text = re.sub(r'(^|,)([^,]*?)\blogos?\b', _logo, text)
    text = re.sub(r'\bsleeves?\s*,\s*(?=caps?\b)', 'sleeves and ', re.sub(r'\bwith\b', ',', text))
    segments = [' '.join(x.split()) for x in text.split(',') if x.strip()]
    first = COLOUR.findall(segments[0]) if segments else []
    if not first:
        return None
    out = dict(body=COLOURS[first[0]], sleeve=None, cap=None, peak=None, body_marks=[], sleeve_marks=[], cap_marks=[])
    accent, area, pending, last = None, 'body', None, (None, None, None)     # last = pattern, colour, base to repeat
    for index, segment in enumerate(segments):
        pieces = [segment] if index == 0 and not AREAS.search(segment) else _pieces(segment)
        for number, piece in enumerate(pieces):
            found = [COLOURS[c] for c in COLOUR.findall(piece)]
            areas = ['cap' if a.startswith('cap') else 'sleeve' for a in AREAS.findall(piece)]
            mark = _pattern(piece)
            left = COLOUR.sub(' ', piece)
            for _, rule in PATTERNS:
                left = rule.sub(' ', left)
            if IGNORE.sub(' ', left).strip() or mark in ('thirds', 'tartan'):
                return None
            if 'peak' in piece and 'cap' not in areas:
                out['peak'] = found[0] if found else out['peak']
                continue
            if SKIP.search(piece) and not mark and not areas:
                continue
            if index == 0 and number == 0 and not areas:
                if mark:
                    accent = found[1] if len(found) > 1 else None
                    out['body_marks'].append([mark, accent])
                elif len(found) > 1:
                    return None
                last = (None, found[0], None)
                continue
            if not areas and not mark:
                if found:
                    pending = found[-1]
                continue
            targets = areas or (['sleeve'] if mark in ('armbands', 'cuffs') else [area])
            inherit = bool(areas) and not found and not mark and number > 0
            if inherit:
                mark, colour = last[0], last[1]      # "hooped sleeves and cap" repeats; "star and sleeves" is plain
            else:
                colour = found[-1] if found else None
            for target in targets:
                base = out[target] if target == 'body' else out[target] or out['body']
                if pending:
                    base = pending
                elif inherit and mark:
                    base = last[2] or base
                if mark:
                    if len(found) > 1:
                        base, colour = found[0], found[-1]
                    paint = colour or accent
                    if paint is None or paint == base:
                        paint = next((c for c in (accent, out['body'], '#ffffff', '#161616') if c and c != base), None)
                    if target != 'body':
                        out[target] = base
                    out[target + '_marks'].append([mark, paint] + (found[:1] if mark == 'checkquarters' and len(found) > 1 else []))
                    if target == 'body':
                        accent = accent or paint
                else:
                    solid = colour or (last[1] if last[1] else accent) or out['body']
                    out[target] = solid
                    out[target + '_marks'] = []
                area = target if areas else area
            pending = None
            shown = colour or (out[targets[-1] + '_marks'][-1][1] if mark else None)
            last = (mark if areas else None, shown or last[1], found[0] if mark and len(found) > 1 else last[2] if inherit else None)
    for target in ('sleeve', 'cap'):
        out[target] = out[target] or out['body']
    for mark in out['body_marks']:
        mark[1] = mark[1] or '#ffffff'
    return out


def _star(draw, x, y, r, fill):
    draw.polygon([(x + (r if i % 2 == 0 else r * .42) * math.sin(i * math.pi / 5),
                   y - (r if i % 2 == 0 else r * .42) * math.cos(i * math.pi / 5)) for i in range(10)], fill=fill)


def _cross(draw, x, y, r, fill):
    k = r * .3
    draw.rectangle((x - k, y - r, x + k, y + r), fill=fill)
    draw.rectangle((x - r, y - k, x + r, y + k), fill=fill)


def _paint(size, box, base, marks, small=False):
    image = Canvas(size, base)
    d = image
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    for mark, c, *more in marks:
        if mark == 'halves':
            d.rectangle((cx, y0, x1, y1), fill=c)
        elif mark == 'quarters':
            d.rectangle((cx, y0, x1, cy), fill=c)
            d.rectangle((x0, cy, cx, y1), fill=c)
        elif mark == 'checkquarters':          # two opposite quarters checked, the other two plain
            for left, top in ((cx, y0), (x0, cy)):
                for i in range(2):
                    for j in range(3):
                        if (i + j) % 2 == 0 or more:
                            a, b = left + w * i / 4, top + h * j / 6
                            d.rectangle((a, b, a + w / 4, b + h / 6), fill=c if (i + j) % 2 == 0 else more[0])
        elif mark == 'maltese':                # four arms flaring outwards, each with a notched end
            r = min(w, h) * .44
            for turn in range(4):
                sin, cos = ((0, 1), (1, 0), (0, -1), (-1, 0))[turn]
                arm = [(0, 0), (-.58, -1), (0, -.68), (.58, -1)]
                d.polygon([(cx + r * (x * cos - y * sin), cy + r * (x * sin + y * cos)) for x, y in arm], fill=c)
            d.rectangle((cx - r * .12, cy - r * .12, cx + r * .12, cy + r * .12), fill=c)
        elif mark == 'lorraine':               # one upright, two bars, the top one shorter
            r = min(w * .8, h) * .5
            for box in ((-.15, -1.1, .15, 1.1), (-.5, -.72, .5, -.44), (-.85, -.14, .85, .16)):
                d.rectangle([centre + r * v for centre, v in zip((cx, cy, cx, cy), box)], fill=c)
        elif mark == 'southern':
            for fx, fy, size_ in ((.5, .2, 1), (.24, .42, 1), (.76, .36, 1), (.62, .55, .6), (.5, .76, 1)):
                _star(d, x0 + w * fx, y0 + h * fy, min(w, h) * .15 * size_, c)
        elif mark == 'cross':
            _cross(d, cx, cy, min(w, h) * .4, c)
        elif mark in ('sash', 'sashes'):
            k = w * .24
            d.polygon([(x0, y0), (x0 + k, y0), (x1, y1 - k), (x1, y1), (x1 - k, y1), (x0, y0 + k)], fill=c)
            if mark == 'sashes':
                d.polygon([(x1, y0), (x1 - k, y0), (x0, y1 - k), (x0, y1), (x0 + k, y1), (x1, y0 + k)], fill=c)
        elif mark == 'hoops':
            for i in (1, 3, 5):
                d.rectangle((x0, y0 + h * i / 7, x1, y0 + h * (i + 1) / 7), fill=c)
        elif mark == 'armbands':
            d.rectangle((x0, y0 + h * .42, x1, y0 + h * .64), fill=c)
        elif mark == 'cuffs':
            d.rectangle((x0, y0 + h * .78, x1, y1), fill=c)
        elif mark == 'stripes':
            for i in (1, 3, 5):
                d.rectangle((x0 + w * i / 7, y0, x0 + w * (i + 1) / 7, y1), fill=c)
        elif mark == 'stripe':
            d.rectangle((x0 + w * .38, y0, x0 + w * .62, y1), fill=c)
        elif mark == 'diagonal':
            for i in range(-3, 6, 2):
                d.polygon([(x0 + w * i / 4, y1), (x0 + w * (i + 1) / 4, y1), (x0 + w * (i + 1) / 4 + h * .5, y0), (x0 + w * i / 4 + h * .5, y0)], fill=c)
        elif mark == 'band':
            d.rectangle((x0, y0 + h * .4, x1, y0 + h * .62), fill=c)
        elif mark in ('chevron', 'chevrons', 'inverted', 'vee'):
            k, rise = h * .18, h * .3
            for start in {'chevrons': (.02, .36, .7), 'chevron': (.3,), 'inverted': (.3,), 'vee': (.06,)}[mark]:
                top = y0 + h * start
                side, mid = (top, top + rise) if mark != 'inverted' else (top + rise, top)
                d.polygon([(x0, side), (cx, mid), (x1, side), (x1, side + k), (cx, mid + k), (x0, side + k)], fill=c)
        elif mark == 'zigzag':
            top, k, n = y0 + h * .36, h * .2, 4
            upper = [(x0 + w * i / n, top + (k * .8 if i % 2 else 0)) for i in range(n + 1)]
            d.polygon(upper + [(x, y + k) for x, y in reversed(upper)], fill=c)
        elif mark == 'braces':
            for f in (.2, .67):
                d.rectangle((x0 + w * f, y0, x0 + w * (f + .14), y1), fill=c)
        elif mark == 'epaulettes':
            d.polygon([(x0, y0), (x0 + w * .36, y0), (x0, y0 + h * .28)], fill=c)
            d.polygon([(x1, y0), (x1 - w * .36, y0), (x1, y0 + h * .28)], fill=c)
        elif mark == 'yoke':
            d.rectangle((x0, y0, x1, y0 + h * .3), fill=c)
        elif mark == 'checks':
            nx, ny = (3, 3) if small else (4, 6)
            for i in range(nx):
                for j in range(ny):
                    if (i + j) % 2:
                        d.rectangle((x0 + w * i / nx, y0 + h * j / ny, x0 + w * (i + 1) / nx, y0 + h * (j + 1) / ny), fill=c)
        elif mark == 'diabolo':
            d.polygon([(x0, y0), (x1, y0), (cx, cy)], fill=c)
            d.polygon([(x0, y1), (x1, y1), (cx, cy)], fill=c)
        elif mark in ('spots', 'stars', 'diamonds', 'crosses'):
            columns, rows = ((.28, .72), 3) if not small else ((.5,), 3)
            r = w * (.13 if not small else .2)
            for j in range(rows):
                for f in columns:
                    x, y = x0 + w * f, y0 + h * (.18 + .32 * j)
                    if mark == 'spots':
                        d.ellipse((x - r, y - r, x + r, y + r), fill=c)
                    elif mark == 'stars':
                        _star(d, x, y, r * 1.35, c)
                    elif mark == 'crosses':
                        _cross(d, x, y, r * 1.25, c)
                    else:
                        d.polygon([(x, y - r * 1.4), (x + r, y), (x, y + r * 1.4), (x - r, y)], fill=c)
        elif mark == 'diamondstripe':
            for j in range(3):
                y, r = y0 + h * (.18 + .32 * j), h * .16
                d.polygon([(cx, y - r), (cx + w * .2, y), (cx, y + r), (cx - w * .2, y)], fill=c)
        elif mark == 'star':
            _star(d, cx, cy, min(w, h) * .42, c)
        elif mark == 'diamond':
            r = min(w, h) * .4
            d.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=c)
        elif mark == 'triangle':
            d.polygon([(cx, cy - h * .24), (cx + w * .36, cy + h * .2), (cx - w * .36, cy + h * .2)], fill=c)
        elif mark in ('ball', 'emblem'):
            r = min(w, h) * (.34 if mark == 'ball' else .26)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=c)
    return image


def jacket(words, height=80):
    spec=read(words)
    if not spec:
        return None
    u=height/100
    size=(round(height*.86),height)
    image=Canvas(size)
    points=lambda rows:[(x*u,y*u) for x,y in rows]
    def put(shape,base,marks,box,small):
        mask=Canvas(size)
        mask.polygon(shape,"#ffffff")
        layer=_paint(size,[v*u for v in box],base,marks,small)
        for i in range(0,len(mask.pixels),4):
            if mask.pixels[i+3]:
                image.pixels[i:i+4]=layer.pixels[i:i+4]
        image.line(shape+[shape[0]],'#333333',max(2,round(2.2*u)))
    sleeves=spec['sleeve_marks']
    put(points([(25,35),(14,42),(2,76),(16,83),(25,62)]),spec['sleeve'],sleeves,(2,35,25,83),True)
    put(points([(61,35),(72,42),(84,76),(70,83),(61,62)]),spec['sleeve'],sleeves,(61,35,84,83),True)
    put(points([(25,35),(36,31),(50,31),(61,35),(63,98),(23,98)]),spec['body'],spec['body_marks'],(23,31,63,98),False)
    dome=[(42*u+17*u*math.cos(math.pi*i/30),21*u-19*u*math.sin(math.pi*i/30)) for i in range(31)]
    put(dome,spec['cap'],spec['cap_marks'],(25,2,59,21),True)
    peak=points([(24,20),(69,20),(69,26),(24,26)])
    image.polygon(peak,spec['peak'] or spec['cap'])
    image.line(peak+[peak[0]],'#333333',2)
    return image.png()

def normal(value):
    return ' '.join(re.findall(r'[a-z0-9]+',str(value or '').lower()))

def horse_name(value):
    return re.sub(r'[^a-z0-9]','',re.sub(r'\(.*?\)','',str(value or '')).lower())

def find(races,meeting,race,number,horse):
    # Exact meeting and race, number AND horse. Never guess from a colour or number alone.
    runners=races.get(normal(meeting)+'|'+str(race).lstrip('Rr'),{})
    runner=runners.get(str(number)) if isinstance(runners,dict) else None
    if isinstance(runner,list) and len(runner)>=2 and horse_name(horse) and horse_name(runner[0])==horse_name(horse):
        return runner[1] if isinstance(runner[1],str) and len(runner[1])<=1000 else None
    return None

