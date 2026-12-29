from decimal import Decimal
import json
from types import MappingProxyType

import pytest

from fastjsonschema import JsonSchemaDefinitionException, JsonSchemaValueException, JsonSchemaValuesException, compile, compile_to_code


exc = JsonSchemaValueException('data must be array', value='{data}', name='data', definition='{definition}', rule='type')
@pytest.mark.parametrize('value, expected', [
    (0, exc),
    (None, exc),
    (True, exc),
    (False, exc),
    ('abc', exc),
    ([], []),
    ([1, 'a', True], [1, 'a', True]),
    ({}, exc),
])
def test_array(asserter, value, expected):
    asserter({'type': 'array'}, value, expected)


exc = JsonSchemaValueException('data must contain less than or equal to 1 items', value='{data}', name='data', definition='{definition}', rule='maxItems')
@pytest.mark.parametrize('value, expected', [
    ([], []),
    ([1], [1]),
    ([1, 1], exc),
    ([1, 2, 3], exc),
])
def test_max_items(asserter, value, expected):
    asserter({
        'type': 'array',
        'maxItems': 1,
    }, value, expected)


exc = JsonSchemaValueException('data must contain at least 2 items', value='{data}', name='data', definition='{definition}', rule='minItems')
@pytest.mark.parametrize('value, expected', [
    ([], exc),
    ([1], exc),
    ([1, 1], [1, 1]),
    ([1, 2, 3], [1, 2, 3]),
])
def test_min_items(asserter, value, expected):
    asserter({
        'type': 'array',
        'minItems': 2,
    }, value, expected)


@pytest.mark.parametrize('value, expected', [
    ([], []),
    ([1], [1]),
    ([1, 1], JsonSchemaValueException('data must contain unique items', value='{data}', name='data', definition='{definition}', rule='uniqueItems')),
    ([1, 2, 3], [1, 2, 3]),
    ([True, False], [True, False]),
    ([True, True], JsonSchemaValueException('data must contain unique items', value='{data}', name='data', definition='{definition}', rule='uniqueItems')),
    (['abc', 'bce', 'hhh'], ['abc', 'bce', 'hhh']),
    (['abc', 'abc'], JsonSchemaValueException('data must contain unique items', value='{data}', name='data', definition='{definition}', rule='uniqueItems')),
    ([{'a': 'a'}, {'b': 'b'}], [{'a': 'a'}, {'b': 'b'}]),
    ([{'a': 'a'}, {'a': 'a'}], JsonSchemaValueException('data must contain unique items', value='{data}', name='data', definition='{definition}', rule='uniqueItems')),
    ([{'a': 'a', 'b': 'b'}, {'b': 'b', 'c': 'c'}], [{'a': 'a', 'b': 'b'}, {'b': 'b', 'c': 'c'}]),
    ([{'a': 'a', 'b': 'b'}, {'b': 'b', 'a': 'a'}], JsonSchemaValueException('data must contain unique items', value='{data}', name='data', definition='{definition}', rule='uniqueItems')),
    ([1, '1'], [1, '1']),
    ([{'a': 'b'}, "{'a': 'b'}"], [{'a': 'b'}, "{'a': 'b'}"]),
    ([[1, 2], [2, 1]], [[1, 2], [2, 1]]),
    ([[1, 2], [1, 2]], JsonSchemaValueException('data must contain unique items', value='{data}', name='data', definition='{definition}', rule='uniqueItems')),
    ([{'a': {'b': {'c': [1, 2]}}}, {'a': {'b': {'c': [1, 2]}}}], JsonSchemaValueException('data must contain unique items', value='{data}', name='data', definition='{definition}', rule='uniqueItems')),
    ([{'a': {'b': {'c': [2, 1]}}}, {'a': {'b': {'c': [1, 2]}}}], [{'a': {'b': {'c': [2, 1]}}}, {'a': {'b': {'c': [1, 2]}}}]),
    ([({'a': 1},), ({'a': 1},)], JsonSchemaValueException('data must contain unique items', value='{data}', name='data', definition='{definition}', rule='uniqueItems')),
    ([([1],), ([1],)], JsonSchemaValueException('data must contain unique items', value='{data}', name='data', definition='{definition}', rule='uniqueItems')),
    ([({'a': 1},), ({'b': 2},)], [({'a': 1},), ({'b': 2},)]),
    ([([1],), ([2],)], [([1],), ([2],)]),
])
def test_unique_items(asserter, value, expected):
    asserter({
        'type': 'array',
        'uniqueItems': True,
    }, value, expected)


