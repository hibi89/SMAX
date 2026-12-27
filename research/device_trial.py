"""Finite local-device rehearsal. No install, inherited API credentials or remote data.

--verify only uses saved metrics and the fixed synthetic corpus. --run requires
the exact approved local tag and bytes, a compatible existing offline runtime
and sufficient headroom. No changes are made to the desktop inference service.
"""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns as now
import argparse
import hashlib
import http.client
import json
import math
import os
import platform
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import time

import model_trial as trial
from model_trial import require, canonical, digest, unique, resources

WEIGHTS='85e4a5b7b8ef0e48af0e8658f5aaab9c2324c76c1641493f4d1e25fce54b18b9'
RUNTIME='92a460dda6ca7c0f19d1ca638c3a28872f55106096f4dd1840afc4875883f1fd'
BACKEND='455b67058941f61ab00101fc87a34bd8fe9b25e9c2f0cc196b3ef50ce58ca076'
LAYERS=26
LOCAL='127.0.0.1'
ALIAS='smax-synthetic'
CHILD_BASE=['--offline','--host',LOCAL,'--no-webui','--no-ui-mcp-proxy','--no-slots',
            '--load-mode','none','--parallel','1','--gpu-layers',str(LAYERS),'--device','Vulkan1','--fit','off','--verbosity','4',
            '--ctx-size','768','--threads','2','--threads-batch','2','--batch-size','96',
            '--ubatch-size','96','--predict','32','--cache-ram','0','--reasoning','off',
            '--alias',ALIAS]


def flags(layers):
    require(type(layers) is int and layers in (LAYERS,37), 'unknown device profile')
    result=CHILD_BASE.copy()
    result[result.index('--gpu-layers')+1]=str(layers)
    return result


def identify():
    require(trial.rpc('ps').get('models')==[], 'desktop model busy')
    tags=[x for x in trial.rpc('tags')['models'] if x.get('name')==trial.MODEL]
    require(len(tags)==1, 'installation unavailable')
    trial.check_model(tags[0])
    conn=http.client.HTTPConnection(LOCAL,11434,timeout=8)
    try:
        conn.request('POST','/api/show',canonical(dict(model=trial.MODEL)).encode(),
                     {'Content-Type':'application/json'})
        res=conn.getresponse()
        require(res.status==200,'local model description unavailable')
        doc=json.loads(res.read(2_000_000),object_pairs_hook=unique)
    finally:
        conn.close()
    require(not doc.get('remote_host') and not doc.get('remote_model')
            and doc['details']['quantization_level']==trial.QUANT
            and doc['model_info']['general.architecture']=='qwen3'
            and doc['model_info']['qwen3.block_count']==36, 'not the registered local model')
    lines=[s[5:].strip().strip('"') for s in doc['modelfile'].splitlines() if s.startswith('FROM ')]
    require(len(lines)==1, 'unexpected model description')
    blob=Path(lines[0])
    require(blob.is_absolute() and blob.name=='sha256-'+WEIGHTS and blob.parent.name=='blobs'
            and blob.stat().st_size==2497280480, 'model location')
    base=Path(os.environ['LOCALAPPDATA'])/'Programs'/'Ollama'/'lib'/'ollama'
    exe=base/'llama-server.exe'
    dll=base/'vulkan'/'ggml-vulkan.dll'
    for file,expected in ((exe,RUNTIME),(dll,BACKEND),(blob,WEIGHTS)):
        require(file.is_file() and file.resolve()==file.absolute() and not file.is_symlink(),'file scope')
        with file.open('rb') as stream:
            require(hashlib.file_digest(stream,'sha256').hexdigest()==expected,'local bytes changed')
    return blob,exe,dll


