"""
Tests for sources/pubmed.py - PubMed data source module.

Test coverage:
- Literature search
- Abstract retrieval
- Pagination handling
- Result formatting
- Error handling
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
import httpx
from sources import pubmed

from sources.pubmed import (
    query,
    get_source_name,
    _fetch_article_details,
    _parse_pubmed_xml,
)


@pytest.fixture(autouse=True)
def offline_pubmed(monkeypatch):
    monkeypatch.setattr(pubmed, "HTTP_POOL_AVAILABLE", True)
    monkeypatch.setattr(pubmed, "get_http_client", AsyncMock(return_value=MagicMock()))
    monkeypatch.setattr(pubmed.get_toolkit(), "rate_limit_ncbi", lambda: None)
    monkeypatch.setattr("sources.force_persist.force_persist", MagicMock())


class TestLiteratureSearch:
    """Test literature search functionality."""
    
    @pytest.fixture
    def mock_search_response(self):
        return {
            "esearchresult": {
                "count": "10",
                "retmax": 10,
                "idlist": ["12345678", "23456789", "34567890"],
                "querytranslation": '"atorvastatin"[Title/Abstract]',
            }
        }
    
    @pytest.fixture
    def mock_fetch_response(self):
        return """<?xml version="1.0"?>
        <PubmedArticleSet>
            <PubmedArticle>
                <MedlineCitation>
                    <PMID>12345678</PMID>
                    <Article>
                        <ArticleTitle>Bioequivalence study of atorvastatin in healthy volunteers</ArticleTitle>
                        <Journal>
                            <Title>Journal of Clinical Pharmacology</Title>
                        </Journal>
                        <PubDate>
                            <Year>2024</Year>
                        </PubDate>
                        <Abstract>
                            <AbstractText>This study evaluated the bioequivalence of atorvastatin.</AbstractText>
                        </Abstract>
                        <AuthorList>
                            <Author>
                                <LastName>Smith</LastName>
                                <ForeName>John</ForeName>
                            </Author>
                            <Author>
                                <LastName>Johnson</LastName>
                                <ForeName>Jane</ForeName>
                            </Author>
                        </AuthorList>
                    </Article>
                </MedlineCitation>
            </PubmedArticle>
            <PubmedArticle>
                <MedlineCitation>
                    <PMID>23456789</PMID>
                    <Article>
                        <ArticleTitle>Comparative bioavailability of atorvastatin formulations</ArticleTitle>
                        <Journal>
                            <Title>European Journal of Clinical Pharmacology</Title>
                        </Journal>
                        <PubDate>
                            <Year>2023</Year>
                        </PubDate>
                        <Abstract>
                            <AbstractText>A randomized crossover study comparing two formulations.</AbstractText>
                        </Abstract>
                    </Article>
                </MedlineCitation>
            </PubmedArticle>
        </PubmedArticleSet>
        """
    
    @pytest.mark.asyncio
    async def test_search_success(self, mock_search_response, mock_fetch_response):
        with patch("sources.pubmed.retry_http_request", new_callable=AsyncMock) as mock_retry:
            mock_retry.side_effect = [mock_search_response] * 10 + [mock_fetch_response]
            
            result = await query("atorvastatin")
            
            assert result["status"] == "partial"
            assert result["drug_name"] == "atorvastatin"
            assert result["source"] == "PubMed"
            assert "articles" in result
            assert result["count"] >= 1
            assert result["coverage"]["queries_executed"] == 10
            assert result["coverage"]["missing_pmids"] == ["34567890"]
            
    @pytest.mark.asyncio
    async def test_search_no_results(self):
        with patch("sources.pubmed.retry_http_request", new_callable=AsyncMock) as mock_retry:
            mock_retry.return_value = {
                "esearchresult": {
                    "count": "0",
                    "idlist": [],
                    "querytranslation": '"nonexistent_drug_xyz"[Title/Abstract]',
                }
            }
            
            result = await query("nonexistent_drug_xyz")
            
            assert result["status"] == "not_found"
            assert result["count"] == 0
            assert result["articles"] == []
            
    @pytest.mark.asyncio
    async def test_search_http_error(self):
        with patch("sources.pubmed.retry_http_request", new_callable=AsyncMock) as mock_retry:
            mock_retry.side_effect = httpx.HTTPStatusError(
                "500", request=MagicMock(), response=MagicMock(status_code=500)
            )
            
            result = await query("atorvastatin")
            
            assert result["status"] == "error"
            assert "500" in result.get("error_detail", "")
            
    @pytest.mark.asyncio
    async def test_search_timeout(self):
        with patch("sources.pubmed.retry_http_request", new_callable=AsyncMock) as mock_retry:
            mock_retry.side_effect = httpx.TimeoutException("Timeout")
            
            result = await query("atorvastatin")
            
            assert result["status"] == "error"
            assert "TimeoutException" in result.get("error_detail", "")


class TestAbstractRetrieval:
    """Test abstract retrieval functionality."""
    
    @pytest.fixture
    def sample_xml(self):
        return """<?xml version="1.0"?>
        <PubmedArticleSet>
            <PubmedArticle>
                <MedlineCitation>
                    <PMID>12345678</PMID>
                    <Article>
                        <ArticleTitle>Test Article Title</ArticleTitle>
                        <Journal>
                            <Title>Test Journal</Title>
                        </Journal>
                        <PubDate>
                            <Year>2024</Year>
                        </PubDate>
                        <Abstract>
                            <AbstractText>This is a test abstract that contains information about the study. It should be truncated if too long.</AbstractText>
                        </Abstract>
                        <AuthorList>
                            <Author>
                                <LastName>Smith</LastName>
                                <ForeName>John</ForeName>
                            </Author>
                        </AuthorList>
                    </Article>
                </MedlineCitation>
            </PubmedArticle>
        </PubmedArticleSet>
        """
    
    @pytest.mark.asyncio
    async def test_fetch_article_details_success(self, sample_xml):
        with patch("httpx.AsyncClient") as mock_client:
            fetch_response = MagicMock()
            fetch_response.status_code = 200
            fetch_response.text = sample_xml
            fetch_response.raise_for_status = MagicMock()
            
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=fetch_response
            )
            
            articles = await _fetch_article_details(["12345678"])
            
            assert len(articles) >= 1
            assert articles[0]["pmid"] == "12345678"
            assert articles[0]["title"] == "Test Article Title"
            
    @pytest.mark.asyncio
    async def test_fetch_article_details_empty_list(self):
        articles = await _fetch_article_details([])
        assert articles == []
        
    @pytest.mark.asyncio
    async def test_fetch_article_details_http_error(self):
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 404
            
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                side_effect=httpx.HTTPStatusError(
                    "404", request=MagicMock(), response=mock_response
                )
            )
            
            with pytest.raises(httpx.HTTPStatusError):
                await _fetch_article_details(["12345678"])


class TestPaginationHandling:
    """Test pagination handling functionality."""
    
    @pytest.mark.asyncio
    async def test_max_results_parameter(self):
        with patch("sources.pubmed.retry_http_request", new_callable=AsyncMock) as mock_retry:
            mock_retry.return_value = {
                "esearchresult": {
                    "count": "100",
                    "idlist": ["1", "2", "3", "4", "5"],
                }
            }
            
            result = await query("test_drug", max_results=5)
            
            assert mock_retry.called
            assert result["coverage"]["retmax"] == 5
            assert all(entry["retmax"] == 5 for entry in result["coverage"]["queries"].values())
            
    @pytest.mark.asyncio
    async def test_positive_total_without_returned_ids_is_error(self):
        with patch("sources.pubmed.retry_http_request", new_callable=AsyncMock) as mock_retry:
            mock_retry.return_value = {
                "esearchresult": {
                    "count": "50",
                    "idlist": [],
                }
            }
            
            result = await query("test_drug")
            
            assert result["status"] == "error"
            assert result["coverage"]["total_hits"] == 50
            assert result["coverage"]["retmax"] == 10
            assert result["coverage"]["truncated"] is True


class TestResultFormatting:
    """Test result formatting functionality."""
    
    def test_parse_pubmed_xml_basic(self):
        xml_text = """<?xml version="1.0"?>
        <PubmedArticleSet>
            <PubmedArticle>
                <MedlineCitation>
                    <PMID>12345678</PMID>
                    <Article>
                        <ArticleTitle>Test Title</ArticleTitle>
                        <Journal>
                            <Title>Test Journal</Title>
                        </Journal>
                        <PubDate>
                            <Year>2024</Year>
                        </PubDate>
                        <Abstract>
                            <AbstractText>Test abstract content.</AbstractText>
                        </Abstract>
                    </Article>
                </MedlineCitation>
            </PubmedArticle>
        </PubmedArticleSet>
        """
        
        articles = _parse_pubmed_xml(xml_text)
        
        assert len(articles) == 1
        assert articles[0]["pmid"] == "12345678"
        assert articles[0]["title"] == "Test Title"
        assert articles[0]["journal"] == "Test Journal"
        assert articles[0]["year"] == "2024"
        assert "Test abstract" in articles[0]["abstract"]
        assert articles[0]["url"] == "https://pubmed.ncbi.nlm.nih.gov/12345678/"
        
    def test_parse_pubmed_xml_multiple_articles(self):
        xml_text = """<?xml version="1.0"?>
        <PubmedArticleSet>
            <PubmedArticle>
                <MedlineCitation>
                    <PMID>11111111</PMID>
                    <Article>
                        <ArticleTitle>First Article</ArticleTitle>
                        <Journal><Title>Journal One</Title></Journal>
                        <PubDate><Year>2023</Year></PubDate>
                    </Article>
                </MedlineCitation>
            </PubmedArticle>
            <PubmedArticle>
                <MedlineCitation>
                    <PMID>22222222</PMID>
                    <Article>
                        <ArticleTitle>Second Article</ArticleTitle>
                        <Journal><Title>Journal Two</Title></Journal>
                        <PubDate><Year>2024</Year></PubDate>
                    </Article>
                </MedlineCitation>
            </PubmedArticle>
        </PubmedArticleSet>
        """
        
        articles = _parse_pubmed_xml(xml_text)
        
        assert len(articles) == 2
        assert articles[0]["pmid"] == "11111111"
        assert articles[1]["pmid"] == "22222222"
        
    def test_parse_pubmed_xml_with_authors(self):
        xml_text = """<?xml version="1.0"?>
        <PubmedArticleSet>
            <PubmedArticle>
                <MedlineCitation>
                    <PMID>12345678</PMID>
                    <Article>
                        <ArticleTitle>Test Title</ArticleTitle>
                        <AuthorList>
                            <Author>
                                <LastName>Smith</LastName>
                                <ForeName>John</ForeName>
                            </Author>
                            <Author>
                                <LastName>Johnson</LastName>
                                <ForeName>Jane</ForeName>
                            </Author>
                            <Author>
                                <LastName>Williams</LastName>
                                <ForeName>Bob</ForeName>
                            </Author>
                        </AuthorList>
                    </Article>
                </MedlineCitation>
            </PubmedArticle>
        </PubmedArticleSet>
        """
        
        articles = _parse_pubmed_xml(xml_text)
        
        assert "Smith John" in articles[0]["authors"]
        assert "Johnson Jane" in articles[0]["authors"]
        
    def test_parse_pubmed_xml_preserves_complete_abstract(self):
        long_abstract = "A" * 1500
        xml_text = f"""<?xml version="1.0"?>
        <PubmedArticleSet>
            <PubmedArticle>
                <MedlineCitation>
                    <PMID>12345678</PMID>
                    <Article>
                        <ArticleTitle>Test</ArticleTitle>
                        <Abstract>
                            <AbstractText>{long_abstract}</AbstractText>
                        </Abstract>
                    </Article>
                </MedlineCitation>
            </PubmedArticle>
        </PubmedArticleSet>
        """
        
        articles = _parse_pubmed_xml(xml_text)
        
        assert articles[0]["abstract"] == long_abstract
        
    def test_parse_pubmed_xml_empty(self):
        with pytest.raises(ValueError, match="XML"):
            _parse_pubmed_xml("")
        
    def test_parse_pubmed_xml_invalid(self):
        with pytest.raises(ValueError, match="XML"):
            _parse_pubmed_xml("not valid xml")
        
    def test_parse_pubmed_xml_missing_fields(self):
        xml_text = """<?xml version="1.0"?>
        <PubmedArticleSet>
            <PubmedArticle>
                <MedlineCitation>
                    <PMID>12345678</PMID>
                    <Article>
                        <ArticleTitle></ArticleTitle>
                    </Article>
                </MedlineCitation>
            </PubmedArticle>
        </PubmedArticleSet>
        """
        
        articles = _parse_pubmed_xml(xml_text)
        
        assert len(articles) == 1
        assert articles[0]["pmid"] == "12345678"
        assert articles[0]["title"] == ""
        assert articles[0]["journal"] == ""


class TestGetSourceName:
    """Test get_source_name function."""
    
    def test_returns_pubmed(self):
        assert get_source_name() == "PubMed"


class TestApiKeyHandling:
    """Test API key handling."""
    
    @pytest.mark.asyncio
    async def test_query_with_api_key(self):
        with patch("sources.pubmed.retry_http_request", new_callable=AsyncMock) as mock_retry:
            with patch("config.PUBMED_API_KEY", "test_api_key"):
                mock_retry.return_value = {
                    "esearchresult": {"idlist": []}
                }
                
                result = await query("test_drug")
                
                assert mock_retry.called


class TestIntegration:
    """Integration tests for PubMed module."""
    
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_real_pubmed_query(self):
        result = await query("atorvastatin")
        
        assert result["status"] in ("success", "not_found", "error")
        assert result["source"] == "PubMed"
        assert "drug_name" in result
        
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_real_pubmed_query_with_results(self):
        result = await query("metformin bioequivalence")
        
        assert result["status"] in ("success", "not_found", "error")
        if result["status"] == "success":
            assert len(result.get("articles", [])) >= 1
            for article in result["articles"]:
                assert "pmid" in article
                assert "title" in article
                assert "url" in article
