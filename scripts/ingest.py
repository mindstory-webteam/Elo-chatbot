#!/usr/bin/env python3
"""Command-line ingestion — register a site and crawl it in one step.

Usage:
    python -m scripts.ingest --name "My Site" --url https://example.com
    python -m scripts.ingest --site-id abc123 --reingest
    python -m scripts.ingest --list

Run from the project root with the virtualenv active.
"""

from __future__ import annotations

import argparse
import sys

# Allow running as `python scripts/ingest.py` from the project root.
sys.path.insert(0, ".")

from app import store  # noqa: E402
from app.ingest import ingest_site  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description="Register and/or ingest a website.")
    p.add_argument("--name", help="Friendly site name (for a new site).")
    p.add_argument("--url", help="Base URL to crawl (for a new site).")
    p.add_argument("--site-id", help="Existing site id to re-ingest.")
    p.add_argument("--max-pages", type=int, default=None, help="Cap pages for this crawl.")
    p.add_argument("--reingest", action="store_true", help="Re-crawl an existing site.")
    p.add_argument("--list", action="store_true", help="List registered sites and exit.")
    args = p.parse_args()

    store.init_db()

    if args.list:
        for s in store.list_sites():
            print(f"{s.id}  {s.name:<30}  chunks={s.chunk_count:<5}  {s.base_url}")
            print(f"        token: {s.api_token}")
        return

    if args.reingest or args.site_id:
        site = store.get_site(args.site_id) if args.site_id else None
        if site is None:
            p.error("--site-id must reference an existing site (use --list to find it).")
        print(f"Re-ingesting {site.name} ({site.base_url}) ...")
        stats = ingest_site(site.id, site.base_url, max_pages=args.max_pages)
        print(f"Done. pages={stats.pages_crawled} chunks={stats.chunks_indexed}")
        return

    if not (args.name and args.url):
        p.error("Provide --name and --url to register a new site, or --site-id to re-ingest.")

    site = store.create_site(name=args.name, base_url=args.url)
    print(f"Created site {site.id}")
    print(f"API token (give this to the website owner): {site.api_token}")
    print("Crawling and indexing ...")
    stats = ingest_site(site.id, site.base_url, max_pages=args.max_pages)
    print(f"Done. pages={stats.pages_crawled} chunks={stats.chunks_indexed}")


if __name__ == "__main__":
    main()