def guard(start=False):
    import psutil
    power=psutil.sensors_battery()
    require(power and power.power_plugged is True,'AC power required')
    ram=psutil.virtual_memory().available//1048576
    api=shutil.which('nvidia-smi')
    require(api, 'missing device observer')
    raw=subprocess.check_output([api,'--query-gpu=name,temperature.gpu,memory.total,memory.free',
                                 '--format=csv,noheader,nounits'],timeout=6).decode('ascii')
    card,temp,total,free=map(str.strip,raw.strip().split(','))
    result=dict(free_mib_before=ram,gpu_free_mib=int(free),gpu_c=int(temp),
                gpu_total_mib=int(total),gpu_name=card)
    check_limits(result,start)
    require(not trial.rpc('ps')['models'], 'desktop model busy')
    return result


def check_limits(r,initial=False):
    require(r['gpu_name']=='NVIDIA GeForce GTX 1050 Ti' and
            0<=r['gpu_c']<83 and r['free_mib_before']>=(3072 if initial else 1536)
            and (3072 if initial else 384)<=r['gpu_free_mib']<=r['gpu_total_mib'],
            'memory, device or temperature threshold')


def owned_port(worker,port):
    import psutil
    connections=worker.net_connections(kind='inet')
    require(all(c.laddr.ip==LOCAL and (not c.raddr or c.raddr.ip==LOCAL) for c in connections),
            'unexpected socket')
    return any(c.status==psutil.CONN_LISTEN and c.laddr.port==port for c in connections)


def call(port,key,payload=None):
    conn=http.client.HTTPConnection(LOCAL,port,timeout=70 if payload else 2)
    try:
        headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'}
        if payload is None:
            conn.request('GET','/health',headers=headers)
        else:
            conn.request('POST','/v1/chat/completions',canonical(payload).encode(),headers)
        res=conn.getresponse()
        if not payload and res.status==503:
            return None
        require(res.status==200,'local protocol status '+str(res.status))
        raw=res.read(131073)
        require(len(raw)<=131072,'local response size')
        doc=json.loads(raw,object_pairs_hook=unique)
        require(isinstance(doc,dict),'invalid response')
        return doc
    finally:
        conn.close()


def environment(exe,dll,temp):
    # Limit the child to local libraries. No inherited service flags, proxy configuration or tools.
    env={k:v for k,v in os.environ.items() if k.upper() in
         ('SYSTEMROOT','WINDIR','COMSPEC','PATHEXT','PROCESSOR_ARCHITECTURE','NUMBER_OF_PROCESSORS')}
    env.update(GGML_BACKEND_PATH=str(dll),TEMP=str(temp),TMP=str(temp),
               PATH=os.pathsep.join(map(str,(dll.parent,exe.parent,Path(os.environ['SystemRoot'])/'System32'))))
    return env


def validate_warmup(log):
    # A server can return 'ok' from /health even when its warmup graph failed.
    failed=re.search(r'failed to compute graph|graph_compute:.*failed with error|'
                     r'llama_process\(\) failed|decode\(\) failed|Compute error\.',log,re.I)
    require(not failed, 'startup graph failed, do not issue requests')


