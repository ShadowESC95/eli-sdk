"""A release manifest: the installed code is what was released, or the product says why not."""
from eli_sdk.integrity import (
    MANIFEST_NAME,
    build_manifest,
    check_tree,
    find_manifest,
    release_public_key,
    sign_manifest,
)
from eli_sdk.issuing import new_signing_key


def _tree(root):
    (root / "app" / "licensing").mkdir(parents=True)
    (root / "app" / "__init__.py").write_text("")
    (root / "app" / "licensing" / "gate.py").write_text("def allowed():\n    return check()\n")
    (root / "app" / "__pycache__").mkdir()
    (root / "app" / "__pycache__" / "x.pyc").write_bytes(b"\0")
    return root


def test_an_untouched_install_passes_and_any_edit_fails(tmp_path):
    root = _tree(tmp_path)
    private, public = new_signing_key()
    token = sign_manifest(build_manifest(root, ["app"], product="eli", version="3.0.174"), private)
    (root / MANIFEST_NAME).write_text(token)
    found = find_manifest(root)
    assert check_tree(root, found, product="eli", version="3.0.174", public_key=public) == []

    (root / "app" / "licensing" / "gate.py").write_text("def allowed():\n    return True\n")
    assert check_tree(root, found, product="eli", version="3.0.174", public_key=public) == [
        "changed or removed: app/licensing/gate.py"]
    (root / "app" / "licensing" / "gate.py").unlink()
    (root / "app" / "sitecustomize.py").write_text("import os\n")
    problems = check_tree(root, found, product="eli", version="3.0.174", public_key=public)
    assert "changed or removed: app/licensing/gate.py" in problems
    assert "not part of the release: app/sitecustomize.py" in problems


def test_no_manifest_a_forged_one_or_another_version_fails(tmp_path):
    root = _tree(tmp_path)
    private, public = new_signing_key()
    assert check_tree(root, None, product="eli", version="1", public_key=public) == [
        "the release manifest is missing"]
    rogue, _ = new_signing_key()
    forged = sign_manifest(build_manifest(root, ["app"], product="eli", version="1"), rogue)
    assert check_tree(root, forged, product="eli", version="1", public_key=public) == [
        "the release manifest is not signed by ELI"]
    token = sign_manifest(build_manifest(root, ["app"], product="eli", version="1"), private)
    assert check_tree(root, token, product="eli", version="2", public_key=public) == [
        "the manifest is for version 1, not 2"]


def test_the_release_key_ships_with_the_sdk():
    assert release_public_key() is not None
