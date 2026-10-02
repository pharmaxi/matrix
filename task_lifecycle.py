"""Cooperative cancellation of query event loops running in worker threads."""
import asyncio
import threading

_controls = {}
_lock = threading.Lock()


def run_query(task_id, store, factory):
    async def run():
        loop = asyncio.get_running_loop()
        pipeline = asyncio.create_task(factory())
        with _lock:
            _controls[task_id] = (loop, pipeline)
            if store[task_id].get("status") == "CANCELLED":
                pipeline.cancel()
        try:
            return await pipeline
        except asyncio.CancelledError:
            return store[task_id]
        finally:
            with _lock:
                _controls.pop(task_id, None)
    return asyncio.run(run())


def cancel_query(task_id, store):
    with _lock:
        task = store.cancel(task_id)
        control = _controls.get(task_id)
        if task["status"] == "CANCELLED" and control:
            loop, pipeline = control
            loop.call_soon_threadsafe(pipeline.cancel)
        return task
