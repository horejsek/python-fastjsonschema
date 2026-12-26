import decimal

import pytest

from fastjsonschema import JsonSchemaValueException, JsonSchemaValuesException, compile, compile_to_code


@pytest.fixture(params=['number', 'integer'])
def number_type(request):
    return request.param


exc = JsonSchemaValueException('data must be {number_type}')
@pytest.mark.parametrize('value, expected', [
    (-5, -5),
    (0, 0),
    (5, 5),
    (None, exc),
    (True, exc),
    ('abc', exc),
    ([], exc),
    ({}, exc),
])
def test_number(asserter, number_type, value, expected):
    if isinstance(expected, JsonSchemaValueException):
        expected = JsonSchemaValueException(expected.message.format(number_type=number_type), value='{data}', name='data', definition='{definition}', rule='type')
    asserter({'type': number_type}, value, expected)


exc = JsonSchemaValueException('data must be smaller than or equal to 10', value='{data}', name='data', definition='{definition}', rule='maximum')
@pytest.mark.parametrize('value, expected', [
    (-5, -5),
    (5, 5),
    (9, 9),
    (10, 10),
    (11, exc),
    (20, exc),
])
def test_maximum(asserter, number_type, value, expected):
    asserter({
        'type': number_type,
        'maximum': 10,
    }, value, expected)


exc = JsonSchemaValueException('data must be smaller than 10', value='{data}', name='data', definition='{definition}', rule='maximum')
@pytest.mark.parametrize('value, expected', [
    (-5, -5),
    (5, 5),
    (9, 9),
    (10, exc),
    (11, exc),
    (20, exc),
])
def test_exclusive_maximum(asserter, number_type, value, expected):
    asserter({
        'type': number_type,
        'maximum': 10,
        'exclusiveMaximum': True,
    }, value, expected)


exc = JsonSchemaValueException('data must be bigger than or equal to 10', value='{data}', name='data', definition='{definition}', rule='minimum')
@pytest.mark.parametrize('value, expected', [
    (-5, exc),
    (9, exc),
    (10, 10),
    (11, 11),
    (20, 20),
])
def test_minimum(asserter, number_type, value, expected):
    asserter({
        'type': number_type,
        'minimum': 10,
    }, value, expected)


exc = JsonSchemaValueException('data must be bigger than 10', value='{data}', name='data', definition='{definition}', rule='minimum')
@pytest.mark.parametrize('value, expected', [
    (-5, exc),
    (9, exc),
    (10, exc),
    (11, 11),
    (20, 20),
])
def test_exclusive_minimum(asserter, number_type, value, expected):
    asserter({
        'type': number_type,
        'minimum': 10,
        'exclusiveMinimum': True,
    }, value, expected)


exc = JsonSchemaValueException('data must be multiple of 3', value='{data}', name='data', definition='{definition}', rule='multipleOf')
@pytest.mark.parametrize('value, expected', [
    (-4, exc),
    (-3, -3),
    (-2, exc),
    (-1, exc),
    (0, 0),
    (1, exc),
    (2, exc),
    (3, 3),
    (4, exc),
    (5, exc),
    (6, 6),
    (7, exc),
])
def test_multiple_of(asserter, number_type, value, expected):
    asserter({
        'type': number_type,
        'multipleOf': 3,
    }, value, expected)


@pytest.fixture(params=[compile, compile_to_code], ids=['compiled', 'generated'])
def multiple_of_compiler(request):
    def generate(definition, fast_fail):
        validator = request.param(definition, fast_fail=fast_fail)
        if isinstance(validator, str):
            namespace = {}
            exec(validator, namespace)
            return namespace['validate']
        return validator
    return generate


