import pytest

from fastjsonschema import JsonSchemaValueException, JsonSchemaValuesException, compile


DRAFT07 = 'http://json-schema.org/draft-07/schema#'
DRAFT2019 = 'https://json-schema.org/draft/2019-09/schema'


def _schema(schema_version):
    definition = {
        '$defs': {'str': {'type': 'string'}},
        'definitions': {'str': {'type': 'string'}},
        '$ref': '#/definitions/str',
        'maxLength': 2,
    }
    if schema_version:
        definition['$schema'] = schema_version
    return definition


@pytest.mark.parametrize('schema_version', [DRAFT2019, None])
@pytest.mark.parametrize('fast_fail', [True, False])
def test_keywords_next_to_ref_apply_since_draft_2019(schema_version, fast_fail):
    validator = compile(_schema(schema_version), fast_fail=fast_fail)
    assert validator('ab') == 'ab'
    with pytest.raises((JsonSchemaValueException, JsonSchemaValuesException)):
        validator(42)
    with pytest.raises((JsonSchemaValueException, JsonSchemaValuesException)):
        validator('abc')


def test_keywords_next_to_ref_are_ignored_before_draft_2019():
    validator = compile(_schema(DRAFT07))
    assert validator('abc') == 'abc'


def test_keywords_next_to_ref_in_nested_schema():
    validator = compile({
        '$schema': DRAFT2019,
        '$defs': {'item': {'type': 'object', 'required': ['id']}},
        'type': 'array',
        'items': {'$ref': '#/$defs/item', 'properties': {'id': {'type': 'integer'}}},
    })
    assert validator([{'id': 1}]) == [{'id': 1}]
    with pytest.raises(JsonSchemaValueException) as exc:
        validator([{'id': 'one'}])
    assert exc.value.name == 'data[0].id'


def test_exception_definition_keeps_keywords_next_to_ref():
    validator = compile({
        '$schema': DRAFT2019,
        '$defs': {'str': {'type': 'string'}},
        'properties': {'a': {'$ref': '#/$defs/str', 'maxLength': 2}},
    })
    with pytest.raises(JsonSchemaValueException) as exc:
        validator({'a': 'abc'})
    assert exc.value.name == 'data.a'
    assert exc.value.rule == 'maxLength'
    assert exc.value.rule_definition == 2
    assert exc.value.definition == {'type': 'string', 'maxLength': 2}


def test_id_next_to_ref_is_resolved_locally():
    # $defs next to $ref are walked, so their $id does not need a remote fetch.
    validator = compile({
        '$schema': DRAFT2019,
        '$id': 'http://example.com/root.json',
        '$ref': '#/$defs/obj',
        'properties': {'b': {'$ref': 'item.json'}},
        '$defs': {
            'obj': {'type': 'object'},
            'item': {'$id': 'item.json', 'type': 'string'},
        },
    }, handlers={'http': lambda uri: pytest.fail('unexpected fetch of ' + uri)})
    assert validator({'b': 'x'}) == {'b': 'x'}
    with pytest.raises(JsonSchemaValueException):
        validator({'b': 1})


@pytest.mark.parametrize('definition, value, expected', [
    # Before, $ref replaced maxLength here, so these rejected valid data.
    ({'not': {'$ref': '#/$defs/str', 'maxLength': 2}}, 'abc', True),
    ({'oneOf': [{'$ref': '#/$defs/str', 'maxLength': 2}, {'minLength': 3}]}, 'abc', True),
    ({'oneOf': [{'$ref': '#/$defs/str', 'maxLength': 2}, {'minLength': 3}]}, 'ab', True),
    ({'not': {'$ref': '#/$defs/str', 'maxLength': 2}}, 'ab', False),
    ({'$ref': '#/$defs/any', 'maximum': 5}, 4, True),
    ({'$ref': '#/$defs/any', 'maximum': 5}, 6, False),
    ({'$ref': '#/$defs/none', 'maximum': 5}, 4, False),
])
def test_keywords_next_to_ref_in_applicators(definition, value, expected):
    definition = dict(definition, **{
        '$schema': DRAFT2019,
        '$defs': {'str': {'type': 'string'}, 'any': True, 'none': False},
    })
    validator = compile(definition)
    if expected:
        assert validator(value) == value
    else:
        with pytest.raises(JsonSchemaValueException):
            validator(value)


def test_keywords_next_to_ref_use_id_of_same_node():
    validator = compile({
        '$schema': DRAFT2019,
        '$id': 'https://example.com/root.json',
        '$defs': {'any': True},
        'properties': {'a': {
            '$id': 'child.json',
            '$ref': 'https://example.com/root.json#/$defs/any',
            '$defs': {'s': {'type': 'integer'}},
            'properties': {'b': {'$ref': '#/$defs/s'}},
        }},
    }, handlers={'https': lambda uri: pytest.fail('unexpected fetch of ' + uri)})
    assert validator({'a': {'b': 1}}) == {'a': {'b': 1}}
    with pytest.raises(JsonSchemaValueException):
        validator({'a': {'b': 'x'}})


DRAFT04 = 'http://json-schema.org/draft-04/schema#'


@pytest.mark.parametrize('schema_version, id_key', [(DRAFT04, 'id'), (DRAFT07, '$id')])
def test_id_next_to_ref_is_ignored_before_draft_2019(schema_version, id_key):
    validator = compile({
        '$schema': schema_version,
        id_key: 'http://x.test/root.json',
        'definitions': {
            'int': {'type': 'integer'},
            'item': {id_key: 'item.json', 'type': 'string'},
            'n': {
                id_key: 'child.json',
                '$ref': '#/definitions/int',
                'definitions': {'inner': {'$ref': '#/definitions/int'}},
            },
        },
        'properties': {
            'p': {'$ref': '#/definitions/n/definitions/inner'},
            'q': {'$ref': 'item.json'},
            'r': {id_key: 'item.json', '$ref': '#/definitions/int'},
            's': {id_key: 'http://x.test/root.json', '$ref': '#/definitions/int'},
        },
    }, handlers={'http': lambda uri: pytest.fail('unexpected fetch of ' + uri)})
    assert validator({'p': 1, 'q': 'x'}) == {'p': 1, 'q': 'x'}
    with pytest.raises(JsonSchemaValueException):
        validator({'p': 'x'})
    with pytest.raises(JsonSchemaValueException):
        validator({'q': 1})


def test_ids_inside_keywords_next_to_ref_are_ignored_before_draft_2019():
    validator = compile({
        '$schema': DRAFT07,
        '$id': 'http://x.test/root.json',
        'definitions': {
            'item': {'$id': 'item.json', 'type': 'string'},
            'alias': {
                '$ref': '#/definitions/item',
                'definitions': {'x': {'$id': 'item.json', 'type': 'integer'}, 'y': {'$id': '#', 'type': 'null'}},
            },
        },
        'properties': {'p': {'$ref': 'item.json'}},
    }, handlers={'http': lambda uri: pytest.fail('unexpected fetch of ' + uri)})
    assert validator({'p': 'x'}) == {'p': 'x'}
    with pytest.raises(JsonSchemaValueException):
        validator({'p': 1})


def test_fragment_only_id_next_to_ref_does_not_replace_document():
    validator = compile({
        '$schema': DRAFT2019,
        '$id': 'http://x.test/root.json',
        '$defs': {'int': {'type': 'integer'}, 'a': {'$id': '#', '$ref': '#/$defs/int'}},
        'properties': {'p': {'$ref': '#/$defs/int'}},
    })
    assert validator({'p': 1}) == {'p': 1}
    with pytest.raises(JsonSchemaValueException):
        validator({'p': 'x'})
