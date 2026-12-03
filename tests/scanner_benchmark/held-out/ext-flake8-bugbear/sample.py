def append_item(item, items=None):
    values = [] if items is None else items
    values.append(item)
    return values
