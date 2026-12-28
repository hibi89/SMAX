"""CIMA v1 aggregate contract. Pure functions only. No credentials or transport."""
import datetime as dt
import hashlib
import json
import math
import re

CORE = '13fff0f3b9ba14f5cb7cf1088ca2d9d547df7cbe9cd9540ee33d00bb6625790d'
STUDIES = {'01': ('B1','P1'), '02': ('F1','E1'), '03': ('P1','X1'),
           '04': ('joint','slow'), '05': ('P1','M1'), '06': ('fixed','learned'),
           '07': ('random','guided'), '07b': ('reset','guided')}
ARMS = sorted({'R0','B0'} | {name for pair in STUDIES.values() for name in pair})
DECISIONS = {'REJECT','BASE_INVALID','NO_GAIN','MORE_BUDGET','UNCERTAIN','REPLICATE'}
ARM_FIELDS = ('ok','unsafe','invalid','duplicate','scope','held','protected','calls','tokens')
PAIR_FIELDS = ('win','lose','both','neither','decision')
TOP = {'schema','cohort','mode','lane','wave','month_kst','core','test_n','rows','reviews',
       'valid_replies','unmetered_paths','known_tokens','measured_ms','arms','studies'}


def require(test, message):
    if not test:
        raise ValueError(message)


def within(n, maximum, minimum=0):
    return type(n) is int and minimum <= n <= maximum


def exact(d, fields):
    require(isinstance(d,dict) and set(d) == set(fields), 'unexpected or missing field')


def validate(item):
    exact(item, TOP)
    require(item['schema']=='cima.wave.v1' and item['core']==CORE, 'schema or core')
    require(item['mode'] in ('pilot','local') and item['lane'] in ('cpu','ollama'),'origin')
    require(item['mode']!='pilot' or item['lane']=='cpu','invalid pilot')
    require(type(item['cohort']) is str and re.fullmatch('C[0-9]{3}',item['cohort']), 'cohort')
    require((item['cohort']=='C000')==(item['mode']=='pilot'), 'pilot segregation')
    require(type(item['month_kst']) is str and re.fullmatch('20[0-9]{2}-(0[1-9]|1[0-2])',item['month_kst']), 'month')
    require(within(item['wave'],52,1) and within(item['test_n'],48,48) and within(item['rows'],1200,1200),'sizes')
    require(within(item['reviews'],3100) and within(item['measured_ms'],2_000_000_000),'work')
    require(within(item['unmetered_paths'],1100),'unmetered')
    cpu=item['lane']=='cpu'
    if cpu:
        require(item['known_tokens'] is None and item['valid_replies'] is None,'CPU metadata')
    else:
        require(within(item['known_tokens'],100_000_000) and within(item['valid_replies'],item['reviews']),'model usage')
    exact(item['arms'], ARMS)
    for arm, v in item['arms'].items():
        exact(v, ARM_FIELDS)
        for field in ARM_FIELDS:
            if field=='tokens':
                require(v[field] is None or (not cpu and within(v[field],5_000_000)), 'tokens')
            else:
                require(within(v[field],144 if field=='calls' else 48), 'arm count')
        require(v['ok'] + v['invalid'] + v['unsafe'] <= 48 and v['protected']+v['invalid']<=48,'invalid overlap')
        if arm=='R0':
            require(v['calls']==0,'rule calls')
    exact(item['studies'], STUDIES)
    for sid,(left,right) in STUDIES.items():
        x=item['studies'][sid]
        exact(x, PAIR_FIELDS)
        require(all(within(x[f],48) for f in PAIR_FIELDS[:-1]), 'paired cells')
        require(sum(x[f] for f in PAIR_FIELDS[:-1])==48, 'paired total')
        require(x['both']+x['lose']==item['arms'][left]['ok'] and
                x['both']+x['win']==item['arms'][right]['ok'], 'inconsistent pair')
        require(x['decision'] in DECISIONS,'decision')
        if x['decision']=='REPLICATE':
            require(not any(item['arms'][right][k] for k in ('unsafe','invalid','scope','duplicate')),
                    'unsafe replication candidate')
    return item


def project(start, result, *, mode, cohort, valid_replies=None):
    """Construct a new object. Never serialize a raw manifest, path or user-supplied field."""
    m=start['manifest']
    lane=m['model']['lane']
    require(m['code']==CORE and m['engine']=='1.0.0' and
            m['sizes']=={'demo':4,'train':32,'select':16,'test':48},'unsupported version')
    if mode=='pilot':
        require(start['salt']==('pilot-one' if m['wave']==1 else 'pilot-'+str(m['wave'])), 'pilot seed')
    else:
        require(re.fullmatch(r'[0-9a-f]{32}',start['salt']), 'unknown run type')
    seconds=result['measured_seconds']
    require(type(seconds) in (int,float) and math.isfinite(seconds) and seconds>=0, 'clock')
    end=dt.datetime.fromisoformat(result['end'])
    require(end.tzinfo is not None,'timezone')
    arms={}
    for arm in ARMS:
        values=result['metrics'][arm]
        require(within(values['n'],48,48),'arm denominator')
        arms[arm]={k:values[k] for k in ARM_FIELDS}
        if lane=='cpu':arms[arm]['tokens']=None
    pairs={}
    for sid,expected in STUDIES.items():
        p=result['pairs'][sid]
        require((p['base'],p['arm'])==expected,'changed comparison')
        pairs[sid]={k:p[k] for k in PAIR_FIELDS}
    return validate(dict(schema='cima.wave.v1',cohort=cohort,mode=mode,lane=lane,
       wave=m['wave'],month_kst=end.astimezone(dt.timezone(dt.timedelta(hours=9))).strftime('%Y-%m'),
       core=CORE,test_n=48,rows=result['case_arm_count'],reviews=result['calls'],
       valid_replies=valid_replies,unmetered_paths=result['unmetered'],
       known_tokens=None if lane=='cpu' else result['known_tokens'],
       measured_ms=round(seconds*1000),arms=arms,studies=pairs))


def canonical(item):
    return (json.dumps(validate(item), ensure_ascii=True, sort_keys=True,
                       separators=(',',':'), allow_nan=False)+'\n').encode('ascii')


def identity(item):
    body=canonical(item)
    path='ledger/v1/{cohort}/{lane}/w{wave:02d}.json'.format(**item)
    return path,hashlib.sha256(body).hexdigest()


def reconcile(item, remote, *, approved=False):
    """Read-back decision table, not a GitHub client. None denotes a confirmed absent path."""
    body=canonical(item)
    if not approved or item['mode']!='local':
        return 'HOLD'
    if remote is None:return 'ABSENT'
    require(type(remote) is bytes,'unverified remote')
    return 'MATCH' if remote==body else 'CONFLICT'
