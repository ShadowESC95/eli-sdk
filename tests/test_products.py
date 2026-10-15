import pytest

from eli_sdk import products


@pytest.mark.parametrize("version,line", [("0.6.1", 1), ("1.0", 1), ("v2.3", 2), ("10.1", 10), ("", None)])
def test_releases_before_1_0_belong_to_the_1_x_line(version, line):
    assert products.major_line(version) == line


def test_an_official_bundle_is_licensed_by_its_product_whatever_its_edition_says():
    assert products.bundle_product("legal", "legal") == "legal"
    assert products.bundle_product("legal", "general") == "legal"
    assert products.bundle_product("acme-notes", "acme") is None


def test_inclusions():
    assert products.parse_includes(["legal", "VR:2", " "]) == {"legal": 1, "vr": 2}
    assert products.parse_includes(None) == {}


def test_products_and_labels():
    assert products.product_ids()[0] == "eli"
    assert products.product_label("vr") == "ELI VR"
    assert products.default_major("eli") == products.CURRENT_PLATFORM_MAJOR
    assert products.default_major("legal") == 1
