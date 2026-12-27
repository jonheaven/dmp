"""Feeds the reference index random and hostile blocks for a while: it must never crash, and undoing must be exact.

  python3 tools/fuzz_index.py <seed> <chain> [seconds]
  python3 tools/fuzz_index.py <seed> <chain> <blocks>b <file>    # also writes the blocks and every answer, to compare another index with"""
import os,sys,random,time,copy,traceback,json
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","reference"))
import ump as U, ump_vectors as V
seed=int(sys.argv[1]); chain=sys.argv[2]; R=random.Random(seed); most=int(sys.argv[3][:-1]) if len(sys.argv)>4 else 0; end=time.time()+(600 if most else int(sys.argv[3]) if len(sys.argv)>3 else 25)
DOGS="c"*64+"i0"   # a collection an offer can name
PATHS=("/status","/market","/listings?limit=7","/listings?unpaid=none","/listings?collection=cats","/auctions","/bids","/offers","/unpaid","/activity?limit=500","/sales?limit=3",*(f"/{p}/cat{i}i0" for i in range(1,7) for p in ("item","bids")))
def record(told,ix):
    """The blocks, and after each the answers that changed (without the head: chain, height, block)."""
    out,old=[],{}
    for b in told:
        ix.apply(b); new={}
        for p in PATHS:
            a=ix.answer(p)[1]; a={k:v for k,v in a.items() if k not in ("chain","height","block")}
            if old.get(p)!=a: new[p]=old[p]=a
        out.append(dict({k:b[k] for k in ("height","hash","prev","time")},txs=[U.ser_tx(t).hex() for t in b["txs"]],
                        items=[dict(id=i["id"],txid=V.shown(i["txid"]),vout=i["vout"],offset=i["offset"]) for i in b["items"]],answers=new))
    return out
w=V.Chain(chain); unit=U.CHAINS[chain]["min_output"]; ds=[11,12,13,14]; w.ix.collections[DOGS]=w.ix.collections["cats"]
kinds=U.CHAINS[chain]["spends"]; scr=lambda d,k=None:U.key_script(k or R.choice(kinds),d)
live=[]; items=[]; crashes={}; n=0; und=0
def snap(ix): return (ix.digest(),repr(sorted(ix.owed.items())),repr(ix.events),repr(sorted(ix.where.items())))
def first():
    global live
    ts=[];its=[]
    for i in range(24):
        d=R.choice(ds); t=w.mint(R.choice([10,50,2000])*unit,scr(d)); ts.append(t); live.append((w.coin(t),d))
        if i<6:
            its.append(dict(id=f"cat{i+1}i0",txid=V.txid(t),vout=0,offset=0)); items.append(live[-1])
    w.block(*ts,items=its)
first()
def carrier():
    c,d=R.choice(items); k=R.randrange(1,9)
    try:
        if k==1: s=V.make_ask(chain,c,R.choice([1,10,500])*unit,time=(V.T0+w.height+1) if w.time else None)
        elif k==3: s=U.encode(U.AUCTION,prev=c["prev"],vout=c["vout"],reserve=R.choice([0,unit]),span=R.randrange(1,9),raise_bps=R.choice([0,500,10000]),raise_min=0,extend=R.randrange(5),early=R.random()<.5)
        elif k==5: s=U.encode(U.FEE,prev=c["prev"],vout=c["vout"],fee_bps=R.choice([1,2000]),to=scr(15))
        elif k==6:
            o=[r for v in w.ix.owed.values() for r in v]; r=R.choice(o) if o else dict(sale=b"\1"*32,input=0); s=U.encode(U.PAID,sale=r["sale"],input=r["input"])
        elif k==7: s=U.encode(U.APPROVE,item=R.choice(["cat1i0".replace("cat1","a"*64),"b"*64+"i65535"]))
        elif k==8: s=U.encode(U.OFFER,collection=DOGS,price=R.choice([1,10,40])*unit,royalty=R.random()<.5)
        else: s=b"\x6a"+U.push(bytes([0xd2,0x20|R.randrange(16)])+R.randbytes(R.choice([0,1,19,30,34,39,42,72,78])))
    except Exception as e: s=b"\x6a"+U.push(b"\xd2\x21"+R.randbytes(78))
    if R.random()<.35:
        b=bytearray(s)
        for _ in range(R.randrange(1,4)): b[R.randrange(len(b))]=R.randrange(256)
        s=bytes(b[:R.randrange(1,len(b)+1)]) if R.random()<.2 else bytes(b)
    return s
