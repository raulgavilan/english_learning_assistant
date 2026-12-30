def admin_insert(session, model, **fields):
    """
    Insert a new row of any model. Raw admin operation - no validation
    beyond what the DB itself enforces (nullability, FKs, uniqueness).
    """

    obj = model(**fields)

    session.add(obj)
    session.flush()

    return obj


def admin_update(session, model, pk: int, **fields) -> bool:
    """
    Update a row of any model by primary key. Returns False if the row
    doesn't exist.
    """

    obj = session.get(model, pk)

    if obj is None:
        return False

    for key, value in fields.items():
        setattr(obj, key, value)

    return True


def admin_delete(session, model, pk: int) -> bool:
    """
    Delete a row of any model by primary key. Returns False if the row
    doesn't exist.
    """

    obj = session.get(model, pk)

    if obj is None:
        return False

    session.delete(obj)

    return True
