import argparse
from pathlib import Path

from bibtex_io import read_entries, write_entries


def entry_key(entry: dict) -> str:
    doi = (entry.get("doi") or "").strip().lower()
    if doi:
        return f"doi:{doi}"
    title = (entry.get("title") or "").strip().lower()
    year = (entry.get("year") or "").strip()
    return f"title:{title}|year:{year}"


def load_bib(path: Path) -> list:
    if not path.exists():
        return []
    return read_entries(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge BibTeX files into a single output.")
    parser.add_argument("--out", default="publications/publications.bib", help="Output BibTeX file")
    parser.add_argument("--inputs", nargs="+", required=True, help="Input BibTeX files")
    args = parser.parse_args()

    merged = {}
    for bib_path in args.inputs:
        for entry in load_bib(Path(bib_path)):
            key = entry_key(entry)
            if key not in merged:
                merged[key] = entry

    entries = []
    reserved = {entry["ID"] for entry in merged.values()}
    used = set()
    for entry in merged.values():
        base = entry["ID"]
        key = base
        index = 2
        while key in used:
            key = f"{base}-{index}"
            index += 1
            while key in reserved:
                key = f"{base}-{index}"
                index += 1
        used.add(key)
        entries.append({**entry, "ID": key})
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(write_entries(entries), encoding="utf-8")

    print(f"Wrote {len(entries)} entries to {out_path}.")


if __name__ == "__main__":
    main()
