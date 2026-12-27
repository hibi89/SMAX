import unittest
from unittest.mock import patch
import collect,brief

class Checks(unittest.TestCase):
    def test_board(self):
        p='posts/001-item.md'
        link='## [001 · test]('+p+')'
        self.assertEqual(sum(collect.board_checks(link+'\n[again]('+p+')',[p]).values()),0)
        self.assertEqual(collect.board_checks(link+'\n'+link,['posts/003-a.md']),dict(duplicate=1,broken=1,unlisted=1))

    def test_refresh(self):
        def scan(k):
            if k=='results':raise ValueError()
            return {'files':{'a':'1','b':'2'}}
        old={'sources':{'board':{'files':{'a':'1','b':'1','c':'3'},'changes':{'a':'before','b':'before'}},
                        'results':{'at':'previous','files':{'sensitive':'unavailable'}}}}
        with patch.object(collect,'scan',scan):
            s=collect.collect(old)['sources']
        self.assertEqual(s['board']['changes']['a'],'before')
        self.assertNotEqual(s['board']['changes']['b'],'before')
        self.assertEqual(s['board']['removed'],['c'])
        self.assertEqual(s['results'],{'error':True,'last':'previous'})

    def test_routes(self):
        feed={'sources':{'board':{'files':{'posts/007-joint-01.md':'a'}},'peter':{'files':{'x':'2'}}}}
        todo,revs=brief.tasks(feed,{'peter/x':'2'},'전체')
        self.assertEqual(len(todo),1)
        self.assertIn('자동 상정 제외',next(iter(todo.values())))
        self.assertEqual(brief.tasks(feed,revs,'셜록')[0],{})
        self.assertTrue(brief.tasks(feed,{'peter/x':'1'},'피터 빅셀')[0])
        self.assertEqual(brief.route('lab','plans/06-speech.md')[0],'한스 짐머')

    def test_privacy(self):
        public={'phase':'투표','rev':1}
        private={'votes':{'person':'secret'},'doc':{'title':'secret'},'room':'secret'}
        self.assertEqual(brief.summarize({'A':public}),brief.summarize({'A':dict(public,**private)}))
        self.assertNotIn('secret',str(brief.summarize({'A':dict(public,**private)})))
        self.assertIn('복구 필요',brief.summarize({'A':public,'B':{'phase':'복구 필요','rev':2}})[0])

if __name__=='__main__':unittest.main()
