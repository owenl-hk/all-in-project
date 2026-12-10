import sys, gc
from math import ceil
from time import thread_time_ns
from pathlib import Path
from allin.loading import load_bot_class
from allin.local import Entrant, play_match
from allin.house import HOUSE_BOTS
B=dict(a.split("=",1) for a in sys.argv[1:]); T={n:{"preflop":[],"postflop":[]} for n in B}
def mk(n):
    c=load_bot_class(Path(B[n])); real=c.act
    def act(self,s):
        a=thread_time_ns(); r=real(self,s); T[n]["preflop" if s.street=="preflop" else "postflop"].append((thread_time_ns()-a)/1000); return r
    c.act=act; return Entrant(n,lambda _:c(),house=True)
line=[mk(n) for n in B]; line+=[Entrant("tag",HOUSE_BOTS["tag"],house=True)]*(6-len(line))
m=play_match(line,150,9100)
for n in B:
    for k,v in T[n].items():
        v.sort(); q=lambda x:v[ceil(x*len(v))-1]; print(f"{n:8}{k:9} n={len(v):6} p50={q(.5):6.1f} p99={q(.99):6.1f} p99.9={q(.999):6.1f} max={v[-1]:7.1f}us  over 500us={sum(x>500 for x in v)}")