@pytest.mark.parametrize('schema_version', ['04', '06', '07'])
@pytest.mark.parametrize('fast_fail', [True, False])
@pytest.mark.parametrize('divisor, value, valid', [
    (2, 2 ** 53 + 1, False),
    (2, -(2 ** 53 + 1), False),
    (2, 2 ** 63 - 1, False),
    (2, 2 ** 63 - 2, True),
    (3, 3 * 10 ** 400, True),
    (3, -3 * 10 ** 400, True),
    (3, 3 * 10 ** 400 + 1, False),
    (3, -(3 * 10 ** 400 + 1), False),
    (10 ** 400 + 3, 2 * (10 ** 400 + 3), True),
    (10 ** 400 + 3, 2 * (10 ** 400 + 3) + 1, False),
    (3, 0, True),
    (1, 10 ** 400, True),
], ids=[
    'above-float-precision', 'negative-above-float-precision',
    'signed-64-bit-odd', 'signed-64-bit-even',
    'huge-multiple', 'negative-huge-multiple',
    'huge-nonmultiple', 'negative-huge-nonmultiple',
    'huge-divisor-multiple', 'huge-divisor-nonmultiple', 'zero', 'unit-divisor',
])
def test_multiple_of_large_integers(multiple_of_compiler, schema_version, fast_fail, divisor, value, valid):
    definition = {
        '$schema': 'http://json-schema.org/draft-{}/schema'.format(schema_version),
        'type': 'integer',
        'multipleOf': divisor,
    }
    validator = multiple_of_compiler(definition, fast_fail)
    if valid:
        assert validator(value) == value
    else:
        exception = JsonSchemaValueException if fast_fail else JsonSchemaValuesException
        with pytest.raises(exception) as exc:
            validator(value)
        errors = [exc.value] if fast_fail else exc.value.errors
        assert len(errors) == 1
        assert errors[0].rule == 'multipleOf'
        assert errors[0].value == value
        assert errors[0].name == 'data'
        assert errors[0].definition == definition


@pytest.mark.parametrize('divisor, value, valid', [
    (3, 6.0, True),
    (3, 4.5, False),
    (3, decimal.Decimal('6'), True),
    (3, decimal.Decimal('4.5'), False),
    (0.01, 19.01, True),
    (0.01, 19.001, False),
    (decimal.Decimal('3'), 6, True),
    (decimal.Decimal('3'), 4, False),
])
def test_multiple_of_non_integer_operands(multiple_of_compiler, divisor, value, valid):
    validator = multiple_of_compiler({'multipleOf': divisor}, True)
    if valid:
        assert validator(value) == value
    else:
        with pytest.raises(JsonSchemaValueException):
            validator(value)


exc = JsonSchemaValueException('data must be multiple of 0.0001', value='{data}', name='data', definition='{definition}', rule='multipleOf')
@pytest.mark.parametrize('value, expected', [
    (0.00751, exc),
    (0.0075, 0.0075),
])
def test_multiple_of_float(asserter, value, expected):
    asserter({
        'type': 'number',
        'multipleOf': 0.0001,
    }, value, expected)


exc = JsonSchemaValueException('data must be multiple of 0.01', value='{data}', name='data', definition='{definition}', rule='multipleOf')
@pytest.mark.parametrize('value, expected', [
    (0, 0),
    (0.01, 0.01),
    (0.1, 0.1),
    (19.01, 19.01),
    (0.001, exc),
    (19.001, exc),
])
def test_multiple_of_float_1_5(asserter, value, expected):
    asserter({
        'type': 'number',
        'multipleOf': 0.01,
    }, value, expected)


@pytest.mark.parametrize('schema_version', (
    'http://json-schema.org/draft-04/schema',
    'http://json-schema.org/draft-06/schema',
    'http://json-schema.org/draft-07/schema',
))
@pytest.mark.parametrize('keywords', (
    {'minimum': 5},
    {'maximum': -5},
    {'multipleOf': 3},
))
@pytest.mark.parametrize('value', (True, False))
def test_numeric_keywords_ignore_boolean(asserter, schema_version, keywords, value):
    asserter({
        '$schema': schema_version,
        'type': ['boolean', 'number'],
        **keywords,
    }, value, value)


@pytest.mark.parametrize('schema_version', (
    'http://json-schema.org/draft-06/schema',
    'http://json-schema.org/draft-07/schema',
))
@pytest.mark.parametrize('keywords', (
    {'exclusiveMinimum': 5},
    {'exclusiveMaximum': -5},
))
@pytest.mark.parametrize('value', (True, False))
def test_exclusive_numeric_keywords_ignore_boolean(asserter, schema_version, keywords, value):
    asserter({
        '$schema': schema_version,
        'type': ['boolean', 'number'],
        **keywords,
    }, value, value)


