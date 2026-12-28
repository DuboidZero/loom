"""Turns source files into graph nodes, and node references into call links."""
from .calls import resolve_calls
from .files import parse_file_structure, process_file_wrapper

__all__ = ["parse_file_structure", "process_file_wrapper", "resolve_calls"]