while time.time()<end and not (most and n>=most):
    n+=1; ts=[]; used=set()
    for _ in range(R.randrange(1,4)):
        pool=[x for x in live if (x[0]["prev"],x[0]["vout"]) not in used]
        if len(pool)<3: break
        ins=R.sample(pool,R.randrange(1,4))
        if R.random()<.3:   # fill an ask, with or without its dues
            asks=[k for k in w.ix.asks if k not in used and any((x[0]["prev"],x[0]["vout"])==k for x in pool)]
            if asks:
                k=R.choice(asks); a=w.ix.live_ask(k); own=next(x for x in pool if (x[0]["prev"],x[0]["vout"])==k)
                pay=[x for x in pool if x is not own and x[0]["value"]>=a["net"]] if a else []
                if pay and a["locktime"]==0:
                    p=R.choice(pay)
                    try: t,_=V.fill(chain,own[0],a,None,[p[0]],scr(12),U.dues(chain,a["net"],w.royalty),drop=R.choice([None,"royalty"]))
                    except Exception: t=None
                    if t:
                        used|={k,(p[0]["prev"],p[0]["vout"])}; live[:]=[x for x in live if x is not own and x is not p]; ts.append(t); continue
        if R.random()<.3:   # the owner says something about an item without moving it: a price, an auction or a venue's fee
            hold=[k for k in w.ix.at if k not in used]; note=[x for x in pool if (x[0]["prev"],x[0]["vout"]) not in w.ix.at]
            if hold and note:
                k=R.choice(hold); c=w.ix.coins[k]; own=next((d for d in ds if any(U.key_script(q,d)==c["script"] for q in kinds)),None)
                say=R.choice([x for x in note if x[1]==own] or note); q=R.randrange(5)
                try:
                    if q<3: o=V.make_ask(chain,c,R.choice([100,200,300,900])*unit,locktime=R.choice([0,0,w.height+R.randrange(1,6)]),time=(V.T0+w.height+1) if w.time else None,d=own)
                    elif q==3: o=U.encode(U.AUCTION,prev=c["prev"],vout=c["vout"],reserve=R.choice([0,200*unit]),span=R.randrange(3,20),raise_bps=R.choice([0,500]),raise_min=0,extend=R.randrange(8),early=R.random()<.5)
                    else: o=U.encode(U.FEE,prev=c["prev"],vout=c["vout"],fee_bps=R.choice([1,200,2000]),to=scr(15))
                except Exception: o=None
                if o and own and say[0]["value"]>2*unit:
                    used.add((say[0]["prev"],say[0]["vout"])); live[:]=[x for x in live if x is not say]
                    t=w.tx([say],[U.tx_out(0,o),U.tx_out(say[0]["value"]-unit,say[0]["script"])]); live.append((w.coin(t,1),say[1])); ts.append(t); continue
        if R.random()<.2:   # a bid: its coin is made first, then the order is sent; or the owner accepts one
            at=lambda x:(x[0]["prev"],x[0]["vout"]); hold=[k for k in w.ix.at if k not in used]
            best=[(k,b) for k in w.ix.bids if k not in used for b in w.ix.live_bids(k)[:1] if b["coin"] not in used]
            if best and R.random()<.4:
                k,b=R.choice(best); c=w.ix.coins[k]; p=w.ix.coins[b["coin"]]; t=w.ix._live_bid(k,b); own=next((d for d in ds if any(U.key_script(q,d)==c["script"] for q in kinds)),None); bidder=next((d for d in ds if any(U.key_script(q,d)==p["script"] for q in kinds)),None)
                if own and bidder:
                    t=copy.deepcopy(t); U.unlock(t,1,p["script"],bidder,b["sig"],U.ALL); U.unlock(t,0,c["script"],own,U.sign64(c["script"],own,U.digest(chain,t,0,c,U.ALL,[c,p])),U.ALL)
                    used|={k,b["coin"]}; live[:]=[x for x in live if at(x) not in (k,b["coin"])]; ts.append(t)
                    live.append((w.coin(t,0),bidder)); live.append((w.coin(t,1),own)); continue
            big=[x for x in pool if x[0]["value"]>=1000*unit]
            if hold and big:
                k=R.choice(hold); m=R.choice(big); d=m[1]; price=R.choice([100,200,300,301,400])*unit
                a=w.tx([m],[U.tx_out(price,m[0]["script"]),U.tx_out(unit*5,m[0]["script"]),U.tx_out(m[0]["value"]-price-unit*6,m[0]["script"])])
                try: o=V.make_bid(chain,w.ix.coins[k],w.coin(a),price,R.choice([None,w.royalty]),d=d)
                except Exception: o=None
                if o:
                    used.add(at(m)); live[:]=[x for x in live if x is not m]; ts.append(a); live.append((w.coin(a),d)); live.append((w.coin(a,2),d))
                    ts.append(w.tx([(w.coin(a,1),d)],[U.tx_out(0,o)])); continue
        used|={(c["prev"],c["vout"]) for c,_ in ins}; tot=sum(c["value"] for c,_ in ins); outs=[]
        s=carrier()
        while tot>unit and len(outs)<4:
            v=R.randrange(0,tot+1) if R.random()<.7 else tot; outs.append(U.tx_out(v,scr(R.choice(ds)))); tot-=v
        outs.insert(R.randrange(len(outs)+1),U.tx_out(0,s))
        t=w.tx([(c,d) for c,d in ins],outs) if R.random()<.8 else w.tx([(c,None) for c,d in ins],outs)
        live[:]=[x for x in live if x not in ins]
        for v,o in enumerate(outs):
            d=next((d for d in ds for k in kinds if U.key_script(k,d)==o["script"]),None)
            if d and o["value"]: live.append((w.coin(t,v),d))
        ts.append(t)
    for _ in range(3): 
        d=R.choice(ds); t=w.mint(R.choice([10,3000])*unit,scr(d)); ts.append(t); live.append((w.coin(t),d))
    items[:]=[(w.ix.coins[k],next((d for d in ds for q in kinds if U.key_script(q,d)==w.ix.coins[k]["script"]),11)) for k in w.ix.at] or items
    try: w.block(*ts)
    except Exception as e:
        crashes.setdefault(traceback.format_exc().strip().split("\n")[-3].strip()+" "+repr(e)[:90],n); break
    for p in ("/market","/market/cats","/listings","/auctions","/bids","/offers","/unpaid","/status","/activity?limit=500","/item/cat1i0"):
        try: w.ix.answer(p)
        except Exception as e: crashes.setdefault(p+" "+traceback.format_exc().strip().split("\n")[-3].strip()+" "+repr(e)[:90],n)
    if n%25==0:
        k=R.randrange(1,20); a=snap(w.ix); ix=w.ix; tail=w.told[-k:]
        for _ in range(k): ix.undo()
        for b in tail: ix.apply(b)
        und+=1
        if snap(ix)!=a: crashes.setdefault("undo differs",n)
from collections import Counter
print(chain,seed,"blocks",n,"undo tests",und,dict(Counter(e["event"] for e in w.ix.events)),"PROBLEMS",crashes)
if most:
    from ump_index import Index
    seen=[dict(name=name,blocks=record(x.told,Index(chain,{"cats":dict(members={"cat1i0","cat2i0","cat3i0"},royalty=x.royalty)},0))) for name,x in (("random",w),)]
    told=[]; real=V.Chain.block
    def keep(self,*a,**k):
        if self not in told: told.append(self)
        real(self,*a,**k)
    V.Chain.block=keep; V.story(chain); V.split_cases() if chain=="doge" else None; V.spent_bid_case() if chain=="doge" else None
    seen+=[dict(name=f"made {i}",blocks=record(x.told,Index(chain,{"cats":dict(members={"cat1i0","cat2i0","cat3i0"},royalty=x.royalty)},0))) for i,x in enumerate(told)]
    json.dump(dict(royalty=[w.royalty[0].hex(),w.royalty[1]],exclusive_from=U.CHAINS[chain]["exclusive_from"],chains=seen),open(sys.argv[4],"w"),separators=(",",":"))
