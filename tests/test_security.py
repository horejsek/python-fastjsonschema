import ast
import re

import pytest

from fastjsonschema import JsonSchemaDefinitionException, JsonSchemaException, JsonSchemaValueException, RefResolver, compile, compile_to_code, validate
from fastjsonschema.draft07 import CodeGeneratorDraft07


@pytest.mark.parametrize('schema', [
    {'type': 'validate(10)'},
    {'enum': 'validate(10)'},
    {'minLength': 'validate(10)'},
    {'maxLength': 'validate(10)'},
    {'minimum': 'validate(10)'},
    {'maximum': 'validate(10)'},
    {'multipleOf': 'validate(10)'},
    {'minItems': 'validate(10)'},
    {'maxItems': 'validate(10)'},
    {'minProperties': 'validate(10)'},
    {'maxProperties': 'validate(10)'},
    {'required': 'validate(10)'},
    {'exclusiveMinimum': 'validate(10)'},
    {'exclusiveMaximum': 'validate(10)'},
])
def test_not_generate_code_from_definition(schema):
    with pytest.raises(JsonSchemaDefinitionException):
        compile({
            '$schema': 'http://json-schema.org/draft-07/schema',
            **schema
        })


@pytest.mark.parametrize('schema,value', [
    ({'const': 'validate(10)'}, 'validate(10)'),
    ({'pattern': '" + validate("10") + "'}, '"  validate"10"  "'),
    ({'pattern': "' + validate('10') + '"}, '\'  validate\'10\'  \''),
    ({'pattern': "' + validate(\"10\") + '"}, '\'  validate"10"  \''),
    ({'properties': {
        'validate(10)': {'type': 'string'},
    }}, {'validate(10)': '10'}),
    ({'patternProperties': {
        'validate(10)': {'type': 'string'},
    }}, {'validate(10)': '10'}),
])
def test_generate_code_with_proper_variable_names(asserter, schema, value):
    asserter({
        '$schema': 'http://json-schema.org/draft-07/schema',
        **schema
    }, value, value)


def test_dependencies_false_escapes_property_name():
    key = '" + validate("10") + "'
    schema = {
        '$schema': 'http://json-schema.org/draft-07/schema',
        'type': 'object',
        'dependencies': {key: False},
    }
    code = compile_to_code(schema)
    tree = ast.parse(code)
    validate_calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == 'validate'
    ]
    assert validate_calls == []

    validator = compile(schema)
    with pytest.raises(JsonSchemaValueException) as exc:
        validator({key: 1})
    assert key in exc.value.message
    assert exc.value.rule == 'dependencies'


@pytest.mark.parametrize('key', ['{foo}', '{data}', '{name_prefix}', '{', '}', '{data.__class__}'])
@pytest.mark.parametrize('fast_fail', [True, False])
@pytest.mark.parametrize('via_ref', [False, True])
def test_property_name_with_braces_is_not_formatted(key, fast_fail, via_ref):
    inner = {'type': 'object', 'properties': {'a': {'type': 'string'}}}
    validator = compile({
        'type': 'object',
        'definitions': {'inner': inner},
        'properties': {
            key: {'$ref': '#/definitions/inner'} if via_ref else inner,
        },
    }, fast_fail=fast_fail)
    with pytest.raises(JsonSchemaException) as exc:
        validator({key: {'a': 1}})
    errors = [exc.value] if fast_fail else exc.value.errors
    assert errors[0].name == 'data.{}.a'.format(key)
    assert errors[0].message == 'data.{}.a must be string'.format(key)


def test_generate_code_without_overriding_variables(asserter):
    # We use variable name by property name. In the code is automatically generated
    # FOO_keys which could colide with keys parameter. Then the variable is reused and
    # for example additionalProperties feature is not working well. We need to make
    # sure the name not colide.
    value = {
        'keys': [1, 2, 3],
    }
    asserter({
        'type': 'object',
        'properties': {
            'keys': {'type': 'array'},
        },
        'additionalProperties': False,
    }, value, value)



def test_deeply_nested_schema_raises_definition_exception():
    schema = generate_deeply_nested_schema(600)

    with pytest.raises(JsonSchemaDefinitionException, match='too deeply nested'):
        RefResolver.from_schema(schema)

    with pytest.raises(JsonSchemaDefinitionException, match='too deeply nested'):
        compile(schema)

    with pytest.raises(JsonSchemaDefinitionException, match='too deeply nested'):
        validate(schema, {'a': {}})


def generate_deeply_nested_schema(depth):
    schema = {'type': 'string'}
    for _ in range(depth):
        schema = {'properties': {'a': schema}}
    return schema


