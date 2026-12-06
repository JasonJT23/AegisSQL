
def rewrite_count_star(sql: str, policy: dict[str, list[str]],
                              grounding_columns: list[str]) -> str | None:





    import re as _re



    count_star = _re.search(r'COUNT\s*\(\s*\*\s*\)', sql, _re.IGNORECASE)
    if not count_star:
        return None



    from_match = _re.search(r'FROM\s+(\w+)', sql, _re.IGNORECASE)
    if not from_match:
        return None
    table_name = from_match.group(1)


    replacement_col = None


    for col in grounding_columns:
        if "." in col:
            t, c = col.split(".", 1)
            if t.lower() == table_name.lower():
                replacement_col = c
                break


    if not replacement_col:
        for t, cols in policy.items():
            if t.lower() == table_name.lower() and cols and "*" not in cols:
                replacement_col = cols[0]
                break

    if not replacement_col:
        return None


    rewritten = sql[:count_star.start()] + f"COUNT(`{replacement_col}`)" + sql[count_star.end():]
    return rewritten
