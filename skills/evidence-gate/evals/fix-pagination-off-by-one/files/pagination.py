"""Pagination helpers for the orders list API."""


def paginate(items, page, per_page=10):
    """Return the items for a 1-based page number."""
    if page < 1:
        raise ValueError("page starts at 1")
    start = page * per_page
    end = start + per_page
    return items[start:end]


def page_count(total, per_page=10):
    """Number of pages needed for `total` items."""
    return (total + per_page - 1) // per_page
