"""Download one day of Companies House bulk accounts (iXBRL) and keep a sample.

Daily files are listed at https://download.companieshouse.gov.uk/en_accountsdata.html
    python scripts/download_accounts.py Accounts_Bulk_Data-2026-12-01.zip --sample 200
"""

import argparse
import io
import random
import zipfile
from pathlib import Path

import requests

BASE = "https://download.companieshouse.gov.uk/"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("zip_name")
    p.add_argument("--sample", type=int, default=200)
    p.add_argument("--out", type=Path, default=Path("data/accounts"))
    args = p.parse_args()

    print("Downloading", BASE + args.zip_name)
    data = requests.get(BASE + args.zip_name, timeout=600).content
    args.out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith((".html", ".xhtml"))]
        for name in random.Random(0).sample(names, min(args.sample, len(names))):
            (args.out / Path(name).name).write_bytes(zf.read(name))
    print(f"Saved {min(args.sample, len(names))} filings to {args.out}")


if __name__ == "__main__":
    main()
