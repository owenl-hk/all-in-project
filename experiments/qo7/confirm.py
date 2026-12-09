"""Offline Q-O7 confirmation. Execute with the pinned team's Python environment."""
import hashlib
import itertools
import math
import random
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

from allin.bot import Action
from allin.cards import category, chen
from allin.hand import play_hand, legalise
from allin.loading import load_bot_class
from allin.scoring import place_points
from pokerkit import StandardHighHand

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[1] / "vendor/all-in-kit"
RANKS = "23456789TJQKA"
DECK = tuple(r+s for r in RANKS for s in "cdhs")
BOARD = ("Qh", "9c", "6s", "3d", "2c")
HERO = {"P": ("As","Ad"), "R": ("Qs","Jd")}
N = 24000
SEED = int.from_bytes(hashlib.sha256((HERE/"FREEZE.md").read_bytes()).digest()[:8],"big")
gen = random.Random(SEED)
U = [gen.random() for _ in range(12)]

def logistic(x):
    return 1/(1+math.exp(-x))

def features(cards, board):
    total = cards + board
    draw = any(sum(c[1]==s for c in total)>=4 and any(c[1]==s for c in cards)
               and sum(c[1]==s for c in board)<5 for s in "cdhs")
    return min(3,category(total)), int(draw)

def policy(cards, spot):
    c = chen(cards)
    jam = logistic((c-6-6*U[0])/(1+2*U[1]))
    if spot=="P":
        return jam
    small = (1-jam)*logistic((c-3-4*U[2])/(2+2*U[3]))
    flop, draw = features(cards,BOARD[:3])
    turn,_ = features(cards,BOARD[:4])
    river,_ = features(cards,BOARD)
    return (small*logistic(-2+2*U[4]+(1+U[5])*flop+(.5+U[6])*draw)
            *logistic(1+U[7]-(.5+U[8])*turn)
            *logistic(-4+3*U[9]+(.5+U[10])*river+2*U[11]*(river==0)))

def weights(cards,spot):
    a,b=sorted((RANKS.index(c[0]) for c in cards),reverse=True)
    pair=a==b
    label=RANKS[a]+RANKS[b]
    suited=cards[0][1]==cards[1][1]
    if spot=="P":
        return [pair and a>=11,(pair and a>=10) or label=="AK",
                (pair and a>=5) or (a==12 and (b>=9 or (suited and b>=8))) or (suited and label=="KQ"),
                1,policy(cards,spot)]
    value=label in ("AA","KK","QQ","99","66","33","22","AQ","KQ","Q9") or (suited and label=="54")
    return [value,value or (suited and label in ("JT","87")),
            value or label in ("JT","T8","87","QJ") or (suited and label in ("QT","Q8")),1,policy(cards,spot)]

def point(stacks):
    out=[None if s else 200 for s in stacks]+[100,99,98]
    starts=[None if s else 4000 for s in stacks]+[500]*3
    return place_points(out, starts, (*stacks,0,0,0))[0]

def values(spot):
    # Hero, button, shover.
    fold=(3600,4000,4400) if spot=="P" else (2000,4000,6000)
    return [point(s) for s in (fold,(8000,4000,0),(4000,4000,4000),(0,4000,8000))]

def fixture(spot):
    starter=load_bot_class(KIT/"examples/starter_bot.py")()
    audited=[]
    class Replay:
        def act(self,s):
            if s.seat==1:
                return Action.fold()
            if s.seat==2:
                if spot=="P" or s.street=="river":
                    return Action.raise_to(s.max_raise_to)
                if s.street in ("preflop","flop"):
                    return Action.raise_to(1000)
                return Action.check()
            view=replace(s,hole_cards=HERO[spot],board=BOARD[:len(s.board)])
            a,note=legalise(starter.act(view),view)
            assert note is None
            audited.append((s.street,s.to_call,s.pot,s.min_raise_to,a.kind))
            return a
    record=play_hand([Replay()]*6,(4000,4000,4000,0,0,0),1,(200,400),19,200,8)
    assert not record.problems
    last=audited[-1]
    assert last==( ('preflop',3600,4400,None,'fold') if spot=='P' else ('river',2000,6000,None,'call'))
    return audited

def evaluate(job):
    spot,i=job
    hero=HERO[spot]
    deck=[c for c in DECK if c not in hero and (spot=="P" or c not in BOARD)]
    combos=list(itertools.combinations(deck,2))
    ws=[float(weights(h,spot)[i]) for h in combos]
    totals=[0.,0.,0.]
    if spot=="R":
        mine=StandardHighHand.from_game("".join(hero),"".join(BOARD))
        for h,w in zip(combos,ws):
            if w:
                opp=StandardHighHand.from_game("".join(h),"".join(BOARD))
                totals[0 if mine>opp else 1 if mine==opp else 2]+=w
    else:
        rng=random.Random(7102000+i)
        left={h:tuple(c for c in deck if c not in h) for h in combos}
        for h in rng.choices(combos,weights=ws,k=N):
            board="".join(rng.sample(left[h],5))
            mine=StandardHighHand.from_game("".join(hero),board)
            opp=StandardHighHand.from_game("".join(h),board)
            totals[0 if mine>opp else 1 if mine==opp else 2]+=1
    f,w,t,l=values(spot)
    probs=[v/sum(totals) for v in totals]
    edge=sum(p*v for p,v in zip(probs,(w,t,l)))-f
    return spot,i,sum(x>0 for x in ws),totals,probs,edge if spot=="P" else -edge

if __name__=="__main__":
    print("holdout seed", SEED)
    for spot in HERO:
        print("starter",spot,fixture(spot),"points FWTL",values(spot))
    print("preflop simultaneous half-width",20*math.sqrt(math.log(2*5/.05)/(2*N)))
    with ProcessPoolExecutor(max_workers=5) as pool:
        for row in pool.map(evaluate,itertools.product(HERO,range(5))):
            print(*row,flush=True)
