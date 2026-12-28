"""Optional metadata watch. No text or result from this feature enters the runner."""
import http.client
import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from engine import atomic, utc, elapsed
from cases import dump
from report import esc,page

QUERY='(ti:"multi-agent" OR ti:"multi agent") AND (abs:coordination OR abs:topology OR abs:collaboration)'
TOPICS={'01':('debate','ensemble','sampling','baseline'),'02':('communication','message','share'),
        '03':('topology','dynamic','adaptive'),'04':('frequency','timescale','co-evolution'),
        '05':('memory','privacy','context'),'06':('routing','selection','router'),
        '07':('evol','search','optimization','improve')}
NS='{http://www.w3.org/2005/Atom}'


def parse(body):
    if len(body)>1000000 or b'<!' in body:raise ValueError('unsafe feed')
    feed=ET.fromstring(body)
    if feed.tag!=NS+'feed':raise ValueError('not atom')
    out={}
    for e in feed.findall(NS+'entry')[:20]:
        uid=e.findtext(NS+'id','')
        m=re.fullmatch(r'https?://arxiv\.org/abs/([0-9]{4}\.[0-9]{4,5}v[0-9]+)',uid)
        if not m:continue
        title=' '.join(e.findtext(NS+'title','').split())[:250]
        topic=(title+' '+e.findtext(NS+'summary','')).lower()
        tags=[k for k,words in TOPICS.items() if any(w in topic for w in words)]
        out[m[1]]=dict(title=title,tags=tags,seen=utc()[:10])
    return out


def download():
    params=urllib.parse.urlencode(dict(search_query=QUERY,start=0,max_results=20,
                                      sortBy='submittedDate',sortOrder='descending'))
    con=http.client.HTTPSConnection('export.arxiv.org',timeout=12)
    try:
        con.request('GET','/api/query?'+params,headers={'User-Agent':'SMAX-CIMA-Local/1.0 (metadata only)'})
        res=con.getresponse()
        if res.status!=200:raise OSError('arXiv status '+str(res.status))
        return parse(res.read(1000001))
    finally:con.close()


def update(log):
    if not (log.root/'literature.on').is_file():return
    before=log.status('radar_attempt')
    if before and elapsed(before)<7*86400:return
    log.status('radar_attempt',utc())
    try:
        papers=download()
        if not papers:raise ValueError('no records')
        path=log.root/'papers.json'
        old=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        for uid,p in papers.items():old.setdefault(uid,p)
        atomic(path,dump(old))
        items=[]
        for uid,p in sorted(old.items(),reverse=True):
            if not re.fullmatch(r'[0-9]{4}\.[0-9]{4,5}v[0-9]+',uid):continue
            items.append(f'<p><small>{esc(p["seen"])} · {esc(", ".join(p["tags"]))}</small><br><a href="https://arxiv.org/abs/{uid}">{esc(p["title"])}</a></p>')
        body='<p>arXiv API 제목과 초록 키워드로 분류한 읽기 후보입니다. 전문 검증과 실험 반영은 하지 않습니다.</p>'+''.join(items)
        atomic(log.root/'papers.html',page('arXiv · WEEKLY','다음에 읽을 논문',body))
        log.status('radar_state',str(len(old))+' records')
    except Exception as e:
        log.status('radar_state','UNAVAILABLE '+type(e).__name__)
