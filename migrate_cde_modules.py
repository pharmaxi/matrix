import re

def migrate_cde_reflisted():
    filepath = r'd:\agent\0.PharmaIntel\sources\cde_reflisted.py'

    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # 1. Find the start of the old query section
    old_query_start = content.find('# 主查询入口')
    if old_query_start == -1:
        print('ERROR: Could not find # 主查询入口')
        return False

    # 2. Find get_source_name() after the query function
    gsn_start = content.find('def get_source_name() -> str:', old_query_start)
    if gsn_start == -1:
        print('ERROR: Could not find get_source_name')
        return False

    # Find end of get_source_name function
    gsn_line_end = content.find('\n', gsn_start)
    gsn_return_end = content.find('\n', gsn_line_end + 1)
    # Skip trailing blank lines
    gsn_end = gsn_return_end
    while gsn_end < len(content) - 1 and content[gsn_end + 1] == '\n':
        gsn_end = content.find('\n', gsn_end + 1)
        if gsn_end == -1:
            gsn_end = len(content) - 1
            break

    # 3. Extract the old query function body
    old_query_def_start = content.find('async def query(', old_query_start)
    sig_end = content.find('\n', old_query_def_start)

    # Skip docstring
    body_start = sig_end + 1
    if '"""' in content[body_start:body_start + 10]:
        doc_end = content.find('"""', body_start + 3)
        body_start = content.find('\n', doc_end) + 1

    # Body goes until get_source_name
    body_end = gsn_start
    old_body = content[body_start:body_end].rstrip()
    while old_body.endswith('\n'):
        old_body = old_body[:-1]

    # 4. Indent the body for _do_query method
    indented_lines = []
    for line in old_body.split('\n'):
        if line.strip():
            indented_lines.append('        ' + line)
        else:
            indented_lines.append('')
    indented_body = '\n'.join(indented_lines)

    # 5. Build the new class
    new_class = (
        'class CDEReflistedSource(BaseDataSource):\n'
        '    def get_source_name(self) -> str:\n'
        '        return "CDE参比制剂"\n'
        '\n'
        '    async def _do_query(self, drug_name: str, dosage_form: str = "", specification: str = "", drug_name_cn: str = "") -> DataSourceResult:\n'
        + indented_body + '\n'
        '\n'
        '    async def query(self, drug_name: str, dosage_form: str = "", specification: str = "", drug_name_cn: str = "") -> DataSourceResult:\n'
        '        self.before_query(drug_name)\n'
        '        try:\n'
        '            result = await self._do_query(drug_name, dosage_form=dosage_form, specification=specification, drug_name_cn=drug_name_cn)\n'
        '            self.after_query(result)\n'
        '            return result\n'
        '        except Exception as e:\n'
        '            return self.on_error(e)\n'
        '\n'
        '\n'
        '_source = CDEReflistedSource()\n'
        '\n'
        '\n'
        'def get_source_name() -> str:\n'
        '    return _source.get_source_name()\n'
        '\n'
        '\n'
        'async def query(drug_name: str, dosage_form: str = "", specification: str = "", drug_name_cn: str = "") -> DataSourceResult:\n'
        '    return await _source.query(drug_name, dosage_form=dosage_form, specification=specification, drug_name_cn=drug_name_cn)\n'
    )

    # 6. Replace old section with new class
    new_content = content[:old_query_start] + new_class + content[gsn_end + 1:]

    # 7. Fix the import (should already be done, but ensure)
    new_content = new_content.replace(
        'from .base import DataSourceResult',
        'from .base import BaseDataSource, DataSourceResult',
        1
    )

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(new_content)

    print('cde_reflisted.py migration completed successfully')
    return True


