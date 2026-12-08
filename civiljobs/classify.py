"""Rule-based tagging: discipline, level, season, employer type and a relevance score.

Everything here is plain regex so it is fast, deterministic and easy to tweak.
"""

from __future__ import annotations

import re

from .config import Firm

DISCIPLINES = [
    "structural",
    "transportation",
    "water",
    "geotechnical",
    "environmental",
    "land_development",
    "construction",
    "surveying",
    "municipal",
    "general_civil",
]

LEVELS = ["intern", "entry", "mid", "senior", "unspecified"]

EMPLOYER_TYPES = ["consulting_firm", "contractor", "public_agency", "other"]

_I = re.IGNORECASE

_DISCIPLINE_RE = {
    "structural": re.compile(r"\bstructur|\bbridge|\bbuilding enclosure|\bforensic engineer", _I),
    "transportation": re.compile(
        r"\btransportation|\btraffic|\bhighway|\broadway|\bpavement|\btransit\b|\brailway|\brailroad|\baviation|\bairport", _I
    ),
    "water": re.compile(
        r"\bwater\b|\bstormwater|\bstorm water|\bwastewater|\bhydraul|\bhydrolog|\bdrainage|\bflood|\bcoastal|\bwater resources", _I
    ),
    "geotechnical": re.compile(r"\bgeotech|\bgeo-tech|\bfoundation engineer|\bgeolog|\bmaterials engineer|\bsoils?\b", _I),
    "environmental": re.compile(r"\benvironmental (engineer|scien|consult)|\bremediation", _I),
    "land_development": re.compile(
        r"\bland development|\bland dev\b|\bsite (civil|development|design|engineer)|\bland planning|\bgrading|\bsubdivision", _I
    ),
    "construction": re.compile(
        r"\bconstruction|\bfield engineer|\bproject engineer|\bestimator|\binspector|\bresident engineer|\bsuperintendent|\bscheduler", _I
    ),
    "surveying": re.compile(r"\bsurvey", _I),
    "municipal": re.compile(r"\bmunicipal|\bpublic works|\bcity engineer|\bcounty engineer|\butilit(y|ies) engineer", _I),
    "general_civil": re.compile(r"\bcivil\b", _I),
}

# Strong civil signals in a TITLE.
_CORE_TITLE = re.compile(
    r"\bcivil\b|\bstructural\b|\bgeotech|\btransportation (engineer|planner|designer|intern)|\btraffic (engineer|signal|operations)"
    r"|\bhighway\b|\broadway\b|\bbridge\b|\bstormwater\b|\bstorm water\b|\bwastewater\b|\bwater resources\b|\bhydraulic\b"
    r"|\bhydrolog|\bdrainage\b|\bland development\b|\bsite civil\b|\bpavement\b|\bmunicipal engineer|\bpublic works engineer"
    r"|\bengineer[- ]in[- ]training\b|\bE\.?I\.?T\.?\b|\bcity engineer\b|\bcounty engineer\b",
    _I,
)

_ENG_WORD = re.compile(
    r"\bengineer|\bengineering\b|\bdesigner\b|\bdrafter\b|\bcad\b|\btechnician\b|\bintern|\bco-?op\b|\bsurveyor\b"
    r"|\binspector\b|\bestimator\b|\bplanner\b|\bmodeler\b|\bproject manager\b|\bscientist\b|\bEIT\b",
    _I,
)

# Clearly not civil, whatever the employer.
_HARD_NEGATIVE = re.compile(
    r"\bsoftware\b|\bdeveloper\b|\bdevops\b|\bdata (engineer|scien|analyst|architect)|\bmachine learning\b|\bml\b|\bai\b"
    r"|\bcloud\b|\bnetwork (engineer|admin)|\bcyber|\bsecurity engineer|\bit (support|specialist|manager)|\bhelp ?desk"
    r"|\bsalesforce\b|\bsap\b|\battorney\b|\blawyer\b|\bparalegal\b|\bcounsel\b|\blitigation\b"
    r"|\bcivil (rights|litigation|process|air patrol|affairs|defense|division|law|court|liberties|service exam)"
    r"|\bnurse\b|\bphysician\b|\btherapist\b|\bpharmac|\bsales\b|\baccount (executive|manager)\b|\brecruit"
    r"|\bmarketing\b|\bteacher\b|\bcustomer service\b|\bfront[- ]end\b|\bback[- ]end\b|\bfull[- ]stack\b",
    _I,
)

# Usually not what a civil job seeker wants.
_SOFT_NEGATIVE = re.compile(
    r"\baircraft\b|\baerospace\b|\bairframe\b|\bstress engineer\b|\bspacecraft\b|\bprofessor\b|\bfaculty\b|\blecturer\b"
    r"|\bpostdoc",
    _I,
)

