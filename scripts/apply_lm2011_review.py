"""Write human-reviewed OCR overrides for LM 2011 pages 74 and 75."""
from __future__ import annotations

import json
from pathlib import Path

REVIEW_DIR = Path("clause_assets/lm2011/TheLegalMetrologicalAct2011_48cd6acdb547/ocr_review")
PAGE_ROUTING = Path("build/lm2011/page_routing.json")

P74_TEXT = """| 6. | Cereals and Pulses | 100g, 200g, 500g, 1 kg, 2 kg, 5 kg and thereafter multiples of 5 kg |
| 7. | Coffee | 25g, 50g, 100g, 200g, 250g, 500g, 1kg and thereafter in multiples of 1kg. |
| 8. | Tea | 25g, 50g, 100g, 125g 250g, 500g, 1kg and thereafter in multiples of 1kg. |
| 9. | Materials which may be constituted or reconstituted as beverages. | 25 g, 50 g, 100 g, 125g, 200 g, 500 g, 1 kg and thereafter in multiples of 1 kg. |
| 10. | Edible Oils Vanaspati, ghee, butter oil | 50 g, 100 g, 200 g, 500 g, 1 kg, 2 kg, 3 kg, 5 kg and thereafter in multiples of 5 kg. If net quantity is declared by volume the same number in milliliters or liters, as the case may be. If the net quantity is declared by volume, then the equivalent quantity in terms of mass to be declared in brackets in same size of letters/ numerals |
| 11. | Milk Powder. | Below 50g no restriction, 50 g, 100g, 200g, 500 g, 1 kg and thereafter in multiples of 500 g. |
| 12. | Non-soapy detergents (powder) | Below 50 g no restriction, 50g, 100g, 200g, 500g, 700g, 1kg, 1.5 kg, 2 kg and thereafter, in multiples of 1 kg. |
| 13. | Rice(powdered), flour, atta, rawa and suji. | 100g, 200g, 500g, 1kg, 2kg, 5 kg and thereafter in multiples of 5 kg. |
| 14. | Salt | Below 50g in multiples of 10g, 50g, 100g, 200g, 500g, 750g, 1 kg, 2 kg, 5 kg and thereafter in multiples of 5 kg. |
| 15. | Soaps | |
| | (a) Laundry Soap | 50g, 75g, 100g, and thereafter in multiples of 50g. |
| | (b) Non-soapy detergent cakes/ bars. | 50g, 75g, 100g, 125g, 150g, 200g, 250g, 300g and thereafter in multiples of 100g |
| | (c) Toilet Soap including all kinds of bath soap (cakes). | 25g, 50g, 75g, 100g, 125g, 150g and thereafter in multiples of 50g. |
| 16. | Aerated soft drinks, non-alcoholic beverages. | 65 ml (fruit based drinks only), 100 ml, 125ml(fruit based drinks only), 150 ml, 200 ml, 250 ml, 300 ml, 330ml(in cans only), 500 ml, 750 ml, 1 litre, 1.5 litre, 2 litre, 3 litre, 4 litre and 5 litre. |
| 17. | Mineral water and drinking water | 100 ml, 150 ml, 200 ml, 250 ml, 300 ml, 500 ml, 750 ml, 1 litre, 1.5 litre, 2 litre, 3 litre, 4 litre and 5 litre. |
"""

P75_TABLE = """| 18. | Cement in bags. | 1 kg, 2 kg, 5 kg, 10 kg, 20 kg, 25 kg, 40 kg (for White cement only) and 50 kg. |
| 19. | Paint varnish etc. | |
| | (a) Paint (other than paste paint or solid paint) varnish, varnish stains, enamels. | 50 ml, 100 ml, 200 ml, 500 ml, 1 litre, 2 litre, 3 litre, 4 litre, 5 litre and thereafter in multiples of 5 litre. |
| | (b) Paste paint and solid paint | 500g, 1 kg, 1.5 kg, 2 kg, 3 kg, 5 kg, 7kg and thereafter multiple of 5 kg. |
| | (c) Base paint: | 450 ml, 500 ml, 900 ml, 925 ml, 950 ml; 975 ml, 1 litre, 3.6 litre, 3.7 litre, 3.8 litre, 3.9 litre and 4 litre and no restriction above 4 litre. |
"""


def main() -> None:
    pages = {p["page"]: p for p in json.loads(PAGE_ROUTING.read_text(encoding="utf-8"))}
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    (REVIEW_DIR / "page_0074_reviewed.txt").write_text(P74_TEXT, encoding="utf-8")
    (REVIEW_DIR / "page_0075_reviewed.txt").write_text(
        P75_TABLE + "\n" + pages[75]["text"],
        encoding="utf-8",
    )
    print("Wrote page_0074_reviewed.txt and page_0075_reviewed.txt")


if __name__ == "__main__":
    main()