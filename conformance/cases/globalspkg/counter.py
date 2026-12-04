"""A module whose functions read and bind its own globals (C-8-29); the case binds and deletes them from outside."""
count = 0


def bump() -> int:
    global count
    count += 1
    return count


def get_count() -> int:
    return count


def size(o: str) -> int:
    return len(o)
