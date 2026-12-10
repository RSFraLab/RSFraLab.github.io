import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import orcid_sync
import parsePubs
from bibtex_io import read_entries


PREPRINT = "10.5194/egusphere-2026-2572"
ARTICLE = "10.5194/amt-19-7815-2026"


def publication(doi, work_type):
    return {"work-summary": [{
        "type": work_type,
        "external-ids": {"external-id": [{"external-id-type": "doi", "external-id-value": doi}]},
    }]}


class PublicationSyncTest(unittest.TestCase):
    def test_incremental_sync_preserves_curated_files_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bib = root / "publications.bib"
            preprints = root / "preprints"
            preprints.mkdir()
            bib.write_text(
                '% Curated bibliography\n'
                '@article{plewa2026a, doi={' + PREPRINT + '}, orcid_type={preprint}}\n'
                '@article{plewa2026amt, doi={' + ARTICLE + '}, volume={19}, '
                'number={22}, pages={7815--7833}}\n',
                encoding="utf-8",
            )
            original_bib = bib.read_bytes()
            article_page = root / "plewa2026amt.qmd"
            preprint_page = preprints / "plewa2026a.qmd"
            manual_page = root / "manual.qmd"
            for page in (article_page, preprint_page, manual_page):
                page.write_text("Hand-edited page\n", encoding="utf-8")

            doi = "10.1234/new"
            works = {"group": [
                publication(PREPRINT, "preprint"),
                publication(ARTICLE, "journal-article"),
                publication(doi, "journal-article"),
            ]}
            metadata = {
                "title": ["A test citation"],
                "author": [{"family": "Plewa", "given": "Thomas"}],
                "issued": {"date-parts": [[2026]]},
                "container-title": ["Test journal"],
                "volume": "12", "issue": "4", "page": "1-5",
            }
            args = ["orcid_sync", "--orcid", "test", "--bib-file", str(bib),
                    "--publications-dir", str(root), "--no-qmd", "--unpaywall-email", ""]
            with patch.object(orcid_sync, "get_orcid_works", return_value=works), \
                    patch.object(orcid_sync, "fetch_crossref", return_value=metadata) as fetch, \
                    patch.object(sys, "argv", args):
                orcid_sync.main()
                first_bib = bib.read_bytes()
                orcid_sync.main()
                fetch.assert_called_once_with(doi)
            self.assertTrue(first_bib.startswith(original_bib))
            self.assertEqual(bib.read_bytes(), first_bib)
            original_preprint, original_article, added = read_entries(bib)
            self.assertEqual(original_preprint["doi"], PREPRINT)
            self.assertEqual((original_article["volume"], original_article["number"],
                              original_article["pages"]), ("19", "22", "7815--7833"))
            self.assertEqual((added["ID"], added["doi"], added["volume"]), ("plewa2026a-2", doi, "12"))

            with patch.object(sys, "argv", ["parsePubs", "--bib", str(bib), "--out-dir", str(root),
                                           "--preprints-dir", str(preprints),
                                           "--include-preprints", "--preserve-existing"]):
                parsePubs.main()
            self.assertTrue((root / "plewa2026a-2.qmd").exists())
            for page in (article_page, preprint_page, manual_page):
                self.assertEqual(page.read_text(encoding="utf-8"), "Hand-edited page\n")

    def test_curated_exclusions_do_not_block_unrelated_older_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bib = root / "publications.bib"
            older = "10.1234/older"
            excluded = [
                "10.22541/essoar.170923255.57545328/v1",
                "10.5194/amt-2016-175",
                "10.5194/amtd-8-6217-2015",
                "10.5194/amtd-7-7641-2014",
                "10.5194/amtd-6-5881-2013",
                "10.1002/essoar.10500358.1",
                "10.5194/egusphere-2026-4858-supplement",
            ]
            works = {"group": [
                *[publication(" https://doi.org/" + doi.upper() + " ", "preprint") for doi in excluded],
                publication(older, "journal-article"),
            ]}
            metadata = {"title": ["An older article"], "issued": {"date-parts": [[1999]]}}
            argv = ["orcid_sync", "--orcid", "test", "--bib-file", str(bib),
                    "--publications-dir", str(root), "--no-qmd", "--unpaywall-email", ""]
            with patch.object(orcid_sync, "get_orcid_works", return_value=works), \
                    patch.object(orcid_sync, "fetch_crossref", return_value=metadata) as fetch, \
                    patch.object(sys, "argv", argv):
                orcid_sync.main()
                first_bib = bib.read_bytes()
                orcid_sync.main()
                fetch.assert_called_once_with(older)
            self.assertEqual(bib.read_bytes(), first_bib)
            self.assertEqual([e["doi"] for e in read_entries(bib)], [older])

    def test_explicit_supplement_is_linked_without_its_own_bib_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bib = root / "publications.bib"
            doi = "10.5194/egusphere-2026-4858"
            supplement_url = "https://doi.org/" + doi + "-supplement"
            bib.write_text(
                "@article{parent, doi={" + doi + "}, year={2026}, "
                "orcid_type={preprint}, supplement={" + supplement_url + "}}",
                encoding="utf-8",
            )
            preprints = root / "preprints"
            with patch.object(sys, "argv", ["parsePubs", "--bib", str(bib), "--out-dir", str(root),
                                           "--preprints-dir", str(preprints), "--include-preprints"]):
                parsePubs.main()
            self.assertEqual(list(root.rglob("*.qmd")), [preprints / "parent.qmd"])
            self.assertIn(f"supplement: '{supplement_url}'", (preprints / "parent.qmd").read_text())

    def test_legacy_duplicate_ids_keep_both_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            bib = Path(tmp) / "duplicates.bib"
            bib.write_text("@article{k, title={First}}\n@article{k, title={Second}}\n", encoding="utf-8")
            self.assertEqual([e["title"] for e in read_entries(bib)], ["First", "Second"])


if __name__ == "__main__":
    unittest.main()
