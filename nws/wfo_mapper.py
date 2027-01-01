"""Generic plotter"""

import click
import numpy as np
import pandas as pd
from pyiem.database import get_sqlalchemy_conn, sql_helper
from pyiem.plot import MapPlot, get_cmap


def get_database_data(year):
    """Get data from database"""
    with get_sqlalchemy_conn("postgis") as pgconn:
        df = pd.read_sql(
            sql_helper("""
            with data as (
    select wfo, vtec_year,
    rank() OVER (PARTITION by vtec_year ORDER by issue ASC, ugc ASC)
    as rank from warnings where phenomena = 'TO' and
    to_char(issue, 'mmdd') < '0201' and significance = 'W'
    ) select wfo, vtec_year from data where rank = 1 order by vtec_year
        """),
            pgconn,
            index_col="wfo",
            params={"year": year},
        )
    return df


@click.command()
@click.option("--year", type=int, default=2021, help="Year to plot")
def main(year: int):
    """Go Main"""
    df = get_database_data(year)
    df.to_csv("wfo.csv")

    gdf = df.groupby("wfo").size().to_frame("count")

    bins = np.arange(1, 7, 1)
    # bins = [1, 2, 5, 10, 20, 30, 50, 75, 100, 125, 150, 175]
    # bins = [-50, -25, -10, -5, 0, 5, 10, 25, 50]
    # bins[0] = 1
    # clevlabels = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW', 'N']
    cmap = get_cmap("YlOrRd")
    mp = MapPlot(
        sector="nws",
        continentalcolor="white",
        figsize=(12.0, 9.0),
        title=("WFO Issuing First Tornado Warning of the UTC New Year"),
        subtitle=("1986-2027 Based on IEM Archives"),
    )
    mp.fill_cwas(
        gdf["count"],
        bins=bins,
        lblformat="%.0f",
        cmap=cmap,
        ilabel=True,  # clevlabels=clevlabels,
        units="count",
        labelbuffer=0,
        extend="neither",
        labelsize=12,
    )

    mp.postprocess(filename="First_TOR.png")


if __name__ == "__main__":
    main()