@pytest.mark.parametrize('schema_version', (
    'http://json-schema.org/draft-06/schema',
    'http://json-schema.org/draft-07/schema',
))
@pytest.mark.parametrize('keywords', (
    {'minimum': 10, 'exclusiveMinimum': 5},
    {'maximum': 10, 'exclusiveMaximum': 15},
))
def test_minimum_and_maximum_stay_inclusive_next_to_exclusive_keywords(asserter, schema_version, keywords):
    asserter({
        '$schema': schema_version,
        **keywords,
    }, 10, 10)


@pytest.mark.parametrize('schema_version, keywords, rule', (
    ('http://json-schema.org/draft-04/schema', {'minimum': 5}, 'minimum'),
    ('http://json-schema.org/draft-04/schema', {'minimum': 5, 'exclusiveMinimum': True}, 'minimum'),
    ('http://json-schema.org/draft-04/schema', {'maximum': 5}, 'maximum'),
    ('http://json-schema.org/draft-04/schema', {'maximum': 5, 'exclusiveMaximum': True}, 'maximum'),
    ('http://json-schema.org/draft-07/schema', {'minimum': 5}, 'minimum'),
    ('http://json-schema.org/draft-07/schema', {'maximum': 5}, 'maximum'),
    ('http://json-schema.org/draft-07/schema', {'exclusiveMinimum': 5}, 'exclusiveMinimum'),
    ('http://json-schema.org/draft-07/schema', {'exclusiveMaximum': 5}, 'exclusiveMaximum'),
))
def test_numeric_range_rejects_nan(schema_version, keywords, rule):
    # json.loads accepts NaN by default and every comparison with it is false.
    validator = compile({'$schema': schema_version, 'type': 'number', **keywords})
    with pytest.raises(JsonSchemaValueException) as exc:
        validator(float('nan'))
    assert exc.value.rule == rule


@pytest.mark.parametrize('value', (
    1.0,
    0.1,
    0.01,
    0.001,
))
def test_integer_is_not_number(asserter, value):
    asserter({
        'type': 'integer',
    }, value, JsonSchemaValueException('data must be integer', value='{data}', name='data', definition='{definition}', rule='type'))


@pytest.mark.parametrize('value', (
    1.0,
    0.1,
    0.01,
    0.001,
))
def test_number_allows_float(asserter, value):
    asserter({
        'type': 'number',
    }, value, value)



@pytest.mark.parametrize('value', (
    decimal.Decimal('1.0'),
    decimal.Decimal('0.1'),
    decimal.Decimal('0.01'),
    decimal.Decimal('0.001'),
))
def test_number_allows_decimal(asserter, value):
    asserter({
        'type': 'number',
    }, value, value)


@pytest.mark.parametrize('schema_version, keywords, value, valid', (
    ('04', {'minimum': decimal.Decimal('0.1')}, decimal.Decimal('0.1'), True),
    ('04', {'maximum': decimal.Decimal('0.3')}, decimal.Decimal('0.3'), True),
    ('04', {'minimum': decimal.Decimal('0.3'), 'exclusiveMinimum': True}, decimal.Decimal('0.3'), False),
    ('04', {'maximum': decimal.Decimal('0.1'), 'exclusiveMaximum': True}, decimal.Decimal('0.1'), False),
    ('07', {'minimum': decimal.Decimal('0.1')}, decimal.Decimal('0.1'), True),
    ('07', {'maximum': decimal.Decimal('0.3')}, decimal.Decimal('0.3'), True),
    ('07', {'exclusiveMinimum': decimal.Decimal('0.3')}, decimal.Decimal('0.3'), False),
    ('07', {'exclusiveMaximum': decimal.Decimal('0.1')}, decimal.Decimal('0.1'), False),
    ('07', {'minimum': decimal.Decimal('12345678901234567890.1')}, decimal.Decimal('12345678901234567890.05'), False),
))
def test_decimal_bounds(schema_version, keywords, value, valid):
    # Schema and data loaded with json.loads(..., parse_float=Decimal).
    validator = compile({'$schema': 'http://json-schema.org/draft-{}/schema'.format(schema_version), **keywords})
    if valid:
        assert validator(value) == value
    else:
        with pytest.raises(JsonSchemaValueException):
            validator(value)


