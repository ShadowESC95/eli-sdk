import pytest

from eli_sdk.versions import Version, VersionRange


@pytest.mark.parametrize("text,parts", [
    ("3.0.137", (3, 0, 137)), ("v2.3", (2, 3)), ("1.0.0-beta.2", (1, 0, 0)), ("10", (10,)),
])
def test_versions_parse(text, parts):
    assert Version.parse(text).parts == parts


@pytest.mark.parametrize("text", ["", None, "beta", "x1.0"])
def test_non_versions(text):
    assert Version.parse(text) is None


def test_ordering_ignores_trailing_zeros():
    assert Version.parse("3.0") == Version.parse("3.0.0")
    assert hash(Version.parse("3.0")) == hash(Version.parse("3.0.0"))
    assert Version.parse("3.0.9") < Version.parse("3.0.10") < Version.parse("3.1")


@pytest.mark.parametrize("spec,inside,outside", [
    ({"min": "3.0", "below": "4"}, ["3.0", "3.0.137", "3.99"], ["2.9", "4.0"]),
    (">=3.0.131", ["3.0.131", "5.0"], ["3.0.130"]),
    (">=3.0,<=3.2", ["3.2", "3.1.5"], ["3.2.1"]),
    ("==3.0.*", ["3.0", "3.0.200"], ["3.1"]),
    ("==3.0.5", ["3.0.5"], ["3.0.6"]),
    (">3.0", ["3.0.1"], ["3.0"]),
])
def test_ranges(spec, inside, outside):
    rng = VersionRange.parse(spec)
    assert all(rng.contains(v) for v in inside), (spec, inside)
    assert not any(rng.contains(v) for v in outside), (spec, outside)


@pytest.mark.parametrize("spec", [{"min": "4", "below": "3"}, ">=3.0,<3.0", {"from": "1"}, "~3.0"])
def test_bad_ranges_are_refused(spec):
    with pytest.raises(ValueError):
        VersionRange.parse(spec)


def test_an_empty_range_accepts_everything():
    rng = VersionRange.parse(None)
    assert rng.unbounded and rng.contains("0.1") and str(rng) == "any"
