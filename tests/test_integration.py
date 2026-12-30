import pytest

from fastjsonschema import JsonSchemaValueException, RefResolver, compile


definition = {
    'type': 'array',
    'items': [
        {
            'type': 'number',
            'maximum': 10,
            'exclusiveMaximum': True,
        },
        {
            'type': 'string',
            'enum': ['hello', 'world'],
        },
        {
            'type': 'array',
            'minItems': 1,
            'maxItems': 3,
            'items': [
                {'type': 'number'},
                {'type': 'string'},
                {'type': 'boolean'},
            ],
        },
        {
            'type': 'object',
            'required': ['a', 'b'],
            'minProperties': 3,
            'properties': {
                'a': {'type': ['null', 'string']},
                'b': {'type': ['null', 'string']},
                'c': {'type': ['null', 'string'], 'default': 'abc'}
            },
            'additionalProperties': {'type': 'string'},
        },
        {'not': {'type': ['null']}},
        {'oneOf': [
            {'type': 'number', 'multipleOf': 3},
            {'type': 'number', 'multipleOf': 5},
        ]},
    ],
}
@pytest.mark.parametrize('value, expected', [
    (
        [9, 'hello', [1, 'a', True], {'a': 'a', 'b': 'b', 'd': 'd'}, 42, 3],
        [9, 'hello', [1, 'a', True], {'a': 'a', 'b': 'b', 'c': 'abc', 'd': 'd'}, 42, 3],
    ),
    (
        [9, 'world', [1], {'a': 'a', 'b': 'b', 'd': 'd'}, 42, 3],
        [9, 'world', [1], {'a': 'a', 'b': 'b', 'c': 'abc', 'd': 'd'}, 42, 3],
    ),
    (
        (9, 'world', (1,), {'a': 'a', 'b': 'b', 'd': 'd'}, 42, 3),
        (9, 'world', (1,), {'a': 'a', 'b': 'b', 'c': 'abc', 'd': 'd'}, 42, 3),
    ),
    (
        [9, 'world', [1], {'a': 'a', 'b': 'b', 'c': 'xy'}, 42, 3],
        [9, 'world', [1], {'a': 'a', 'b': 'b', 'c': 'xy'}, 42, 3],
    ),
    (
        [9, 'world', [1], {'a': 'a', 'b': 'b', 'c': 'xy'}, 'str', 5],
        [9, 'world', [1], {'a': 'a', 'b': 'b', 'c': 'xy'}, 'str', 5],
    ),
    (
        [9, 'world', [1], {'a': 'a', 'b': 'b', 'c': 'xy'}, 'str', 5, 'any'],
        [9, 'world', [1], {'a': 'a', 'b': 'b', 'c': 'xy'}, 'str', 5, 'any'],
    ),
    (
        [10, 'world', [1], {'a': 'a', 'b': 'b', 'c': 'xy'}, 'str', 5],
        JsonSchemaValueException('data[0] must be smaller than 10', value=10, name='data[0]', definition=definition['items'][0], rule='maximum'),
    ),
    (
        [9, 'xxx', [1], {'a': 'a', 'b': 'b', 'c': 'xy'}, 'str', 5],
        JsonSchemaValueException('data[1] must be one of [\'hello\', \'world\']', value='xxx', name='data[1]', definition=definition['items'][1], rule='enum'),
    ),
    (
        [9, 'hello', [], {'a': 'a', 'b': 'b', 'c': 'xy'}, 'str', 5],
        JsonSchemaValueException('data[2] must contain at least 1 items', value=[], name='data[2]', definition=definition['items'][2], rule='minItems'),
    ),
    (
        [9, 'hello', [1, 2, 3], {'a': 'a', 'b': 'b', 'c': 'xy'}, 'str', 5],
        JsonSchemaValueException('data[2][1] must be string', value=2, name='data[2][1]', definition={'type': 'string'}, rule='type'),
    ),
    (
        [9, 'hello', [1], {'q': 'q', 'x': 'x', 'y': 'y'}, 'str', 5],
        JsonSchemaValueException('data[3] must contain [\'a\', \'b\'] properties', value={'q': 'q', 'x': 'x', 'y': 'y'}, name='data[3]', definition=definition['items'][3], rule='required'),
    ),
    (
        [9, 'hello', [1], {'a': 'a', 'x': 'x', 'y': 'y'}, 'str', 5],
        JsonSchemaValueException('data[3] must contain [\'b\'] properties', value={'a': 'a', 'x': 'x', 'y': 'y'}, name='data[3]', definition=definition['items'][3], rule='required'),
    ),
    (
        [9, 'hello', [1], {}, 'str', 5],
        JsonSchemaValueException('data[3] must contain at least 3 properties', value={}, name='data[3]', definition=definition['items'][3], rule='minProperties'),
    ),
    (
        [9, 'hello', [1], {'a': 'a', 'b': 'b', 'x': 'x'}, None, 5],
        JsonSchemaValueException('data[4] must NOT match a disallowed definition', value=None, name='data[4]', definition=definition['items'][4], rule='not'),
    ),
    (
        [9, 'hello', [1], {'a': 'a', 'b': 'b', 'x': 'x'}, 42, 15],
        JsonSchemaValueException('data[5] must be valid exactly by one definition (2 matches found)', value=15, name='data[5]', definition=definition['items'][5], rule='oneOf'),
    ),
])
def test_integration(asserter, value, expected):
    asserter(definition, value, expected)