@pytest.mark.parametrize('schema_version', ['04', '06', '07'])
@pytest.mark.parametrize('fast_fail', [True, False])
@pytest.mark.parametrize('precision', [2, 28])
@pytest.mark.parametrize('divisor, value, valid', [
    (1.5, 10 ** 30 + 1, False),
    (1.5, 10 ** 30 + 2, True),
    (2.5, -(10 ** 30 + 1), False),
    (2.5, -(10 ** 30 + 5), True),
    (3, decimal.Decimal('1000000000000000000000000000001'), False),
    (3, decimal.Decimal('1000000000000000000000000000002'), True),
    (0.01, decimal.Decimal('19.01'), True),
    (0.01, decimal.Decimal('19.001'), False),
    (0.01, 19.01, True),
    (0.01, 19.001, False),
    (decimal.Decimal('0.01'), 19.01, True),
    (decimal.Decimal('0.01'), 19.001, False),
    (decimal.Decimal('0.01'), decimal.Decimal('19.01'), True),
    (decimal.Decimal('0.01'), decimal.Decimal('19.001'), False),
    (0.5, 10 ** 400, True),
    (1.5, 3 * 10 ** 400 + 1, False),
])
def test_multiple_of_decimal_precision(multiple_of_compiler, schema_version, fast_fail, precision, divisor, value, valid):
    definition = {
        '$schema': 'http://json-schema.org/draft-{}/schema'.format(schema_version),
        'multipleOf': divisor,
    }
    # Compilation and validation must neither depend on nor alter caller context.
    with decimal.localcontext() as context:
        context.prec = precision
        context.clear_flags()
        context.traps[decimal.Inexact] = True
        context.traps[decimal.Rounded] = True
        validator = multiple_of_compiler(definition, fast_fail)
        if valid:
            assert validator(value) == value
        else:
            exception = JsonSchemaValueException if fast_fail else JsonSchemaValuesException
            with pytest.raises(exception) as exc_info:
                validator(value)
            errors = [exc_info.value] if fast_fail else exc_info.value.errors
            assert len(errors) == 1
            assert errors[0].rule == 'multipleOf'
            assert errors[0].value == value
        assert context.prec == precision
        assert not context.flags[decimal.Inexact]
        assert not context.flags[decimal.Rounded]


@pytest.mark.parametrize('divisor, value, valid', [
    (1.5, 10 ** 30 + 1, False),
    (1.5, 10 ** 30 + 2, True),
    (2.5, -(10 ** 30 + 1), False),
    (0.01, decimal.Decimal('19.01'), True),
    (3, decimal.Decimal('1000000000000000000000000000001'), False),
])
def test_multiple_of_default_decimal_context(multiple_of_compiler, divisor, value, valid):
    with decimal.localcontext(decimal.DefaultContext):
        validator = multiple_of_compiler({'multipleOf': divisor}, True)
        if valid:
            assert validator(value) == value
        else:
            with pytest.raises(JsonSchemaValueException):
                validator(value)


@pytest.mark.parametrize('divisor', [decimal.Decimal('1E-100000000'), decimal.Decimal('1E+1000000')])
def test_multiple_of_extreme_divisor_compilation(multiple_of_compiler, divisor):
    # Compiling a schema must not expand its compact Decimal exponent into
    # enormous integers or emit integer literals beyond Python's digit limit.
    validator = multiple_of_compiler({'multipleOf': divisor}, True)
    # Numeric divisibility remains deferred until a numeric value is validated.
    assert validator(None) is None


@pytest.mark.parametrize('fast_fail', [True, False])
@pytest.mark.parametrize('digits', [17, 18, 28, 40])
@pytest.mark.parametrize('is_valid', [True, False])
def test_multiple_of_preserves_precise_decimal_divisor(multiple_of_compiler, fast_fail, digits, is_valid):
    divisor = decimal.Decimal('1.' + '0' * (digits - 2) + '1')
    value = decimal.Decimal('2.' + '0' * (digits - 2) + '2') if is_valid else decimal.Decimal('2.0')
    validator = multiple_of_compiler({'multipleOf': divisor}, fast_fail)
    if is_valid:
        assert validator(value) == value
    else:
        exception = JsonSchemaValueException if fast_fail else JsonSchemaValuesException
        with pytest.raises(exception):
            validator(value)


