import decimal

import pytest

from fastjsonschema import (
    JsonSchemaValueException,
    JsonSchemaValuesException,
    compile,
    compile_to_code,
)


@pytest.mark.parametrize('draft, keyword', (
    ('04', 'enum'), ('06', 'enum'), ('07', 'enum'), ('2019-09', 'enum'),
    ('06', 'const'), ('07', 'const'), ('2019-09', 'const'),
))
@pytest.mark.parametrize('generated', (False, True))
@pytest.mark.parametrize('detailed_exceptions', (False, True))
@pytest.mark.parametrize('fast_fail', (False, True))
@pytest.mark.parametrize('literal, value, valid', (
    (1, decimal.Decimal('1.0'), True),
    (1.5, decimal.Decimal('1.5'), True),
    ({'n': 1}, {'n': decimal.Decimal('1.0')}, True),
    ([1.5], [decimal.Decimal('1.5')], True),
    (decimal.Decimal('1.0'), 1, True),
    (decimal.Decimal('1.5'), decimal.Decimal('1.5'), True),
    (decimal.Decimal('1.0'), True, False),
    (decimal.Decimal('0.0'), False, False),
    ({'n': decimal.Decimal('1.0')}, {'n': True}, False),
    ([decimal.Decimal('0.0')], [False], False),
    (1, decimal.Decimal('1.1'), False),
    (decimal.Decimal('1.0'), '1', False),
    (True, decimal.Decimal('1.0'), False),
    (1, 1.0, True),
    (1, True, False),
))
def test_decimal_numeric_literals(draft, keyword, generated, detailed_exceptions,
                                  fast_fail, literal, value, valid):
    schema_uri = (
        'https://json-schema.org/draft/2019-09/schema'
        if draft == '2019-09'
        else 'http://json-schema.org/draft-{}/schema#'.format(draft)
    )
    definition = {'$schema': schema_uri, keyword: [literal] if keyword == 'enum' else literal}
    options = {'detailed_exceptions': detailed_exceptions, 'fast_fail': fast_fail}
    if generated:
        namespace = {}
        exec(compile_to_code(definition, **options), namespace)
        validator = namespace['validate']
    else:
        validator = compile(definition, **options)

    if valid:
        assert validator(value) is value
    else:
        error = JsonSchemaValueException if fast_fail else JsonSchemaValuesException
        with pytest.raises(error) as exc:
            validator(value)
        if detailed_exceptions and fast_fail:
            assert exc.value.rule == keyword
