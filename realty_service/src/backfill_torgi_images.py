"""Clear current_image_url for torgi — photos are intentionally not used.

Browser cannot load torgi.gov.ru/file-store (ERR_CERT_AUTHORITY_INVALID),
and proxying would burn proxy.market quota.
"""

from __future__ import annotations

import database as db


def main() -> None:
    session = db.SessionLocal()
    try:
        props = (
            session.query(db.Property)
            .filter(db.Property.sources.contains("torgi"))
            .all()
        )
        cleared = 0
        for prop in props:
            if prop.current_image_url:
                prop.current_image_url = None
                cleared += 1
        # Also drop image_url on torgi observations so history doesn't rehydrate.
        obs = (
            session.query(db.PriceObservation)
            .filter(db.PriceObservation.source == "torgi")
            .filter(db.PriceObservation.image_url.isnot(None))
            .all()
        )
        for row in obs:
            row.image_url = None
            cleared += 1
        session.commit()
        print(f"cleared torgi image urls: {cleared}")
    finally:
        session.close()


if __name__ == "__main__":
    main()
