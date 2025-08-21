def merge_dicts(dicts):
    res = {}
    for d in dicts:
        res.update(d)
    return res