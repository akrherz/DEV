"""Maintain the NWSCF6 network."""

from pyiem.database import get_sqlalchemy_conn, sql_helper
from pyiem.network import Table as NetworkTable


def add_entry(data: dict):
    """Add the mesosite entry!"""
    print(f"Adding {data}")
    with get_sqlalchemy_conn("mesosite") as conn:
        conn.execute(
            sql_helper("""
        INSERT into stations(id, name, network, country, state,
        plot_name, elevation, online, metasite, geom)
        VALUES (:id, :name, 'NWSCF6',
        'US', :state, :name, -999, 't', 't', ST_Point(:lon, :lat, 4326))
        """),
            data,
        )
        conn.commit()


def main():
    """Go Main Go"""
    nt = NetworkTable("NWSCF6", only_online=False)
    nt_nwscli = NetworkTable("NWSCLI", only_online=False)

    known_bad = [
        "KWRK",
    ]

    with get_sqlalchemy_conn("iem") as conn:
        res = conn.execute(
            sql_helper(
                """
                select station from cf6_data where valid = '2026-12-02'
                order by station asc
                """
            )
        )
        for row in res.mappings():
            station4 = row["station"]
            station = station4.removeprefix("K")

            if station4 in known_bad:
                continue
            if station4 in nt.sts:
                continue
            if station4 in nt_nwscli.sts:
                add_entry(
                    {
                        "id": station4,
                        "name": nt_nwscli.sts[station4]["name"],
                        "state": nt_nwscli.sts[station4]["state"],
                        "lon": nt_nwscli.sts[station4]["lon"],
                        "lat": nt_nwscli.sts[station4]["lat"],
                    }
                )
                continue
            # Go fishing
            res2 = conn.execute(
                sql_helper("""
    select id, name, state, st_x(geom) as lon, st_y(geom) as lat from stations
    where id = :station ORDER by network asc
                """),
                {"station": station},
            )
            row2 = res2.mappings().fetchone()
            if row2:
                add_entry(
                    {
                        "id": station4,
                        "name": row2["name"],
                        "state": row2["state"],
                        "lon": row2["lon"],
                        "lat": row2["lat"],
                    }
                )
                continue
            print(f"Could not find {station4} in any network.")


if __name__ == "__main__":
    main()