_DESC_CIVIL = re.compile(
    r"civil 3d|autocad|microstation|openroads|\bEIT\b|engineer[- ]in[- ]training|\bP\.?E\.? licen|professional engineer"
    r"|civil engineering|hec-ras|stormwater|structural analysis|\bABET\b",
    _I,
)

_INTERN = re.compile(r"\bintern(ship)?s?\b|\bco-?op\b|\bsummer (student|associate|engineer)\b|\bstudent (engineer|intern|worker)\b", _I)
_SENIOR = re.compile(
    r"\bsenior\b|\bsr\.?\b|\blead\b|\bprincipal\b|\bmanager\b|\bdirector\b|\bchief\b|\bhead of\b|\bvice president\b|\bvp\b"
    r"|\b(engineer|designer|technician)\s+(iii|iv|v|3|4|5)\b|\bsupervis",
    _I,
)
_MID = re.compile(r"\b(engineer|designer|technician|planner)\s+(ii|2)\b|\bproject engineer\b", _I)
_ENTRY = re.compile(
    r"\bentry[- ]level\b|\bentry\b|\bengineer[- ]in[- ]training\b|\bE\.?I\.?T\.?\b|\b(engineer|designer|technician|planner|scientist)\s+(i|1)\b"
    r"|\bgraduate (engineer|civil)|\bnew grad|\brecent grad|\bjunior\b|\bjr\.?\b|\bassistant (civil |project |staff )?engineer\b"
    r"|\bstaff engineer\b|\bearly career\b|\bengineer associate\b|\bfield engineer\b",
    _I,
)
_ENTRY_DESC = re.compile(r"\b0\s*(-|to|–)\s*[1-3]\+?\s*years\b|\brecent graduates?\b|\bnew graduates?\b", _I)

_SEASON = re.compile(r"\b(summer|fall|spring|winter)\s*('?\d{2}|20\d{2})\b", _I)

_AGENCY = re.compile(
    r"^(city|county|town|village|state|commonwealth|port|borough|township|district) of\b|\bcounty\b|\bcity of\b"
    r"|department of transportation|\bdot\b|\bdepartment of\b|army corps|corps of engineers|federal highway|bureau of"
    r"|\bauthority\b|water district|sanitation district|utility district|public works|\bgovernment\b|metropolitan"
    r"|transit district|turnpike|naval facilities|\bnavfac\b|u\.?s\.? (army|navy|air force|department)",
    _I,
)

CATEGORY_TO_EMPLOYER = {
    "design": "consulting_firm",
    "structural": "consulting_firm",
    "geotech_env": "consulting_firm",
    "water": "consulting_firm",
    "contractor": "contractor",
}


def disciplines_for(title: str, description: str = "") -> list[str]:
    tags = [name for name, rx in _DISCIPLINE_RE.items() if rx.search(title)]
    if not tags and description:
        # Fall back to the description, but only for the strong civil buckets.
        for name in ("structural", "transportation", "water", "geotechnical", "land_development"):
            if _DISCIPLINE_RE[name].search(description[:1500]):
                tags.append(name)
                break
    if len(tags) > 1 and "general_civil" in tags:
        tags.remove("general_civil")
    return tags


def level_for(title: str, description: str = "", job_type: str | None = None) -> str:
    if _INTERN.search(title) or "internship" in (job_type or "").lower():
        return "intern"
    if _SENIOR.search(title):
        return "senior"
    if _ENTRY.search(title):
        return "entry"
    if _MID.search(title):
        return "mid"
    if description and _ENTRY_DESC.search(description[:3000]):
        return "entry"
    return "unspecified"


def season_for(title: str, description: str = "") -> str | None:
    m = _SEASON.search(title) or (_SEASON.search(description[:2000]) if description else None)
    if not m:
        return None
    season, year = m.group(1).capitalize(), m.group(2).lstrip("'")
    if len(year) == 2:
        year = "20" + year
    return f"{season} {year}"


def employer_type_for(company: str, firm: Firm | None) -> str:
    if firm is not None:
        return CATEGORY_TO_EMPLOYER.get(firm.category, "consulting_firm")
    if company and _AGENCY.search(company):
        return "public_agency"
    return "other"


def relevance(title: str, description: str, firm: Firm | None, employer_type: str) -> int:
    """Higher = more clearly a civil engineering job. Default keep threshold is 5."""
    if _HARD_NEGATIVE.search(title):
        return -20
    score = 0
    has_eng_word = bool(_ENG_WORD.search(title))
    if _CORE_TITLE.search(title):
        score += 5
    if any(rx.search(title) for name, rx in _DISCIPLINE_RE.items() if name != "general_civil"):
        score += 2
    if has_eng_word:
        score += 1
    if firm is not None and has_eng_word:
        score += 3
    if employer_type == "public_agency" and has_eng_word:
        score += 1
    if description and _DESC_CIVIL.search(description[:4000]):
        score += 1
    if _SOFT_NEGATIVE.search(title):
        score -= 6
    return score
