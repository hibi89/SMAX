"""Disposable local SMAX demonstration. Never opens the regular inbox."""
import tempfile
import webbrowser
from pathlib import Path
import orderdesk
import orders

def demo(folder):
    inbox=orders.folders(folder)[1]
    for batch,items in [('good',orders.EXAMPLE['orders']),('missing',orders.EXAMPLE['orders'][:1])]:
        path=inbox/(batch+'.ready.json')
        path.write_text(orders.encode(dict(orders.EXAMPLE,batch=batch,retry_key=batch,orders=items)),'utf8')
    orders.scan(folder)
    return orderdesk.start(folder)

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='smax-order-demo-') as folder:
        http,url,close=demo(Path(folder))
        print('SMAX | Synthetic order demo. Close the console with Ctrl+C to exit.')
        if not webbrowser.open(url):print('Open locally:',url)
        try:http.serve_forever()
        except KeyboardInterrupt:pass
        finally:close()
