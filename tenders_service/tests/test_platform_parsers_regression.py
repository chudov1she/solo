from __future__ import annotations

import unittest

from bs4 import BeautifulSoup

from app.parsing.tenders_parser.parsers.b2bcenter_parser import B2BCenterParser
from app.parsing.tenders_parser.parsers.fabrikant_parser import FabrikantParser
from app.parsing.tenders_parser.parsers.lsr_parser import LsrParser
from app.parsing.tenders_parser.parsers.sberbank_ast_parser import SberbankAstParser
from app.parsing.tenders_parser.parsers.tektorg_parser import TekTorgParser


class PlatformParsersRegressionTest(unittest.TestCase):
    def test_tektorg_skips_noise_cta_title(self) -> None:
        parser = TekTorgParser(browser_manager=None)
        html = """
        <div>
          <a href="/procedures/100">Узнать стоимость участия</a>
          <a href="/market/procedures/200">Оказание услуг по оценке имущества</a>
        </div>
        """
        soup = BeautifulSoup(html, "html.parser")
        name, href = parser._extract_title_and_href(soup)  # noqa: SLF001
        self.assertEqual(name, "Оказание услуг по оценке имущества")
        self.assertIn("/market/procedures/200", href)

    def test_fabrikant_build_url_respects_page_number(self) -> None:
        parser = FabrikantParser(browser_manager=None)
        url = parser._build_url(page_number=7, date_from_str="2026-01-01", date_to_str="2026-01-31")  # noqa: SLF001
        self.assertIn("page_number=7", url)
        self.assertIn("date_publication_from=2026-01-01", url)
        self.assertIn("date_publication_to=2026-01-31", url)

    def test_b2b_base_url_not_limited_to_keyword(self) -> None:
        parser = B2BCenterParser(browser_manager=None)
        self.assertNotIn("f_keyword=", parser.base_url)

    def test_lsr_parser_does_not_force_keyword_search(self) -> None:
        parser = LsrParser(browser_manager=None)
        self.assertEqual(parser.search_words, [])

    def test_sberbank_listing_urls_order(self) -> None:
        parser = SberbankAstParser(browser_manager=None)
        urls = parser._listing_urls_to_try()  # noqa: SLF001
        self.assertEqual(urls[0], parser.base_url)
        self.assertIn("sberbank-ast.ru", urls[1])

    def test_sberbank_absolute_href_respects_resolve_base(self) -> None:
        parser = SberbankAstParser(browser_manager=None)
        parser._href_resolve_base = "https://www.sberbank-ast.ru"  # noqa: SLF001
        self.assertEqual(parser._absolute_href("/Main/Purchase/1"), "https://www.sberbank-ast.ru/Main/Purchase/1")  # noqa: SLF001

    def test_sberbank_generic_fallback_extracts_rows(self) -> None:
        parser = SberbankAstParser(browser_manager=None)
        html = """
        <table>
          <tr>
            <td><a href="/Main/Purchase/Trade/123">Оказание услуг по разработке модели</a></td>
            <td>№ 32615955056</td>
          </tr>
        </table>
        """
        soup = BeautifulSoup(html, "html.parser")
        items = parser._parse_generic_rows(soup)  # noqa: SLF001
        self.assertEqual(len(items), 1)
        self.assertIn("32615955056", items[0]["uniknumber"])
        self.assertIn("Оказание услуг", items[0]["name"])


if __name__ == "__main__":
    unittest.main()

