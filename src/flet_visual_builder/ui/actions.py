"""Document actions that need the platform: open, save, export, new."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import flet as ft

from flet_visual_builder.app_context import Workspace
from flet_visual_builder.ui import dialogs, file_dialogs


class FileActions:
    """Thin command layer shared by the toolbar, menus, and shortcuts.

    File choice goes through in-app dialogs rather than a native picker: the
    native picker needs a desktop portal and hangs without one.
    """

    def __init__(self, ws: Workspace) -> None:
        self.ws = ws

    # ── files ─────────────────────────────────────────────────────────
    def open(self) -> None:
        session = self.ws.session
        self._show(
            file_dialogs.open_dialog(
                initial_path=str(
                    session.path or file_dialogs.suggested_path(self.ws.project.name)
                ),
                recents=session.recents(),
                on_confirm=self._open_path,
                on_close=self._close_dialog,
            )
        )

    def _open_path(self, path: Path) -> None:
        self._close_dialog()
        self._confirm_discard(lambda: self.ws.open_path(path))

    def save(self) -> None:
        if self.ws.session.path is None:
            self.save_as()
            return
        self.ws.save_to(self.ws.session.path)

    def save_as(self) -> None:
        self._show(
            file_dialogs.save_dialog(
                title="Save project",
                initial_path=str(
                    self.ws.session.path
                    or file_dialogs.suggested_path(self.ws.project.name)
                ),
                suffix=".fvb.json",
                confirm_label="Save",
                on_confirm=self._save_path,
                on_close=self._close_dialog,
            )
        )

    def _save_path(self, path: Path) -> None:
        self._close_dialog()
        target = self.ws.project_path(path)
        current = self.ws.session.path
        if target.exists() and target.resolve() != current:
            self._confirm_replace(
                target,
                title="Replace existing project?",
                message=(
                    f"{target} already exists. Saving replaces that project file, "
                    "including any changes made outside this builder."
                ),
                action=lambda: self.ws.save_to(target),
            )
            return
        self.ws.save_to(target)

    def export_code(self) -> None:
        if self.ws.artifact() is None:
            self.ws.toast("Nothing to export: fix the diagnostics first", "error")
            return
        self._show(
            file_dialogs.confirm_export_dialog(
                initial_path=file_dialogs.suggested_path(self.ws.project.name, ".py"),
                on_confirm=self._export_path,
                on_close=self._close_dialog,
            )
        )

    def _export_path(self, path: Path) -> None:
        self._close_dialog()
        target = self._export_target(path)
        if target.exists():
            self._confirm_replace(
                target,
                title="Replace existing file?",
                message=(
                    f"{target} already exists. Exporting replaces it, including "
                    "any changes made outside this builder."
                ),
                action=lambda: self._write_export(target, replace=True),
            )
            return
        self._write_export(target)

    def _export_target(self, raw_path: str | Path) -> Path:
        path = Path(raw_path).expanduser()
        if path.suffix != ".py":
            path = path.with_suffix(".py")
        return path

    def _write_export(self, raw_path: str | Path, *, replace: bool = False) -> bool:
        """Write the generated app, refusing to clobber an existing file.

        ``replace=True`` is only passed after the user approves the replace
        prompt. Without it the file is opened in "x" mode, so a file that
        appears between the existence check and the write is left alone too.
        """
        artifact = self.ws.artifact()
        if artifact is None:
            return False
        path = self._export_target(raw_path)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("w" if replace else "x", encoding="utf-8") as handle:
                handle.write(artifact.source)
        except FileExistsError:
            self.ws.toast(f"Export cancelled: {path.name} already exists", "warning")
            return False
        except OSError as exc:
            self.ws.toast(f"Could not export {path.name}: {exc}", "error")
            return False
        self.ws.toast(f"Exported {path.name}", "success")
        return True

    def _confirm_replace(
        self,
        target: Path,
        *,
        title: str,
        message: str,
        action: Callable[[], object],
        replace_label: str = "Replace",
    ) -> None:
        """Ask before a write replaces a file the user may have edited."""

        def replace(event: ft.ControlEvent) -> None:
            self._close_dialog()
            action()

        self._show(
            ft.AlertDialog(
                modal=True,
                title=ft.Text(title),
                content=ft.Text(message),
                actions=[
                    ft.TextButton("Keep file", on_click=lambda e: self._close_dialog()),
                    ft.TextButton(replace_label, on_click=replace),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
        )

    # ── dialogs ───────────────────────────────────────────────────────
    def new_document(self) -> None:
        """Open the template gallery; the current document is only replaced on choice."""
        self._show(dialogs.new_document_dialog(self._apply_new, self._close_dialog))

    def templates(self) -> None:
        self._show(dialogs.template_gallery_dialog(self._apply_new, self._close_dialog))

    def about(self) -> None:
        self._show(dialogs.about_dialog(self._close_dialog))

    def shortcuts(self) -> None:
        self._show(dialogs.shortcuts_dialog(self._close_dialog))

    def _show(self, dialog: ft.AlertDialog) -> None:
        try:
            self.ws.page.show_dialog(dialog)
        except Exception as exc:  # a dialog must never take the workspace down
            self.ws.toast(f"Could not open dialog: {exc}", "error")

    def _close_dialog(self) -> None:
        try:
            self.ws.page.pop_dialog()
        except Exception:
            pass

    def _apply_new(self, project) -> None:
        self._close_dialog()

        def replace_document() -> None:
            self.ws.new_document(project)
            self.ws.toast(f"Started from {project.name}", "success")

        self._confirm_discard(replace_document)

    def _confirm_discard(
        self,
        proceed: Callable[[], object],
        *,
        message: str = "The current document has changes that are not on disk.",
        discard_label: str = "Discard",
    ) -> None:
        """Run ``proceed``, first asking when the document is dirty.

        Shared by New, Open, and window close so every path that throws away
        the editor's contents asks through one prompt.
        """
        if not self.ws.session.dirty:
            proceed()
            return

        def discard(event: ft.ControlEvent) -> None:
            self._close_dialog()
            proceed()

        self._show(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Discard unsaved changes?"),
                content=ft.Text(message),
                actions=[
                    ft.TextButton(
                        "Keep editing", on_click=lambda e: self._close_dialog()
                    ),
                    ft.TextButton(discard_label, on_click=discard),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
        )

    # ── window ────────────────────────────────────────────────────────
    def close_window(self) -> None:
        """Handle the native close request; unsaved edits can still object."""
        if not self.ws.session.dirty:
            self._quit(keep_recovery=True)
            return
        self._confirm_discard(
            lambda: self._quit(keep_recovery=False),
            message=(
                "The current document has changes that are not on disk. "
                "Closing now discards them."
            ),
            discard_label="Discard and close",
        )

    def _quit(self, *, keep_recovery: bool) -> None:
        try:
            self.ws.close(autosave=keep_recovery)
        except Exception:
            pass
        window = getattr(self.ws.page, "window", None)
        if window is None:
            return
        try:
            window.prevent_close = False
            window.update()
        except Exception:
            pass
        try:
            self.ws.page.run_task(window.destroy)
        except Exception:
            pass
