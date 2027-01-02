"""Local, contrast-aware appearance settings; no network or Kodi data changes."""
import re
from pathlib import Path
from monty_silks import Canvas

DEFAULT = "E8E8E8"
SWATCHES = (
    ("Original grey", DEFAULT), ("Pearl", "F4F2EC"),
    ("Champagne", "EFE2BF"), ("Warm sand", "E5D6BF"),
    ("Sage", "E0E8D9"), ("Mist blue", "DDE9F0"),
    ("Lavender", "E7E1EF"), ("Pale rose", "EFE0E2"),
    ("Mint", "E0EEE8"), ("Cool silver", "DDE2E8"),
)
# Each scheme has a coordinated focus hue. Gold remains Blinkie's brand accent.
FOCUS_HUES = {
    DEFAULT:"A8862C", "F4F2EC":"A58656", "EFE2BF":"A17D27",
    "E5D6BF":"9B7658", "E0E8D9":"648354", "DDE9F0":"567E9A",
    "E7E1EF":"806C9C", "EFE0E2":"A56D7B", "E0EEE8":"4F8C7C",
    "DDE2E8":"697E95",
}
PREFIX = "BlinkieAppearance"
TRACKSIDE_WHITE = "F6FAF7"  # Style default, not an eleventh user swatch.
# Existing installations have no style key and therefore remain Classic.
STYLES = {
    "classic": ("Classic Blinkie", DEFAULT, "A8862C", 12),
    "signature": ("Signature Club", "F4F2EC", "783B50", 10),
    "coastal": ("Coastal Luxe", "E0EEE8", "26736B", 18),
    "grandstand": ("Grandstand", "DDE2E8", "245B8D", 3),
    "trackside": ("Trackside Live", TRACKSIDE_WHITE, "00C853", 3),
}
STYLE_IDS = tuple(STYLES)

def style_choice(style, base=None):
    if style not in STYLES:
        raise ValueError("Unknown style")
    if base is None:
        base = STYLES[style][1]
    if base not in FOCUS_HUES and not (style == "trackside" and base == TRACKSIDE_WHITE):
        raise ValueError("Unknown background")
    return style, base


def normalize(value):
    value = value.strip().lstrip("#").upper()
    if not re.fullmatch(r"[0-9A-F]{6}", value):
        raise ValueError("Enter six hexadecimal colour digits, e.g. 30343B.")
    return value

def rgb(value):
    return tuple(bytes.fromhex(normalize(value)))

def mix(a, b, amount):
    return "".join(f"{round(x+(y-x)*amount):02X}" for x,y in zip(rgb(a),rgb(b)))

def bevel_fill(fill, y):
    """Own two-tone Trackside finish: upper sheen, recessed lower face."""
    if y < 32:
        return mix(fill,"FFFFFF",.20*(31-y)/31)
    return mix(fill,"101710",.10+.10*(y-32)/31)

def luminance(value):
    def linear(x):
        x /= 255
        return x/12.92 if x <= .04045 else ((x+.055)/1.055)**2.4
    return sum(a*linear(b) for a,b in zip((.2126,.7152,.0722),rgb(value)))

def contrast(a,b):
    x,y=sorted((luminance(a),luminance(b)))
    return (y+.05)/(x+.05)

def accessible(colour, surfaces, target=4.5):
    # Move only as far as needed toward the best contrasting extreme.
    candidates=[]
    for end in ("000000","FFFFFF"):
        for step in range(101):
            c=mix(colour,end,step/100)
            if min(contrast(c,s) for s in surfaces)>=target:
                candidates.append((step,c))
                break
    if not candidates:
        raise ValueError("No common contrast colour")
    return min(candidates)[1]

def palette(base, style="classic"):
    base=normalize(base)
    style, base = style_choice(style, base)
    ink="101010" if style == "classic" else {"signature":"292123","coastal":"20352F","grandstand":"182A41","trackside":"101710"}[style]
    opposite="FFFFFF"
    # Surface shifts towards the opposite of ink, never reducing text contrast.
    surface=mix(base,opposite,.13)
    row=mix(base,opposite,.23)
    if style == "trackside" and base == TRACKSIDE_WHITE:
        surface, row = "FFFFFF", "E8F7EC"
    focus=mix(surface,FOCUS_HUES[base] if style == "classic" else STYLES[style][2],.78 if style == "trackside" else .40)
    if contrast(ink,focus)<4.5:
        focus=mix(surface,opposite,.24)
    surfaces=(base,surface,row,focus)
    if style == "trackside":
        # Include actual extrema of the rendered two-tone textures.
        surfaces=surfaces+tuple(bevel_fill(v,y) for v in (base,surface,focus) for y in (0,31,32,63))
    return {"Background":base,"Ink":ink,"Muted":accessible(mix(ink,base,.32),surfaces),
            "Disabled":accessible(mix(ink,base,.48),surfaces,3),
            "Surface":surface,"Row":row,"Focus":focus,
            "Rule":accessible(mix(base,ink,.38),surfaces,3),
            "Gold":accessible(STYLES[style][2],surfaces),
            "Blue":accessible("205CB6",surfaces),
            "Green":accessible("287A44",surfaces),
            "Maroon":accessible("800020",surfaces),
            "Charcoal":accessible("383B40",surfaces)}

