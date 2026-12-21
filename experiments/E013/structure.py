"""Independent row oracle by scanning prior paths for prefix membership."""


def check(x, paths, r):
    h = len(x)
    n = h + len(paths)
    if r["ids"][:n] != x + [p[-1] for p in paths] or r["rows"] != [h - 1, *range(h, n)]:
        raise ValueError("row binding")
    if len(r["pos"]) != len(r["see"]) or len(r["ids"]) != len(r["pos"]):
        raise ValueError("width")
    for i, (p, allowed) in enumerate(zip(r["pos"], r["see"])):
        if i < h:
            visible = list(range(i + 1))
            pos = i
        elif i < n:
            path = paths[i - h]
            visible = list(range(h)) + [h + j for j, b in enumerate(paths) if path[: len(b)] == b]
            pos = h + len(path) - 1
            if max(visible) != i or len(visible) != pos + 1:
                raise ValueError("tree order")
        else:
            visible = [i]
            pos = 0
        if visible != allowed or p != pos:
            raise ValueError(("visibility/position", i))
