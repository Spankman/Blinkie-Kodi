"""Local, contrast-aware appearance settings; no network or Kodi data changes."""
import re
from pathlib import Path
from monty_silks import Canvas

DEFAULT = "E8E8E8"
SWATCHES = (
    ("Soft grey", DEFAULT), ("Pearl", "F5F3ED"), ("Champagne", "E9DAB0"),
    ("Sand", "CAB78E"), ("Sage", "A4B7A3"), ("Mist blue", "A8BDCD"),
    ("Slate", "596675"), ("Charcoal", "30343B"), ("Black", "101010"),
    ("Forest", "263E35"), ("Navy", "172B46"), ("Burgundy", "482C38"),
)
PREFIX = "BlinkieAppearance"

def normalize(value):
    value = value.strip().lstrip("#").upper()
    if not re.fullmatch(r"[0-9A-F]{6}", value):
        raise ValueError("Enter six hexadecimal colour digits, e.g. 30343B.")
    return value

def rgb(value):
    return tuple(bytes.fromhex(normalize(value)))

def mix(a, b, amount):
    return "".join(f"{round(x+(y-x)*amount):02X}" for x,y in zip(rgb(a),rgb(b)))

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

def palette(base):
    base=normalize(base)
    ink=max(("000000","FFFFFF"),key=lambda c:contrast(c,base))
    opposite="FFFFFF" if ink=="000000" else "000000"
    # Surface shifts towards the opposite of ink, never reducing text contrast.
    surface=mix(base,opposite,.13)
    row=mix(base,opposite,.23)
    focus=mix(surface,"B59A53",.34)
    if contrast(ink,focus)<4.5:
        focus=mix(surface,opposite,.24)
    surfaces=(base,surface,row,focus)
    return {"Background":base,"Ink":ink,"Muted":accessible(mix(ink,base,.32),surfaces),
            "Disabled":accessible(mix(ink,base,.48),surfaces,3),
            "Surface":surface,"Row":row,"Focus":focus,
            "Rule":accessible(mix(base,ink,.38),surfaces,3),
            "Gold":accessible("A8862C",surfaces),
            "Blue":accessible("205CB6",surfaces),
            "Green":accessible("287A44",surfaces),
            "Maroon":accessible("800020",surfaces),
            "Charcoal":accessible("383B40",surfaces)}

def argb(value):
    return "FF"+value

def write_tiles(folder, p):
    folder.mkdir(parents=True,exist_ok=True)
    for name,fill,stroke in (("tile",p["Surface"],p["Rule"]),
                             ("focus",p["Focus"],p["Gold"]),
                             ("panel",p["Surface"],p["Rule"]),
                             ("bar",p["Background"],p["Rule"])):
        c=Canvas((64,64))
        for y in range(64):
            for x in range(64):
                dx=max(0,12-x,x-51)
                dy=max(0,12-y,y-51)
                if dx*dx+dy*dy<=144:
                    edge=(dx*dx+dy*dy>100 or min(x,y,63-x,63-y)<2)
                    c._set(x,y,bytes.fromhex(stroke if edge else fill)+b"\xff")
        path=folder/(name+".png")
        path.write_bytes(c.png())

def launch():
    import xbmc
    import xbmcgui
    import xbmcaddon
    import xbmcvfs
    addon=xbmcaddon.Addon()
    root=Path(xbmcvfs.translatePath(addon.getAddonInfo("profile")))/"appearance"
    class Appearance(xbmcgui.WindowXMLDialog):
        def onInit(self):
            self.base=DEFAULT
            if xbmc.getCondVisibility("Skin.HasSetting("+PREFIX+"Custom)"):
                try:
                    self.base=normalize(xbmc.getInfoLabel("Skin.String("+PREFIX+"Background)")[2:])
                except ValueError:
                    pass
            self.reset=False
            self.preview()
        def preview(self):
            p=palette(self.base)
            for role,value in p.items():
                self.setProperty("Preview"+role,argb(value))
            self.setProperty("PreviewHex","#"+self.base)
            for i,(name,value) in enumerate(SWATCHES):
                self.setProperty("Swatch"+str(i),argb(value))
                self.setProperty("SwatchInk"+str(i),argb(palette(value)["Ink"]))
        def onClick(self,cid):
            if 100<=cid<112:
                self.base=SWATCHES[cid-100][1]
                self.reset=False
            elif cid in (120,121):
                self.base=mix(self.base,"000000" if cid==120 else "FFFFFF",.15)
                self.reset=False
            elif cid==122:
                answer=xbmcgui.Dialog().input("Background colour (six hex digits)",self.base)
                if not answer:
                    return
                try:
                    self.base=normalize(answer)
                    self.reset=False
                except ValueError as exc:
                    xbmcgui.Dialog().ok("Personalise Appearance",str(exc))
                    return
            elif cid==123:
                self.base=DEFAULT
                self.reset=True
            elif cid==124:
                if self.reset:
                    xbmc.executebuiltin("Skin.Reset("+PREFIX+"Custom)",True)
                else:
                    p=palette(self.base)
                    folder=root/("v1-"+self.base)
                    write_tiles(folder,p)
                    for role,value in p.items():
                        xbmc.executebuiltin("Skin.SetString("+PREFIX+role+","+argb(value)+")",True)
                    xbmc.executebuiltin("Skin.SetString("+PREFIX+"Overlay,FF"+self.base+")",True)
                    for role,name in (("Tile","tile"),("FocusTile","focus"),("Panel","panel"),("Bar","bar")):
                        # special:// path avoids device-specific absolute path and builtin commas.
                        path="special://profile/addon_data/script.blinkie.setup/appearance/v1-"+self.base+"/"+name+".png"
                        xbmc.executebuiltin("Skin.SetString("+PREFIX+role+","+path+")",True)
                    xbmc.executebuiltin("Skin.SetBool("+PREFIX+"Custom)",True)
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
