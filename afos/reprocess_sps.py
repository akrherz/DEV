"""Cross check the SPS storage against AFOS, we have some conflicts."""

from datetime import UTC, datetime

import click
import pandas as pd
import requests
from pyiem.database import get_sqlalchemy_conn, sql_helper
from pyiem.nws.products.sps import parser
from pyiem.util import logger

LOG = logger()


def afos_exists(product_id: str) -> bool:
    """Check that AFOS has this already."""
    resp = requests.get(
        f"https://mesonet.agron.iastate.edu/api/1/nwstext/{product_id}",
        timeout=10,
    )
    return resp.status_code == 200


@click.command()
@click.option("--year", type=int, required=True)
def main(year: int):
    """Go Main Go."""
    # Get what our database has
    with get_sqlalchemy_conn("postgis") as conn:
        spsdf = pd.read_sql(
            sql_helper(
                """
    select ctid, product, product_id from {table} WHERE
    product is not null ORDER by issue asc
            """,
                table=f"sps_{year}",
            ),
            conn,
        )
    LOG.info("Found %s SPS entries for %s", len(spsdf.index), year)

    with get_sqlalchemy_conn("postgis") as conn:
        for _, row in spsdf.iterrows():
            dt = datetime.strptime(
                row["product_id"][:12], "%Y%m%d%H%M"
            ).replace(tzinfo=UTC)
            try:
                prod = parser(row["product"], ugc_provider={}, utcnow=dt)
            except Exception as exp:
                LOG.exception(exp)
                continue
            newprodid = prod.get_product_id()
            # Account for old products without AFOS with good product_id and
            # mostly matching product_id
            if (
                prod.afos is None
                and afos_exists(row["product_id"])
                and newprodid[:24] == row["product_id"][:24]
            ):
                LOG.info(
                    "Synthetic AFOS OK to empty storage for %s",
                    row["product_id"],
                )
                conn.execute(
                    sql_helper(
                        """
                        update {table} set product = null
                        where ctid = :ctid
                        """,
                        table=f"sps_{year}",
                    ),
                    {"ctid": row["ctid"]},
                )
                conn.commit()
                continue

            # Good branch
            if newprodid == row["product_id"]:
                if len(row["product"]) > 10 and afos_exists(newprodid):
                    LOG.info("Empty product storage for %s", newprodid)
                    conn.execute(
                        sql_helper(
                            """
                            update {table} set product = null
                            where ctid = :ctid
                            """,
                            table=f"sps_{year}",
                        ),
                        {"ctid": row["ctid"]},
                    )
                    conn.commit()
                    continue
            # Account for when the new product_id contains additional BBB field
            if newprodid.startswith(row["product_id"]):
                if afos_exists(newprodid):
                    LOG.info("%s -> %s", row["product_id"], newprodid)
                    conn.execute(
                        sql_helper(
                            """
                            update {table} set product_id = :newprodid,
                            product = null where ctid = :ctid
                            """,
                            table=f"sps_{year}",
                        ),
                        {
                            "newprodid": newprodid,
                            "ctid": row["ctid"],
                        },
                    )
                    conn.commit()
                    continue
                LOG.info(
                    "AFOS db failure for %s",
                    newprodid,
                )
                continue

            LOG.info(
                "Unaccounted for for %s new:%s",
                row["product_id"],
                newprodid,
            )


if __name__ == "__main__":
    main()
