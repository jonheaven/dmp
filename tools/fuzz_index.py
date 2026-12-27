"""Feeds the reference index random and hostile blocks for a while: it must never crash, and undoing must be exact.

  python3 tools/fuzz_index.py <seed> <chain> [seconds]"""
import os,sys,random,time,copy,traceback
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","reference"))
import ump as U, ump_vectors as V
seed=int(sys.argv[1]); chain=sys.argv[2]; R=random.Random(seed); end=time.time()+(int(sys.argv[3]) if len(sys.argv)>3 else 25)
w=V.Chain(chain); unit=U.CHAINS[chain]["min_output"]; ds=[11,12,13,14]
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
        else: s=b"\x6a"+U.push(bytes([0xd2,0x20|R.randrange(16)])+R.randbytes(R.choice([0,1,19,30,34,42,72,78]))) 
    except Exception as e: s=b"\x6a"+U.push(b"\xd2\x21"+R.randbytes(78))
    if R.random()<.35:
        b=bytearray(s)
        for _ in range(R.randrange(1,4)): b[R.randrange(len(b))]=R.randrange(256)
        s=bytes(b[:R.randrange(1,len(b)+1)]) if R.random()<.2 else bytes(b)
    return s
while time.time()<end:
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
    for p in ("/market","/market/cats","/listings","/auctions","/bids","/unpaid","/status","/activity?limit=500","/item/cat1i0"):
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
