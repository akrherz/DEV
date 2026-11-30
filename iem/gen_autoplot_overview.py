"""Create HTML and resources to drive an autoplot overview page."""

from html import escape
from io import StringIO
from textwrap import shorten

import requests
from bs4 import BeautifulSoup
from pyiem.util import logger
from tqdm import tqdm

LOG = logger()
BASEURL = "https://mesonet.agron.iastate.edu/plotting/auto"
STORAGE = "/mesonet/share/pickup/autoplot"


def write_html(html, plot, meta):
    """Write HTML."""
    desc = BeautifulSoup(meta["description"], "lxml").get_text(" ", strip=True)
    desc = shorten(desc, width=120, placeholder="...")
    html.write(
        '<div class="col">'
        '<div class="card h-100">'
        '<div class="card-body">'
        f'<a href="/plotting/auto/?q={plot["id"]}" '
        'class="text-decoration-none">'
        f'<h3 class="card-title h5">#{plot["id"]}. '
        f"{escape(plot['label'])}</h3>"
        '<div class="ratio ratio-4x3 mb-2">'
        f'<img src="/pickup/autoplot/{plot["id"]}_thumb.png" '
        'loading="lazy" class="object-fit-contain" alt="">'
        "</div></a>"
        f'<p class="card-text">{escape(desc)}</p>'
        "</div></div></div>\n"
    )


def main():
    """Go Main Go."""
    html = StringIO()
    # 1. get general metadata for all autoplots
    entries = requests.get(f"{BASEURL}/meta/0.json", timeout=30).json()

    html.write('<nav aria-label="Autoplot sections" class="mb-4">\n')
    html.write('<ul class="list-inline mb-0">\n')
    for index, section in enumerate(entries["plots"]):
        html.write(
            '<li class="list-inline-item">'
            f'<a href="#autoplot-section-{index}">'
            f"{escape(section['label'])}</a></li>\n"
        )
    html.write("</ul></nav>\n")

    # for each entry
    for index, section in enumerate(entries["plots"]):
        html.write('<section class="mb-4">\n')
        html.write(
            f'<h2 id="autoplot-section-{index}">'
            f"{escape(section['label'])}</h2>\n"
        )
        html.write(
            '<div class="row row-cols-1 row-cols-sm-2 row-cols-lg-4 g-3">\n'
        )
        count = 0
        progress = tqdm(section["options"])
        for plot in progress:
            apid = plot["id"]
            progress.set_description(str(apid))
            # 2. get a thumbnail image result (when possible)
            uri = f"{BASEURL}/plot/{apid}/dpi:50::_r:43::_gallery:1.png"
            # HACK
            if apid == 205:
                uri = (
                    f"{uri[:-4]}::_opt_max_tmpf_above:on::"
                    "max_tmpf_above:90.png"
                )
            req = requests.get(uri, timeout=300)
            if req.status_code != 200:
                LOG.info("got %s status_code from %s", req.status_code, uri)
                continue
            with open(f"{STORAGE}/{apid}_thumb.png", "wb") as fh:
                fh.write(req.content)
            # 3. get autoplot metadata to drive an info box
            meta = requests.get(
                f"{BASEURL}/meta/{apid}.json", timeout=30
            ).json()
            write_html(html, plot, meta)
            count += 1
        html.write("</div>\n")
        if not count:
            html.write("<p>No previews are currently available.</p>\n")
        html.write("</section>\n")

    with open(f"{STORAGE}/overview.html", "w", encoding="utf-8") as fh:
        fh.write('<div class="container-fluid">\n')
        fh.write(html.getvalue())
        fh.write("</div>")


if __name__ == "__main__":
    main()
