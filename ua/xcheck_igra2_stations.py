"""Sigh."""

import pandas as pd
import requests
from pyiem.database import get_sqlalchemy_conn, sql_helper


def main():
    """GO Main."""
    with get_sqlalchemy_conn("raob") as conn:
        archivedf = pd.read_sql(
            sql_helper("""
            select station, count(*), min(valid), max(valid) from
            raob_flights GROUP by station order by count asc
            """),
            conn,
            index_col="station",
        )
    archivedf["igra2_count"] = 0

    fn = "/home/akrherz/projects/pyIEM/src/pyiem/data/reference/igra2icao.txt"
    pyiem_xref = pd.read_csv(
        fn, sep=" ", names=["igra2", "icao"], skiprows=[0, 1, 2, 3]
    ).set_index("igra2")

    with get_sqlalchemy_conn("mesosite") as conn:
        iem_xref = pd.read_sql(
            sql_helper(
                """
    select id, synop, country, archive_end, name
    from stations where network = 'RAOB'
    """
            ),
            conn,
        )
    url = (
        "https://www.ncei.noaa.gov/data/integrated-global-radiosonde-archive/"
        "doc/igra2-station-list.txt"
    )
    igra2_known = {}
    resp = requests.get(url, timeout=30)
    for line in resp.text.split("\n"):
        if line.strip() == "":
            continue
        igra2 = line[:11]
        igra2_state = line[38:40]
        igra2_country = igra2[:2]
        last_year = int(line[77:81])
        if not all(line[x].isdigit() for x in range(6, 11)):
            # print(f"Skipping: {line.strip()}")
            continue
        igra2_known[igra2] = {
            "state": igra2_state,
            "country": igra2_country,
            "last_year": last_year,
            "count": int(line[82:]),
        }

    print(" + Archive station unknown to RAOB network")
    for station, row in archivedf.iterrows():
        if station not in iem_xref["id"].to_list():
            print(
                f"-- Archive station {station} cnt:{row['count']} "
                f"[{row['min']:%Y%m%d}-{row['max']:%Y%m%d})is unknown "
                "to RAOB network"
            )
            print(
                "delete from raob_profile p USING raob_flights f "
                f"WHERE p.fid = f.fid and f.station = '{station}';"
                f"delete from raob_flights where station = '{station}';"
            )

    print(" + Checking for unknown IGRA2 stations with 30_000 obs")
    for igra2, info in igra2_known.items():
        if info["count"] < 30000:
            continue
        if not igra2.startswith(("CA", "US")):
            continue
        if igra2 not in pyiem_xref.index:
            print(f"IGRA2 {igra2} has {info['count']} obs, not in pyIEM")

    print(" + Checking for IGRA2 stations with current data not in RAOB")
    for igra2, info in igra2_known.items():
        if info["country"] not in ["US", "CA"]:
            continue
        if info["last_year"] >= 2026:
            if igra2 not in pyiem_xref.index:
                print(f"IGRA2 station {igra2} is current data, not in pyIEM")
                continue
            icao = pyiem_xref.loc[igra2, "icao"]
            if icao not in iem_xref["id"].to_list():
                print(f"IGRA2 station {igra2} has ICAO {icao}, not in IEM")

    print(" * Checking _ Virtual sites without backend station info")
    for _, row in iem_xref.iterrows():
        if not row["id"].startswith("_"):
            continue
        for vstation in row["name"].split("--")[1].strip().split():
            if vstation not in iem_xref["id"].to_list():
                print(
                    f"Virtual station {vstation} referenced "
                    f"by {row['id']} {row['name']} is unknown"
                )

    print(" + Checking that IEM RAOB Stations w/out synop found in IGRA2")
    for _, row in iem_xref.iterrows():
        if row["id"].startswith("_"):
            continue
        if pd.isna(row["synop"]):
            print(f"Station {row['id']} has no synop assignment...")
            continue
        igra2id = f"{row['country']}M000{row['synop']:05.0f}"
        if igra2id not in igra2_known:
            print(
                f"{igra2id} iem:{row['id']} archive_end:{row['archive_end']} "
                "is unknown to IGRA2\n"
                "python delete_station.py "
                f"--network=RAOB --station={row['id']}"
            )
            continue
        archivedf.loc[row["id"], "igra2_count"] = igra2_known[igra2id]["count"]

    print(" + Top 10 largest ob count difference IGRA2 - IEM")
    archivedf["diff"] = archivedf["igra2_count"] - archivedf["count"]
    for station, row in (
        archivedf.sort_values(by="diff", ascending=False).head(10).iterrows()
    ):
        print(
            f"{station} diff: {row['diff']} igra2_count: {row['igra2_count']} "
            f"iem_count: {row['count']}"
        )

    print(" + Checking that pyIEM igra2icao exist in NCEI IGRA2")
    for igra2, row in pyiem_xref.iterrows():
        if igra2 not in igra2_known:
            print(f"pyiem {igra2} has ICAO {row['icao']}, but not in IGRA2")

    print(" + Check that synop is unique in RAOB network")
    synop_seen = set()
    for _, row in iem_xref.iterrows():
        if row["id"].startswith("_"):
            continue
        if pd.isna(row["synop"]):
            continue
        if row["synop"] in synop_seen:
            print(f"Duplicate synop {row['synop']} found for {row['id']}")
        synop_seen.add(row["synop"])


if __name__ == "__main__":
    main()
