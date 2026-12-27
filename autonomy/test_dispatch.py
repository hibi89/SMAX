from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import unittest

from dispatch import Lane,Work


class Scheduling(unittest.TestCase):
    def test_urgent_fair_oldest_and_stable_id_order(self):
        lane=Lane()
        items=[Work(k,w,k,ready,due) for k,w,ready,due in (
               ('q','a',1,80),('b','b',3,80),('a','a',1,80),('c','a',0,80),
               ('y','b',1,80),('z','c',2,20))]
        for w in reversed(items):
            lane.submit(w)
        order=[]
        while c:=lane.claim(5):
            order.append(c.work.key)
            self.assertEqual(lane.finish(c,6),'OK')
        self.assertEqual(order,['z','c','y','a','b','q'])
        self.assertEqual(lane.status()['peak'],1)
        self.assertEqual(lane.submit(items[0]),'OK')
        with self.assertRaises(ValueError):
            lane.submit(replace(items[0],workspace='elsewhere'))

    def test_backpressure_cancellation_and_fencing(self):
        lane=Lane(1,1)
        job=Work('id','w','a',0,10)
        first=lane.submit(job)
        self.assertEqual(first,'WAITING')
        c=lane.claim(1)
        self.assertEqual(lane.submit(replace(job,key='b')),'WAITING')
        self.assertEqual(lane.submit(replace(job,key='c')),'BACKPRESSURE')
        self.assertEqual(lane.status()['rejected'],1)
        self.assertEqual(lane.cancel('b'),'CANCELLED')
        self.assertEqual(lane.submit(replace(job,key='c')),'WAITING')
        self.assertEqual(lane.cancel('id'),'CANCELLING')
        self.assertIsNone(lane.claim(2))
        self.assertEqual(lane.finish(c,3),'CANCELLED')
        with self.assertRaises(ValueError):
            lane.finish(c,4)
        self.assertEqual(lane.finish(lane.claim(5),10),'DEADLINE')
        self.assertEqual(lane.status()['running'],0)

    def test_same_employee_single_occupancy_and_atomic_capacity(self):
        lane=Lane(4,10)
        with ThreadPoolExecutor(4) as workers:
            tasks=[workers.submit(lane.submit,Work(str(i),'w',str(i%2),0,20)) for i in range(100)]
            self.assertEqual(sum(t.result()=='WAITING' for t in tasks),10)
            pending=[workers.submit(lane.claim,2) for _ in range(10)]
            claimed=[t.result() for t in pending if t.result()]
        self.assertEqual(len(claimed),2)
        self.assertEqual(len({c.work.employee for c in claimed}),2)
        self.assertEqual(lane.status()['peak'],2)
        for c in claimed:
            lane.finish(c,10)
        self.assertIsNone(lane.claim(20))
        self.assertEqual(list(lane.status()['states'].values()).count('DEADLINE'),8)

    def test_no_early_or_unauthorized_slots(self):
        for n in (0,True,3,8):
            with self.assertRaises(ValueError):
                Lane(n)
        lane=Lane()
        lane.submit(Work('k','w','e',3,7))
        self.assertIsNone(lane.claim(2))
        job=lane.claim(3)
        with self.assertRaises(ValueError):
            lane.finish(job,2)
        self.assertEqual(lane.finish(job,4,'HOLD'),'HOLD')


if __name__=='__main__':
    unittest.main()