@pytest.mark.parametrize('draft', ['04', '06', '07'])
@pytest.mark.parametrize('value', [
    [True, 'True'],
    [False, 'False'],
    [[True], ['True']],
    [[False], ['False']],
    [{'a': True}, {'a': 'True'}],
    [{'a': False}, {'a': 'False'}],
    [True, 1],
    [False, 0],
])
def test_unique_items_distinguishes_booleans(asserter, draft, value):
    asserter({
        '$schema': 'http://json-schema.org/draft-{}/schema'.format(draft),
        'type': 'array',
        'uniqueItems': True,
    }, value, value)


def test_not_unique_items(asserter):
    value = [{'id': 1}, {'id': 1}]
    asserter({
        'type': 'array',
        'uniqueItems': False,
    }, value, value)


def test_min_and_unique_items(asserter):
    value = None
    asserter({
        'type': ['array', 'null'],
        'minItems': 1,
        'uniqueItems': True,
    }, value, value)


@pytest.mark.parametrize('value, expected', [
    ([{}, []], [{}, []]),
    ([[], ()], JsonSchemaValueException('data must contain unique items', value='{data}', name='data', definition='{definition}', rule='uniqueItems')),
    ([[[], []], [[[]]]], [[[], []], [[[]]]]),
    ([{'a': 1}, [['a', 1]]], [{'a': 1}, [['a', 1]]]),
    ([{'a': True}, {'a': 1}], [{'a': True}, {'a': 1}]),
    ([{'a': False}, {'a': 0}], [{'a': False}, {'a': 0}]),
    ([1, Decimal('1.0')], JsonSchemaValueException('data must contain unique items', value='{data}', name='data', definition='{definition}', rule='uniqueItems')),
    ([True, Decimal('1.0')], [True, Decimal('1.0')]),
    ([{1: 'a', 'b': 2}, {'b': 2, 1: 'a'}], JsonSchemaValueException('data must contain unique items', value='{data}', name='data', definition='{definition}', rule='uniqueItems')),
    ([{(1, 2): 'x'}, {(1, 2): 'x'}], JsonSchemaValueException('data must contain unique items', value='{data}', name='data', definition='{definition}', rule='uniqueItems')),
    ([MappingProxyType({'a': 1, 'b': 2}), {'b': 2, 'a': 1}], JsonSchemaValueException('data must contain unique items', value='{data}', name='data', definition='{definition}', rule='uniqueItems')),
    ([True, [True]], [True, [True]]),
])
def test_unique_items_edge_cases(asserter, value, expected):
    asserter({
        'type': 'array',
        'uniqueItems': True,
    }, value, expected)


@pytest.mark.parametrize('depth, from_json', [
    (600, True),
    (2000, False),
])
def test_unique_items_deeply_nested(depth, from_json):
    validator = compile({'type': 'array', 'uniqueItems': True})

    if from_json:
        list_a = json.loads('[' * depth + '1' + ']' * depth)
        list_b = json.loads('[' * depth + '1' + ']' * depth)
        list_c = json.loads('[' * depth + '2' + ']' * depth)
        dict_a = json.loads('{"a":' * depth + '1' + '}' * depth)
        dict_b = json.loads('{"a":' * depth + '1' + '}' * depth)
        dict_c = json.loads('{"a":' * depth + '2' + '}' * depth)
    else:
        list_a, list_b, list_c = 1, 1, 2
        dict_a, dict_b, dict_c = 1, 1, 2
        for _ in range(depth):
            list_a = [list_a]
            list_b = [list_b]
            list_c = [list_c]
            dict_a = {'a': dict_a}
            dict_b = {'a': dict_b}
            dict_c = {'a': dict_c}

    assert validator([list_a, list_c]) == [list_a, list_c]
    with pytest.raises(JsonSchemaValueException) as exc:
        validator([list_a, list_b])
    assert exc.value.rule == 'uniqueItems'

    assert validator([dict_a, dict_c]) == [dict_a, dict_c]
    with pytest.raises(JsonSchemaValueException) as exc:
        validator([dict_a, dict_b])
    assert exc.value.rule == 'uniqueItems'


