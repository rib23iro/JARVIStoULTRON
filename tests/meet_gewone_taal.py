"""Meet hoe goed het echte lokale model gewone zinnen begrijpt. Geen pytest: Ollama moet aan staan.

    .venv/bin/python tests/meet_gewone_taal.py            alles
    .venv/bin/python tests/meet_gewone_taal.py T V        alleen deze groepen (zo kun je hem in twee helften tegelijk draaien)

Wikipedia wordt nagebootst en alles gebeurt in een tijdelijke map. Zinnen staan in gewone_zinnen.py:
V = raketbeeld open na een vulkaan, W = vulkaanuitleg open, I = infoscherm, R = met een herinnering, N = nog niets getoond.
"""
import asyncio,sys,time,shutil,tempfile,collections
from pathlib import Path
P=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(P)); sys.path.insert(0,str(P/"tests"))
from datetime import datetime,timedelta
from kern.jarvis import bouw
import modules.mac; from nep_mac import NepMac; modules.mac.Mac=NepMac   # nooit de echte Mac
from kern.agenten import voer_uit,MetBeeld,Bedien
t=Path(tempfile.mkdtemp()); shutil.copytree(P/"tests/proefconfig",t/"config")
j=bouw(t); s=j.scherm; ai=j.ai["ai_lokaal"]; h=j.herinneringen
u=j.agenten["uitleg"].direct.__self__
async def nepzoek(vraag,gezocht,streng=False,over=""): return MetBeeld("Wiki "+gezocht,{"titel":gezocht,"scene":"wiki","stappen":[{"kop":"a","tekst":"b"}]*3},onderwerp=over or gezocht)
async def nepmeer(wat): return MetBeeld("Meer "+wat,{"titel":wat,"scene":"wiki","stappen":[]},vervangt=True)
u._zoek=nepzoek; u._meer=nepmeer
echt=ai.vat_samen
async def vs(o,x,m=0,vorm=None): return await echt(o,x,m,vorm) if vorm else "Kort."
ai.vat_samen=vs
keuze=[None]; eb=ai.begrijp
async def beg(*a,**k): keuze[0]=await eb(*a,**k); return keuze[0]
ai.begrijp=beg
H=lambda *z:[{"role":"user" if i%2==0 else "assistant","content":x} for i,x in enumerate(z)]
def soort(uit,ber):
    if uit is None: return "chat"
    l,a=uit
    if isinstance(a,Bedien): return a.scherm["doe"]
    if l=="Mac": return next((n for b,n in (("Shall I open","ask_open"),("Do you mean","ask_open"),("You might be","ask_close"),("Shall I close","ask_close"),("The volume","volume"),("There is nothing","undo"),("Undone","undo")) if a.startswith(b)),"close" if "closed" in a else "open" if "open" in a else "other:"+a)
    if l=="Brief": return "brieftime" if a.startswith("Very well. I will offer") else "briefoff" if "not offer" in a else "brief"
    if l in ("Set times","Reminders") and ("every" in a or "weekdays" in a or "set time" in a): return "ask_stop" if a.startswith(("Shall I stop","You have a few")) else "ask_set" if a.startswith("Shall I remind") else "setrep" if a.startswith("Very good") else "rep_list"
    if l in ("Set times","Reminders") and "quiet" in a.lower() or "not speak up" in a: return "ask_quiet" if a.startswith("Shall") else "quiet"
    if l=="Memory": return next((n for b,n in (("Very good","set"),("I wrote","note"),("Shall I write","ask_note"),("Shall I remove","ask_forget"),("You told me","recall"),("I have","recall")) if a.startswith(b)),"other:"+a)
    if isinstance(a,MetBeeld):
        if a.plek is not None: return "show:"+s.beelden[a.plek].onderwerp
        if a.beeld["scene"]=="simulatie": return "change" if a.vervangt else "draw"
        return "more" if a.startswith("Meer") else "explain"
    if l=="Reminders":
        for k,v in (("Very good","set"),("Shall I remind","ask_set"),("You have","list"),("Shall I cancel","ask_cancel")):
            if a.startswith(k): return v
        return "when" if a.endswith("?") else "rem:"+a
    if l=="Whoop": return "health"
    if l=="Shorter": return "shorter"
    if "Do you mean" in a or "not sure which" in a or "only thing I" in a: return "which"
    if "would like to change" in a: return "ask_change"
    if len(ber)>1 and a==ber[-2]["content"]: return "repeat"
    return "other:"+a
async def zet(st):
    s.beelden,s.plek,s.staat=[],-1,"info"
    with j.opslag.verbinding() as db: db.execute("DELETE FROM herinneringen")
    for n in j.geheugen.notities(): n.pad.unlink()
    j.bediening.mac=NepMac(); j.bediening.apps(); j.ongedaan._lijst.clear()
    with j.opslag.verbinding() as db: db.execute("DELETE FROM vaste_tijden"); db.execute("DELETE FROM dagritme")
    if st=="T":
        if len(s.beelden)==0: j.vaste_tijden._voeg_toe({"tekst":"pack the parcels","tijd":"16:30","dagen":"0123456"})
        return H("hello","Good evening.")
    if st=="A": return H("hello","Good evening.")
    if st=="M":
        for f in ("My supplier needs three weeks","Sam likes tea","Lisa handles the returns","My printer charges 12 euros per hoodie"): j.geheugen.bewaar(f)
        return H("hello","Good evening.")
    if st=="N": return H("hello","Good evening. How are you?")
    w=await nepzoek("","volcano"); w=MetBeeld("A volcano is a vent in the crust.",{**w.beeld,"titel":"Volcano"},onderwerp="Volcano"); s.onthoud(w)
    r=(await voer_uit(j.agenten,H("Show me a rocket launching into space"),object(),s))[1]; s.onthoud(r)
    b=H("Tell me about volcanoes",str(w),"Show me a rocket launching into space",str(r))
    if st=="W": s.plek=0; s.staat="beeld"; b=H("Tell me about volcanoes",str(w))
    if st=="I": s.staat="info"; b=H("hello","Good evening.","how are you","Quite well, thank you.")
    if st=="R": s.staat="info"; h._bewaar("call Sam",datetime.now()+timedelta(days=1)); b=H("hello","Good evening.")
    return b
from gewone_zinnen import G
async def main():
    ok=n=0;ts=[];await eb("hi",{"x":"y"})
    for st,lijst in G:
        if sys.argv[1:] and st not in sys.argv[1:]: continue
        for q,goed in lijst:
            b=await zet(st)+[{"role":"user","content":q}]; keuze[0]="direct"; t0=time.time()
            try: r=soort(await voer_uit(j.agenten,b,ai,s),b)
            except Exception as e: r="ERR "+repr(e.__cause__ or e)
            d=time.time()-t0; ts.append(d) if keuze[0]!="direct" else 0
            g=r in goed.split("|"); ok+=g; n+=1
            if not g: print("BAD",st,"|",q,"->",r,"| want",goed,"| model:",keuze[0],flush=True)
    ts.sort(); print(f"{ok}/{n} goed; model bij {len(ts)}, mediaan {ts[len(ts)//2]:.2f}s, p95 {ts[int(len(ts)*.95)]:.2f}s, max {ts[-1]:.2f}s")
asyncio.run(main()); shutil.rmtree(t)
