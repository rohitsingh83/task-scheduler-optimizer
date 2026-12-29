"""A binary heap, written by hand. The smallest item is always at index 0."""


class Heap:
    def __init__(self, items=()):
        self.a = list(items)
        for i in range(len(self.a) // 2 - 1, -1, -1):   # building this way is O(n)
            self._down(i)

    def __len__(self):
        return len(self.a)

    def push(self, item):
        self.a.append(item)
        i = len(self.a) - 1
        while i and self.a[i] < self.a[(i - 1) // 2]:    # climb while smaller than the parent
            parent = (i - 1) // 2
            self.a[i], self.a[parent] = self.a[parent], self.a[i]
            i = parent

    def pop(self):
        a = self.a
        a[0], a[-1] = a[-1], a[0]
        item = a.pop()
        if a:
            self._down(0)
        return item

    def _down(self, i):
        a, n = self.a, len(self.a)
        while True:
            small = i
            for child in (2 * i + 1, 2 * i + 2):
                if child < n and a[child] < a[small]:
                    small = child
            if small == i:
                return
            a[i], a[small] = a[small], a[i]
            i = small
