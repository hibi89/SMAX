"""Start the existing SMAX local edition with a separate read-only order inbox."""
from contextlib import closing
import sqlite3
import threading
import webbrowser
import local
import orders

def poll(folder,stop,health,seconds=10):
    while not stop.is_set():
        try:
            orders.scan(folder)
            health.update(ok=True,last=orders.now())
        except (OSError,sqlite3.Error,ValueError):
            health.update(ok=False,last=orders.now())
        stop.wait(seconds)

def start(folder=local.HOME,seconds=10):
    # Process-local extension. Keep Moa's version and existing delegation intact.
    original=local.transact
    health={'ok':None,'last':None,'seconds':seconds}
    stop=threading.Event()
    def transact(root,req):
        if req.get('action')=='orders.pending':
            cursor=req.get('cursor')
            if cursor is not None and not isinstance(cursor,str):
                raise ValueError('페이지를 다시 열어 주세요.')
            try:
                with closing(orders.connect(root)) as db:
                    db.execute('BEGIN')
                    return orders.feed.page(db,'pending',10,cursor)
            except (OSError,sqlite3.Error,ValueError):
                raise ValueError('전체 미해결 목록을 다시 확인하세요.') from None
        if req.get('action')=='orders.status':
            try:
                snapshot=orders.summary(root)
                for r in snapshot['items']:
                    r['issue_count']=len(r['issues'])
                    r['issues']=r['issues'][:10]
                return dict(snapshot,watch=dict(health))
            except (OSError,sqlite3.Error,ValueError):
                raise ValueError('주문 검산 기록을 열 수 없습니다.') from None
        result=original(root,req)
        if req.get('action')=='state':result['ordersEnabled']=True
        return result
    local.transact=transact
    http,url=local.server(folder)
    worker=threading.Thread(target=poll,args=(folder,stop,health,seconds),daemon=True)
    worker.start()
    def finish():
        stop.set()
        worker.join(timeout=10)
        http.server_close()
        local.transact=original
    return http,url,finish

if __name__=='__main__':
    local.start_worker(local.HOME)
    http,url,finish=start()
    print('SMAX | Order checks every 10 seconds. Close this console to stop the order inbox.')
    print('Inbox:',orders.folders(local.HOME)[1])
    if not webbrowser.open(url):print('Open locally:',url)
    try:http.serve_forever()
    except KeyboardInterrupt:pass
    finally:finish()
