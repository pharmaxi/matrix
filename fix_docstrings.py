import re


def fix_cde_reflisted():
    filepath = r'd:\agent\0.PharmaIntel\sources\cde_reflisted.py'

    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    # Find the _do_query method definition line
    do_query_line = None
    for i, line in enumerate(lines):
        if 'async def _do_query(self, drug_name:' in line:
            do_query_line = i
            break

    if do_query_line is None:
        print('ERROR: Could not find _do_query in cde_reflisted.py')
        return False

    # Find the first actual code line after _do_query (skip docstring remnants)
    # The docstring remnants are lines between _do_query and the first 'if not drug_name'
    first_code_line = None
    for i in range(do_query_line + 1, len(lines)):
        stripped = lines[i].strip()
        if stripped.startswith('if not drug_name') and 'drug_name.strip()' in stripped:
            first_code_line = i
            break

    if first_code_line is None:
        print('ERROR: Could not find first code line in _do_query')
        return False

    # Remove the docstring remnant lines (from do_query_line+1 to first_code_line-1)
    # Replace them with just a blank line
    new_lines = lines[:do_query_line + 1] + ['\n'] + lines[first_code_line:]

    with open(filepath, 'w', encoding='utf-8') as f:
        f.writelines(new_lines)

    print(f'cde_reflisted.py: Removed docstring remnant lines {do_query_line + 2} to {first_code_line}')
    return True


def fix_cde_pub():
    filepath = r'd:\agent\0.PharmaIntel\sources\cde_pub.py'

    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    # Find the _do_query method definition line
    do_query_line = None
    for i, line in enumerate(lines):
        if 'async def _do_query(self, drug_name:' in line:
            do_query_line = i
            break

    if do_query_line is None:
        print('ERROR: Could not find _do_query in cde_pub.py')
        return False

    # Find the first actual code line after _do_query (skip docstring remnants)
    first_code_line = None
    for i in range(do_query_line + 1, len(lines)):
        stripped = lines[i].strip()
        if stripped.startswith('if not drug_name') and 'drug_name.strip()' in stripped:
            first_code_line = i
            break

    if first_code_line is None:
        print('ERROR: Could not find first code line in _do_query')
        return False

    # Remove the docstring remnant lines
    new_lines = lines[:do_query_line + 1] + ['\n'] + lines[first_code_line:]

    with open(filepath, 'w', encoding='utf-8') as f:
        f.writelines(new_lines)

    print(f'cde_pub.py: Removed docstring remnant lines {do_query_line + 2} to {first_code_line}')
    return True


if __name__ == '__main__':
    ok1 = fix_cde_reflisted()
    ok2 = fix_cde_pub()
    if ok1 and ok2:
        print('\nBoth files fixed successfully!')
    else:
        print('\nFix had errors!')
