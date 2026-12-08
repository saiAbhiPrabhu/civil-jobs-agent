import pytest

from civiljobs import classify
from civiljobs.config import load_firms
from civiljobs.firms import FirmMatcher, normalize_company


@pytest.fixture(scope="module")
def matcher():
    return FirmMatcher(load_firms())


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Kimley-Horn and Associates, Inc.", "Kimley-Horn"),
        ("Kimley-Horn", "Kimley-Horn"),
        ("HDR", "HDR"),
        ("HDR Engineering, Inc.", "HDR"),
        ("WSP USA", "WSP"),
        ("Burns & McDonnell", "Burns & McDonnell"),
        ("Gannett Fleming TranSystems", "GFT"),
        ("RK&K", "RK&K"),
        ("Simpson Gumpertz & Heger Inc.", "Simpson Gumpertz & Heger"),
        ("Austin Bridge & Road", "Austin Industries"),
        ("The Walsh Group", "Walsh Construction"),
        ("EXP U.S. Services Inc.", "EXP"),
        ("Atkins Nutritionals", None),
        ("Hdrive Robotics", None),
        ("MSA Safety", None),
        ("Acme Biotech", None),
        ("", None),
    ],
)
def test_firm_matching(matcher, raw, expected):
    firm = matcher.match(raw)
    assert (firm.name if firm else None) == expected


def test_normalize_company():
    assert normalize_company("The Lane Construction Corporation") == "lane construction"
    assert normalize_company("Kier + Wright") == "kier and wright"


@pytest.mark.parametrize(
    "title,level",
    [
        ("Civil Engineering Intern - Summer 2027", "intern"),
        ("Civil Engineering Co-op", "intern"),
        ("Structural Engineer I", "entry"),
        ("Engineer in Training (EIT) - Land Development", "entry"),
        ("Entry-Level Civil Engineer", "entry"),
        ("Civil Engineer II", "mid"),
        ("Senior Transportation Engineer", "senior"),
        ("Civil Engineer III", "senior"),
        ("Civil Engineer", "unspecified"),
    ],
)
def test_levels(title, level):
    assert classify.level_for(title) == level


def test_level_from_description():
    assert classify.level_for("Water Resources Engineer", "Requires 0-2 years of experience") == "entry"


def test_disciplines():
    assert classify.disciplines_for("Bridge Engineer") == ["structural"]
    assert set(classify.disciplines_for("Stormwater / Drainage Engineer")) == {"water"}
    assert classify.disciplines_for("Civil Engineer") == ["general_civil"]
    assert "transportation" in classify.disciplines_for("Traffic Signal Engineer")


def test_season():
    assert classify.season_for("Civil Intern - Summer 2027") == "Summer 2027"
    assert classify.season_for("Intern (Fall '26)") == "Fall 2026"
    assert classify.season_for("Civil Engineer") is None


def test_relevance_keeps_civil_and_drops_noise(matcher):
    def score(title, company, desc=""):
        firm = matcher.match(company)
        return classify.relevance(title, desc, firm, classify.employer_type_for(company, firm))

    assert score("Civil Engineering Intern", "Kimley-Horn") >= 5
    assert score("Project Engineer", "Kiewit") >= 5          # contractor on the list
    assert score("Project Engineer", "Acme Biotech") < 5     # ambiguous title, unknown company
    assert score("Software Engineer", "AECOM") < 0
    assert score("Civil Rights Investigator", "State of Maryland") < 0
    assert score("Structural Engineer - Aircraft", "Boeing") < 5
    assert score("Civil Engineer II - Public Works", "City of Rockville") >= 5


def test_employer_type(matcher):
    assert classify.employer_type_for("City of Rockville", None) == "public_agency"
    assert classify.employer_type_for("Maryland Department of Transportation", None) == "public_agency"
    assert classify.employer_type_for("Kiewit", matcher.match("Kiewit")) == "contractor"
    assert classify.employer_type_for("Acme", None) == "other"
