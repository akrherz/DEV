"""Predict year 7 from earlier crop rotations and evaluate the results.

All fields contribute transitions from years 1-6; year 7 is held out for
every field. This evaluates forecasting the next year for these fields, not
generalization to new fields or other years.
"""

from collections import Counter, defaultdict

from pyiem.database import get_sqlalchemy_conn, sql_helper


def train_crop_predictor(rotations: list[str], max_order: int = 4):
    # Maps n-gram history -> Counter of next crops
    transitions = defaultdict(Counter)
    for seq in rotations:
        for i in range(1, len(seq)):
            for order in range(1, min(max_order, i) + 1):
                history = seq[i - order : i]
                transitions[history][seq[i]] += 1
    return transitions


def predict_next_crop(transitions, history: str, max_order: int = 4):
    # Backoff from longest matching pattern to shortest
    for order in range(min(max_order, len(history)), 0, -1):
        sub = history[-order:]
        if sub in transitions:
            total = sum(transitions[sub].values())
            probs = {
                crop: count / total
                for crop, count in sorted(
                    transitions[sub].items(),
                    key=lambda item: (-item[1], item[0]),
                )
            }
            return probs
    return None


def main():
    """Go Main."""
    with get_sqlalchemy_conn("dep") as conn:
        res = conn.execute(
            sql_helper("""
            select substr(landuse, 10, 7) from field f JOIN huc12 h
            on (f.huc12_id = h.huc12_id) where h.states = 'MN'
            """)
        )
        data = [row[0] for row in res.fetchall()]

    rotations = [
        seq
        for seq in data
        if isinstance(seq, str)
        and len(seq) == 7
        and not any(c.isspace() for c in seq)
    ]
    print(f"Skipped invalid rotations: {len(data) - len(rotations)}")
    if not rotations:
        raise ValueError("No complete 7-year crop rotations found")

    model = train_crop_predictor([rotation[:6] for rotation in rotations])
    hits = 0
    predicted = 0
    baseline_hits = 0
    for rotation in rotations:
        history, actual = rotation[:6], rotation[6]
        prediction = predict_next_crop(model, history)
        if prediction is not None and actual == "E":
            predicted += 1
            hits += next(iter(prediction)) == actual
        baseline_hits += history[-1] == actual

    total = len(rotations)
    print(
        f"Predictions: {predicted}/{total} "
        f"(no prediction: {total - predicted})"
    )
    print(f"Correct: {hits}/{total} ({hits / total:.1%} of all rotations)")
    if predicted:
        print(f"Accuracy on predictions: {hits / predicted:.1%}")
    print(
        f"Repeat-year-6 baseline: {baseline_hits}/{total} "
        f"({baseline_hits / total:.1%})"
    )


if __name__ == "__main__":
    main()
