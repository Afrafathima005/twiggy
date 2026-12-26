from pathlib import Path
import argparse
from backend.core import SessionLocal, init_db
from backend.ingest import ingest

parser = argparse.ArgumentParser(description="Idempotently ingest Twiggy restaurant and dish data")
parser.add_argument("--restaurants", type=Path, required=True)
parser.add_argument("--dishes", type=Path, required=True)
args = parser.parse_args()
init_db()
db = SessionLocal()
try:
    print(ingest(db, args.restaurants, args.dishes))
finally:
    db.close()
