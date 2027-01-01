"""Run lots of requests and see if something breaks."""

# import socket
from datetime import datetime

import requests
import tqdm

# import urllib3.util.connection as urllib3_cn


# def allowed_gai_family():
#    return socket.AF_INET


# urllib3_cn.allowed_gai_family = allowed_gai_family


URL = "https://mesonet.agron.iastate.edu/robots.txt"


def main():
    """Go Main Go."""
    timing_max = 0
    progress = tqdm.tqdm(range(1_000))
    for _ in progress:
        start = datetime.now()
        resp = requests.get(URL, timeout=60)
        elapsed = (datetime.now() - start).total_seconds()
        if elapsed > timing_max:
            timing_max = elapsed
            msg = resp.headers["x-iem-serverid"]
            progress.write(f"New max timing: {timing_max} {msg}")
        if resp.status_code != 200:
            print(resp.content)
            break


if __name__ == "__main__":
    main()
