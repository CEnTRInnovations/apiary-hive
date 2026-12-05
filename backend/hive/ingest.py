import unicodedata
from typing import Any

import pandas as pd

# Edge sign values. UNCLASSIFIED means the contributor left the edge without a
# polarity label (or polarity collection was off) — it is NOT counted as support.
POSITIVE = 1
NEGATIVE = -1
UNCLASSIFIED = 0


def fingerprint_term(term: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", term).lower().split())


def normalize_effect(value: Any) -> int:
    """Map a raw effect/polarity value to +1, -1, or 0 (unclassified).

    Only an explicit sign counts: 1, -1, "+", "-", "+1", "-1" (and float forms such
    as 1.0 / -1.0, which pandas produces for numeric CSV columns with blanks).
    Missing, empty, NaN, 0 and anything unrecognized are unclassified — never
    silently promoted to positive.
    """
    if value is None:
        return UNCLASSIFIED
    s = str(value).strip()
    if s in ("+", "+1", "1", "1.0", "+1.0"):
        return POSITIVE
    if s in ("-", "-1", "-1.0"):
        return NEGATIVE
    return UNCLASSIFIED


def _pairs_in_both_orders(df: pd.DataFrame) -> bool:
    pairs = set(zip(df["from"].map(fingerprint_term), df["to"].map(fingerprint_term)))
    return any((b, a) in pairs for a, b in pairs if a != b)


def _orient_undirected(df: pd.DataFrame) -> pd.DataFrame:
    """Put every undirected pair in one fixed (fingerprint-sorted) order.

    Without this, from/to in an undirected map just reflects the order the tiles
    were created in, so two groups that drew the same pair would look like opposite
    edges downstream. Rows are reoriented, never dropped or merged.
    """
    df = df.copy()
    swap = df["from"].map(fingerprint_term) > df["to"].map(fingerprint_term)
    df.loc[swap, ["from", "to"]] = df.loc[swap, ["to", "from"]].to_numpy()
    return df


def _sign_message(df: pd.DataFrame) -> str:
    n_unclassified = int((df["effect"] == UNCLASSIFIED).sum())
    if n_unclassified == 0:
        return ""
    return f" {n_unclassified} of {len(df)} edge(s) have no polarity label (kept as unclassified)."


def validate_apiary_csv(df: pd.DataFrame) -> dict:
    required = {"from", "to"}
    if not required.issubset(df.columns):
        missing = required - set(df.columns)
        return {
            "status": "SCHEMA_MISMATCH",
            "message": f"Missing required columns: {', '.join(sorted(missing))}",
            "df": None,
            "directed": False,
        }

    df = df.assign(**{c: df[c].astype(str) for c in ["from", "to"]})
    empty = df[df["from"].str.strip().eq("") | df["to"].str.strip().eq("")]
    if len(empty):
        return {
            "status": "SCHEMA_MISMATCH",
            "message": f"{len(empty)} row(s) with empty from/to.",
            "df": None,
            "directed": False,
        }

    status = "VALID"
    if "weight" not in df.columns:
        df = df.assign(weight=1)
        status = "NO_WEIGHT"
    else:
        df["weight"] = pd.to_numeric(df["weight"], errors="coerce").fillna(1)

    # Apiary's CSV export names the sign column `polarity`; `.bee` and Hive's own
    # export call it `effect`. Accept either (effect wins if both are present).
    if "effect" not in df.columns and "polarity" in df.columns:
        df = df.rename(columns={"polarity": "effect"})
    if "effect" in df.columns:
        df["effect"] = df["effect"].apply(normalize_effect)
    else:
        df["effect"] = UNCLASSIFIED

    # Apiary's CSV contract: the presence of a `direction` column flags directed mode
    # (from = influencer). Without it the edge list is undirected.
    directed = "direction" in df.columns
    if not directed:
        df = _orient_undirected(df)

    message = "File validated." if status == "VALID" else "No weight column — imputed as 1."
    message += _sign_message(df)
    return {"status": status, "message": message, "df": df, "directed": directed}


def parse_bee_file(data: dict) -> dict:
    edges_raw = data.get("edges", [])
    contributor = data.get("contributor") or {}
    contributor_label = contributor.get("label", "")
    contributor_id = str(contributor.get("id", "") or "")
    dimensions = data.get("dimensions")
    dimensions = dimensions if isinstance(dimensions, dict) else {}

    if not edges_raw:
        return {
            "status": "SCHEMA_MISMATCH",
            "message": "No edges in .bee file.",
            "contributor_label": contributor_label,
            "contributor_id": contributor_id,
            "df": None,
            "directed": False,
        }

    # dimensions.polarity == false means the contributor never classified valence:
    # any stray per-edge effect is noise (bee-file-spec.json).
    polarity_off = dimensions.get("polarity") is False

    rows = []
    for e in edges_raw:
        if not e.get("from") or not e.get("to"):
            continue
        rows.append({
            "from": str(e["from"]).strip(),
            "to": str(e["to"]).strip(),
            "weight": float(e.get("weight", 1) or 1),
            "effect": UNCLASSIFIED if polarity_off else normalize_effect(e.get("effect")),
        })

    if not rows:
        return {
            "status": "SCHEMA_MISMATCH",
            "message": "All edges had empty from/to.",
            "contributor_label": contributor_label,
            "contributor_id": contributor_id,
            "df": None,
            "directed": False,
        }

    df = pd.DataFrame(rows)

    # Direction: honor the declared dimension; when it isn't declared, infer it the
    # same way Apiary does on Load — directed only if some pair appears in both orders.
    if "direction" in dimensions:
        directed = bool(dimensions["direction"])
    else:
        directed = _pairs_in_both_orders(df)
    if not directed:
        df = _orient_undirected(df)

    return {
        "status": "VALID",
        "message": "File validated." + _sign_message(df),
        "contributor_label": contributor_label,
        "contributor_id": contributor_id,
        "df": df,
        "directed": directed,
    }