@pytest.mark.parametrize('divisor, value, is_valid', [
    (decimal.Decimal('1E-10000'), decimal.Decimal('2E-10000'), True),
    (decimal.Decimal('1E-10000'), decimal.Decimal('2.5E-10000'), False),
    (decimal.Decimal('1E+10000'), decimal.Decimal('2E+10000'), True),
    (decimal.Decimal('1E+10000'), decimal.Decimal('2.5E+10000'), False),
])
def test_multiple_of_decimal_exponents_beyond_float_range(multiple_of_compiler, divisor, value, is_valid):
    validator = multiple_of_compiler({'multipleOf': divisor}, True)
    if is_valid:
        assert validator(value) == value
    else:
        with pytest.raises(JsonSchemaValueException):
            validator(value)


@pytest.mark.parametrize('schema_uri', (
    None,
    'http://json-schema.org/draft-06/schema',
    'http://json-schema.org/draft-07/schema',
    'https://json-schema.org/draft/2019-09/schema',
))
@pytest.mark.parametrize('fast_fail', (True, False))
@pytest.mark.parametrize('value, valid', (
    (decimal.Decimal('0'), True),
    (decimal.Decimal('-0.0'), True),
    (decimal.Decimal('0.000'), True),
    (decimal.Decimal('1'), True),
    (decimal.Decimal('1.0'), True),
    (decimal.Decimal('-42.00'), True),
    (decimal.Decimal('1e3'), True),
    (decimal.Decimal('1e1000000'), True),
    (decimal.Decimal('1000000000000000000000000000001.0'), True),
    (decimal.Decimal('1.5'), False),
    (decimal.Decimal('-0.1'), False),
    (decimal.Decimal('0.0001'), False),
    (decimal.Decimal('1e-1000000'), False),
    (decimal.Decimal('1000000000000000000000000000001.1'), False),
    (decimal.Decimal('NaN'), False),
    (decimal.Decimal('sNaN'), False),
    (decimal.Decimal('Infinity'), False),
    (decimal.Decimal('-Infinity'), False),
    (True, False),
    (False, False),
))
def test_integer_type_allows_integral_decimal(multiple_of_compiler, schema_uri, fast_fail, value, valid):
    definition = {'type': 'integer'}
    if schema_uri is not None:
        definition['$schema'] = schema_uri
    validator = multiple_of_compiler(definition, fast_fail)
    with decimal.localcontext() as context:
        context.prec = 2
        context.clear_flags()
        context.traps[decimal.Inexact] = True
        context.traps[decimal.Rounded] = True
        context.traps[decimal.InvalidOperation] = True
        if valid:
            assert validator(value) is value
        else:
            exception = JsonSchemaValueException if fast_fail else JsonSchemaValuesException
            with pytest.raises(exception) as exc_info:
                validator(value)
            errors = [exc_info.value] if fast_fail else exc_info.value.errors
            assert len(errors) == 1
            assert errors[0].rule == 'type'
        assert not context.flags[decimal.Inexact]
        assert not context.flags[decimal.Rounded]
        assert not context.flags[decimal.InvalidOperation]


@pytest.mark.parametrize('types, value, valid', (
    (['integer', 'string'], decimal.Decimal('1.0'), True),
    (['integer', 'string'], decimal.Decimal('1.5'), False),
    (['integer', 'string'], 'ok', True),
    (['integer', 'string'], True, False),
    (['integer', 'boolean'], decimal.Decimal('1.0'), True),
    (['integer', 'boolean'], decimal.Decimal('1.5'), False),
    (['integer', 'boolean'], True, True),
))
def test_union_integer_type_with_decimal(types, value, valid):
    validator = compile({'$schema': 'http://json-schema.org/draft-07/schema', 'type': types})
    if valid:
        assert validator(value) is value
    else:
        with pytest.raises(JsonSchemaValueException) as exc_info:
            validator(value)
        assert exc_info.value.rule == 'type'


def test_draft04_integer_type_rejects_decimal():
    validator = compile({
        '$schema': 'http://json-schema.org/draft-04/schema',
        'type': 'integer',
    })
    with pytest.raises(JsonSchemaValueException) as exc_info:
        validator(decimal.Decimal('1.0'))
    assert exc_info.value.rule == 'type'
