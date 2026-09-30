"""Portable, evidence-labelled clinical reference library (no network/model calls)."""

from .catalog import ReferenceLibrary, get_library, preflight, format_report_references

__all__ = ["ReferenceLibrary", "get_library", "preflight", "format_report_references"]