def argb(value):
    return "FF"+value

def write_tiles(folder, p, style="classic"):
    radius=STYLES[style][3]
    folder.mkdir(parents=True,exist_ok=True)
    for name,fill,stroke in (("tile",p["Surface"],p["Rule"]),
                             ("focus",p["Focus"],p["Gold"]),
                             ("panel",p["Surface"],p["Rule"]),
                             ("bar",p["Background"],p["Rule"])):
        c=Canvas((64,64),fill if name in ("panel","bar") else None)
        if style == "trackside" and name in ("panel","bar"):
            for y in range(64):
                colour=bytes.fromhex(bevel_fill(fill,y))+b"\xff"
                for x in range(64): c._set(x,y,colour)
        for y in range(64) if name not in ("panel","bar") else ():
            for x in range(64):
                dx=max(0,radius-x,x-(63-radius))
                dy=max(0,radius-y,y-(63-radius))
                if dx*dx+dy*dy<=radius*radius:
                    edge=(dx*dx+dy*dy>(radius-2)**2 or min(x,y,63-x,63-y)<2)
                    face=bevel_fill(fill,y) if style == "trackside" else fill
                    c._set(x,y,bytes.fromhex(stroke if edge else face)+b"\xff")
        path=folder/(name+".png")
        path.write_bytes(c.png())

def launch():
    import xbmc
    import xbmcgui
    import xbmcaddon
    import xbmcvfs
    addon=xbmcaddon.Addon()
    root=Path(xbmcvfs.translatePath(addon.getAddonInfo("profile")))/"appearance"
    def get(key):
        return xbmc.getInfoLabel("Skin.String("+PREFIX+key+")")
    def setstr(key,value):
        xbmc.executebuiltin("Skin.SetString("+PREFIX+key+","+value+")",True)
    def read_base(key, fallback, style="classic"):
        value=get(key)
        try:
            value=normalize(value[2:] if len(value)==8 else value)
            return style_choice(style,value)[1]
        except ValueError:
            return fallback
    class Appearance(xbmcgui.WindowXMLDialog):
        def onInit(self):
            self.style=get("Style")
            if self.style not in STYLES:
                self.style="classic"
            self.base=DEFAULT
            if xbmc.getCondVisibility("Skin.HasSetting("+PREFIX+"Custom)"):
                self.base=read_base("Base",read_base("Background",STYLES[self.style][1],self.style),self.style)
            self.classic_base=read_base("ClassicBase",self.base if self.style=="classic" else DEFAULT)
            self.preview()
        def preview(self):
            p=palette(self.base,self.style)
            for role,value in p.items():
                self.setProperty("Preview"+role,argb(value))
            name=next((name for name,value in SWATCHES if value==self.base),"Broadcast white")
            self.setProperty("PreviewName",STYLES[self.style][0]+" · "+name)
            self.setProperty("PreviewStyle",self.style)
            for i,(name,value) in enumerate(SWATCHES):
                self.setProperty("Swatch"+str(i),argb(value))
                self.setProperty("SwatchInk"+str(i),argb(palette(value)["Ink"]))
        def onClick(self,cid):
            if 100<=cid<110:
                self.base=SWATCHES[cid-100][1]
                if self.style=="classic":
                    self.classic_base=self.base
            elif 130<=cid<135:
                if self.style=="classic":
                    self.classic_base=self.base
                if self.style == STYLE_IDS[cid-130]:
                    return
                self.style=STYLE_IDS[cid-130]
                self.base=self.classic_base if self.style=="classic" else STYLES[self.style][1]
            elif cid==123:
                self.style="classic"
                self.base=self.classic_base=DEFAULT
            elif cid==124:
                # Prepare assets before touching persistent Kodi skin settings.
                if self.style=="classic" and self.base==DEFAULT:
                    xbmc.executebuiltin("Skin.Reset("+PREFIX+"Custom)",True)
                else:
                    p=palette(self.base,self.style)
                    name=("v1-"+self.base) if self.style=="classic" else ("v3-" if self.style=="trackside" else "v2-")+self.style+"-"+self.base
                    folder=root/name
                    write_tiles(folder,p,self.style)
                    for role,value in p.items():
                        setstr(role,argb(value))
                    setstr("Overlay",argb(self.base))
                    for role,texture in (("Tile","tile"),("FocusTile","focus"),("Panel","panel"),("Bar","bar")):
                        path="special://profile/addon_data/script.blinkie.setup/appearance/"+name+"/"+texture+".png"
                        setstr(role,path)
                    xbmc.executebuiltin("Skin.SetBool("+PREFIX+"Custom)",True)
                setstr("Style",self.style)
                setstr("Base",self.base)
                setstr("ClassicBase",self.classic_base)
                self.close()
                return
            elif cid==125:
                self.close()
                return
            self.preview()
        def onAction(self,action):
            if action.getId() in (9,10,92):
                self.close()
    dlg=Appearance("Appearance.xml",addon.getAddonInfo("path"),"default","1080i")
    dlg.doModal()
    del dlg

