# SPDX-License-Identifier: MIT
"""Stock Hold Guard — oversell prevention for F-commerce sellers."""
from .core import Product, Hold, analyze, parse_products_csv, parse_holds_csv, render_text
__all__=["Product","Hold","analyze","parse_products_csv","parse_holds_csv","render_text"]
__version__="0.1.0"
