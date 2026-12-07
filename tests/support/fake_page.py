"""A tiny stand-in for :class:`flet.Page` for headless composition tests."""

from __future__ import annotations


class FakeWindow:
    def __init__(self) -> None:
        self.prevent_close = False
        self.on_event = None
        self.min_width = 0
        self.min_height = 0
        self.updates = 0

    def update(self) -> None:
        self.updates += 1

    async def destroy(self) -> None:
        pass

    async def close(self) -> None:
        pass


class FakePage:
    def __init__(self) -> None:
        self.title = ""
        self.padding = 0
        self.spacing = 0
        self.bgcolor = None
        self.theme = None
        self.theme_mode = None
        self.window = FakeWindow()
        self.controls: list[object] = []
        self.services: list[object] = []
        self.overlay: list[object] = []
        self.dialogs: list[object] = []
        self.on_keyboard_event = None
        self.on_close = None
        self.updates = 0
        self.tasks: list[str] = []

    def add(self, *controls: object) -> None:
        self.controls.extend(controls)

    def update(self) -> None:
        self.updates += 1

    def show_dialog(self, control: object) -> None:
        self.dialogs.append(control)

    def pop_dialog(self) -> None:
        if self.dialogs:
            self.dialogs.pop()

    def run_task(self, handler, *args, **kwargs):
        self.tasks.append(getattr(handler, "__name__", type(handler).__name__))
        return None
