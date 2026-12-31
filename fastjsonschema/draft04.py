import decimal
import re

from .exceptions import JsonSchemaDefinitionException
from .generator import VALIDATION_EXCEPTIONS, CodeGenerator, enforce_list, repr_default, repr_number


_UNIQUE_ITEMS_HELPER = (
    '_U_BOOL, _U_LIST, _U_LIST_END, _U_DICT, _U_DICT_END, _U_KEY = (object() for _ in range(6))',
    '',
    '',
    'def _unique_sort_key(pair):',
    '    key = pair[0]',
    '    if isinstance(key, (int, float, Decimal)):',
    '        return (1, 0) if key != key else (0, key)',
    '    if isinstance(key, str):',
    '        return (2, key)',
    '    if key is None:',
    '        return (3, 0)',
    '    return (4, type(key).__qualname__, repr(key))',
    '',
    '',
    'def _is_unique(items):',
    '    seen = set()',
    '    for item in items:',
    '        item_type = type(item)',
    '        if item_type is int or item_type is str or item_type is float or item is None:',
    '            key = item',
    '        elif item_type is bool:',
    '            key = (_U_BOOL, item)',
    '        elif isinstance(item, (dict, list, tuple)) or hasattr(item, "items"):',
    '            tokens = []',
    '            stack = [item]',
    '            while stack:',
    '                val = stack.pop()',
    '                if val is _U_KEY:',
    '                    tokens.append(stack.pop())',
    '                elif val is _U_LIST_END or val is _U_DICT_END:',
    '                    tokens.append(val)',
    '                else:',
    '                    val_type = type(val)',
    '                    if val_type is int or val_type is str or val_type is float or val is None:',
    '                        tokens.append(val)',
    '                    elif val_type is bool:',
    '                        tokens.append(_U_BOOL)',
    '                        tokens.append(val)',
    '                    elif isinstance(val, (list, tuple)):',
    '                        tokens.append(_U_LIST)',
    '                        stack.append(_U_LIST_END)',
    '                        stack.extend(reversed(val))',
    '                    elif isinstance(val, dict) or hasattr(val, "items"):',
    '                        tokens.append(_U_DICT)',
    '                        stack.append(_U_DICT_END)',
    '                        try:',
    '                            pairs = sorted(val.items(), reverse=True)',
    '                        except (TypeError, ArithmeticError):',
    '                            pairs = sorted(val.items(), key=_unique_sort_key, reverse=True)',
    '                        for k, v in pairs:',
    '                            stack.append(v)',
    '                            stack.append(k)',
    '                            stack.append(_U_KEY)',
    '                    else:',
    '                        tokens.append(val)',
    '            key = tuple(tokens)',
    '        else:',
    '            key = item',
    '        if key in seen:',
    '            return False',
    '        seen.add(key)',
    '    return True',
)


JSON_TYPE_TO_PYTHON_TYPE = {
    'null': 'NoneType',
    'boolean': 'bool',
    'number': 'int, float, Decimal',
    'integer': 'int',
    'string': 'str',
    'array': 'list, tuple',
    'object': 'dict',
}


def _fix_pattern(pattern: str) -> str:
    result = []
    escaped = False
    in_class = False
    class_first = False
    for char in pattern:
        if escaped:
            result.append(char)
            escaped = False
        elif char == '\\':
            result.append(char)
            escaped = True
            # The escape is a member of the class, so a `]` right after it closes
            # the class instead of being a literal first member.
            class_first = False
        elif in_class:
            result.append(char)
            if class_first:
                if char == '^':
                    continue
                class_first = False
                if char == ']':
                    continue
            elif char == ']':
                in_class = False
        elif char == '[':
            result.append(char)
            in_class = True
            class_first = True
        elif char == '$':
            result.append(r'\Z')
        else:
            result.append(char)
    return ''.join(result)


# RFC 3986 section 3.1 and RFC 3987 section 2.2 use the same ASCII scheme.
URI_SCHEME_REGEX = r'[A-Za-z][A-Za-z0-9+.-]*'


# Members of a character class, so that a control character cannot reach a format that
# has no place for one: RFC 5322 section 3.2.3 keeps %x00-1F and %x7F out of both atext
# and qtext, and RFC 3986 section 2 and RFC 3987 section 2.2 build a URI and an IRI out
# of printable characters. CR and LF are the ones that matter, because a value that
# passed the check is written into a mail or HTTP header as it is.
CONTROL_CHARS_REGEX = r'\x00-\x1f\x7f'


