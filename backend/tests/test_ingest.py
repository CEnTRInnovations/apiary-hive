import io

import pandas as pd
import pytest
from hive.ingest import fingerprint_term, validate_apiary_csv, parse_bee_file, normalize_effect


def test_fingerprint_lowercases():
    assert fingerprint_term("Community") == "community"


def test_fingerprint_squishes_whitespace():
    assert fingerprint_term("  community  engaged  ") == "community engaged"


def test_validate_csv_valid():
    df = pd.DataFrame({"from": ["a"], "to": ["b"], "weight": [1.0]})
    result = validate_apiary_csv(df)
    assert result["status"] == "VALID"
    assert result["df"] is not None


def test_validate_csv_no_weight_imputed():
    df = pd.DataFrame({"from": ["a"], "to": ["b"]})
    result = validate_apiary_csv(df)
    assert result["status"] == "NO_WEIGHT"
    assert result["df"]["weight"].iloc[0] == 1


def test_validate_csv_schema_mismatch():
    df = pd.DataFrame({"from": ["a"], "x": ["b"]})
    result = validate_apiary_csv(df)
    assert result["status"] == "SCHEMA_MISMATCH"
    assert result["df"] is None


def test_validate_csv_effect_parsed():
    df = pd.DataFrame({"from": ["a"], "to": ["b"], "effect": ["-1"]})
    result = validate_apiary_csv(df)
    assert result["df"]["effect"].iloc[0] == -1


def test_validate_csv_missing_effect_is_unclassified():
    df = pd.DataFrame({"from": ["a"], "to": ["b"]})
    result = validate_apiary_csv(df)
    assert result["df"]["effect"].iloc[0] == 0


def test_normalize_effect_variants():
    assert normalize_effect("+") == 1
    assert normalize_effect("+1") == 1
    assert normalize_effect("1") == 1
    assert normalize_effect(1) == 1
    assert normalize_effect("-") == -1
    assert normalize_effect("-1") == -1
    assert normalize_effect(-1) == -1
    assert normalize_effect(1.0) == 1
    assert normalize_effect(-1.0) == -1
    assert normalize_effect(None) == 0
    assert normalize_effect("") == 0
    assert normalize_effect(0) == 0
    assert normalize_effect(float("nan")) == 0
    assert normalize_effect("garbage") == 0


def test_parse_bee_file_basic():
    data = {
        "version": "1.0",
        "contributor": {"label": "Group A"},
        "edges": [{"from": "community", "to": "trust", "weight": 2, "effect": 1}],
    }
    result = parse_bee_file(data)
    assert result["status"] == "VALID"
    assert result["contributor_label"] == "Group A"
    assert result["contributor_id"] == ""
    df = result["df"]
    assert list(df.columns) >= ["from", "to", "weight", "effect"]
    assert df["effect"].iloc[0] == 1


def test_parse_bee_file_contributor_id():
    data = {
        "contributor": {"label": "Group A", "id": "C07"},
        "edges": [{"from": "a", "to": "b"}],
    }
    result = parse_bee_file(data)
    assert result["contributor_id"] == "C07"


def test_parse_bee_file_missing_contributor_id_defaults_empty():
    data = {"contributor": {"label": "X"}, "edges": [{"from": "a", "to": "b"}]}
    result = parse_bee_file(data)
    assert result["contributor_id"] == ""


def test_parse_bee_file_missing_effect_is_unclassified():
    data = {
        "contributor": {"label": "X"},
        "edges": [{"from": "a", "to": "b"}],
    }
    result = parse_bee_file(data)
    assert result["df"]["effect"].iloc[0] == 0
    assert "no polarity label" in result["message"]


def test_parse_bee_file_no_edges():
    data = {"contributor": {"label": "X"}, "edges": []}
    result = parse_bee_file(data)
    assert result["status"] == "SCHEMA_MISMATCH"


# --- Apiary CSV `polarity` column -------------------------------------------------

def test_validate_csv_accepts_apiary_polarity_column():
    # Apiary's Export csv writes `polarity`, not `effect`; blanks are unclassified edges.
    df = pd.read_csv(io.StringIO("from,to,polarity\na,b,-1\nb,c,1\nc,d,\n"))
    result = validate_apiary_csv(df)
    assert list(result["df"]["effect"]) == [-1, 1, 0]


def test_validate_csv_effect_wins_over_polarity():
    df = pd.DataFrame({"from": ["a"], "to": ["b"], "effect": ["1"], "polarity": ["-1"]})
    result = validate_apiary_csv(df)
    assert result["df"]["effect"].iloc[0] == 1


# --- polarity dimension --------------------------------------------------------------

def test_parse_bee_polarity_off_ignores_stray_effects():
    data = {
        "dimensions": {"polarity": False, "magnitude": False, "direction": False},
        "edges": [{"from": "a", "to": "b", "effect": -1}],
    }
    assert parse_bee_file(data)["df"]["effect"].iloc[0] == 0


def test_parse_bee_polarity_on_keeps_labels_and_unclassified():
    data = {
        "dimensions": {"polarity": True, "magnitude": False, "direction": False},
        "edges": [{"from": "a", "to": "b", "effect": -1}, {"from": "b", "to": "c"}],
    }
    assert list(parse_bee_file(data)["df"]["effect"]) == [-1, 0]


# --- direction -----------------------------------------------------------------------

def test_parse_bee_undirected_pairs_are_oriented():
    # Two groups that placed the same tiles in different creation orders must agree.
    a = parse_bee_file({"dimensions": {"direction": False}, "edges": [{"from": "Trust", "to": "care"}]})
    b = parse_bee_file({"dimensions": {"direction": False}, "edges": [{"from": "care", "to": "Trust"}]})
    assert a["directed"] is False
    assert (a["df"]["from"].iloc[0], a["df"]["to"].iloc[0]) == ("care", "Trust")
    assert (b["df"]["from"].iloc[0], b["df"]["to"].iloc[0]) == ("care", "Trust")


def test_parse_bee_directed_keeps_order():
    data = {"dimensions": {"direction": True}, "edges": [{"from": "trust", "to": "care"}]}
    result = parse_bee_file(data)
    assert result["directed"] is True
    assert (result["df"]["from"].iloc[0], result["df"]["to"].iloc[0]) == ("trust", "care")


def test_parse_bee_direction_inferred_when_dimensions_absent():
    one_way = parse_bee_file({"edges": [{"from": "trust", "to": "care"}]})
    assert one_way["directed"] is False
    both_ways = parse_bee_file({"edges": [
        {"from": "trust", "to": "care"}, {"from": "care", "to": "trust"}, {"from": "power", "to": "care"},
    ]})
    assert both_ways["directed"] is True
    assert both_ways["df"]["from"].iloc[2] == "power"


def test_validate_csv_direction_column_flags_directed():
    directed = validate_apiary_csv(pd.DataFrame({"from": ["trust"], "to": ["care"], "direction": [1]}))
    assert directed["directed"] is True
    assert directed["df"]["from"].iloc[0] == "trust"
    undirected = validate_apiary_csv(pd.DataFrame({"from": ["trust"], "to": ["care"]}))
    assert undirected["directed"] is False
    assert undirected["df"]["from"].iloc[0] == "care"


def test_orientation_never_drops_rows():
    data = {"dimensions": {"direction": False}, "edges": [
        {"from": "b", "to": "a"}, {"from": "a", "to": "b"}, {"from": "c", "to": "a"},
    ]}
    assert len(parse_bee_file(data)["df"]) == 3
