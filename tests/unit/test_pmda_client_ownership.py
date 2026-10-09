"""Default DrugFuture operations with owner-checked fakes; no live requests."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
import threading
from unittest.mock import AsyncMock

import httpx
import pytest

import sources.pmda_drugfuture as module


HTML = """<html><table><tr><th>product</th></tr><tr>
<td>MockDrug product</td><td>MockDrug</td><td>Mock brand</td>
<td>MockDrug ingredient</td><td>Mock manufacturer</td><td>2000-01-01</td>
<td><a href='mock.pdf'>IF PDF</a></td></tr></table></html>"""


@pytest.fixture
def fake_clients(monkeypatch):
    clients = []
    borrowed = {}
    registry_lock = threading.Lock()
    options = {"post_barrier": None, "post_status": 200}

    class OwnerClient:
        def __init__(self, **_kwargs):
            self.owner_loop = asyncio.get_running_loop()
            self.is_closed = False
            self.close_calls = 0
            self.calls = []
            with registry_lock:
                clients.append(self)

        def assert_owner(self):
            assert asyncio.get_running_loop() is self.owner_loop, "foreign event loop client use"
            assert not self.is_closed, "closed client reuse"

        async def post(self, url, **kwargs):
            self.assert_owner()
            self.calls.append(("POST", url, kwargs))
            if options["post_barrier"] is not None:
                options["post_barrier"].wait(timeout=5)
            return httpx.Response(options["post_status"], text=HTML,
                                  request=httpx.Request("POST", url))

        async def get(self, url, **kwargs):
            self.assert_owner()
            self.calls.append(("GET", url, kwargs))
            if url.endswith("mock.pdf"):
                return httpx.Response(200, content=b"%PDF-1.4\n" + b"mock" * 350,
                                      request=httpx.Request("GET", url))
            return httpx.Response(200, text=HTML, request=httpx.Request("GET", url))

        async def aclose(self):
            assert asyncio.get_running_loop() is self.owner_loop, "foreign event loop client close"
            self.close_calls += 1
            self.is_closed = True

    async def acquire():
        loop = asyncio.get_running_loop()
        with registry_lock:
            client = borrowed.get(loop)
        if client is None or client.is_closed:
            client = OwnerClient()
            with registry_lock:
                borrowed[loop] = client
        return client

    provider = AsyncMock(side_effect=acquire)
    monkeypatch.setattr(module, "HTTP_POOL_AVAILABLE", True)
    monkeypatch.setattr(module, "get_http_client", provider)
    return clients, provider, OwnerClient, options


def test_same_source_reacquires_borrowed_client_in_two_consecutive_task_loops(fake_clients):
    clients, provider, _factory, _options = fake_clients
    source = module.PMDADrugFutureClient()

    async def once():
        result = await source.search_drug("MockDrug")
        assert len(result) == 1
        local = source.client
        await source.close()
        assert not local.is_closed and source.client is None
        await local.aclose()  # The pool owner, rather than this source, closes it.

    asyncio.run(once())
    asyncio.run(once())
    assert provider.await_count == 2 and len(clients) == 2
    assert clients[0].owner_loop is not clients[1].owner_loop
    assert len(source._metrics_history) == 2
    assert all(metric.status == "success" and metric.data_count == 1 for metric in source._metrics_history)
    assert source._clients_by_loop == {}


@pytest.mark.asyncio
async def test_public_close_never_closes_a_borrowed_pool_client(fake_clients):
    clients, _provider, _factory, _options = fake_clients
    source = module.PMDADrugFutureClient()
    await source.search_drug("MockDrug")
    client = source.client
    assert source._client_needs_close is False
    await source.close()
    await source._close_client()
    assert client.close_calls == 0 and not client.is_closed
    assert (await client.get("https://mock.invalid/another-source")).status_code == 200
    await client.aclose()
    assert len(clients) == 1


@pytest.mark.asyncio
async def test_download_initializes_its_local_client_and_records_actual_fetch(fake_clients, tmp_path, monkeypatch):
    clients, provider, _factory, _options = fake_clients
    monkeypatch.chdir(tmp_path)
    source = module.PMDADrugFutureClient()
    path = await source.download_if_pdf("https://mock.invalid/mock.pdf", "MockDrug")
    assert path is not None and path.read_bytes().startswith(b"%PDF-1.4")
    assert path.resolve().is_relative_to(tmp_path.resolve())
    assert provider.await_count == 1
    assert clients[0].calls[0][0:2] == ("GET", "https://mock.invalid/mock.pdf")
    assert source._metrics_history[-1].step_name == "FETCH"
    assert source._metrics_history[-1].status == "success"
    await source.close()
    assert clients[0].close_calls == 0
    await clients[0].aclose()


@pytest.mark.asyncio
async def test_homepage_operation_initializes_its_own_local_client(fake_clients):
    clients, provider, _factory, _options = fake_clients
    source = module.PMDADrugFutureClient()
    result = await source._search_from_homepage("MockDrug")
    assert len(result) == 1
    assert provider.await_count == 1
    assert clients[0].calls[0][0:2] == ("GET", module.DRUGFUTURE_PMDA_BASE_URL)
    await source.close()
    assert not clients[0].is_closed
    await clients[0].aclose()


def test_owned_fallback_reuses_within_loop_and_closes_before_next_loop(fake_clients, monkeypatch):
    clients, provider, factory, _options = fake_clients
    monkeypatch.setattr(module, "HTTP_POOL_AVAILABLE", False)
    monkeypatch.setattr(module.httpx, "AsyncClient", factory)
    source = module.PMDADrugFutureClient()

    async def once():
        await source.search_drug("MockDrug")
        client = source.client
        assert source._client_needs_close is True
        assert await source._initialize_client() is client
        await source.close()
        assert client.is_closed and client.close_calls == 1
        assert source.client is None

    asyncio.run(once())
    asyncio.run(once())
    provider.assert_not_awaited()
    assert len(clients) == 2 and clients[0].owner_loop is not clients[1].owner_loop
    assert source._clients_by_loop == {}


def test_concurrent_borrowed_search_keeps_alternate_request_on_local_client(fake_clients):
    clients, _provider, _factory, options = fake_clients
    options.update(post_status=404, post_barrier=threading.Barrier(2))
    source = module.PMDADrugFutureClient()

    async def once():
        result = await source.search_drug("MockDrug")
        client = source.client
        assert len(result) == 1
        assert [call[0] for call in client.calls] == ["POST", "GET"]
        await source.close()
        assert not client.is_closed
        await client.aclose()

    with ThreadPoolExecutor(max_workers=2) as executor:
        tasks = [executor.submit(lambda: asyncio.run(once())) for _ in range(2)]
        for task in tasks:
            task.result(timeout=10)
    assert len(clients) == 2
    assert len(source._metrics_history) == 2
    assert all(metric.status == "success" for metric in source._metrics_history)


@pytest.mark.asyncio
async def test_decorated_search_records_and_propagates_actual_initialization_error(fake_clients, monkeypatch):
    source = module.PMDADrugFutureClient()
    monkeypatch.setattr(module, "get_http_client", AsyncMock(side_effect=RuntimeError("synthetic owner initialization failure")))
    with pytest.raises(RuntimeError, match="synthetic owner initialization failure"):
        await source.search_drug("MockDrug")
    assert len(source._metrics_history) == 1
    metric = source._metrics_history[0]
    assert metric.step_name == "QUERY" and metric.status == "error"
    assert metric.data_count == 0 and "synthetic owner initialization failure" in metric.error_message
    await source.close()


def test_fallback_close_only_closes_current_owner_loop(fake_clients, monkeypatch):
    clients, _provider, factory, _options = fake_clients
    monkeypatch.setattr(module, "HTTP_POOL_AVAILABLE", False)
    monkeypatch.setattr(module.httpx, "AsyncClient", factory)
    source = module.PMDADrugFutureClient()
    ready, release = threading.Event(), threading.Event()
    other = {}

    async def background():
        other["client"] = await source._initialize_client()
        ready.set()
        try:
            assert await asyncio.to_thread(release.wait, 5)
            assert not other["client"].is_closed
            await other["client"].get("https://mock.invalid/fallback-other-loop")
        finally:
            await source.close()

    async def foreground():
        client = await source._initialize_client()
        await source.close()
        assert client.is_closed and not other["client"].is_closed
        assert len(source._clients_by_loop) == 1

    with ThreadPoolExecutor(max_workers=1) as executor:
        task = executor.submit(lambda: asyncio.run(background()))
        try:
            assert ready.wait(timeout=5)
            asyncio.run(foreground())
        finally:
            release.set()
        task.result(timeout=10)
    assert len(clients) == 2 and all(client.is_closed and client.close_calls == 1 for client in clients)
    assert source._clients_by_loop == {}