def test_any_of_with_patterns(asserter):
    asserter({
        'type': 'object',
        'properties': {
            'hash': {
                'anyOf': [
                    {
                        'type': 'string',
                        'pattern': '^AAA'
                    },
                    {
                        'type': 'string',
                        'pattern': '^BBB'
                    }
                ]
            }
        }
    }, {
        'hash': 'AAAXXX',
    }, {
        'hash': 'AAAXXX',
    })


def test_swap_handlers():
    # Make sure that by swapping resolvers, the schemas do not get cached
    repo1 = {
        "sch://schema": {"type": "array"}
    }
    validator1 = compile({"$ref": "sch://schema"}, handlers={"sch": repo1.__getitem__})
    assert validator1([1, 2, 3]) is not None

    repo2 = {
        "sch://schema": {"type": "string"}
    }
    validator2 = compile({"$ref": "sch://schema"}, handlers={"sch": repo2.__getitem__})
    assert validator2("hello world") is not None


def test_default_store_is_not_shared_between_resolvers():
    # A resolver built without an explicit store must not see what another one walked,
    # or a $ref resolves to a schema of an unrelated document instead of being fetched.
    first = RefResolver.from_schema({'$id': 'sch://registry', 'type': 'array'})
    assert 'sch://registry' in first.store

    fetched = []

    def handler(uri):
        fetched.append(uri)
        return {'type': 'string'}

    second = RefResolver.from_schema({'$ref': 'sch://registry'}, handlers={'sch': handler})
    assert second.store is not first.store
    assert 'sch://registry' not in second.store

    with second.resolving('sch://registry') as schema:
        assert schema == {'type': 'string'}
    assert fetched == ['sch://registry']


def test_relative_ref_in_remote_schema_is_resolved_once():
    repo = {
        'schemas/main.json': {
            'definitions': {
                'object': {
                    'type': 'object',
                    'properties': {'value': {'$ref': 'main.json#/definitions/string'}},
                },
                'string': {'type': 'string'},
            },
        },
    }

    validator = compile(
        {'$ref': 'schemas/main.json#/definitions/object'},
        handlers={'': repo.__getitem__},
    )

    assert validator({'value': 'ok'}) == {'value': 'ok'}



def test_ref_inside_const_is_data():
    schema = {
        '$id': 'http://example.com/root.json',
        'properties': {
            'a': {
                '$id': 'sub/schema.json',
                'definitions': {'string': {'type': 'string'}},
                'const': {'$ref': '#/definitions/string'},
            },
        },
    }

    validator = compile(schema)

    value = {'a': {'$ref': '#/definitions/string'}}
    assert validator(value) == value


def test_id_inside_unknown_keyword_is_not_an_identifier():
    schema = {
        '$id': 'http://example.com/user.json',
        'definitions': {
            'role': {'$id': 'http://example.com/role.json', 'enum': ['viewer', 'editor']},
        },
        'x-ui': {
            'sample': {'$id': 'http://example.com/role.json', 'type': 'string'},
        },
        'type': 'object',
        'properties': {'role': {'$ref': 'http://example.com/role.json'}},
    }

    validator = compile(schema)

    assert validator({'role': 'viewer'}) == {'role': 'viewer'}
    with pytest.raises(JsonSchemaValueException) as exc:
        validator({'role': 'admin'})
    assert exc.value.rule == 'enum'


def test_ref_inside_unknown_keyword_is_data():
    schema = {
        'type': 'object',
        'x-example': {'$ref': '#/definitions/missing'},
    }

    validator = compile(schema)

    assert validator({}) == {}


@pytest.mark.parametrize('first, second', [
    ('Foo', 'foo'),
    ('a-b', 'a_b'),
])
def test_refs_differing_only_in_case_or_punctuation(first, second):
    schema = {
        'definitions': {
            first: {'type': 'string'},
            second: {'type': 'integer'},
        },
        'properties': {
            'a': {'$ref': '#/definitions/' + first},
            'b': {'$ref': '#/definitions/' + second},
        },
    }

    validator = compile(schema)

    assert validator({'a': 'ok', 'b': 1}) == {'a': 'ok', 'b': 1}
    with pytest.raises(JsonSchemaValueException) as exc:
        validator({'b': 'not a number'})
    assert exc.value.message == 'data.b must be integer'
    with pytest.raises(JsonSchemaValueException) as exc:
        validator({'a': 1})
    assert exc.value.message == 'data.a must be string'


def test_remote_refs_differing_only_in_case():
    repo = {
        'http://example.com/A.json': {'type': 'string'},
        'http://example.com/a.json': {'type': 'integer'},
    }

    validator = compile(
        {
            'properties': {
                'a': {'$ref': 'http://example.com/A.json'},
                'b': {'$ref': 'http://example.com/a.json'},
            },
        },
        handlers={'http': repo.__getitem__},
    )

    assert validator({'a': 'ok', 'b': 1}) == {'a': 'ok', 'b': 1}
    with pytest.raises(JsonSchemaValueException) as exc:
        validator({'b': 'not a number'})
    assert exc.value.message == 'data.b must be integer'