@pytest.mark.parametrize('key', ['definition_rule', 'variable', 'name', 'rule', 'definition', 'errors'])
@pytest.mark.parametrize('detailed_exceptions', [True, False])
@pytest.mark.parametrize('fast_fail', [True, False])
def test_schema_key_named_after_template_placeholder_is_not_interpolated(key, detailed_exceptions, fast_fail):
    # A schema key must never become an addressable {field} of a code template;
    # otherwise a quote-containing value breaks out of a string literal in the
    # generated source.
    payload = '" + str(1234+5678) + "'
    value = {
        'properties': {
            'a': {
                key: payload,
                'const': 'x',
            },
        },
    }
    code = '\n'.join(compile_to_code(
        value, detailed_exceptions=detailed_exceptions, fast_fail=fast_fail))
    assert payload not in code
    assert '1234+5678' not in code

    validator = compile(value, detailed_exceptions=detailed_exceptions, fast_fail=fast_fail)
    with pytest.raises(JsonSchemaException) as exc:
        validator({'a': 'not-x'})
    if fast_fail:
        errors = [exc.value]
    else:
        errors = exc.value.errors
    assert errors[0].message == 'data.a must be same as const definition: x'
    if detailed_exceptions and fast_fail:
        assert errors[0].rule == 'const'


@pytest.mark.parametrize('custom_format', [
    lambda value: value == 'a',
    r'^a$',
])
def test_custom_format_name_is_not_generated_as_code(custom_format):
    # A format name is a mapping key and a schema string, never Python source.
    # The conditional expression below used to be copied into the generated
    # validator, where print() ran while the format was being looked up.
    format_name = 'x" if print("pwned") else "y'
    schema = {'type': 'string', 'format': format_name}
    formats = {format_name: custom_format, 'y': custom_format}

    tree = ast.parse(compile_to_code(schema, formats=formats))
    print_calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == 'print'
    ]
    assert print_calls == []

    validator = compile(schema, formats=formats)
    assert validator('a') == 'a'
    with pytest.raises(JsonSchemaValueException) as exc:
        validator('b')
    assert exc.value.message == 'data must be {}'.format(format_name)
    assert exc.value.rule == 'format'


class CodeGeneratorWithTitle(CodeGeneratorDraft07):
    """
    Draft 07 with one more keyword, whose template is passed by the test.
    """

    def __init__(self, definition, generate_title, **kwds):
        super().__init__(definition, **kwds)
        self._json_keywords_to_function['title'] = lambda: generate_title(self)


def test_code_template_cannot_name_schema_keyword():
    # Values of the schema have to be passed to the template explicitly.
    generator = CodeGeneratorWithTitle({'title': 'print("pwned")'}, lambda self: self.l('{title}'))
    with pytest.raises(KeyError, match='title'):
        generator.func_code


@pytest.mark.parametrize('detailed_exceptions', [True, False])
@pytest.mark.parametrize('fast_fail', [True, False])
@pytest.mark.parametrize('title', ['" + print("pwned") + "', '\\" + print("pwned") + "', '"\n', '{data}', '\\'])
def test_exception_message_escapes_arguments(title, detailed_exceptions, fast_fail):
    generator = CodeGeneratorWithTitle(
        {'title': title},
        lambda self: self.exc('{name} must be {}', self._definition['title'], rule='title'),
        detailed_exceptions=detailed_exceptions,
        fast_fail=fast_fail,
    )
    assert not is_name_in_code('print', generator.func_code)

    global_state = generator.global_state
    exec(generator.func_code, global_state)
    with pytest.raises(JsonSchemaException) as exc:
        global_state['validate']('value')
    error = exc.value if fast_fail else exc.value.errors[0]
    assert error.message == 'data must be ' + title


@pytest.mark.parametrize('draft', ['draft-04/schema', 'draft-06/schema', 'draft-07/schema', 'draft/2019-09/schema'])
@pytest.mark.parametrize('detailed_exceptions', [True, False])
@pytest.mark.parametrize('text', [
    'print("pwned")',
    '" + print("pwned") + "',
    "' + print('pwned') + '",
    '\\" + print("pwned") + "',
    '"]; print("pwned") #',
    '\nprint("pwned")\n',
    '{print}',
])
def test_schema_strings_are_not_generated_as_code(draft, detailed_exceptions, text):
    regex = re.escape(text)
    schemas = [
        {'enum': [text, [text], {text: text}]},
        {'const': {text: text}},
        {'pattern': regex},
        {'format': text},
        {'required': [text]},
        {'properties': {text: {'type': 'string', 'default': text}}, 'additionalProperties': False},
        {'patternProperties': {regex: {'minLength': 1}}},
        {'dependencies': {text: [text + '2'], text + '3': False, text + '4': {'required': [text]}}},
        {'dependentRequired': {text: [text + '2']}},
        {'definitions': {text: {'type': 'string'}}, 'title': text, 'description': text, 'type': 'string'},
    ]
    for schema in schemas:
        code = compile_to_code(
            {'$schema': 'http://json-schema.org/' + draft, **schema},
            formats={text: regex},
            detailed_exceptions=detailed_exceptions,
        )
        assert not is_name_in_code('print', code)


def is_name_in_code(name, code):
    return any(isinstance(node, ast.Name) and node.id == name for node in ast.walk(ast.parse(code)))
