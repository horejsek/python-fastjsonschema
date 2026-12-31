import copy
import math

import pytest

import fastjsonschema
from fastjsonschema import JsonSchemaValueException, validate


@pytest.mark.parametrize('value, expected', [
    (None, JsonSchemaValueException('data must be object', value='{data}', name='data', definition='{definition}', rule='type')),
    ({}, {'a': '', 'b': 42, 'c': {}, 'd': []}),
    ({'a': 'abc'}, {'a': 'abc', 'b': 42, 'c': {}, 'd': []}),
    ({'b': 123}, {'a': '', 'b': 123, 'c': {}, 'd': []}),
    ({'a': 'abc', 'b': 123}, {'a': 'abc', 'b': 123, 'c': {}, 'd': []}),
])
def test_default_in_object(asserter, value, expected):
    asserter({
        'type': 'object',
        'properties': {
            'a': {'type': 'string', 'default': ''},
            'b': {'type': 'number', 'default': 42},
            'c': {'type': 'object', 'default': {}},
            'd': {'type': 'array', 'default': []},
        },
    }, value, expected)


@pytest.mark.parametrize('value, expected', [
    (None, JsonSchemaValueException('data must be array', value='{data}', name='data', definition='{definition}', rule='type')),
    ([], ['', 42]),
    (['abc'], ['abc', 42]),
    (['abc', 123], ['abc', 123]),
])
def test_default_in_array(asserter, value, expected):
    asserter({
        'type': 'array',
        'items': [
            {'type': 'string', 'default': ''},
            {'type': 'number', 'default': 42},
        ],
    }, value, expected)


@pytest.mark.parametrize('value, expected', [
    ([], []),
    ([1], [1, 'x']),
    ([1, 'a'], [1, 'a']),
    ((), ()),
    ((1,), (1,)),
    ((1, 'a'), (1, 'a')),
])
def test_default_in_array_keeps_position(asserter, value, expected):
    asserter({
        'type': 'array',
        'items': [
            {'type': 'number'},
            {'type': 'string', 'default': 'x'},
        ],
    }, value, expected)


def test_default_turned_off():
    output = validate({
        'type': 'object',
        'properties': {
            'a': {'type': 'string', 'default': ''},
        },
    }, {}, use_default=False)
    assert output == {}


def test_default_non_finite_float():
    """Non-finite float defaults must be generated as valid Python source (#101)."""
    output = validate({
        'type': 'object',
        'properties': {
            'a': {'type': 'number', 'default': float('nan')},
            'b': {'type': 'number', 'default': float('inf')},
            'c': {'type': 'number', 'default': float('-inf')},
        },
    }, {})
    assert math.isnan(output['a'])
    assert output['b'] == float('inf')
    assert output['c'] == float('-inf')


def test_default_non_finite_float_in_array():
    output = validate({
        'type': 'array',
        'items': [{'type': 'number', 'default': float('nan')}],
    }, [])
    assert len(output) == 1 and math.isnan(output[0])


def test_default_nested_non_finite_float():
    output = validate({
        'type': 'object',
        'properties': {
            'a': {'default': {'x': float('inf'), 'y': [1, float('nan')]}},
        },
    }, {})
    assert output['a']['x'] == float('inf')
    assert math.isnan(output['a']['y'][1])


DEFAULT_IN_FAILING_BRANCH = {
    'properties': {
        'size': {'default': 1},
        'kind': {'const': 'a'},
    },
}


@pytest.mark.parametrize('definition, value, expected', [
    # The first branch fails after it filled in `size`, which must not make the second
    # branch fail on additionalProperties.
    ({'oneOf': [
        DEFAULT_IN_FAILING_BRANCH,
        {'properties': {'kind': {'const': 'b'}}, 'additionalProperties': False},
    ]}, {'kind': 'b'}, {'kind': 'b'}),
    ({'oneOf': [
        DEFAULT_IN_FAILING_BRANCH,
        {'properties': {'kind': {'const': 'b'}, 'color': {'default': 'red'}}},
    ]}, {'kind': 'b'}, {'kind': 'b', 'color': 'red'}),
    ({'oneOf': [
        DEFAULT_IN_FAILING_BRANCH,
        {'properties': {'kind': {'const': 'b'}}},
    ]}, {'kind': 'a'}, {'kind': 'a', 'size': 1}),
    ({'anyOf': [
        DEFAULT_IN_FAILING_BRANCH,
        {'properties': {'kind': {'const': 'b'}}},
    ]}, {'kind': 'b'}, {'kind': 'b'}),
    ({'not': DEFAULT_IN_FAILING_BRANCH}, {'kind': 'b'}, {'kind': 'b'}),
    ({'if': DEFAULT_IN_FAILING_BRANCH, 'else': {}}, {'kind': 'b'}, {'kind': 'b'}),
    ({'if': DEFAULT_IN_FAILING_BRANCH, 'then': {}}, {'kind': 'a'}, {'kind': 'a', 'size': 1}),
    ({'contains': DEFAULT_IN_FAILING_BRANCH}, [{'kind': 'b'}, {'kind': 'a'}], [{'kind': 'b'}, {'kind': 'a', 'size': 1}]),
    ({'oneOf': [
        {'items': [{'default': 0}], 'contains': {'const': 'a'}},
        {'maxItems': 0},
    ]}, [], []),
    ({'oneOf': [
        {'properties': {'nested': DEFAULT_IN_FAILING_BRANCH}},
        {'properties': {'nested': {'properties': {'kind': {'const': 'b'}}, 'additionalProperties': False}}},
    ]}, {'nested': {'kind': 'b'}}, {'nested': {'kind': 'b'}}),
    ({'definitions': {'a': DEFAULT_IN_FAILING_BRANCH}, 'oneOf': [
        {'$ref': '#/definitions/a'},
        {'properties': {'kind': {'const': 'b'}}, 'additionalProperties': False},
    ]}, {'kind': 'b'}, {'kind': 'b'}),
])
@pytest.mark.parametrize('fast_fail', [True, False])
def test_default_of_failing_subschema_is_not_used(definition, value, expected, fast_fail):
    definition = dict(definition, **{'$schema': 'http://json-schema.org/draft-07/schema#'})
    assert fastjsonschema.compile(definition, fast_fail=fast_fail)(value) == expected
    code = fastjsonschema.compile_to_code(definition, fast_fail=fast_fail)
    namespace = {}
    exec(code, namespace)  # pylint: disable=exec-used
    assert namespace['validate'](copy.deepcopy(value)) == expected
