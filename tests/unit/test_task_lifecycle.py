import asyncio, threading, time
from concurrent.futures import ThreadPoolExecutor
from task_lifecycle import run_query, cancel_query
from task_queue_persistent import PersistentTaskQueue

def test_cancel_pending_and_terminal_states_never_resurrect(tmp_path):
    store=PersistentTaskQueue(tmp_path/'tasks.db')
    store['a']={'status':'PENDING','result':None}
    stale=store['a']
    assert cancel_query('a',store)['status']=='CANCELLED'
    store.update('a',status='DONE',result={'fake':True})
    store['a']={**stale,'status':'RUNNING'}
    assert store['a']['status']=='CANCELLED'
    assert store['a']['result'] is None
    store['done']={'status':'DONE'}
    assert cancel_query('done',store)['status']=='DONE'

def test_running_coroutines_stop_and_queued_cancel_runs_no_work(tmp_path):
    store=PersistentTaskQueue(tmp_path/'tasks.db')
    store['active']={'status':'RUNNING'}
    started=threading.Event(); stopped=threading.Event()
    async def pipeline():
        started.set()
        try: await asyncio.sleep(100)
        finally: stopped.set()
    with ThreadPoolExecutor(max_workers=1) as executor:
        future=executor.submit(run_query,'active',store,pipeline)
        assert started.wait(2)
        assert cancel_query('active',store)['status']=='CANCELLED'
        assert future.result(timeout=2)['status']=='CANCELLED'
        assert stopped.is_set()
    store['queued']={'status':'CANCELLED'}
    async def forbidden(): raise AssertionError('cancelled queued task ran')
    assert run_query('queued',store,forbidden)['status']=='CANCELLED'
