"""See what IGRA2 has for closest sites that the IEM may want to add/thread."""

import click
import pandas as pd
import requests
from pyiem.database import get_sqlalchemy_conn, sql_helper
from pyiem.network import Table as NetworkTable


@click.command()
@click.option("--icao", required=True, help="IEM RAOB site to go fishing")
def main(icao: str):
    """Go Main Go."""
    nt = NetworkTable("RAOB", only_online=False)
    with get_sqlalchemy_conn("raob") as conn:
        res = conn.execute(
            sql_helper("""select count(*), min(valid), max(valid) from
            raob_flights WHERE station = :station"""),
            {"station": icao},
        )
        row = res.fetchone()
    print(" + IEM Archive contains")
    print(f"   {row[0]} flights from {row[1]:%Y-%m-%d} to {row[2]:%Y-%m-%d}")

    # Figure out how this RAOB station maps to IGRA2 station
    fn = "/home/akrherz/projects/pyIEM/src/pyiem/data/reference/igra2icao.txt"
    with open(fn) as fh:
        for line in fh:
            if icao in line:
                igra2 = line[:11]
                break

    url = (
        "https://www.ncei.noaa.gov/data/integrated-global-radiosonde-archive/"
        "doc/igra2-station-list.txt"
    )
    rows = []
    resp = requests.get(url, timeout=30)
    if resp.status_code != 200:
        print(f"Abort IGRA2 station list: {resp.status_code}")
        return
    for line in resp.text.split("\n"):
        if line.strip() == "" or line[0] == " ":
            continue
        rows.append(
            {
                "igra2": line[:11],
                "state": line[38:40],
                "country": line[:2],
                "last_year": int(line[77:81]),
                "count": int(line[82:]),
                "lat": float(line[12:21]),
                "lon": float(line[21:31]),
                "line": line.strip(),
            }
        )

    igra2df = pd.DataFrame(rows).set_index("igra2")
    # approx
    igra2df["distance"] = (
        (igra2df["lat"] - nt.sts[icao]["lat"]) ** 2
        + (igra2df["lon"] - nt.sts[icao]["lon"]) ** 2
    ) ** 0.5
    print(" + Top 10 Closest Sites")
    for idx, row in (
        igra2df.sort_values("distance", ascending=True).head(10).iterrows()
    ):
        if idx == igra2:
            continue
        print(f"{row['distance']:.2f} {row['line']}")


if __name__ == "__main__":
    main()
