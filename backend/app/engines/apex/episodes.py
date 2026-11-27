"""Causal opportunity onset tracking, independent of admission outcomes."""

class Episodes:
    def __init__(self):
        self.active = set()

    def clear(self):
        self.active.clear()

    def discard(self, token):
        self.active.discard(token)

    def observe(self, token, eligible):
        if type(eligible) is not bool:
            raise ValueError("explicit eligibility required")
        if not eligible:
            self.discard(token)
            return False
        onset = token not in self.active
        self.active.add(token)
        return onset