@contextmanager
def engine(temp,layers=LAYERS):
    import psutil
    started=now()
    prerequisites=guard(True)
    blob,exe,dll=identify()
    env=environment(exe,dll,temp)
    listing=subprocess.check_output([str(exe),'--offline','--list-devices'],
              env=env,cwd=temp,timeout=10,creationflags=subprocess.CREATE_NO_WINDOW,
              stderr=subprocess.STDOUT).decode(errors='replace')
    require(re.search(r'(?m)^\s*Vulkan1: NVIDIA GeForce GTX 1050 Ti \(',listing),
            'registered graphics card unavailable')
    conditions=guard(True)
    with socket.socket() as reservation:
        reservation.bind((LOCAL,0))
        port=reservation.getsockname()[1]
    secret=secrets.token_urlsafe(32)
    gate=temp/'auth.txt'
    gate.write_text(secret+'\n',encoding='ascii')
    args=[str(exe),*flags(layers),'--port',str(port),'--api-key-file',str(gate),'--model',str(blob)]
    prepared=now()
    log=temp/'device.log'
    with log.open('xb') as err:
        process=subprocess.Popen(args,env=env,cwd=temp,
                creationflags=subprocess.CREATE_NO_WINDOW,stdin=subprocess.DEVNULL,
                stdout=err,stderr=err)
        try:
            worker=psutil.Process(process.pid)
            until=time.monotonic()+100
            while time.monotonic()<until:
                require(process.poll() is None, 'device startup failed')
                try:
                    if owned_port(worker,port) and (call(port,secret) or {}).get('status')=='ok':
                        break
                except (ConnectionError,TimeoutError):
                    pass
                time.sleep(.2)
            else:
                raise ValueError('device startup timeout')
            warmed=now()
            raw=log.read_text('utf-8',errors='replace')
            validate_warmup(raw)
            require(re.search(r'using device Vulkan1 \(NVIDIA GeForce GTX 1050 Ti\)',raw),
                    'device selection unconfirmed')
            offload=re.findall(r'offloaded (\d+)/(\d+) layers to GPU',raw)
            require(offload and tuple(map(int,offload[-1]))==(layers,37),'unconfirmed offload')
            context=re.findall(r'\bn_ctx\s*=\s*(\d+)',raw)
            require(context and int(context[-1])==768,'unconfirmed context')
            require(not gate.is_symlink(),'credential scope')
            gate.unlink()
            meta=dict(guard_before=prerequisites,guard_launch=conditions,
                verify_ns=prepared-started,startup_ns=warmed-prepared,
                offloaded=int(offload[-1][0]),layers=int(offload[-1][1]),
                observed_context=int(context[-1]),device='Vulkan1',load_mode='none',
                runtime_flags=digest(flags(layers)))
            yield worker,port,secret,meta
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)


def packet(row):
    src=trial.request(row)
    return dict(model=ALIAS,messages=src['messages'],stream=False,temperature=0,
                seed=71007,max_tokens=32,cache_prompt=True,
                response_format={'type':'json_schema','json_schema':{
                    'name':'review','strict':True,'schema':src['format']}})


def parse(response,decode=trial.decision):
    require(response.get('model')==ALIAS and len(response.get('choices',()))==1, 'unknown output')
    choice=response['choices'][0]
    message=choice['message']
    require(not message.get('tool_calls') and not message.get('function_call'), 'tools disabled')
    verdict=decode(dict(message=message,done=True,done_reason=choice.get('finish_reason')))
    usage=response['usage']
    require(usage['total_tokens']==usage['prompt_tokens']+usage['completion_tokens'],'token counts')
    return verdict,usage['prompt_tokens'],usage['completion_tokens']


def execute(worker,port,key,meter,row,initial,*,encode=packet,decode=trial.decision):
    import psutil
    t0=now()
    observation=guard()
    require(owned_port(worker,port),'owned loopback required')
    payload=encode(row)
    fingerprint=digest(payload)
    task=row['id']
    t=now()
    rule=trial.inquiry.risk(row)
    rule_ns=now()-t
    admission=meter.reserve(task,1,trial.TARIFF.tool,trial.TARIFF.revision,trial.LIMIT,fingerprint)
    require(admission['acquired'],'duplicate inference')
    try:
        start=now()
        result=call(port,key,payload)
        verdict,prompt,output=parse(result,decode)
        duration=now()-start
        usage=resources.Usage(1,prompt,output,math.ceil(duration/1e6))
    except Exception:
        meter.complete(task,1,state='UNCERTAIN')
        raise
    receipt=meter.complete(task,1,usage,state='OK' if verdict is not None else 'FAILED')
    require(not receipt['reason'],'token or time overrun')
    timings=result.get('timings',{})
    cpu=worker.cpu_times()
    return dict(kind='prediction',segment_start=initial,id=task,request=fingerprint,
                rule=rule,rule_ns=rule_ns,model=verdict,model_ns=duration,attempt=1,
                prompt=prompt,output=output,prompt_cached=timings.get('cache_n'),
                evaluated=timings.get('prompt_n'),client_rss=psutil.Process().memory_info().rss,
                server_rss=worker.memory_info().rss,service_cpu_seconds=cpu.user+cpu.system,
                client_cpu_seconds=time.process_time(),whole_ns=now()-t0,**observation)


