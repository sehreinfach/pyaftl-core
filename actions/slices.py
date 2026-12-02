"""
helpers to split a host list into slices, one Kubernetes pod per slice

kept free of Kubernetes/Flask side effects so it can be unit tested on its own
"""


def parse_slices(value):
    """
    validates the "slices" request parameter
    :param value: raw value from the request (int, numeric string or None)
    :return: int >= 1; None/empty means 1 (no slicing)
    :raises ValueError: if the value is not a whole number >= 1
    """
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return 1
    # bool is a subclass of int, but True/False are not a valid slice count
    if isinstance(value, bool):
        raise ValueError("slices must be an integer >= 1")
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError("slices must be an integer >= 1")
        value = int(value)
    try:
        slices = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError("slices must be an integer >= 1") from None
    if slices < 1:
        raise ValueError("slices must be an integer >= 1")
    return slices


def split_hosts(hosts, slices):
    """
    splits hosts into `slices` contiguous chunks in file order
    chunk sizes differ by at most one, the larger chunks come first:
    50 hosts / 5 slices -> 5 x 10 hosts, 50 hosts / 10 slices -> 10 x 5 hosts,
    50 hosts / 3 slices -> 17, 17, 16 hosts
    :param hosts: list of host names
    :param slices: number of chunks (>= 1, <= len(hosts))
    :return: list of `slices` lists of host names
    :raises ValueError: if slices < 1 or slices > len(hosts)
    """
    if slices < 1:
        raise ValueError("slices must be an integer >= 1")
    if slices > len(hosts):
        raise ValueError(
            f"slices ({slices}) must not be greater than the number of hosts ({len(hosts)})"
        )
    base, extra = divmod(len(hosts), slices)
    chunks = []
    start = 0
    for index in range(slices):
        size = base + (1 if index < extra else 0)
        chunks.append(list(hosts[start:start + size]))
        start += size
    return chunks