def test_unique_items_helper_emitted_once_and_fast_fail_false():
    schema = {
        'type': 'object',
        'properties': {
            'a': {'type': 'array', 'uniqueItems': True},
            'b': {'$ref': '#/$defs/uniq'},
        },
        '$defs': {
            'uniq': {'type': 'array', 'uniqueItems': True},
        },
    }
    code = compile_to_code(schema)
    assert code.count('def _is_unique(') == 1

    validator = compile(schema, fast_fail=False)
    with pytest.raises(JsonSchemaValuesException) as exc:
        validator({'a': [1, 1], 'b': [2, 2]})
    assert [err.rule for err in exc.value.errors] == ['uniqueItems', 'uniqueItems']


@pytest.mark.parametrize('value, expected', [
    ([], []),
    ([1], [1]),
    ([1, 'a'], JsonSchemaValueException('data[1] must be number', value='a', name='data[1]', definition={'type': 'number'}, rule='type')),
])
def test_items_all_same(asserter, value, expected):
    asserter({
        'type': 'array',
        'items': {'type': 'number'},
    }, value, expected)


@pytest.mark.parametrize('value, expected', [
    ([], []),
    ([1], [1]),
    ([1, 'a'], [1, 'a']),
    ([1, 2], JsonSchemaValueException('data[1] must be string', value=2, name='data[1]', definition={'type': 'string'}, rule='type')),
    ([1, 'a', 2], [1, 'a', 2]),
    ([1, 'a', 'b'], [1, 'a', 'b']),
])
def test_different_items(asserter, value, expected):
    asserter({
        'type': 'array',
        'items': [
            {'type': 'number'},
            {'type': 'string'},
        ],
    }, value, expected)


@pytest.mark.parametrize('value, expected', [
    ([], []),
    ([1], [1]),
    ([1, 'a'], [1, 'a']),
    ([1, 2], JsonSchemaValueException('data[1] must be string', value=2, name='data[1]', definition={'type': 'string'}, rule='type')),
    ([1, 'a', 2], JsonSchemaValueException('data[2] must be string', value=2, name='data[2]', definition={'type': 'string'}, rule='type')),
    ([1, 'a', 'b'], [1, 'a', 'b']),
])
def test_different_items_with_additional_items(asserter, value, expected):
    asserter({
        'type': 'array',
        'items': [
            {'type': 'number'},
            {'type': 'string'},
        ],
        'additionalItems': {'type': 'string'},
    }, value, expected)


@pytest.mark.parametrize('value, expected', [
    ([], []),
    ([1], [1]),
    ([1, 'a'], [1, 'a']),
    ([1, 2], JsonSchemaValueException('data[1] must be string', value=2, name='data[1]', definition={'type': 'string'}, rule='type')),
    ([1, 'a', 2], JsonSchemaValueException('data must contain only specified items', value='{data}', name='data', definition='{definition}', rule='items')),
    ([1, 'a', 'b'], JsonSchemaValueException('data must contain only specified items', value='{data}', name='data', definition='{definition}', rule='items')),
])
def test_different_items_without_additional_items(asserter, value, expected):
    asserter({
        'type': 'array',
        'items': [
            {'type': 'number'},
            {'type': 'string'},
        ],
        'additionalItems': False,
    }, value, expected)


@pytest.mark.parametrize('schema_version', [
    'http://json-schema.org/draft-04/schema',
    'http://json-schema.org/draft-06/schema',
    'http://json-schema.org/draft-07/schema',
])
@pytest.mark.parametrize('value, expected', [
    ([], []),
    ([1], [1]),
    ([1, 'a'], [1, 'a']),
    (['a'], JsonSchemaValueException('data[0] must be number', value='a', name='data[0]', definition={'type': 'number'}, rule='type')),
])
def test_different_items_with_additional_items_true(asserter, schema_version, value, expected):
    asserter({
        '$schema': schema_version,
        'type': 'array',
        'items': [
            {'type': 'number'},
        ],
        'additionalItems': True,
    }, value, expected)


