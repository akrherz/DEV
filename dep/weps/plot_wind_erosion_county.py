"""Diagnostic"""

import click
import geopandas as gpd
import numpy as np
import pandas as pd
from dailyerosion.reference import KG_M2_TO_TON_ACRE
from matplotlib.colors import BoundaryNorm
from pyiem.database import get_sqlalchemy_conn, sql_helper
from pyiem.plot import MapPlot, get_cmap
from pyiem.reference import Z_POLITICAL


@click.command()
def main():
    """Go Main Go."""
    years = 19.0  # 2008 through 2026
    with get_sqlalchemy_conn("postgis") as conn:
        countydf = gpd.read_postgis(  # type: ignore
            sql_helper(
                """
    select st_transform(simple_geom, 5070) as geo, ugc
    from ugcs where substr(ugc, 1, 3) = 'MNC' and end_ts is null
                """
            ),
            conn,
            geom_col="geo",
            index_col="ugc",
        )
    with get_sqlalchemy_conn("dep") as conn:
        countyerosiondf = pd.read_sql(
            sql_helper(
                """
        with agg as (
            select field_id, sum(erosion_kgm2)
                * :factor / :years as erosion_tayr from
            field_wind_erosion_results WHERE erosion_kgm2 > 0
            and valid >= '2008-01-01'
            group by field_id),
        countyagg as (
            select h.ugc, a.erosion_tayr
            from agg a JOIN field f on (a.field_id = f.field_id)
            JOIN huc12 h on (f.huc12_id = h.huc12_id)
            WHERE h.states = 'MN'
        )
        select ugc, avg(erosion_tayr) as erosion_tayr, count(*)
        from countyagg
        group by ugc
                """
            ),
            conn,
            params={
                "factor": KG_M2_TO_TON_ACRE,
                "years": years,
            },
            index_col="ugc",
        )
    # Drop any counties with less than 10 eroding fields
    countyerosiondf = countyerosiondf[countyerosiondf["count"] >= 10]

    # Group the fields by the county they reside in and compute the
    # average erosion for that county
    countydf["data"] = countyerosiondf["erosion_tayr"]
    """
    for idx, row in countydf.iterrows():
        localfields = fieldsdf[fieldsdf.within(row["geo"])]
        if len(localfields) < 10:
            print(f"Low sample count {idx} {len(localfields)}")
            continue
        countydf.loc[idx, "data"] = (
            localfields["days"].sum() / len(localfields) / 20.0
        )
    countydf["data"] = pd.to_numeric(countydf["data"])
    """
    print(countydf["data"])

    stats = countydf["data"].describe(
        percentiles=[0.05, 0.25, 0.5, 0.75, 0.95]
    )
    print(stats)

    mp = MapPlot(
        apctx={"_r": "43"},
        sector="state",
        state="MN",
        title="2008-2026 Erosion by Wind by County",
        subtitle=(
            f"County mean: {stats['mean']:.1f} "
            r"$T a^{-1} yr^{-1}$, "
            f" 95%: {stats['95%']:.1f} "
            r"$T a^{-1} yr^{-1}$,"
            f" max: {stats['max']:.1f} "
            r"$T a^{-1} yr^{-1}$, county mean of erosive fields"
        ),
        logo="dep",
        caption="Daily Erosion Project",
        continentalcolor="white",
        stateborderwidth=1,
    )
    bins = [
        int(x)
        for x in [
            0,
            stats["5%"],
            stats["25%"],
            stats["50%"],
            stats["75%"],
            stats["95%"],
            stats["max"],
        ]
    ]
    bins = [0, 0.25, 0.5, 0.75, 1, 1.5, 2, 4]
    cmap = get_cmap("viridis")
    cmap.set_bad("#EEEEEE")
    cmap.set_under(cmap(0.0))
    cmap.set_over(cmap(1.0))
    norm = BoundaryNorm(bins, cmap.N, extend="both")
    mp.draw_colorbar(
        bins,
        cmap,
        norm,
        title="Wind Erosion " r"$T a^{-1} yr^{-1}$",
        extend="max",
        spacing="proportional",
    )
    countydf.to_crs(mp.panels[0].crs).plot(
        aspect=None,
        ax=mp.panels[0].ax,
        facecolor=cmap(
            norm(np.ma.masked_invalid(countydf["data"].to_numpy()))
        ),
        edgecolor="k",
        zorder=Z_POLITICAL,
        add_labels=False,
    )
    # Plot the values at the centroid of the county
    hasdata = countydf[countydf["data"] >= 0]
    projected = hasdata["geo"].centroid.to_crs("EPSG:4326")
    mp.plot_values(
        projected.x,
        projected.y,
        hasdata["data"].to_numpy(),
        fmt="%.1f",
        labelbuffer=0,
        textsize=10,
    )

    mp.fig.savefig("MN_county_wind.png")


if __name__ == "__main__":
    main()
