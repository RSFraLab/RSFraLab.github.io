"""Shared BibTeX 2.x input/output for the publication scripts."""

from pathlib import Path

import bibtexparser
from bibtexparser.library import Library
from bibtexparser.model import DuplicateBlockKeyBlock, Entry, Field, String


def read_entries(path: Path) -> list[dict]:
    # The existing bibliography contains legacy duplicate citation IDs.
    # Preserve all records, as v1 did, so the generator can still dedupe by DOI.
    library = bibtexparser.parse_file(str(path))
    strings = [block for block in library.blocks if isinstance(block, String)]
    entries = []
    for block in library.blocks:
        if isinstance(block, Entry):
            entries.append(block)
        elif isinstance(block, DuplicateBlockKeyBlock) and isinstance(block.previous_block, Entry):
            parsed = bibtexparser.parse_string(block.raw, library=Library(strings))
            if not parsed.failed_blocks and len(parsed.entries) == 1:
                entries.append(parsed.entries[0])
                continue
            raise ValueError(f"Could not recover duplicate key {block.key} in {path}")
        elif block in library.failed_blocks:
            raise ValueError(f"Could not parse BibTeX in {path} (line {block.start_line + 1})")
    return [
        {
            **{
                field.key.lower(): "\n".join(line.lstrip() for line in str(field.value).split("\n"))
                for field in entry.fields
            },
            "ENTRYTYPE": entry.entry_type.lower(),
            "ID": entry.key,
        }
        for entry in entries
    ]


def write_entries(entries: list[dict]) -> str:
    library = Library([
        Entry(
            entry_type=entry["ENTRYTYPE"],
            key=entry["ID"],
            fields=[Field(key, value) for key, value in entry.items() if key not in {"ID", "ENTRYTYPE"}],
        )
        for entry in entries
    ])
    return bibtexparser.write_string(library)
