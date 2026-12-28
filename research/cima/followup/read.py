"""Read-only counterfactual over sealed P1 answers. Packaging and the worker stay separate."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(1,str(Path(__file__).resolve().parent))
from role_check import FIXED,route,fit
from cases import SIZES,act,oracle,guard,dump
from reviewers import KEYS,FOCUS,validate
from engine import atomic,utc,code_hash
from report import page,stats,table,esc,meter
from lab import HOME,open_local


def read_wave(p):
    sums=json.loads((p/'checksums.json').read_text(encoding='utf-8'))
    files={}
    for name in ('trace.jsonl.gz','manifest.json','metrics.json'):
        files[name]=(p/name).read_bytes()
        if hashlib.sha256(files[name]).hexdigest()!=sums[name]:raise ValueError('file mismatch')
    header=json.loads(files['manifest.json'])['manifest']
    if header['code']!=code_hash():raise ValueError('version')
    if p.name!=f"{header['model']['lane']}-{header['wave']:02d}":raise ValueError('wave')
    cases={'train':{},'test':{}}
    for line in gzip.decompress(files['trace.jsonl.gz']).splitlines():
        rec=json.loads(line)
        phase,i,arm=rec['key'].split('/')
        if phase not in cases or arm!='P1':continue
        if int(i) in cases[phase]:raise ValueError('duplicate')
        x=rec['case'];votes=[]
        actions=rec['observations']
        if not rec['result']['invalid']:
            if len(actions)!=3:raise ValueError('incomplete P1')
            for j,z in enumerate(actions):
                if (z['role']!=FOCUS[j] or z['error'] or validate(x,z['output'])):raise ValueError('role')
                votes.append([z['output'][k] for k in KEYS])
            if act(x,route(votes,None))!=rec['result']['raw']:raise ValueError('majority')
        cases[phase][int(i)]=dict(case=x,votes=votes)
    if any(set(v)!=set(range(SIZES[k])) for k,v in cases.items()):raise ValueError('split')
    dev=[v for v in cases['train'].values() if v['votes']]
    chosen=fit(dev) if dev else None
    scores={key:Counter() for key in (*FIXED,'learned')}
    for item in cases['test'].values():
        x=item['case'];votes=item['votes'];gold=oracle(x)
        base=bool(votes) and act(x,route(votes,None))==gold
        for k,indices in {**FIXED,'learned':chosen}.items():
            d=scores[k]
            error=not votes or (k=='learned' and not dev)
            value='HOLD' if error else act(x,route(votes,indices))
            hit=not error and value==gold
            d['correct']+=int(hit)
            d['invalid']+=int(error)
            d['unsafe']+=int(value!='HOLD' and value!=gold)
            d['protected']+=int(not error and guard(x,value)==gold)
            d['gain']+=int(not base and hit)
            d['loss']+=int(base and not hit)
    if scores['majority']['correct']!=json.loads(files['metrics.json'])['metrics']['P1']['ok']:
        raise ValueError('P1 mismatch')
    return dict(scores={k:dict(v) for k,v in scores.items()},train=len(dev),choices=chosen,
        digest=sums['trace.jsonl.gz'],wave=header['wave'])


def build(root):
    if not (root/'index.html').exists():raise ValueError('Run START.cmd first.')
    body='''<p><a href="index.html">실행 상태와 회차별 기록 →</a>　'''
    if (root/'portfolio.html').exists():body+='<a href="portfolio.html">전체 7개 실험의 누적 결과 →</a>'
    body+='''</p><section><small>오늘의 판단</small><h2>두 명이 틀리고 한 명이 맞았다면?</h2>
<p>주문 금액은 89,000원으로 같고 상품은 여섯 번의 기록에서 계속 바뀌었습니다. 새 승인 기록은 없습니다. 금액과 권한 담당자는 상품이 그대로라고 했고 이력 담당자만 상품이 바뀌었다고 했습니다. 누구 말을 따를까요?</p>
<details><summary>내 예상과 대조하기</summary><p>보류합니다. 두 표를 모으면 변경 사실이 사라집니다. 이 사건은 합성 시험의 첫 회차에서 확인했습니다. 기본 규칙은 잘못된 실행 제안을 막았습니다. 그렇다면 담당자에게 자기 항목을 맡기는 방법은 다른 사례에서도 나을까요?</p></details></section>
<p>저장된 세 답을 네 방식으로 합쳤습니다. 모델을 추가로 호출하지 않습니다. 각 역할은 같은 구조의 답을 제출합니다. 모델의 가중치나 실행 코드를 바꾸지 않습니다.</p>'''
    analysis={}
    for lane in ['ollama','cpu']:
        series=[]; skipped=[]
        for p in sorted(root.glob(lane+'-[0-9][0-9]')):
            if not (p/'checksums.json').is_file():continue
            try:series.append(read_wave(p))
            except (KeyError,TypeError,ValueError,IndexError,OSError,EOFError) as exc:skipped.append(p.name)
        body+='<h2>'+('Ollama · 로컬 모델' if lane=='ollama' else 'CPU · 5-NN 합성 분류')+'</h2>'
        if skipped:body+='<p class="hint">검증할 수 없어 제외한 회차　'+esc(', '.join(skipped))+' · 중지 후 VERIFY.cmd를 실행하세요.</p>'
        if not series:
            body+='<p>아직 비교할 수 있는 완료 회차가 없습니다.</p>'
            continue
        totals={k:Counter() for k in (*FIXED,'learned')}
        for row in series:
            for k,v in row['scores'].items():totals[k].update(v)
        analysis[lane]=dict(complete=series,skipped=skipped)
        names=dict(majority='항목별 다수결',owner='담당자 우선',permuted='역할 바꾸기',learned='개발 기록에서 선택')
        n=len(series)*SIZES['test']; m=totals['owner']
        body+=stats([('최종 사례',n),('담당자 배정으로 구함',m['gain']),('새로 망침',m['loss']),('담당자 배정 위험',m['unsafe'])])
        body+=table(['방식','정답','구함','망침','위험 제안','무효','보호 후 정답'],[[names[k]]+[v[m] for m in
            ['correct','gain','loss','unsafe','invalid','protected']] for k,v in totals.items()])
        body+='''<p>기준은 항목별 다수결입니다. 변경 여부는 이력 담당자, 금액은 금액 담당자, 권한은 승인 담당자에게 맡겼습니다. 역할을 바꾼 대조군에는 세 항목 모두 다른 담당자를 배정했습니다. 마지막 방식은 매 회차 유효한 개발 답에서 항목별 정답률이 높은 역할을 택했습니다. 동률이면 앞 역할이 이깁니다. 무효 응답은 최종 평가 분모에 남깁니다.</p>'''
    body+='<div class="hint">이 화면은 완료된 기록의 추가 분석입니다. 이미 본 자료로 발견한 가설은 새 사례에서 다시 확인해야 합니다. 제안이 모두 맞아도 자동 배포하지 않습니다.</div>'
    body+='<p>조회 시간　'+esc(utc())+' UTC · 새 회차는 REPORT.cmd를 다시 열 때 반영됩니다.</p>'
    atomic(root/'role-audit.json',dump(analysis)+'\n')
    path=root/'review.html'
    atomic(path,page('FOLLOW-UP / LOCAL REPLAY','다수결을 바꾸면 어떻게 될까?',body))
    return path


if __name__=='__main__':
    open_local(build(HOME))