def migrate_cde_pub():
    filepath = r'd:\agent\0.PharmaIntel\sources\cde_pub.py'

    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # 1. Fix the import
    content = content.replace(
        'from .base import DataSourceResult',
        'from .base import BaseDataSource, DataSourceResult',
        1
    )

    # 2. Find the old module-level get_source_name
    gsn_start = content.find('def get_source_name() -> str:')
    if gsn_start == -1:
        print('ERROR: Could not find module-level get_source_name')
        return False

    # Find end of get_source_name
    gsn_line_end = content.find('\n', gsn_start)
    gsn_return_end = content.find('\n', gsn_line_end + 1)
    gsn_end = gsn_return_end

    # 3. Find the old module-level query function
    old_query_start = content.find('async def query(drug_name: str, drug_name_cn: str = "") -> DataSourceResult:')
    if old_query_start == -1:
        print('ERROR: Could not find module-level query function')
        return False

    # Find end of module-level query function - it ends at the next top-level def
    # Look for 'def _parse_browser_content' which follows
    next_def = content.find('\ndef _parse_browser_content', old_query_start)
    if next_def == -1:
        print('ERROR: Could not find end of module-level query')
        return False

    # Trim trailing blank lines
    query_end = next_def
    while query_end > old_query_start and content[query_end - 1] == '\n':
        query_end -= 1

    # 4. Extract the old module-level query body
    sig_end = content.find('\n', old_query_start)
    body_start = sig_end + 1

    # Skip docstring
    if '"""' in content[body_start:body_start + 10]:
        doc_end = content.find('"""', body_start + 3)
        body_start = content.find('\n', doc_end) + 1

    old_body = content[body_start:query_end].rstrip()
    while old_body.endswith('\n'):
        old_body = old_body[:-1]

    # 5. Indent the body for _do_query method
    indented_lines = []
    for line in old_body.split('\n'):
        if line.strip():
            indented_lines.append('        ' + line)
        else:
            indented_lines.append('')
    indented_body = '\n'.join(indented_lines)

    # 6. Build the new class + module-level wrappers
    new_class_and_wrappers = (
        'class CDEPubSource(BaseDataSource):\n'
        '    def get_source_name(self) -> str:\n'
        '        return "CDE临床试验"\n'
        '\n'
        '    async def _do_query(self, drug_name: str, drug_name_cn: str = "") -> DataSourceResult:\n'
        + indented_body + '\n'
        '\n'
        '    async def query(self, drug_name: str, drug_name_cn: str = "") -> DataSourceResult:\n'
        '        self.before_query(drug_name)\n'
        '        try:\n'
        '            result = await self._do_query(drug_name, drug_name_cn=drug_name_cn)\n'
        '            self.after_query(result)\n'
        '            return result\n'
        '        except Exception as e:\n'
        '            return self.on_error(e)\n'
        '\n'
        '\n'
        '_source = CDEPubSource()\n'
        '\n'
        '\n'
        'def get_source_name() -> str:\n'
        '    return _source.get_source_name()\n'
        '\n'
        '\n'
        'async def query(drug_name: str, drug_name_cn: str = "") -> DataSourceResult:\n'
        '    return await _source.query(drug_name, drug_name_cn=drug_name_cn)\n'
        '\n'
    )

    # 7. Replace: remove old get_source_name + old module-level query, insert new class
    # We need to remove both the old get_source_name and the old module-level query
    # The old get_source_name comes before the old query in the file
    # Let's find the exact boundaries

    # The get_source_name is at gsn_start, and the query is at old_query_start
    # We need to replace from gsn_start to query_end with the new class
    # But we also need to keep the CDEDataSource class and CDEWorkflowEngine class intact

    # Actually, let's be more careful. The structure is:
    # ... (CDEDataSource class, CDEWorkflowEngine class) ...
    # def get_source_name() -> str: ...
    # ... (helper functions) ...
    # async def query(...): ...
    # def _parse_browser_content(...): ...

    # We need to:
    # - Remove the old module-level get_source_name
    # - Remove the old module-level query
    # - Insert the new CDEPubSource class + _source + new get_source_name + new query

    # Strategy: replace from gsn_start to query_end, then insert new class at gsn_start
    # But there might be code between get_source_name and query that we need to keep

    # Let me check what's between them
    between = content[gsn_end + 1:old_query_start]
    print(f"Between get_source_name and query: {repr(between[:200])}")

    # Remove old get_source_name (from gsn_start to gsn_end+1)
    # Remove old query (from old_query_start to query_end)
    # Insert new class at the position of old get_source_name

    # First, remove old query function
    content_before_query = content[:old_query_start]
    content_after_query = content[query_end:]

    # Then, remove old get_source_name from the remaining content
    gsn_start_in_new = content_before_query.find('def get_source_name() -> str:')
    gsn_line_end_in_new = content_before_query.find('\n', gsn_start_in_new)
    gsn_return_end_in_new = content_before_query.find('\n', gsn_line_end_in_new + 1)
    gsn_end_in_new = gsn_return_end_in_new

    # Skip trailing blank lines after get_source_name
    while gsn_end_in_new < len(content_before_query) - 1 and content_before_query[gsn_end_in_new + 1] == '\n':
        gsn_end_in_new += 1

    # Build final content
    final_content = (
        content_before_query[:gsn_start_in_new] +
        new_class_and_wrappers +
        content_before_query[gsn_end_in_new + 1:] +
        content_after_query
    )

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(final_content)

    print('cde_pub.py migration completed successfully')
    return True


if __name__ == '__main__':
    ok1 = migrate_cde_reflisted()
    ok2 = migrate_cde_pub()
    if ok1 and ok2:
        print('\nBoth modules migrated successfully!')
    else:
        print('\nMigration had errors!')
