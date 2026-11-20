"""Reprocess old METAR files to fix a horrid problem.

The METAR files had mismatched stationName vs rawMETAR fields, which then
cascaded into another failure causing the ASOS database to contain truncated
reports.  Here we are.

Findings:
  - The netcdf corruption is endless, but **hopefully** the rawMETAR values
    are in good shape.
"""

import warnings
from datetime import UTC, datetime
from subprocess import PIPE, Popen, run

import pandas as pd
import requests
import xarray as xr
from pyiem.database import get_sqlalchemy_conn, sql_helper
from sqlalchemy.engine import Connection
from tqdm import tqdm
from xarray.coding.variables import SerializationWarning

# File has missing_value and fillValue set :/
warnings.simplefilter("ignore", SerializationWarning)


def process_metars(valid: datetime, metars: list[str], progress: tqdm):
    """Send these through the ingest..."""
    collective = f"000 \r\r\nSAUS99 KISU {valid:%d%H%M}\r\r\nMETAR\r\r\n"
    collective += "\r\r\n".join(metars)
    collective += "\r\r\n\003"
    cmd = [
        "pywwa-parse-metar",
        "-x",
        "-l",
        "-u",
        f"{(valid + pd.Timedelta(hours=2)):%Y-%m-%dT%H:%M:%SZ}",
    ]
    progress.write(" ".join(cmd))
    with Popen(cmd, stdout=PIPE, stdin=PIPE, stderr=PIPE) as proc:
        stdout, stderr = proc.communicate(collective.encode("utf-8"))
        progress.write(f"pywwa-parse-metar stdout: {stdout.decode('utf-8')}")
        progress.write(f"pywwa-parse-metar stderr: {stderr.decode('utf-8')}")


def process_ncfn(
    dt: datetime, ncfn: str, conn: Connection, progress: tqdm
) -> list[str]:
    """Do the processing work."""
    obs = pd.read_sql(
        sql_helper("""
        select station, valid at time zone 'UTC' as utc_valid,
        metar from alldata
        where valid > :sts and valid < :ets
        and report_type in (3, 4)"""),
        conn,
        params={
            "sts": dt - pd.Timedelta(hours=3),
            "ets": dt + pd.Timedelta(hours=1),
        },
        parse_dates=[
            "utc_valid",
        ],
    )
    metars_to_process = []
    obs["valid"] = obs["utc_valid"].dt.tz_localize(UTC)
    progress.write(f"Found {len(obs)} observations for {dt:%Y-%m-%d %H}")

    ds = xr.open_dataset(ncfn)
    sids = ds["stationName"].values
    raw_metars = ds["rawMETAR"].values
    valids = pd.to_datetime(ds["timeObs"].to_numpy()).tz_localize(UTC)
    count_mismatch = 0
    matches = 0
    not_found = 0
    for idx, full_id in enumerate(sids):
        rawid = full_id.decode("ascii")
        if len(rawid) != 4:
            continue
        station = rawid.removeprefix("K")
        metar = raw_metars[idx].tobytes().decode("ascii").rstrip("\x00")
        if station not in metar:
            count_mismatch += 1
            continue
        dbrows = obs[
            (obs["station"] == station) & (obs["valid"] == valids[idx])
        ]
        if dbrows.empty:
            not_found += 1
        else:
            dbrow = dbrows.iloc[0]
            if metar == dbrow["metar"]:
                matches += 1
                continue
        metars_to_process.append(f"{metar}=")
    progress.write(
        f"Summary {dt:%Y-%m-%d %H}: count_mismatch={count_mismatch}, "
        f"matches={matches}, not_found={not_found}, "
        f"to_process={len(metars_to_process)}"
    )
    return metars_to_process


def main():
    """Go Main Go."""
    progress = tqdm(
        pd.date_range(
            "2026/09/14 00:00", "2026/11/20 14:00", freq="1h", tz=UTC
        )
    )
    for dt in progress:
        progress.set_description(f"{dt:%Y-%m-%d %H}")

        url = (
            "https://madis-data.ncep.noaa.gov/madisPublic1/data/archive/"
            f"{dt:%Y/%m/%d}/point/metar/netcdf/{dt:%Y%m%d_%H%M}.gz"
        )
        try:
            resp = requests.get(url, timeout=30)
            resp.raise_for_status()
        except requests.RequestException as exp:
            progress.write("Fail %s for %s", exp, url)
            continue
        with open("tmp.nc.gz", "wb") as fh:
            fh.write(resp.content)
        run(["gunzip", "-d", "-f", "tmp.nc.gz"], check=True)
        with get_sqlalchemy_conn("asos") as conn:
            metars_to_process = process_ncfn(dt, "tmp.nc", conn, progress)
            if metars_to_process:
                process_metars(dt, metars_to_process, progress)


if __name__ == "__main__":
    main()
