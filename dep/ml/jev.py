"""Play with Jev."""

import requests
from pyiem.database import get_sqlalchemy_conn, sql_helper


def main():
    """Go Main Go."""
    jev_key = open("/home/akrherz/.jev").read().strip()
    with get_sqlalchemy_conn("dep") as conn:
        res = conn.execute(
            # 2017 through 2023
            sql_helper("""
            select substr(landuse, 10, 7), acres from field f JOIN huc12 h
            on (f.huc12_id = h.huc12_id) where h.states = 'MN'
            """)
        )
        data = [row for row in res.fetchall() if "E" in row[0]]

    hits = 0
    total_acres = 0
    for history, acres in data[:200]:
        uniques = list(set(history))
        resp = requests.post(
            "https://api.defapi.org/api/v1/decisions",
            timeout=10,
            headers={"Authorization": f"Bearer {jev_key}"},
            json={
                "model": "typesafe/jev-1.13",
                "state": history,
                "questions": {
                    "next_code": {
                        "type": "score",
                        "instructions": (
                            "What is the next character in the rotation_code?"
                        ),
                        "criteria": uniques,
                    }
                },
            },
        )
        payload = resp.json()
        e_idx = uniques.index("E")
        prob = payload["answers"]["next_code"]["probabilities"][f"{e_idx}"]
        if prob >= 0.40:
            hits += 1
            total_acres += acres

    print(hits * 100.0, total_acres * 100.0, len(data))


if __name__ == "__main__":
    main()
