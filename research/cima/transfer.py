"""Pre-committed observation budget trial on UCI optical digits. No dependency on sklearn."""
import base64
import hashlib
import zlib
import math
from collections import Counter,defaultdict
from pathlib import Path
from statistics import mean
from cases import dump,seed
import random

DATA_ID='68aea062d35a127749050fa0e52dca09d6569ac08092c925610e0954e172dde2'
ARMS_D=('single','repeat','vote','pool','adaptive')
NAMES_D=['단독 64칸','같은 16칸 반복','다른 칸 투표','거리 벡터 공유','어려울 때 추가']
ATTR='E. Alpaydin & C. Kaynak (1998) · UCI Optical Recognition of Handwritten Digits · doi.org/10.24432/C50P49 · CC BY 4.0 · subset via scikit-learn, recoded and re-split.'


def samples():
    b=zlib.decompress(base64.b64decode((Path(__file__).resolve().parent/'data/digits.b64').read_bytes()))
    if hashlib.sha256(b).hexdigest()!=DATA_ID:raise ValueError('digits dataset failed validation')
    return [(b[i:i+64],b[i+64]) for i in range(0,len(b),65)]


def model(train):
    by=defaultdict(list)
    for row,label in train:by[label].append(row)
    return [[sum(p)/len(p) for p in zip(*by[c])] for c in range(10)]


def mask(w):
    if w==1:return []
    return sorted(random.Random(seed('occlusion',w)).sample(range(64),4+4*((w-2)%6)))


def measure(row,centers,hidden):
    # Four disjoint 16-pixel shards. Every reviewer uses the same train-only centroids.
    obs=[0 if j in hidden else v for j,v in enumerate(row)]
    blocks=[[math.fsum((obs[j]-c[j])**2 for j in range(k,64,4)) for c in centers] for k in range(4)]
    order=sorted(range(10),key=blocks[0].__getitem__)
    margin=blocks[0][order[1]]-blocks[0][order[0]]
    choices=[min(range(10),key=ds.__getitem__) for ds in blocks]
    pooled=[math.fsum(z) for z in zip(*blocks)]
    counts=Counter(choices)
    # Deterministic tie rule. Repeated identical deterministic views must agree.
    vote=min(range(10),key=lambda i:(-counts[i],i))
    return dict(views=choices,margin=margin,vote=vote,pool=min(range(10),key=pooled.__getitem__),
                single=min(range(10),key=lambda c:math.fsum((v-m)**2 for v,m in zip(obs,centers[c]))))


def evaluate(w):
    data=samples()
    centers=model(data[:1000])
    hidden=mask(w)
    dev=[(measure(x,centers,hidden),y) for x,y in data[1000:1320]]
    def penalty(t):
        return mean((p['views'][0] if p['margin']>=t else p['pool'])!=y for p,y in dev)+.05*mean(
             .25 if p['margin']>=t else 1 for p,y in dev)
    t=min((0,5,10,20,40,60,80,120,160,240,320,10000),key=penalty)
    trace=[]
    for j,(x,y) in enumerate(data[1320:],1320):
        p=measure(x,centers,hidden)
        pred={k:p[k] for k in ('single','pool','vote')}
        pred['repeat']=p['views'][0]
        early=p['margin']>=t
        pred['adaptive']=pred['repeat'] if early else pred['pool']
        trace.append(dict(idx=j,gold=y,pred=pred,early=early,views=p['views'],margin=round(p['margin'],3)))
    stats={}
    for name in ARMS_D:
        s=Counter((z['pred']['single']==z['gold'],z['pred'][name]==z['gold']) for z in trace)
        cells=sum(16 if name=='adaptive' and z['early'] else 64 for z in trace)
        stats[name]=dict(correct=sum(z['pred'][name]==z['gold'] for z in trace),win=s[False,True],
            lose=s[True,False],pixels=cells)
    return dict(wave=w,mask=hidden,threshold=t,stats=stats,trace=trace,data=DATA_ID,
                credit=ATTR,n=len(trace))


def markup(data):
    from report import table,esc
    images=samples()
    stats=data['stats']
    display=table(['방법','정답 / 477','단독 대비 구함','망침','평균 관측 칸'],
        [[name,stats[k]['correct'],stats[k]['win'],stats[k]['lose'],round(stats[k]['pixels']/data['n'],1)]
        for k,name in zip(ARMS_D,NAMES_D)])
    examples=[]
    for win in (True,False):
        for z in data['trace']:
            p=z['pred']
            if (p['single']==z['gold'])==win or (p['vote']==z['gold'])!=win:continue
            grid=''.join(f'<i style="background:rgb({245-v*13},{247-v*10},{240-v*9})"></i>'
                         for v in [0 if i in data['mask'] else x for i,x in enumerate(images[z['idx']][0])])
            summary=f'#{z["idx"]} · 정답 {z["gold"]} · 단독 {p["single"]} · 투표 {p["vote"]}'
            examples.append(f'<details><summary>{summary}</summary><div style="display:grid;grid-template-columns:repeat(8,16px);grid-auto-rows:16px;width:128px">{grid}</div><p>각 분류기의 답 {z["views"]} · 거리 공유 {p["pool"]}</p></details>')
            break
    return f"""<h2>다른 데이터에서도 협력이 유리할까?</h2>
<p>공개 손글씨 477건 · 분류기 네 개가 16칸씩 보고 표결하거나, 숫자별 거리 정보를 공유합니다. 단독은 전체 64칸을 봅니다. 같은 칸 반복은 동일한 결정론적 분류를 네 번 할 때의 값입니다.</p>
{display}<p>가려진 칸 {len(data['mask'])}개 · 추가 검토 기준 {data['threshold']} · 관측 칸은 정책상 사용량으로, 실제 속도나 토큰이 아닙니다. 거리의 합은 단독 계산과 수학적으로 같습니다. 통제군입니다.</p>
{''.join(examples)}<p class="legend">{esc(ATTR)} 새 분할을 썼고, 회차 간 같은 평가 손글씨를 재사용합니다. 언어 모델의 성능과 분리합니다.</p>"""
