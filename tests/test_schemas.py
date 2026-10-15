import json
from importlib.resources import files

import pytest

jsonschema = pytest.importorskip("jsonschema")


def _schema(name):
    return json.loads(files("eli_sdk").joinpath("schemas", name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("kind,schema", [("bundles", "bundle-2.schema.json"),
                                         ("packages", "package-1.schema.json")])
def test_the_examples_match_the_published_schemas(examples, kind, schema):
    validator = jsonschema.Draft202012Validator(_schema(schema))
    for path in sorted((examples / kind).glob("*.json")):
        errors = list(validator.iter_errors(json.loads(path.read_text())))
        assert not errors, (path.name, [e.message for e in errors])


def test_the_schemas_are_valid_schemas():
    for name in ("bundle-2.schema.json", "package-1.schema.json"):
        jsonschema.Draft202012Validator.check_schema(_schema(name))
