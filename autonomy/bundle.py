"""Build two offline deliverables from explicit source allowlists. Never uploads."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
import argparse
import json
import re

import moa
import studio

PINNED={
    'team-input.json':'2ec656101f260e4727a4cc32e269a1906fe8b0a6da841b93700cd1946f071395',
    'input.json':'4149f266341178b0f6a53f43fa22acd6cec2af98c914c4cd88ac9e7f7b78471e',
    'catalog.json':'e305d089e76623740829858c681df57a48910e332ffe8fd2928cf7b28b3263fb',
}
SOURCE=('team_graph.py','teams.py','industry.py','practice.py','closings.py','market.py',
        'studio.py','settle_due.py','local.py','night.py','follow.py','runtime.py','policy.py','moa.py',
        'office.py','readmodel.py','publication.py','inquiry.py','inquiry_evaluation.py',
        'bora.py','bora_fixtures.py','snapshot_checks.py','snapshot.py','restore_drill.py','status_limit.py','review.html',*studio.SCRIPTS,*studio.STYLES)
STATIC_LIMIT=512*1024  # Local review budget, not a provider's quota.
LOCAL_LIMIT=4*1024*1024


def asset(path):
    if path.resolve()!=path.absolute() or not path.is_file() or path.stat().st_nlink!=1:
        raise ValueError('Unexpected input path')
    return path.read_bytes().replace(b'\r\n',b'\n')


def fixtures():
    output={}
    for name,expected in PINNED.items():
        contents=asset(moa.INPUT.with_name(name))
        if moa.digest(contents)!=expected or json.loads(contents).get('synthetic') is not True:
            raise ValueError('Unreviewed public fixture')
        output[name]=contents
    return output


def static_page(examples,limit=STATIC_LIMIT):
    data=json.loads(examples['input.json'])
    catalog=json.loads(examples['catalog.json'])
    # A closed set of public examples. No user database and no inquiry records.
    payload=moa.encode(dict(period=data['period'],cases=moa.review(data),catalog=catalog))
    html=asset(moa.HERE/'review.html').decode()
    csp="""<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; base-uri 'none'">"""
    html=html.replace('<title>',csp+'<title>')
    html=html.replace('/*STYLE*/',asset(moa.HERE/'square.css').decode())
    html=html.replace('/*PAYLOAD*/',payload.replace('<',r'\u003c'))
    html=html.replace('/*APP*/',asset(moa.HERE/'square.js').decode())
    if (len(html.encode())>limit or re.search(r'fetch\s*\(|WebSocket|XMLHttpRequest|X-Smax|'
            r'localhost|127\.0\.0\.1|https?://|company\.sqlite|<iframe|sendBeacon|serviceWorker',html,re.I)):
        raise ValueError('Static boundary exceeded')
    return html.encode()


