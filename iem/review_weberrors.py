"""
Review website_telemetry for errors.
"""

import subprocess
from datetime import timedelta

import click
import pandas as pd
import requests
from pyiem.database import get_sqlalchemy_conn, sql_helper
from pyiem.util import utc

VHOST_MAPPER = {
    "datateam.agron.iastate.edu": "datateam.local",
    "weather.im": "weatherim.local",
    "mesonet-dep.agron.iastate.edu": "depbackend.local",
    "mesonet.agron.iastate.edu": "iem.local",
    "iem-web-services.agron.iastate.edu": "iem.local",
    "www.mesonet.agron.iastate.edu": "iem.local",
    "mesonet1.agron.iastate.edu": "iem.local",
    "mesonet2.agron.iastate.edu": "iem.local",
    "mesonet3.agron.iastate.edu": "iem.local",
    "mesonet4.agron.iastate.edu": "iem.local",
    "mesonet-origin.agron.iastate.edu": "iem.local",
}


@click.command()
@click.option(
    "--hours", type=int, default=24, help="Number of hours to look back"
)
@click.option("--ignoreapi", is_flag=True, help="Ignore API requests")
def main(hours: int, ignoreapi: bool) -> None:
    """Go Main Go."""
    # Allow https to localhost dev hosts to work
    ca_root = subprocess.check_output(["mkcert", "-CAROOT"]).decode().strip()
    ca_path = f"{ca_root}/rootCA.pem"

    with get_sqlalchemy_conn("mesosite") as conn:
        # We want errors and not ones related to proxy or load balancers
        # 502 is a bad response, but mostly a false positive
        df = pd.read_sql(
            sql_helper("""
            select distinct vhost, status_code, request_uri
            from website_telemetry
            where status_code >= 500 and status_code not in (503, 504)
            and valid > :sts
            and vhost not in ('iem.local', '')
            """),
            conn,
            params={"sts": utc() - timedelta(hours=hours)},
        )
    for _, row in df.iterrows():
        vhost = str(row["vhost"])
        uri = row["request_uri"]
        if ignoreapi and uri.startswith("/api/"):
            print(f"Skipping API request {uri}")
            continue
        # Unclear how this happens, but alas
        if uri.startswith("http"):
            continue
        print("-------------------------------------------------")
        print(f"[{vhost}] {row['status_code']} {uri}")
        if uri.find("hads.py") > 0:
            print("Skipping HADS request")
            continue
        waiting = True
        while waiting:
            vhost = VHOST_MAPPER.get(vhost, vhost)
            try:
                req = requests.get(
                    f"https://{vhost}{uri}", verify=ca_path, timeout=60
                )
            except requests.RequestException as e:
                print(f"Request failed: {e}")
                res = input("Try again?([y]/n) ")
                if res == "n":
                    waiting = False
                continue
            # Rumfields Known Knowns
            if req.status_code in [200, 301, 400, 404, 422, 503]:
                waiting = False
                continue
            res = input(f"Got {req.status_code} Try again?([y]/n) ")
            if res == "n":
                waiting = False


if __name__ == "__main__":
    main()
