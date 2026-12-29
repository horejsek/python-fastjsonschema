import json
from urllib.parse import urlparse
from urllib.request import url2pathname

import pytest

import fastjsonschema


URN = 'urn:uuid:deadbeef-4321-ffff-ffff-1234feebdaed'


def test_a_file_ref_is_refused_without_a_handler(tmp_path):
    secret = tmp_path / 'secret.json'
    secret.write_text(json.dumps({'a': 'TOP-SECRET-VALUE'}))
    schema = {'$ref': secret.as_uri() + '#/a'}

    with pytest.raises(fastjsonschema.JsonSchemaDefinitionException):
        fastjsonschema.compile(schema)


def test_a_remote_ref_is_refused_without_a_handler():
    schema = {'$ref': 'https://schemas.example.com/foo.json'}

    with pytest.raises(fastjsonschema.JsonSchemaDefinitionException):
        fastjsonschema.compile(schema)


def test_a_handler_still_resolves_a_file_ref(tmp_path):
    target = tmp_path / 'target.json'
    target.write_text(json.dumps({'type': 'string'}))
    uri = target.as_uri()

    def read(uri):
        # url2pathname turns the file URI back into a path on every platform:
        # on Windows the URI path is /C:/..., which open() rejects as it stands.
        with open(url2pathname(urlparse(uri).path)) as fh:
            return json.load(fh)

    validate = fastjsonschema.compile({'$ref': uri}, handlers={'file': read})
    validate('hello')
    with pytest.raises(fastjsonschema.JsonSchemaException):
        validate(1)


@pytest.mark.parametrize(
    'version',
    ['http://json-schema.org/draft-06/schema#', 'http://json-schema.org/draft-07/schema#'],
)
def test_urn_ref_with_nested_pointer(version):
    schema = {
        '$schema': version,
        'allOf': [{'$ref': URN}],
        'definitions': {
            'foo': {
                '$id': URN,
                'definitions': {'bar': {'type': 'string'}},
                'allOf': [{'$ref': '#/definitions/bar'}],
            }
        },
    }
    validate = fastjsonschema.compile(schema)
    assert validate('bar') == 'bar'
    with pytest.raises(fastjsonschema.JsonSchemaValueException):
        validate(12)


def test_urn_ref_with_nested_pointer_draft4():
    schema = {
        '$schema': 'http://json-schema.org/draft-04/schema#',
        'properties': {'foo': {'$ref': URN}},
        'definitions': {
            'foo': {
                'id': URN,
                'definitions': {'bar': {'type': 'string'}},
                'properties': {'bar': {'$ref': '#/definitions/bar'}},
            }
        },
    }
    validate = fastjsonschema.compile(schema)
    assert validate({'foo': {'bar': 'bar'}}) == {'foo': {'bar': 'bar'}}
    with pytest.raises(fastjsonschema.JsonSchemaValueException):
        validate({'foo': {'bar': 12}})
