import pytest
from sources.base import BaseDataSource, DataSourceResult


class MockDataSource(BaseDataSource):
    def __init__(self):
        self.before_called = False
        self.after_called = False
        self._query_called = False

    def get_source_name(self) -> str:
        return "MockSource"

    async def _do_query(self, drug_name: str) -> DataSourceResult:
        self._query_called = True
        return {
            "status": "success",
            "drug_name": drug_name,
            "source": "MockSource",
        }

    def before_query(self, drug_name: str) -> None:
        self.before_called = True

    def after_query(self, result: DataSourceResult) -> None:
        self.after_called = True


class FailingDataSource(BaseDataSource):
    def get_source_name(self) -> str:
        return "FailingSource"

    async def _do_query(self, drug_name: str) -> DataSourceResult:
        raise ConnectionError("Network unreachable")


class TestBaseDataSource:
    def test_get_source_name(self):
        ds = MockDataSource()
        assert ds.get_source_name() == "MockSource"

    @pytest.mark.asyncio
    async def test_query_calls_do_query(self):
        ds = MockDataSource()
        result = await ds.query("metformin")
        assert ds._query_called is True
        assert result["status"] == "success"
        assert result["drug_name"] == "metformin"
        assert result["source"] == "MockSource"

    @pytest.mark.asyncio
    async def test_query_calls_before_hook(self):
        ds = MockDataSource()
        await ds.query("metformin")
        assert ds.before_called is True

    @pytest.mark.asyncio
    async def test_query_calls_after_hook(self):
        ds = MockDataSource()
        await ds.query("metformin")
        assert ds.after_called is True

    @pytest.mark.asyncio
    async def test_query_handles_exception(self):
        ds = FailingDataSource()
        result = await ds.query("metformin")
        assert result["status"] == "error"
        assert result["source"] == "FailingSource"
        assert "Network unreachable" in result.get("error_detail", "")

    @pytest.mark.asyncio
    async def test_before_hook_receives_drug_name(self):
        received = {}

        class TrackingSource(BaseDataSource):
            def get_source_name(self) -> str:
                return "Tracking"

            async def _do_query(self, drug_name: str) -> DataSourceResult:
                return {"status": "success", "drug_name": drug_name, "source": "Tracking"}

            def before_query(self, drug_name: str) -> None:
                received["drug_name"] = drug_name

        ds = TrackingSource()
        await ds.query("empagliflozin")
        assert received.get("drug_name") == "empagliflozin"

    @pytest.mark.asyncio
    async def test_after_hook_receives_result(self):
        received = {}

        class TrackingSource(BaseDataSource):
            def get_source_name(self) -> str:
                return "Tracking"

            async def _do_query(self, drug_name: str) -> DataSourceResult:
                return {"status": "success", "drug_name": drug_name, "source": "Tracking"}

            def after_query(self, result: DataSourceResult) -> None:
                received["status"] = result["status"]

        ds = TrackingSource()
        await ds.query("empagliflozin")
        assert received.get("status") == "success"

    @pytest.mark.asyncio
    async def test_on_error_returns_error_result(self):
        ds = FailingDataSource()
        result = await ds.query("metformin")
        assert result["status"] == "error"
        assert "note" in result
        assert "ConnectionError" in result["note"]
