"""What is in front of you: title, process and (on Windows) the rectangle."""


class Window:
    def __init__(self, title=None, process="", rect=None, locked=False):
        self.title, self.process, self.rect, self.locked = title, process, rect, locked
