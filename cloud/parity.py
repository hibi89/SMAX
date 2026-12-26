"""Compare supported synthetic ledger decisions against the local Python engine."""
from pathlib import Path
import sys,subprocess,json
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'autonomy'))
import local
texts=[]
for q in [1,5,50,95,100,101]:
    for r in [0,1,5,40,41]:
        for credit in [0,1,5,60,100]:
            t=local.SAMPLE.replace('청구,I11,P100,1,부품A,EA,100,','청구,I11,P100,1,부품A,EA,'+str(q)+',')
            if r:
                t=t.replace('5,24000,R12',str(r)+',24000,R12')
            else:
                t='\n'.join(line for line in t.splitlines() if not line.startswith('반품,'))+'\n'
            if credit:t+=f'감액,C1,P100,1,부품A,EA,{credit},24000,I11'
            texts.append(t)
js="""import {compute} from './engine.mjs'
import {readFileSync} from 'node:fs'
console.log(JSON.stringify(JSON.parse(readFileSync(0,'utf8')).map(t=>{
 try{return compute(t)[0]}catch{return null}
})))"""
results=json.loads(subprocess.check_output(['node','--input-type=module','-e',js],input=json.dumps(texts).encode(),cwd=here))
for i,(t,r) in enumerate(zip(texts,results,strict=True)):
    try: row=local.compute(t)[1][0]
    except ValueError:
        assert r is None,i
        continue
    assert r and all(row[k]==r[k] for k in ('ordered','net','price','bill','due','status','difference')),(i,row,r)
print('PASS',len(texts),'synthetic input comparisons')
