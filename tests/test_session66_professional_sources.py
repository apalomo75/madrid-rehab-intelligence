"""Regression checks for S66 source-specific business evidence."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from madrid_rehab.session66_professional_sources import rite_rows, stage_borme, write_jsonl


class ProfessionalSourceTests(unittest.TestCase):
    def test_title_case_technical_row_does_not_bleed_into_corporation(self):
        def word(y: int, x: int, value: str) -> str:
            return f'<word yMin="{y}" xMin="{x}">{value}</word>'

        words = [
            word(200, 74, "Técnico"),
            word(200, 115, "Titulado"),
            word(207, 190, "APELLIDO"),
            word(200, 336, "DIRECCIÓN"),
            word(200, 498, "28048"),
            word(231, 74, "Empresa"),
            word(231, 115, "mantenedora"),
            word(231, 190, "Mantenimientos"),
            word(231, 282, "S.L."),
            word(231, 336, "Oficina"),
            word(231, 498, "28070"),
            word(231, 535, "Madrid"),
            word(231, 648, "910000000"),
        ]
        markup = (
            '<html xmlns="http://www.w3.org/1999/xhtml"><body><page>'
            + "".join(words)
            + "</page></body></html>"
        ).encode()
        with patch("madrid_rehab.session66_professional_sources.subprocess.run") as run:
            run.return_value.stdout = markup
            rows = list(rite_rows(Path("input.pdf")))
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            rows[1],
            (
                1,
                2,
                "Empresa mantenedora",
                "Mantenimientos S.L.",
                "Oficina",
                "28070 Madrid",
                "910000000",
            ),
        )

    def test_exact_historical_act_does_not_download_document(self):
        with tempfile.TemporaryDirectory() as temp:
            staging = Path(temp)
            checkpoints = staging / "professional_borme_2023" / "checkpoints"
            checkpoints.mkdir(parents=True)
            checkpoint = checkpoints / "20230109.json"
            checkpoint.write_text(
                '{"documents":[{"identifier":"BORME-A-2023-1-28"}],'
                '"records":[{"archivo_origen":"BORME-A-2023-1-28","id_evidencia":"existing-act"}]}',
                encoding="utf-8",
            )
            with patch("madrid_rehab.session66_professional_sources._fetch") as fetch:
                stage_borme(staging, "2023", "test", {"01"}, {"existing-act"})
            fetch.assert_not_called()
            self.assertEqual(
                (staging / "professional_borme_test_records.jsonl").read_text(encoding="utf-8"),
                "",
            )

    def test_stage_replacement_writes_complete_utf8(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "records.jsonl"
            write_jsonl(path, [{"name": "A"}])
            write_jsonl(path, [{"name": "Compañía"}])
            self.assertEqual(path.read_text(encoding="utf-8"), '{"name": "Compañía"}\n')
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertFalse(path.with_suffix(".tmp").exists())


if __name__ == "__main__":
    unittest.main()
