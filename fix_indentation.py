import re


def fix_indentation(filepath, class_name):
    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    # Find the class definition
    class_start = None
    for i, line in enumerate(lines):
        if f'class {class_name}(BaseDataSource):' in line:
            class_start = i
            break

    if class_start is None:
        print(f'ERROR: Could not find class {class_name} in {filepath}')
        return False

    # Find _do_query method
    do_query_start = None
    for i in range(class_start, len(lines)):
        if 'async def _do_query(self,' in lines[i]:
            do_query_start = i
            break

    if do_query_start is None:
        print(f'ERROR: Could not find _do_query in {filepath}')
        return False

    # Find the end of _do_query method (next method definition at same or lower indentation)
    # The _do_query method ends when we hit 'async def query(self,' at 4-space indent
    do_query_end = None
    for i in range(do_query_start + 1, len(lines)):
        stripped = lines[i].rstrip()
        # Check for next method at class level (4-space indent)
        if stripped and not stripped.startswith(' ' * 8) and not stripped.startswith('\t'):
            if stripped.startswith('    async def query(self,') or stripped.startswith('    def get_source_name'):
                do_query_end = i
                break

    if do_query_end is None:
        print(f'ERROR: Could not find end of _do_query in {filepath}')
        return False

    # Fix indentation: reduce 12 spaces to 8 spaces for lines in _do_query body
    fixed_lines = list(lines)
    for i in range(do_query_start + 1, do_query_end):
        line = lines[i]
        if line.strip() == '':
            continue
        # Count leading spaces
        stripped = line.lstrip(' ')
        leading_spaces = len(line) - len(stripped)
        if leading_spaces >= 12:
            # Reduce by 4 spaces
            fixed_lines[i] = ' ' * (leading_spaces - 4) + stripped

    with open(filepath, 'w', encoding='utf-8') as f:
        f.writelines(fixed_lines)

    print(f'{filepath}: Fixed indentation in _do_query (lines {do_query_start + 1} to {do_query_end})')
    return True


if __name__ == '__main__':
    ok1 = fix_indentation(
        r'd:\agent\0.PharmaIntel\sources\cde_reflisted.py',
        'CDEReflistedSource'
    )
    ok2 = fix_indentation(
        r'd:\agent\0.PharmaIntel\sources\cde_pub.py',
        'CDEPubSource'
    )
    if ok1 and ok2:
        print('\nBoth files indentation fixed!')
    else:
        print('\nIndentation fix had errors!')