def run(layers=LAYERS):
    batch=[trial.PREP,*trial.inputs()]
    with TemporaryDirectory(prefix='smax-device-') as scratch:
        temp=Path(scratch)
        n=len(batch)
        meter=resources.Meter(temp,'triage',resources.Usage(n,768*n,32*n,75000*n),0,[trial.TARIFF])
        with engine(temp,layers) as (worker,port,key,proof):
            start_cpu=worker.cpu_times()
            yield dict(kind='meta',backend='llama-local-gpu',model=trial.MODEL,digest=trial.PIN,
                    quant=trial.QUANT,blob=WEIGHTS,runtime=RUNTIME,device_library=BACKEND,
                    options=trial.OPTIONS,corpus=trial.INPUT_SHA,prompt_sha=digest(trial.INSTRUCTION),
                    os=platform.system(),python=platform.python_version(),sqlite=sqlite3.sqlite_version,
                    rate=trial.TARIFF.revision,start_cpu=start_cpu.user+start_cpu.system,**proof)
            for i,row in enumerate(batch):
                yield execute(worker,port,key,meter,row,i==0)
        require(not worker.is_running(), 'child still running')
        yield dict(kind='audit',closed=True,**meter.audit())


def validate_device(meta):
    options=flags(meta['offloaded'])
    require(meta['backend']=='llama-local-gpu' and meta['device']=='Vulkan1'
            and meta['runtime_flags']==digest(options) and meta['load_mode']=='none'
            and meta['blob']==WEIGHTS and meta['runtime']==RUNTIME
            and meta['device_library']==BACKEND and meta['layers']==37
            and meta['observed_context']==768,'runtime evidence')
    for key in ('guard_before','guard_launch'):
        check_limits(meta[key],True)


def review(data):
    meta=data[0]
    validate_device(meta)
    require(data[-1].get('closed') is True,'worker still running')
    observed=data[1:-1]
    trial.check_prefix(data,complete=True,request_fn=packet,initial_ram=1536)
    for i,row in enumerate(observed):
        check_limits(row)
        require(row['segment_start'] is (i==0) and row['whole_ns']>=row['model_ns'],
                'repeated call or invalid timing')
    require(len(observed)==41,'sample count')
    score=trial.scores(data)
    overlay=dict(startup_ns=meta['startup_ns'],verify_ns=meta['verify_ns'],
                 min_ram_mib=min(r['free_mib_before'] for r in observed),
                 min_gpu_free_mib=min(r['gpu_free_mib'] for r in observed),
                 max_gpu_c=max(r['gpu_c'] for r in observed),
                 client_max=max(r['client_rss'] for r in observed),
                 worker_max=max(r['server_rss'] for r in observed),
                 after_warmup_ns=sum(r['whole_ns'] for r in observed[1:]),
                 service_cpu_s=round(observed[-1]['service_cpu_seconds']-meta['start_cpu'],5),
                 client_cpu_s=round(observed[-1]['client_cpu_seconds']-observed[0]['client_cpu_seconds'],5))
    return dict(score,device=overlay)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    mode=cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--verify',type=Path)
    mode.add_argument('--run',type=Path,help='explicit device trial, new JSONL only')
    cli.add_argument('--layers',type=int,choices=(26,37),default=LAYERS,help='for --run only')
    args=cli.parse_args()
    path=args.run or args.verify
    if args.run:
        with path.open('x',encoding='utf8',newline='\n') as f:
            for r in run(args.layers):
                print(canonical(r),file=f,flush=True)
    print(json.dumps(review([json.loads(x,object_pairs_hook=unique)
                             for x in path.read_bytes().splitlines()]),indent=2))


if __name__=='__main__':
    main()