@pytest.mark.parametrize('value, expected', [
    ((), ()),
    (('a',), ('a',)),
    (('a', 'b'), ('a', 'b')),
    (('a', 'b', 3), JsonSchemaValueException('data[2] must be string', value=3, name='data[2]',
                                        definition={'type': 'string'}, rule='type')),
])
def test_tuples_as_arrays(asserter, value, expected):
    asserter({
        '$schema': 'http://json-schema.org/draft-06/schema',
        'type': 'array',
        'items':
            {'type': 'string'},

    }, value, expected)


@pytest.mark.parametrize('value, expected', [
    ({'a': [], 'b': ()}, {'a': [], 'b': ()}),
    ({'a': (1, 2), 'b': (3, 4)}, {'a': (1, 2), 'b': (3, 4)}),
])
def test_mixed_arrays(asserter, value, expected):
    asserter({
        'type': 'object',
        'properties': {
            'a': {'type': 'array'},
            'b': {'type': 'array'},
        },
    }, value, expected)


def test_issue_114(asserter):
    """Prevent the faulty scheme to generate an empty for-loop."""
    schema = {
        "type": "object",
        "properties": {
            "a": {
                "type": "array",
                "items": {
                    "b": {
                        "type": "string"
                    }
                }
            }
        }
    }
    value = {"a": []}
    expected = value
    asserter(schema, value, expected)


def test_items_subschema_without_validation_code(asserter):
    asserter({'items': {'not': False}}, [1, 2], [1, 2])


def test_additional_items_subschema_without_validation_code(asserter):
    asserter({
        'items': [{'type': 'string'}],
        'additionalItems': {'format': 'unknown-format'},
    }, ['a', 1], ['a', 1])


def test_min_items_with_min_length(asserter):
    # regression test for issue #157: minLength defines data_len inside an
    # `isinstance(data, str)` block, so minItems must not reuse it in its own
    # block, where it is not bound.
    asserter({'minItems': 1, 'minLength': 1}, ['str'], ['str'])


def test_max_items_with_max_length(asserter):
    asserter({'maxItems': 2, 'maxLength': 2}, ['a'], ['a'])


DRAFT2019 = 'https://json-schema.org/draft/2019-09/schema'
exc_min = JsonSchemaValueException('data must contain at least 2 items valid against contains definition', value='{data}', name='data', definition='{definition}', rule='minContains')
exc_max = JsonSchemaValueException('data must contain at most 3 items valid against contains definition', value='{data}', name='data', definition='{definition}', rule='maxContains')
@pytest.mark.parametrize('value, expected', [
    ([], exc_min),
    (['a', 1], exc_min),
    ([1, 2], [1, 2]),
    (['a', 1, 2, 3], ['a', 1, 2, 3]),
    ([1, 2, 3, 4], exc_max),
    ('not an array', 'not an array'),
])
def test_min_max_contains(asserter, value, expected):
    asserter({
        '$schema': DRAFT2019,
        'contains': {'type': 'number'},
        'minContains': 2,
        'maxContains': 3,
    }, value, expected)


@pytest.mark.parametrize('definition, value, expected', [
    ({'contains': True, 'maxContains': 1}, [1], [1]),
    ({'contains': True, 'maxContains': 1}, [1, 2], JsonSchemaValueException('data must contain at most 1 items valid against contains definition', value='{data}', name='data', definition='{definition}', rule='maxContains')),
    ({'contains': False, 'minContains': 0}, [1], [1]),
    ({'contains': {'type': 'string'}, 'minContains': 0}, [], []),
    ({'contains': {'type': 'string'}, 'minContains': 0, 'maxContains': 0}, ['a'], JsonSchemaValueException('data must contain at most 0 items valid against contains definition', value='{data}', name='data', definition='{definition}', rule='maxContains')),
])
def test_min_max_contains_with_boolean_and_zero(asserter, definition, value, expected):
    asserter(dict(definition, **{'$schema': DRAFT2019}), value, expected)


@pytest.mark.parametrize('keyword, value', [
    ('minContains', -1),
    ('minContains', 1.5),
    ('minContains', True),
    ('maxContains', 'two'),
])
def test_min_max_contains_invalid_definition(keyword, value):
    with pytest.raises(JsonSchemaDefinitionException, match=keyword + ' must be a non-negative integer'):
        compile({'$schema': DRAFT2019, 'contains': {'type': 'number'}, keyword: value})
