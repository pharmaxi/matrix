import re
from typing import Optional

PK_FIELDS = (
    "Cmax",
    "AUC",
    "tmax",
    "t1/2",
    "bioavailability",
    "protein_binding",
    "clearance",
    "Vd",
)

_PK_PATTERNS = {
    "Cmax": [
        r"Cmax[:\s]+(?:of\s+)?(?:approximately\s+)?([\d\.]+)\s*(ng/mL|μg/mL|ng/ml|μg/ml)",
        r"maximum\s+plasma\s+concentration[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(ng/mL|μg/mL)",
        r"peak\s+(?:plasma\s+)?concentration[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(ng/mL|μg/mL)",
    ],
    "tmax": [
        r"(?:Tmax|T\s*max|t\s*max)[:\s]+(?:approximately\s+)?(?:within\s+)?([\d\.]+)\s*(hours?|h|hr)",
        r"(?:attained|reached)\s+(?:within|in)\s+(?:approximately\s+)?([\d\.]+)\s*(hours?|h)",
        r"time\s+to\s+(?:maximum|peak|Cmax)[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(hours?|h)",
    ],
    "t1/2": [
        r"(?:t\s*½|t1/2|t½)[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(hours?|h|hr|days?)",
        r"(?:elimination|terminal|plasma)?\s*half[- ]?life[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(hours?|h|hr|days?)",
        r"half[- ]?life\s*(?:of|for)?[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(hours?|h)",
    ],
    "AUC": [
        r"AUC(?:0[-–]t|0[-–]∞)?[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d,\.]+)\s*(ng·h/mL|μg·h/mL|ng\*h/mL|μg\*h/mL)",
        r"area\s+under\s+the\s+(?:plasma\s+)?concentration[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d,\.]+)\s*(ng·h/mL|μg·h/mL)",
    ],
    "bioavailability": [
        r"(?:absolute\s+)?(?:oral\s+)?bioavailability[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(%)",
        r"bioavailability[^.]*?([\d\.]+)\s*(%)",
    ],
    "protein_binding": [
        r"(?:approximately\s+)?([\d\.]+)\s*(%)\s*(?:protein\s+bound|bound\s+to\s+(?:plasma\s+)?proteins)",
        r"(?:protein\s+binding|bound\s+to\s+(?:plasma\s+)?proteins)[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(%)",
        r"is\s+(?:approximately\s+)?([\d\.]+)\s*(%)\s*(?:protein\s+bound|bound)",
    ],
    "clearance": [
        r"\b(?:total\s+)?clearance\b[^.;]{0,120}?(?:is|:)?\s*(?:approximately\s+)?(\d+(?:\.\d+)?)\s*(L/h/kg|mL/min|L/hours?|L/h)(?![A-Za-z])",
        r"\bCL(?:/F)?\b[^.;]{0,120}?(?:is|:)?\s*(?:approximately\s+)?(\d+(?:\.\d+)?)\s*(L/h/kg|mL/min|L/hours?|L/h)(?![A-Za-z])",
    ],
    "Vd": [
        r"(?:apparent\s+)?volume\s+of\s+distribution[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(L/kg|L)",
        r"Vd(?:ss)?[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(L/kg|L)",
    ],
}


def _extract_with_unit(text: str, patterns: list[str]) -> str:
    for pattern in patterns:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            value = m.group(1).replace(",", "")
            unit = m.group(2)
            prefix = ""
            raw = m.group(0).lower()
            if "approximately" in raw or "about" in raw:
                prefix = "约 "
            return f"{prefix}{value} {unit}"
    return ""


_RENAL_FUNCTION_MARKER = re.compile(
    r"\b(?:creatinine|CrCL|CLcr|eGFR|GFR)\b|"
    r"\bglomerular\s+filtration(?:\s+rate)?\b",
    re.IGNORECASE,
)
_RENAL_CLEARANCE_PREFIX = re.compile(
    r"(?:\b(?:creatinine|CrCL|CLcr|eGFR|GFR)|"
    r"\bglomerular\s+filtration(?:\s+rate)?|"
    r"\bcreatinine\s+clearance)\s*(?:\([^)]{0,60}\))?\s*\(?\s*$",
    re.IGNORECASE,
)


def _extract_clearance(text: str) -> str:
    """Keep drug CL candidates separate from kidney-function thresholds.

    This extracts a nearby value followed by its unit, rather than assigning
    columns from flattened tables or interpreting patient renal-function limits.
    """
    for pattern in _PK_PATTERNS["clearance"]:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            prefix = text[max(0, match.start() - 100):match.start()]
            if (_RENAL_CLEARANCE_PREFIX.search(prefix)
                    or _RENAL_FUNCTION_MARKER.search(match.group(0))):
                continue
            # mL/min indexed to body surface area is a renal-function measure,
            # not the unindexed drug CL unit represented by this scalar field.
            if re.match(r"\s*/\s*\d", text[match.end():]):
                continue
            value = match.group(1)
            unit = match.group(2)
            approximate = "约 " if re.search(
                r"\b(?:approximately|about)\b", match.group(0), re.IGNORECASE
            ) else ""
            return f"{approximate}{value} {unit}"
    return ""


def extract_pk_from_text(text: Optional[str], max_chars: int = 15000) -> dict:
    if not text:
        return {}

    t = text[:max_chars]

    cmax = _extract_with_unit(t, _PK_PATTERNS["Cmax"])
    tmax = _extract_with_unit(t, _PK_PATTERNS["tmax"])
    t12 = _extract_with_unit(t, _PK_PATTERNS["t1/2"])
    auc = _extract_with_unit(t, _PK_PATTERNS["AUC"])
    ba = _extract_with_unit(t, _PK_PATTERNS["bioavailability"])
    pb = _extract_with_unit(t, _PK_PATTERNS["protein_binding"])
    cl = _extract_clearance(t)
    vd = _extract_with_unit(t, _PK_PATTERNS["Vd"])

    return {
        "Cmax": cmax,
        "AUC": auc,
        "tmax": tmax,
        "t1/2": t12,
        "bioavailability": ba,
        "protein_binding": pb,
        "clearance": cl,
        "Vd": vd,
        "raw_snippet": t[:2000],
    }