def build(out):
    examples=fixtures()
    static=static_page(examples)
    files={'autonomy/'+k:asset(moa.HERE/k) for k in SOURCE}
    files.update({'docs/autonomy/examples/'+k:v for k,v in examples.items()})
    files['START.cmd']=b'@echo off\r\ncd /d "%~dp0"\r\npython -B -X utf8 autonomy\\studio.py --folder "%~dp0demo"\r\nif errorlevel 1 pause\r\n'
    files['START.md']=('''# SMAX² 합성 실험실

Windows 11과 Python 3.11에서 시험한 로컬 개발판입니다. 압축을 새 폴더에 풀고 START.cmd를 실행하세요.
기존 회사 자료, 실계정, API 키와 인터넷 연결이 필요하지 않습니다.
가상 회사 두 곳의 기록은 이 폴더 안의 demo에만 저장됩니다. 다른 사람과 demo를 공유하지 마세요.

직원 설정에서 경리 모아를 추가하고 합성 시험과 승인 요청을 거친 뒤 허용 범위를 확인하세요.
첫 원장을 실행하고 결정함에서 추가 증빙 확인을 맡기세요. 업무 현황에서 감액 도착을 선택하면 해소 근거가 나타납니다.
같은 달의 첫 원장을 다시 선택해 재개를 확인하세요. 성장 연구소에서 보라의 분리 시험과 복구도 시도할 수 있습니다.

이 앱은 브라우저와 같은 컴퓨터의 실행기만 사용합니다. 예약은 업무 현황에서 직접 확인하고 터미널에서 Ctrl+C로 종료합니다.
브라우저를 닫은 뒤에도 이미 승인한 예약을 한 번 처리할 수 있습니다. 압축을 푼 위치에서 한빛 공방은 아래 명령을 사용하세요.
여름 문구는 마지막 인수만 south로 바꿉니다. 합성 폴더 demo는 START.cmd로 먼저 만들어야 합니다.

    python -B -X utf8 autonomy/settle_due.py demo north

명령을 시작할 때 시각이 지난 예약만 한 번에 최대 16개 확인하고 종료합니다. PC에 상주 작업이 생기지 않습니다.
DONE과 IDLE은 처리가 끝났거나 현재 할 일이 없는 경우입니다. PARTIAL은 다음 묶음이 남은 경우이고, HOLD는 확인이 필요한 경우입니다.
업무 현황에서 마지막 신호와 검토본을 확인하세요. 정지 또는 철회된 위임은 이 명령으로 다시 열 수 없습니다.
실제 출금, 게시, 전송 또는 운영 위임을 수행하지 않습니다. 여러 사람의 인증이나 운영 용도로 사용하지 마세요.

## 복원 연습 A23

직접 생성한 합성 사본에만 사용하세요. 다른 사람이 만든 파일은 열지 마세요.
첫 PC에서 압축을 푼 위치의 PowerShell을 열고 아래 명령으로 정산 검토본 두 건과 정정 마감본을 준비합니다.

    python -B -X utf8 autonomy/restore_drill.py make A23-copy

결과의 receipt와 history 값을 별도로 보관하세요. 같은 프로그램과 A23-copy 폴더 전체를 다른 Windows PC에 복사합니다.
둘째 PC에서 마지막 인수를 첫 PC의 receipt 값으로 바꾸고 새 폴더 이름을 지정해 실행합니다.

    python -B -X utf8 autonomy/restore_drill.py verify A23-copy A23-new RECEIPT_VALUE

두 history 값이 같고 기존 예약 0건, 이전 위임 차단, 검토본 2건과 재승인 후 3건이 확인되어야 합니다.
도구는 장치 식별 정보를 수집하지 않습니다. 실제 두 PC에서 시험했는지는 별도 입회 기록에 남겨야 합니다.
새 결과는 A23-new에만 남습니다. START.cmd로 여는 demo와 별개입니다.
''').encode()
    if sum(map(len,files.values()))>LOCAL_LIMIT or len(files)!=len(SOURCE)+len(examples)+2:
        raise ValueError('Local package boundary exceeded')
    out.mkdir(parents=True,exist_ok=False)
    public=out/'example'
    public.mkdir()
    (public/'index.html').write_bytes(static)
    hashes={name:moa.digest(raw) for name,raw in files.items()}
    files['checksums.json']=moa.encode(hashes).encode()
    archive=out/'SMAX-Studio.zip'
    with ZipFile(archive,'x') as z:
        for name,payload in sorted(files.items()):
            z.writestr(ZipInfo(name),payload,compress_type=ZIP_DEFLATED,compresslevel=8)
    with ZipFile(archive) as z:
        if z.testzip() or sorted(z.namelist())!=sorted(files):
            raise ValueError('Archive mismatch')
        if any(z.read(name)!=data for name,data in files.items()):
            raise ValueError('Archive readback failed')
    receipt=dict(local_files=len(files),local_bytes=archive.stat().st_size,
                 local_digest=moa.digest(archive.read_bytes()),static_files=['index.html'],
                 static_bytes=len(static),static_digest=moa.digest(static),
                 sources=hashes,static_limit=STATIC_LIMIT,local_limit=LOCAL_LIMIT)
    (out/'build.json').write_text(moa.encode(receipt),encoding='utf8')
    return receipt


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('new_directory',type=Path)
    result=build(p.parse_args().new_directory)
    print(moa.encode({k:v for k,v in result.items() if k!='sources'}))
