"""Run lots of requests and see if something breaks."""

from datetime import datetime

import requests
import tqdm

URL = "https://mesonet.agron.iastate.edu/data/mesonet.gif"


def main():
    """Go Main Go."""
    timing_max = 0
    progress = tqdm.tqdm(range(1_000))
    for _ in progress:
        start = datetime.now()
        resp = requests.get(URL, timeout=10)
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
