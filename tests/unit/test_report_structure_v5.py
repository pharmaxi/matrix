import pytest
from report_structure import (
    REPORT_STRUCTURE_V5,
    ChapterTypeV5,
    ChapterV5,
    get_chapter_by_number_v5,
    get_required_chapters_v5,
    validate_report_data_v5,
)


class TestReportStructureV5:
    def test_nine_chapters(self):
        assert len(REPORT_STRUCTURE_V5) == 9

    def test_chapter_types(self):
        types = [c.chapter_type for c in REPORT_STRUCTURE_V5]
        assert ChapterTypeV5.EXECUTIVE_SUMMARY in types
        assert ChapterTypeV5.CROSS_SOURCE_APPENDIX in types

    def test_required_chapters(self):
        required = get_required_chapters_v5()
        required_numbers = [c.number for c in required]
        assert 1 in required_numbers
        assert 9 in required_numbers
        assert all(c.required for c in required)

    def test_get_chapter_by_number(self):
        ch = get_chapter_by_number_v5(1)
        assert ch is not None
        assert ch.chapter_type == ChapterTypeV5.EXECUTIVE_SUMMARY

        ch9 = get_chapter_by_number_v5(9)
        assert ch9 is not None
        assert ch9.chapter_type == ChapterTypeV5.CROSS_SOURCE_APPENDIX

        ch_none = get_chapter_by_number_v5(99)
        assert ch_none is None

    def test_chapter_data_sources(self):
        ch2 = get_chapter_by_number_v5(2)
        assert "cde_reflisted" in ch2.data_sources or "nmpa" in ch2.data_sources

        ch6 = get_chapter_by_number_v5(6)
        assert "fda_review" in ch6.data_sources

    def test_validate_report_data_missing(self):
        data = {}
        is_valid, missing = validate_report_data_v5(data)
        assert not is_valid
        assert len(missing) > 0

    def test_validate_report_data_complete(self):
        data = {}
        for ch in REPORT_STRUCTURE_V5:
            if ch.required and ch.required_fields:
                key = f"chapter_{ch.number}"
                data[key] = {f: "test_value" for f in ch.required_fields}
        is_valid, missing = validate_report_data_v5(data)
        assert is_valid
        assert len(missing) == 0

    def test_chapter_citation_required(self):
        ch6 = get_chapter_by_number_v5(6)
        assert ch6.citation_required is True

    def test_chapter_6_has_sub_chapters(self):
        ch6 = get_chapter_by_number_v5(6)
        assert ch6.sub_chapters is not None
        assert len(ch6.sub_chapters) >= 2
