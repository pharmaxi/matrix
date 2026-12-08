"""Loop ownership with real httpx clients and entirely local mock transports."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
import threading

import httpx
import pytest

import http_client_pool as module


REAL_ASYNC_CLIENT = httpx.AsyncClient


@pytest.fixture
def owned_clients(monkeypatch):
    clients = []
    created_lock = threading.Lock()

    class OwnedAsyncClient(REAL_ASYNC_CLIENT):
        def __init__(self, **kwargs):
            self.owner_loop = asyncio.get_running_loop()
            self.closed_in_loop = None
            kwargs["transport"] = httpx.MockTransport(
                lambda request: httpx.Response(200, json={"mock": True}, request=request))
            super().__init__(**kwargs)
            with created_lock:
                clients.append(self)

        async def request(self, *args, **kwargs):
            assert asyncio.get_running_loop() is self.owner_loop, "client used in a different loop"
            return await super().request(*args, **kwargs)

        async def aclose(self):
            assert asyncio.get_running_loop() is self.owner_loop, "client closed in a different loop"
            self.closed_in_loop = asyncio.get_running_loop()
            await super().aclose()

    monkeypatch.setattr(module.httpx, "AsyncClient", OwnedAsyncClient)
    monkeypatch.setattr(module.HttpClientPool, "_instance", None)
    monkeypatch.setattr(module, "_global_pool", None)
    return clients


def test_two_consecutive_asyncio_runs_have_distinct_clients_and_owner_cleanup(owned_clients):
    async def once():
        pool = await module.get_http_pool()
        client = await module.get_http_client()
        response = await pool.get("https://mock.invalid/repeat")
        assert response.json() == {"mock": True}
        assert await module.get_http_client() is client
        assert pool.stats["is_initialized"] is True
        await module.cleanup_http_client()
        assert pool.stats["is_initialized"] is False
        return pool, client

    first_pool, first_client = asyncio.run(once())
    second_pool, second_client = asyncio.run(once())
    assert first_pool is second_pool
    assert first_client is not second_client
    assert first_client.owner_loop is not second_client.owner_loop
    assert all(client.is_closed and client.closed_in_loop is client.owner_loop for client in owned_clients)
    assert second_pool.stats["active_loop_pools"] == 0
    assert second_pool.stats["total_requests"] == second_pool.stats["successful_requests"] == 2
    assert second_pool.stats["failed_requests"] == 0


@pytest.mark.asyncio
async def test_same_loop_concurrent_gets_reuse_client_and_lock(owned_clients):
    clients = await asyncio.gather(*(module.get_http_client() for _ in range(20)))
    assert len(owned_clients) == 1
    assert all(client is clients[0] for client in clients)
    pool = await module.get_http_pool()
    resources = pool._loop_resources[asyncio.get_running_loop()]
    assert isinstance(resources.lock, asyncio.Lock)
    assert resources.client is clients[0]
    assert pool.stats["active_loop_pools"] == 1
    await module.cleanup_http_client()
    assert clients[0].is_closed
    assert pool._loop_resources == {}


def test_concurrent_thread_loops_have_independent_clients_and_locks(owned_clients):
    rendezvous = threading.Barrier(2)

    async def worker():
        pool = await module.get_http_pool()
        client = await module.get_http_client()
        lock = pool._loop_resources[asyncio.get_running_loop()].lock
        rendezvous.wait(timeout=5)
        response = await pool.get("https://mock.invalid/thread")
        assert response.status_code == 200
        await module.cleanup_http_client()
        return pool, client, lock

    with ThreadPoolExecutor(max_workers=2) as executor:
        tasks = [executor.submit(lambda: asyncio.run(worker())) for _ in range(2)]
        first, second = [task.result(timeout=10) for task in tasks]
    assert first[0] is second[0]
    assert first[1] is not second[1]
    assert first[2] is not second[2]
    assert first[1].owner_loop is not second[1].owner_loop
    assert all(client.is_closed and client.closed_in_loop is client.owner_loop for client in owned_clients)
    assert first[0].stats["total_requests"] == 2
    assert first[0].stats["active_loop_pools"] == 0


def test_cleanup_current_loop_does_not_close_another_active_loop(owned_clients):
    ready = threading.Event()
    release = threading.Event()
    other = {}

    async def background():
        other["client"] = await module.get_http_client()
        other["pool"] = await module.get_http_pool()
        ready.set()
        try:
            assert await asyncio.to_thread(release.wait, 5)
            assert not other["client"].is_closed
            assert (await other["client"].get("https://mock.invalid/still-active")).status_code == 200
        finally:
            await module.cleanup_http_client()

    async def foreground():
        client = await module.get_http_client()
        pool = await module.get_http_pool()
        assert pool.stats["active_loop_pools"] == 2
        await module.cleanup_http_client()
        assert client.is_closed
        assert not other["client"].is_closed
        assert pool.stats["active_loop_pools"] == 1
        assert pool.stats["is_initialized"] is False
        assert await module.get_http_pool() is other["pool"]

    with ThreadPoolExecutor(max_workers=1) as executor:
        task = executor.submit(lambda: asyncio.run(background()))
        try:
            assert ready.wait(timeout=5)
            asyncio.run(foreground())
        finally:
            release.set()
        task.result(timeout=10)
    assert all(client.is_closed for client in owned_clients)
    assert other["pool"].stats["active_loop_pools"] == 0


def test_closed_loop_records_are_discarded_without_closing_them_from_new_loop(owned_clients):
    async def unclean_owner():
        return await module.get_http_client()

    stale = asyncio.run(unclean_owner())
    assert stale.owner_loop.is_closed() and stale.closed_in_loop is None

    async def next_owner():
        client = await module.get_http_client()
        pool = await module.get_http_pool()
        assert client is not stale
        assert len(pool._loop_resources) == 1
        assert pool.stats["discarded_closed_loop_pools"] == 1
        assert stale.closed_in_loop is None
        await module.cleanup_http_client()
        return pool

    pool = asyncio.run(next_owner())
    assert pool._loop_resources == {}
    assert pool.stats["active_loop_pools"] == 0


@pytest.mark.asyncio
async def test_cleanup_can_recreate_client_within_same_owner_loop(owned_clients):
    first = await module.get_http_client()
    await module.cleanup_http_client()
    second = await module.get_http_client()
    assert first is not second and first.is_closed
    assert first.owner_loop is second.owner_loop
    await module.cleanup_http_client()


@pytest.mark.asyncio
async def test_concurrent_cleanup_and_get_keep_recreated_client_registered(owned_clients, monkeypatch):
    first = await module.get_http_client()
    entered = asyncio.Event()
    release = asyncio.Event()
    original_close = first.aclose

    async def slow_close():
        entered.set()
        await release.wait()
        await original_close()

    monkeypatch.setattr(first, "aclose", slow_close)
    closing = asyncio.create_task(module.cleanup_http_client())
    await entered.wait()
    getting = asyncio.create_task(module.get_http_client())
    await asyncio.sleep(0)
    assert not getting.done()
    release.set()
    await closing
    second = await getting
    pool = await module.get_http_pool()
    assert first.is_closed and second is not first and not second.is_closed
    assert pool._loop_resources[asyncio.get_running_loop()].client is second
    assert len(pool._loop_resources) == 1
    await module.cleanup_http_client()


@pytest.mark.asyncio
async def test_idle_cleanup_is_noop_and_reset_requires_owner_cleanup(owned_clients):
    await module.cleanup_http_client()
    pool = await module.get_http_pool()
    client = await module.get_http_client()
    with pytest.raises(RuntimeError, match="owner loop"):
        module.HttpClientPool.reset_instance()
    assert await module.get_http_pool() is pool and not client.is_closed
    await module.cleanup_http_client()
    module.HttpClientPool.reset_instance()
    assert await module.get_http_pool() is not pool

