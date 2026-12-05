from pydantic import BaseModel


class EdgeRow(BaseModel):
    from_term: str
    to_term: str
    weight: float
    effect: int          # 1 supportive | -1 detracting | 0 unclassified
    directed: bool = False  # False = undirected pair, stored in fingerprint-sorted order


class TermRow(BaseModel):
    term: str
    frequency: int


class ValidateResponse(BaseModel):
    status: str          # VALID | NO_WEIGHT | SCHEMA_MISMATCH
    message: str
    contributor_label: str
    contributor_id: str = ""
    terms: list[TermRow]
    edges: list[EdgeRow]
    n_terms: int
    n_edges: int
    n_positive: int
    n_negative: int
    n_unclassified: int = 0
    directed: bool = False
