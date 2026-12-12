# slice example: a program's class through its methods (the methods row): typed bodies with field reads and stores at their
# own sites, a direct method call, and the class's call entered directly into __init__'s typed body


class Point:
    def __init__(self, x: int, y: int) -> None:
        self.x = x
        self.y = y

    def moved(self, d: int) -> Point:
        return Point(self.x + d, self.y - d)


def walk(p: Point, n: int) -> Point:
    for _ in range(n):
        p = p.moved(1)
    return p


p = walk(Point(0, 0), 1000)
print(p.x, p.y)
q = walk(Point(2**62 - 3, 3 - 2**62), 6)
print(q.x, q.y, q.x > 2**62)
