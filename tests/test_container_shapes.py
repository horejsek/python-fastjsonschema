from decimal import Decimal

import pytest

from fastjsonschema import JsonSchemaValueException, compile


@pytest.mark.parametrize('value', [{1: 2}, {True: 2}, {None: 2}, {(1, 2): 2}])
def test_pattern_properties_non_string_key(value):
    # A non-string key cannot match a pattern; it must be left for
    # additionalProperties instead of crashing in re.search().
    validator = compile({'patternProperties': {'^x': {'type': 'number'}}})
    assert validator(value) == value


def test_pattern_properties_non_string_key_additional_properties():
    validator = compile({
        'patternProperties': {'^x': {'type': 'number'}},
        'additionalProperties': False,
    })
    with pytest.raises(JsonSchemaValueException):
        validator({1: 2})
    assert validator({'x1': 2}) == {'x1': 2}


def test_unique_items_set_items():
    validator = compile({'uniqueItems': True})
    assert validator([{1, 2}, {3}]) == [{1, 2}, {3}]
    with pytest.raises(JsonSchemaValueException):
        validator([{1, 2}, {2, 1}])


def test_unique_items_bool_and_int_dict_keys_are_distinct():
    validator = compile({'uniqueItems': True})
    value = [{1: 'a'}, {True: 'a'}]
    assert validator(value) == value
    with pytest.raises(JsonSchemaValueException):
        validator([{1: 'a'}, {1: 'a'}])


@pytest.mark.parametrize('value', [float('nan'), float('inf'), float('-inf'),
                                   Decimal('NaN'), Decimal('Infinity')])
def test_multiple_of_non_finite(value):
    validator = compile({'multipleOf': 2})
    with pytest.raises(JsonSchemaValueException):
        validator(value)
    assert validator(4) == 4
