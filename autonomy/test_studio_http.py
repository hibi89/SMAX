"""Exercise the actual loopback boundary with synthetic actors and unauthenticated requests."""
from http.client import HTTPConnection
from threading import Thread
from unittest.mock import patch
import json
import sqlite3
import unittest

import local
from test_office import Fixture


class Http(Fixture):
    def setUp(self):
        super().setUp()
        self.http,_=local.server(self.root,portal=self.portal)
        self.thread=Thread(target=self.http.serve_forever,kwargs={'poll_interval':0.03},daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.http.shutdown()
        self.http.server_close()
        self.thread.join(timeout=3)
        self.assertFalse(self.thread.is_alive())

    def ask(self,body,token=None,*,method='POST',path='/local',headers=None):
        host='127.0.0.1:'+str(self.http.server_port)
        fields={'Content-Type':'application/json','Origin':'http://'+host,
                'X-Smax':token if token is not None else self.a.key}
        if headers:
            fields.update(headers)
        raw=body if isinstance(body,bytes) else json.dumps(body,ensure_ascii=False).encode()
        req=HTTPConnection(host,timeout=6)
        try:
            req.request(method,path,raw,fields)
            response=req.getresponse()
            data=response.read()
            self.assertEqual(response.getheader('Cache-Control'),'no-store')
            self.assertIn("frame-ancestors 'none'",response.getheader('Content-Security-Policy'))
            self.assertNotIn(str(self.root).encode(),data)
            if token:
                self.assertNotIn(token.encode(),data)
            return response.status, data
        finally:
            req.close()

    def test_transport_and_malformed(self):
        o={'action':'overview'}
        self.assertEqual(self.ask(o)[0],200)
        for header in [{'Origin':'null'},{'Host':'invalid'},{'Content-Type':'text/plain'},
                       {'X-Smax':'unissued'}]:
            self.assertEqual(self.ask(o,headers=header)[0],403)
        self.assertEqual(self.ask(o,path='/wrong')[0],403)
        self.assertEqual(self.ask(b'x',headers={'Content-Length':'1000001'})[0],413)
        for bad in (b'null',b'{',b'{"action":"overview","action":"draft"}',b'{"n":NaN}'):
            self.assertEqual(self.ask(bad)[0],400)
        status,html=self.ask(b'',method='GET',path='/')
        self.assertEqual(status,200)
        self.assertNotIn(self.a.key.encode(),html)
        self.assertNotIn(b'P100,P100,',html)

    def test_reason_codes_and_replay(self):
        req=self.a.form('draft',0)
        self.assertEqual(self.ask(req),self.ask(req))
        self.assertEqual(self.ask(dict(req,title='other'))[0],409)
        self.assertEqual(self.ask(dict(req,workspace='north'))[0],403)
        no_id=dict(req)
        del no_id['request_id']
        self.assertEqual(self.ask(no_id)[0],422)
        for field in ('actor','role','workspace','space','path','command'):
            self.assertEqual(self.ask(dict(req,**{field:'local'}))[0],403)
        with patch.object(local,'connect',side_effect=sqlite3.OperationalError('private-name')):
            code,data=self.ask({'action':'overview'})
        self.assertEqual(code,503)
        self.assertNotIn(b'private-name',data)
        self.assertEqual(json.loads(data)['retry_after_s'],5)

    def test_no_access_after_switch_or_logout(self):
        self.a.activate()
        job=self.a.run()
        a=self.a
        selection=dict(action='select',choice='south',scope_ref=a.state['scope_ref'])
        status,data=self.ask(selection)
        self.assertEqual(status,200)
        key=json.loads(data)['key']
        self.assertEqual(self.ask({'action':'overview'})[0],403)
        for action in ('read','export','case','run.detail','search','pending','history'):
            self.assertEqual(self.ask(a.form(action,id=job),key)[0],403)
        self.portal.drop(key)
        self.assertEqual(self.ask({'action':'overview'},key)[0],403)

    def test_tick_dedup_and_lifecycle(self):
        a=self.a
        a.activate()
        when=self.now.replace(minute=1)
        a.call('schedule',due=when.strftime('%Y-%m-%dT%H:%M'),consent=True)
        self.now=when
        cmd=a.form('poll_due')
        first=self.ask(cmd)
        self.assertEqual(first[0],200)
        self.assertEqual(json.loads(first[1])['dispatched'],1)
        self.assertEqual(self.ask(cmd),first)
        self.assertEqual(a.refresh()['counts']['outputs'],1)
        self.assertEqual(a.call('read',id=a.state['recent'][0]['job_id'])['payments'],0)


if __name__=='__main__':
    unittest.main()
