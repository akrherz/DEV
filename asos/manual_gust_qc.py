"""
Look for wind information that is likely bad and null it out.
"""

from zoneinfo import ZoneInfo

import click
import pandas as pd
from pyiem.database import get_sqlalchemy_conn, sql_helper
from pyiem.network import Table as NetworkTable
from pyiem.util import logger

LOG = logger()


def process(conn, row, station, nt, threshold: int, autozap: bool):
    """Do what we need to do here."""
    delta = pd.Timedelta(hours=3)
    obs = pd.read_sql(
        sql_helper("""
    SELECT valid, drct, sknt, gust, peak_wind_gust from alldata where
    station = :station and valid >= :sts and valid <= :ets
    ORDER by valid ASC
        """),
        conn,
        params={
            "station": station,
            "sts": row["valid"] - delta,
            "ets": row["valid"] + delta,
        },
    )
    if len(obs.index) > 10:
        obs = obs[
            (obs["sknt"] >= threshold)
            | (obs["gust"] >= threshold)
            | (obs["peak_wind_gust"] >= threshold)
        ]
    print(obs.head(100))
    if autozap:
        res = []
        for i, row in obs.iterrows():
            if pd.notna(row["sknt"]) and row["sknt"] >= threshold:
                res.append(f"{i}s")
            if pd.notna(row["gust"]) and row["gust"] >= threshold:
                res.append(f"{i}g")
            if (
                pd.notna(row["peak_wind_gust"])
                and row["peak_wind_gust"] >= threshold
            ):
                res.append(f"{i}p")
        res = " ".join(res)
    else:
        res = input("Null space sep list (#s #g #p): ")
    if res == "":
        return
    tzinfo = ZoneInfo(nt.sts[station]["tzname"])
    mapper = {
        "s": "sknt",
        "g": "gust",
        "p": "peak_wind_gust",
    }
    with get_sqlalchemy_conn("iem") as iconn:
        for entry in res.split():
            idx = int(entry[:-1])
            cullrow = obs.loc[idx]
            colval = entry[-1]
            col = mapper[colval]
            conn.execute(
                sql_helper(
                    "UPDATE {table} SET {col} = null, "
                    "editable = 'f' "
                    "WHERE station = :station and valid = :dt",
                    table=f"t{cullrow['valid']:%Y}",
                    col=col,
                ),
                {
                    "station": station,
                    "dt": cullrow["valid"],
                },
            )
            print(f"Setting {cullrow['valid']} {col}->null")

            iconn.execute(
                sql_helper(
                    """
    update {table} set max_sknt = null,
    max_gust = null where iemid = :iemid and day = :day""",
                    table=f"summary_{cullrow['valid']:%Y}",
                ),
                {
                    "iemid": nt.sts[station]["iemid"],
                    "day": cullrow["valid"].astimezone(tzinfo).date(),
                },
            )
            iconn.commit()
    conn.commit()


@click.command()
@click.option("--station", required=True)
@click.option("--network", required=True)
@click.option("--threshold", type=int, default=100)
@click.option("--autozap", is_flag=True)
@click.option("--month", type=int, default=None)
def main(station, network, threshold, autozap: bool, month: int | None):
    """Go Main Go."""
    nt = NetworkTable(network, only_online=False)

    month_limiter = (
        "" if month is None else "and extract(month from valid) = :month"
    )

    # Look for obs that are maybe bad
    with get_sqlalchemy_conn("asos") as conn:
        obs = pd.read_sql(
            sql_helper(
                """
            select valid, sknt, gust, peak_wind_gust, drct from alldata
            where station = :station and (
                 sknt > :t or gust > :t or peak_wind_gust > :t
            ) {month_limiter}
            ORDER by greatest(sknt, gust, peak_wind_gust) desc
                """,
                month_limiter=month_limiter,
            ),
            conn,
            params={"station": station, "t": threshold, "month": month},
        )
        LOG.info("Found %s rows", len(obs.index))

        for _, row in obs.iterrows():
            process(conn, row, station, nt, threshold, autozap)


if __name__ == "__main__":
    main()