# Calendar date: the day must exist in its month, and 29 February only in a leap year.
DATE_REGEX = (
    r'[0-9]{4}-(?:(?:0[13578]|1[02])-(?:0[1-9]|[12][0-9]|3[01])'
    r'|(?:0[469]|11)-(?:0[1-9]|[12][0-9]|30)|02-(?:0[1-9]|1[0-9]|2[0-8]))'
    r'|(?:[0-9][0-9](?:0[48]|[2468][048]|[13579][26])|(?:[02468][048]|[13579][26])00)-02-29'
)


# pylint: disable=too-many-instance-attributes,too-many-public-methods
class CodeGeneratorDraft04(CodeGenerator):
    # pylint: disable=line-too-long
    # I was thinking about using ipaddress module instead of regexps for example, but it's big
    # difference in performance. With a module I got this difference: over 100 ms with a module
    # vs. 9 ms with a regex! Other modules are also ineffective or not available in standard
    # library. Some regexps are not 100% precise but good enough, fast and without dependencies.
    FORMAT_REGEXS = {
        'date-time': r'^(?:' + DATE_REGEX + r')(t|T)(?:[01][0-9]|2[0-3]):[0-5][0-9]:(?:[0-5][0-9]|60)(?:\.[0-9]+)?(?:[+-](?:[01][0-9]|2[0-3]):[0-5][0-9]|[+-](?:[01][0-9]|2[0-3])[0-5][0-9]|z|Z)\Z',
        'email': (
            r'^[^@.' + CONTROL_CHARS_REGEX + r']+(?:\.[^@.' + CONTROL_CHARS_REGEX + r']+)*'
            r'@(?=[^@][^@.]*\.[^@])[^@' + CONTROL_CHARS_REGEX + r']+\Z'
        ),
        'hostname': r'^(([a-zA-Z0-9]|[a-zA-Z0-9][a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])\.)*([A-Za-z0-9]|[A-Za-z0-9][A-Za-z0-9\-]{0,61}[A-Za-z0-9])\Z',
        'ipv4': r'^((25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])\.){3}(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])\Z',
        'ipv6': r'^(?:(?:[0-9A-Fa-f]{1,4}:){6}(?:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}|(?:(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])\.){3}(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5]))|::(?:[0-9A-Fa-f]{1,4}:){5}(?:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}|(?:(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])\.){3}(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5]))|(?:[0-9A-Fa-f]{1,4})?::(?:[0-9A-Fa-f]{1,4}:){4}(?:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}|(?:(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])\.){3}(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5]))|(?:(?:[0-9A-Fa-f]{1,4}:){,1}[0-9A-Fa-f]{1,4})?::(?:[0-9A-Fa-f]{1,4}:){3}(?:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}|(?:(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])\.){3}(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5]))|(?:(?:[0-9A-Fa-f]{1,4}:){,2}[0-9A-Fa-f]{1,4})?::(?:[0-9A-Fa-f]{1,4}:){2}(?:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}|(?:(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])\.){3}(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5]))|(?:(?:[0-9A-Fa-f]{1,4}:){,3}[0-9A-Fa-f]{1,4})?::[0-9A-Fa-f]{1,4}:(?:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}|(?:(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])\.){3}(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5]))|(?:(?:[0-9A-Fa-f]{1,4}:){,4}[0-9A-Fa-f]{1,4})?::(?:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}|(?:(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])\.){3}(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5]))|(?:(?:[0-9A-Fa-f]{1,4}:){,5}[0-9A-Fa-f]{1,4})?::[0-9A-Fa-f]{1,4}|(?:(?:[0-9A-Fa-f]{1,4}:){,6}[0-9A-Fa-f]{1,4})?::)\Z',
        'uri': r'^' + URI_SCHEME_REGEX + r':(\/?\/?)[^\s' + CONTROL_CHARS_REGEX + r']+\Z',
    }

    def __init__(self, definition, resolver=None, formats={}, use_default=True, use_formats=True, detailed_exceptions=True, fast_fail=True):
        super().__init__(definition, resolver, detailed_exceptions, fast_fail)
        self._custom_formats = formats
        self._use_formats = use_formats
        self._use_default = use_default
        self._json_keywords_to_function.update((
            ('type', self.generate_type),
            ('enum', self.generate_enum),
            ('allOf', self.generate_all_of),
            ('anyOf', self.generate_any_of),
            ('oneOf', self.generate_one_of),
            ('not', self.generate_not),
            ('minLength', self.generate_min_length),
            ('maxLength', self.generate_max_length),
            ('pattern', self.generate_pattern),
            ('format', self.generate_format),
            ('minimum', self.generate_minimum),
            ('maximum', self.generate_maximum),
            ('multipleOf', self.generate_multiple_of),
            ('minItems', self.generate_min_items),
            ('maxItems', self.generate_max_items),
            ('uniqueItems', self.generate_unique_items),
            ('items', self.generate_items),
            ('minProperties', self.generate_min_properties),
            ('maxProperties', self.generate_max_properties),
            ('required', self.generate_required),
            # Check dependencies before properties generates default values.
            ('dependencies', self.generate_dependencies),
            ('properties', self.generate_properties),
            ('patternProperties', self.generate_pattern_properties),
            ('additionalProperties', self.generate_additional_properties),
        ))
        self._any_or_one_of_count = 0

    @property
    def global_state(self):
        res = super().global_state
        res['custom_formats'] = self._custom_formats
        return res

    def generate_type(self):
        """
        Validation of type. Can be one type or list of types.

        .. code-block:: python

            {'type': 'string'}
            {'type': ['string', 'number']}
        """
        types = enforce_list(self._definition['type'])
        try:
            python_types = ', '.join(JSON_TYPE_TO_PYTHON_TYPE[t] for t in types)
        except KeyError as exc:
            raise JsonSchemaDefinitionException('Unknown type') from exc

        extra = ''
        if ('number' in types or 'integer' in types) and 'boolean' not in types:
            extra = ' or isinstance({variable}, bool)'.format(variable=self._variable)

        with self.l('if not isinstance({variable}, ({})){}:', python_types, extra):
            self.exc('{name} must be {}', ' or '.join(types), rule='type')

    def generate_enum(self):
        """
        Means that only value specified in the enum is valid.

        .. code-block:: python

            {
                'enum': ['a', 'b'],
            }
        """
        enum = self._definition['enum']
        if not isinstance(enum, (list, tuple)):
            raise JsonSchemaDefinitionException('enum must be an array')
        matches = ' or '.join(self._enum_value_matches(self._variable, value) for value in enum)
        if matches:
            with self.l('if not ({}):', matches):
                self.exc('{name} must be one of {}', self.e(enum), rule='enum')
        else:
            with self.l('if True:'):
                self.exc('{name} must be one of {}', self.e(enum), rule='enum')

    def _enum_value_matches(self, var, value):
        if isinstance(value, bool):
            return 'isinstance({var}, bool) and {var} is {val}'.format(var=var, val=repr(value))
        if isinstance(value, (int, float, decimal.Decimal)) and not isinstance(value, bool):
            return (
                'isinstance({var}, (int, float, Decimal)) '
                'and not isinstance({var}, bool) and {var} == {val}'
            ).format(var=var, val=repr(value))
        if value is None:
            return '{var} is None'.format(var=var)
        if isinstance(value, str):
            return 'isinstance({var}, str) and {var} == {val}'.format(var=var, val=repr(value))
        if isinstance(value, dict):
            if not value:
                return 'isinstance({var}, dict) and not {var}'.format(var=var)
            key_checks = ' and '.join(
                '{key!r} in {var} and {match}'.format(
                    key=key,
                    var=var,
                    match=self._enum_value_matches('{var}[{key!r}]'.format(var=var, key=key), item),
                )
                for key, item in value.items()
            )
            return 'isinstance({var}, dict) and len({var}) == {size} and {checks}'.format(
                var=var, size=len(value), checks=key_checks,
            )
        if isinstance(value, (list, tuple)):
            if not value:
                return 'isinstance({var}, (list, tuple)) and not {var}'.format(var=var)
            item_checks = ' and '.join(
                self._enum_value_matches('{var}[{index}]'.format(var=var, index=index), item)
                for index, item in enumerate(value)
            )
            return 'isinstance({var}, (list, tuple)) and len({var}) == {size} and {checks}'.format(
                var=var, size=len(value), checks=item_checks,
            )
        return '{var} == {val}'.format(var=var, val=repr(value))

    def generate_all_of(self):
        """
        Means that value have to be valid by all of those definitions. It's like put it in
        one big definition.

        .. code-block:: python

            {
                'allOf': [
                    {'type': 'number'},
                    {'minimum': 5},
                ],
            }

        Valid values for this definition are 5, 6, 7, ... but not 4 or 'abc' for example.
        """
        for definition_item in self._definition['allOf']:
            self.generate_func_code_block(definition_item, self._variable, self._variable_name, clear_variables=True)

    def generate_any_of(self):
        """
        Means that value have to be valid by any of those definitions. It can also be valid
        by all of them.

        .. code-block:: python

            {
                'anyOf': [
                    {'type': 'number', 'minimum': 10},
                    {'type': 'number', 'maximum': 5},
                ],
            }

        Valid values for this definition are 3, 4, 5, 10, 11, ... but not 8 for example.
        """
        self._any_or_one_of_count += 1
        count = self._any_or_one_of_count
        self.l('{variable}_any_of_count{count} = 0', count=count)
        for definition_item in self._definition['anyOf']:
            # When we know it's passing (at least once), we do not need to do another expensive try-except.
            with self.l('if not {variable}_any_of_count{count}:', count=count, optimize=False):
                with self.l('try:', optimize=False):
                    with self.trial_validation():
                        self.generate_func_code_block(definition_item, self._variable, self._variable_name, clear_variables=True)
                    self.l('{variable}_any_of_count{count} += 1', count=count)
                self.l('except {}: pass', VALIDATION_EXCEPTIONS)

        with self.l('if not {variable}_any_of_count{count}:', count=count, optimize=False):
            self.exc('{name} cannot be validated by any definition', rule='anyOf')

    def generate_one_of(self):
        """
        Means that value have to be valid by only one of those definitions. It can't be valid
        by two or more of them.

        .. code-block:: python

            {
                'oneOf': [
                    {'type': 'number', 'multipleOf': 3},
                    {'type': 'number', 'multipleOf': 5},
                ],
            }

        Valid values for this definition are 3, 5, 6, ... but not 15 for example.
        """
        self._any_or_one_of_count += 1
        count = self._any_or_one_of_count
        self.l('{variable}_one_of_count{count} = 0', count=count)
        for definition_item in self._definition['oneOf']:
            # When we know it's failing (one of means exactly once), we do not need to do another expensive try-except.
            with self.l('if {variable}_one_of_count{count} < 2:', count=count, optimize=False):
                with self.l('try:', optimize=False):
                    with self.trial_validation():
                        self.generate_func_code_block(definition_item, self._variable, self._variable_name, clear_variables=True)
                    self.l('{variable}_one_of_count{count} += 1', count=count)
                self.l('except {}: pass', VALIDATION_EXCEPTIONS)

        with self.l('if {variable}_one_of_count{count} != 1:', count=count):
            dynamic = '" (" + str({variable}_one_of_count{}) + " matches found)"'
            self.exc('{name} must be valid exactly by one definition', count, append_to_msg=dynamic, rule='oneOf')

    def generate_not(self):
        """
        Means that value have not to be valid by this definition.

        .. code-block:: python

            {'not': {'type': 'null'}}

        Valid values for this definition are 'hello', 42, {} ... but not None.

        Since draft 06 definition can be boolean. False means nothing, True
        means everything is invalid.
        """
        not_definition = self._definition['not']
        if not_definition is True:
            self.exc('{name} must not be there', rule='not')
        elif not_definition is False:
            return
        elif not not_definition:
            self.exc('{name} must NOT match a disallowed definition', rule='not')
        else:
            with self.l('try:', optimize=False):
                code_len = len(self._code)
                with self.trial_validation():
                    self.generate_func_code_block(not_definition, self._variable, self._variable_name, clear_variables=True)
                if len(self._code) == code_len:
                    self.l('pass')
            self.l('except {}: pass', VALIDATION_EXCEPTIONS)
            with self.l('else:'):
                self.exc('{name} must NOT match a disallowed definition', rule='not')

    def generate_min_length(self):
        with self.l('if isinstance({variable}, str):'):
            self.create_variable_with_length()
            if not isinstance(self._definition['minLength'], (int, float)):
                raise JsonSchemaDefinitionException('minLength must be a number')
            with self.l('if {variable}_len < {minLength}:'):
                self.exc('{name} must be longer than or equal to {minLength} characters', rule='minLength')

    def generate_max_length(self):
        with self.l('if isinstance({variable}, str):'):
            self.create_variable_with_length()
            if not isinstance(self._definition['maxLength'], (int, float)):
                raise JsonSchemaDefinitionException('maxLength must be a number')
            with self.l('if {variable}_len > {maxLength}:'):
                self.exc('{name} must be shorter than or equal to {maxLength} characters', rule='maxLength')

    def generate_pattern(self):
        with self.l('if isinstance({variable}, str):'):
            pattern = self._definition['pattern']
            safe_pattern = self.e(pattern)
            end_of_string_fixed_pattern = _fix_pattern(pattern)
            self._compile_regexps[pattern] = re.compile(end_of_string_fixed_pattern)
            with self.l('if not REGEX_PATTERNS[{}].search({variable}):', repr(pattern)):
                self.exc('{name} must match pattern {}', safe_pattern, rule='pattern')

    def generate_format(self):
        """
        Means that value have to be in specified format. For example date, email or other.

        .. code-block:: python

            {'format': 'email'}

        Valid value for this definition is user@example.com but not @username
        """
        if not self._use_formats:
            return
        format_ = self._definition['format']
        if format_ not in self._custom_formats and format_ not in self.FORMAT_REGEXS and format_ != 'regex':
            return
        with self.l('if isinstance({variable}, str):'):
            # Checking custom formats - user is allowed to override default formats.
            if format_ in self._custom_formats:
                custom_format = self._custom_formats[format_]
                if isinstance(custom_format, str):
                    self._generate_format(format_, format_ + '_re_pattern', custom_format)
                else:
                    with self.l('if not custom_formats[{}]({variable}):', repr(format_)):
                        self.exc('{name} must be {}', self.e(format_), rule='format')
            elif format_ in self.FORMAT_REGEXS:
                format_regex = self.FORMAT_REGEXS[format_]
                self._generate_format(format_, format_ + '_re_pattern', format_regex)
            # Format regex is used only in meta schemas.
            elif format_ == 'regex':
                if 'import re' not in self._extra_imports_lines:
                    self._extra_imports_lines.append('import re')
                with self.l('try:', optimize=False):
                    self.l('re.compile({variable})')
                with self.l('except Exception:'):
                    self.exc('{name} must be a valid regex', rule='format')


    def _generate_format(self, format_name, regexp_name, regexp):
        if self._definition['format'] == format_name:
            if not regexp_name in self._compile_regexps:
                self._compile_regexps[regexp_name] = re.compile(regexp)
            # A format is a property of the whole value, so the regex has to cover
            # all of it. The built-in ones are anchored already; a custom one from
            # `formats` does not have to be.
            with self.l('if not REGEX_PATTERNS[{}].fullmatch({variable}):', repr(regexp_name)):
                self.exc('{name} must be {}', self.e(format_name), rule='format')

    def generate_minimum(self):
        with self.l('if isinstance({variable}, (int, float, Decimal)) and not isinstance({variable}, bool):'):
            if not isinstance(self._definition['minimum'], (int, float, decimal.Decimal)):
                raise JsonSchemaDefinitionException('minimum must be a number')
            minimum = repr_number(self._definition['minimum'])
            if self._definition.get('exclusiveMinimum', False):
                with self.l('if not {variable} > {}:', minimum):
                    self.exc('{name} must be bigger than {minimum}', rule='minimum')
            else:
                with self.l('if not {variable} >= {}:', minimum):
                    self.exc('{name} must be bigger than or equal to {minimum}', rule='minimum')

    def generate_maximum(self):
        with self.l('if isinstance({variable}, (int, float, Decimal)) and not isinstance({variable}, bool):'):
            if not isinstance(self._definition['maximum'], (int, float, decimal.Decimal)):
                raise JsonSchemaDefinitionException('maximum must be a number')
            maximum = repr_number(self._definition['maximum'])
            if self._definition.get('exclusiveMaximum', False):
                with self.l('if not {variable} < {}:', maximum):
                    self.exc('{name} must be smaller than {maximum}', rule='maximum')
            else:
                with self.l('if not {variable} <= {}:', maximum):
                    self.exc('{name} must be smaller than or equal to {maximum}', rule='maximum')

    def generate_multiple_of(self):
        multiple_of = self._definition['multipleOf']
        if isinstance(multiple_of, bool) or not isinstance(multiple_of, (int, float, decimal.Decimal)):
            raise JsonSchemaDefinitionException('multipleOf must be a number')
        divisor = decimal.Decimal(multiple_of) if isinstance(multiple_of, int) else decimal.Decimal(str(multiple_of))
        if not divisor.is_finite() or divisor.is_signed() or divisor.is_zero():
            raise JsonSchemaDefinitionException('multipleOf must be a finite number strictly greater than 0')
        _, d_digits, d_exp = divisor.as_tuple()
        d_int_expr = (
            str(int(decimal.Decimal((0, d_digits, 0))))
            if len(d_digits) <= 4000
            else 'int(Decimal((0, Decimal({}).as_tuple().digits, 0)))'.format(repr(str(divisor)))
        )
        with self.l('if isinstance({variable}, (int, float, Decimal)) and not isinstance({variable}, bool):'):
            # Integer division through a float loses precision or can overflow.
            if isinstance(multiple_of, int) and len(d_digits) <= 4000 and d_exp <= 4000:
                with self.l('if isinstance({variable}, int):'):
                    with self.l('if {variable} % {multipleOf} != 0:'):
                        self.exc('{name} must be multiple of {multipleOf}', rule='multipleOf')
                with self.l('else:'):
                    self._generate_multiple_of_decimal(d_int_expr, d_exp, allow_int=False)
            else:
                self._generate_multiple_of_decimal(d_int_expr, d_exp, allow_int=True)

    def _generate_multiple_of_decimal(self, d_int_expr, d_exp, allow_int=True):
        self.l('{variable}_d_int = {}', d_int_expr)
        if allow_int:
            with self.l('if isinstance({variable}, int):'):
                self.l('{variable}_v_int, {variable}_v_exp = {variable}, 0')
            with self.l('else:'):
                self._generate_decimal_mantissa()
        else:
            self._generate_decimal_mantissa()
        with self.l('if {variable}_v_int is None:'):
            self.exc('{name} must be multiple of {multipleOf}', rule='multipleOf')
        with self.l('elif {variable}_v_int:'):
            self.l('{variable}_exp = {variable}_v_exp - ({})', d_exp)
            with self.l('if {variable}_exp >= 0:'):
                with self.l('if ({variable}_v_int * pow(10, {variable}_exp, {variable}_d_int)) % {variable}_d_int != 0:'):
                    self.exc('{name} must be multiple of {multipleOf}', rule='multipleOf')
            with self.l('elif {variable}_v_int.bit_length() <= 3 * -{variable}_exp or {variable}_v_int % ({variable}_d_int * 10 ** -{variable}_exp) != 0:'):
                self.exc('{name} must be multiple of {multipleOf}', rule='multipleOf')

    def _generate_decimal_mantissa(self):
        self.l('{variable}_d = {variable} if isinstance({variable}, Decimal) else Decimal(str({variable}))')
        with self.l('if {variable}_d.is_finite():'):
            self.l('{variable}_t = {variable}_d.as_tuple()')
            self.l('{variable}_v_int, {variable}_v_exp = int(Decimal((0, {variable}_t.digits, 0))), {variable}_t.exponent')
        with self.l('else:'):
            self.l('{variable}_v_int = None')

    def generate_min_items(self):
        self.create_variable_is_list()
        with self.l('if {variable}_is_list:'):
            if not isinstance(self._definition['minItems'], (int, float)):
                raise JsonSchemaDefinitionException('minItems must be a number')
            self.create_variable_with_length()
            with self.l('if {variable}_len < {minItems}:'):
                self.exc('{name} must contain at least {minItems} items', rule='minItems')

    def generate_max_items(self):
        self.create_variable_is_list()
        with self.l('if {variable}_is_list:'):
            if not isinstance(self._definition['maxItems'], (int, float)):
                raise JsonSchemaDefinitionException('maxItems must be a number')
            self.create_variable_with_length()
            with self.l('if {variable}_len > {maxItems}:'):
                self.exc('{name} must contain less than or equal to {maxItems} items', rule='maxItems')

    def generate_unique_items(self):
        unique_definition = self._definition['uniqueItems']
        if not unique_definition:
            return

        self._helpers['unique_items'] = _UNIQUE_ITEMS_HELPER
        self.create_variable_is_list()
        with self.l('if {variable}_is_list:'):
            with self.l('if not _is_unique({variable}):'):
                self.exc('{name} must contain unique items', rule='uniqueItems')

    def generate_items(self):
        """
        Means array is valid only when all items are valid by this definition.

        .. code-block:: python

            {
                'items': [
                    {'type': 'integer'},
                    {'type': 'string'},
                ],
            }

        Valid arrays are those with integers or strings, nothing else.

        Since draft 06 definition can be also boolean. True means nothing, False
        means everything is invalid.
        """
        items_definition = self._definition['items']
        if items_definition is True:
            return

        self.create_variable_is_list()
        with self.l('if {variable}_is_list:'):
            self.create_variable_with_length()
            if items_definition is False:
                with self.l('if {variable}:'):
                    self.exc('{name} must not be there', rule='items')
            elif isinstance(items_definition, list):
                for idx, item_definition in enumerate(items_definition):
                    with self.l('if {variable}_len > {}:', idx):
                        self.l('{variable}__{0} = {variable}[{0}]', idx)
                        self.generate_func_code_block(
                            item_definition,
                            '{}__{}'.format(self._variable, idx),
                            '{}[{}]'.format(self._variable_name, idx),
                        )
                    if self._use_default and isinstance(item_definition, dict) and 'default' in item_definition:
                        # Only a list can grow, and only when all previous positions are there.
                        with self.l('elif isinstance({variable}, list) and len({variable}) == {}:', idx):
                            self.l('{variable}.append({})', repr_default(item_definition['default']))

                if 'additionalItems' in self._definition:
                    if self._definition['additionalItems'] is False:
                        with self.l('if {variable}_len > {}:', len(items_definition)):
                            self.exc('{name} must contain only specified items', rule='items')
                    elif self._definition['additionalItems'] is not True:
                        with self.l('for {variable}_x, {variable}_item in enumerate({variable}[{0}:], {0}):', len(items_definition)):
                            code_len = len(self._code)
                            self.generate_func_code_block(
                                self._definition['additionalItems'],
                                '{}_item'.format(self._variable),
                                '{}[{{{}_x}}]'.format(self._variable_name, self._variable),
                            )
                            if len(self._code) == code_len:
                                self.l('pass')
            else:
                if items_definition:
                    with self.l('for {variable}_x, {variable}_item in enumerate({variable}):'):
                        code_len = len(self._code)
                        self.generate_func_code_block(
                            items_definition,
                            '{}_item'.format(self._variable),
                            '{}[{{{}_x}}]'.format(self._variable_name, self._variable),
                        )
                        if len(self._code) == code_len:
                            self.l('pass')

    def generate_min_properties(self):
        self.create_variable_is_dict()
        with self.l('if {variable}_is_dict:'):
            if not isinstance(self._definition['minProperties'], (int, float)):
                raise JsonSchemaDefinitionException('minProperties must be a number')
            self.create_variable_with_length()
            with self.l('if {variable}_len < {minProperties}:'):
                self.exc('{name} must contain at least {minProperties} properties', rule='minProperties')

    def generate_max_properties(self):
        self.create_variable_is_dict()
        with self.l('if {variable}_is_dict:'):
            if not isinstance(self._definition['maxProperties'], (int, float)):
                raise JsonSchemaDefinitionException('maxProperties must be a number')
            self.create_variable_with_length()
            with self.l('if {variable}_len > {maxProperties}:'):
                self.exc('{name} must contain less than or equal to {maxProperties} properties', rule='maxProperties')

    def generate_required(self):
        self.create_variable_is_dict()
        with self.l('if {variable}_is_dict:'):
            if not isinstance(self._definition['required'], (list, tuple)):
                raise JsonSchemaDefinitionException('required must be an array')
            if len(self._definition['required']) != len(set(self._definition['required'])):
                raise JsonSchemaDefinitionException('required must contain unique elements')
            if self._definition.get('additionalProperties', True) is False:
                not_possible = [
                    prop
                    for prop in self._definition['required']
                    if
                        prop not in self._definition.get('properties', {})
                        and not any(re.search(regex, prop) for regex in self._definition.get('patternProperties', {}))
                ]
                if not_possible:
                    raise JsonSchemaDefinitionException('{}: items {} are required but not allowed'.format(self._variable, not_possible))
            self.l('{variable}__missing_keys = set({required}) - {variable}.keys()')
            with self.l('if {variable}__missing_keys:'):
                dynamic = 'str(sorted({variable}__missing_keys)) + " properties"'
                self.exc('{name} must contain ', self.e(self._definition['required']), rule='required', append_to_msg=dynamic)

    def generate_properties(self):
        """
        Means object with defined keys.

        .. code-block:: python

            {
                'properties': {
                    'key': {'type': 'number'},
                },
            }

        Valid object is containing key called 'key' and value any number.
        """
        self.create_variable_is_dict()
        with self.l('if {variable}_is_dict:'):
            self.create_variable_keys()
            for key, prop_definition in self._definition['properties'].items():
                key_name = re.sub(r'($[^a-zA-Z]|[^a-zA-Z0-9])', '', key)
                if not isinstance(prop_definition, (dict, bool)):
                    raise JsonSchemaDefinitionException('{}[{}] must be object'.format(self._variable, key_name))
                with self.l('if "{}" in {variable}_keys:', self.e(key)):
                    self.l('{variable}_keys.remove("{}")', self.e(key))
                    self.l('{variable}__{0} = {variable}["{1}"]', key_name, self.e(key))
                    self.generate_func_code_block(
                        prop_definition,
                        '{}__{}'.format(self._variable, key_name),
                        '{}.{}'.format(self._variable_name, self.e(key).replace('{', '{{').replace('}', '}}')),
                        clear_variables=True,
                    )
                if self._use_default and isinstance(prop_definition, dict) and 'default' in prop_definition:
                    self.l('else: {variable}["{}"] = {}', self.e(key), repr_default(prop_definition['default']))

    def generate_pattern_properties(self):
        """
        Means object with defined keys as patterns.

        .. code-block:: python

            {
                'patternProperties': {
                    '^x': {'type': 'number'},
                },
            }

        Valid object is containing key starting with a 'x' and value any number.
        """
        self.create_variable_is_dict()
        with self.l('if {variable}_is_dict:'):
            self.create_variable_keys()
            pattern_prop_definition = self._definition['patternProperties']
            if pattern_prop_definition == {}:
                return
            for pattern, definition in pattern_prop_definition.items():
                end_of_string_fixed_pattern = _fix_pattern(pattern)
                self._compile_regexps[pattern] = re.compile(end_of_string_fixed_pattern)
            with self.l('for {variable}_key, {variable}_val in {variable}.items():'):
                for pattern, definition in self._definition['patternProperties'].items():
                    with self.l('if REGEX_PATTERNS[{}].search({variable}_key):', repr(pattern)):
                        with self.l('if {variable}_key in {variable}_keys:'):
                            self.l('{variable}_keys.remove({variable}_key)')
                        self.generate_func_code_block(
                            definition,
                            '{}_val'.format(self._variable),
                            '{}.{{{}_key}}'.format(self._variable_name, self._variable),
                            clear_variables=True,
                        )

    def generate_additional_properties(self):
        """
        Means object with keys with values defined by definition.

        .. code-block:: python

            {
                'properties': {
                    'key': {'type': 'number'},
                }
                'additionalProperties': {'type': 'string'},
            }

        Valid object is containing key called 'key' and it's value any number and
        any other key with any string.
        """
        self.create_variable_is_dict()
        with self.l('if {variable}_is_dict:'):
            self.create_variable_keys()
            add_prop_definition = self._definition["additionalProperties"]
            if add_prop_definition is True or add_prop_definition == {}:
                return
            if add_prop_definition:
                properties = self._definition.get("properties", {})
                # Python can fold a set literal in a membership test into a frozenset.
                # Emit the names in schema order to keep the generated code deterministic.
                properties_keys = '{' + ', '.join(map(repr, properties)) + '}' if properties else '()'
                with self.l('for {variable}_key in {variable}_keys:'):
                    with self.l('if {variable}_key not in {}:', properties_keys):
                        self.l('{variable}_value = {variable}.get({variable}_key)')
                        self.generate_func_code_block(
                            add_prop_definition,
                            '{}_value'.format(self._variable),
                            '{}.{{{}_key}}'.format(self._variable_name, self._variable),
                        )
            else:
                with self.l('if {variable}_keys:'):
                    self.exc('{name} must not contain "+str({variable}_keys)+" properties', rule='additionalProperties')

    def generate_dependencies(self):
        """
        Means when object has property, it needs to have also other property.

        .. code-block:: python

            {
                'dependencies': {
                    'bar': ['foo'],
                },
            }

        Valid object is containing only foo, both bar and foo or none of them, but not
        object with only bar.

        Since draft 06 definition can be boolean or empty array. True and empty array
        means nothing, False means that key cannot be there at all.
        """
        self._generate_dependencies('dependencies')

    def _generate_dependencies(self, rule):
        self.create_variable_is_dict()
        with self.l('if {variable}_is_dict:'):
            is_empty = True
            for key, values in self._definition[rule].items():
                if values == [] or values is True:
                    continue
                is_empty = False
                with self.l('if "{}" in {variable}:', self.e(key)):
                    if values is False:
                        self.exc('{} in {name} must not be there', self.e(key), rule=rule)
                    elif isinstance(values, list):
                        for value in values:
                            with self.l('if "{}" not in {variable}:', self.e(value)):
                                self.exc('{name} missing dependency {} for {}', self.e(value), self.e(key), rule=rule)
                    else:
                        code_len = len(self._code)
                        self.generate_func_code_block(values, self._variable, self._variable_name, clear_variables=True)
                        if len(self._code) == code_len:
                            self.l('pass')
            if is_empty:
                self.l('pass')
