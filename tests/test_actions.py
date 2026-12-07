"""Document actions: template adoption, export writing, and dialog plumbing."""

from __future__ import annotations

import json
from pathlib import Path

import flet as ft

from flet_visual_builder.app_context import Workspace
from flet_visual_builder.services.session import ProjectSession
from flet_visual_builder.services.starter import starter_project
from flet_visual_builder.services.templates import TEMPLATES
from flet_visual_builder.ui.actions import FileActions
from tests.support.fake_page import FakePage


def make(tmp_path: Path) -> tuple[Workspace, FileActions, FakePage]:
    page = FakePage()
    ws = Workspace(page, starter_project(), session=ProjectSession(base=tmp_path))
    return ws, FileActions(ws), page


def test_export_writes_generated_python(tmp_path: Path) -> None:
    ws, actions, _ = make(tmp_path)
    target = tmp_path / "exported"
    actions._write_export(str(target))
    written = target.with_suffix(".py")
    assert written.exists()
    source = written.read_text(encoding="utf-8")
    assert "def main(page: ft.Page)" in source
    assert "ft.run(main)" in source


def test_apply_new_replaces_a_clean_document(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    template = next(t for t in TEMPLATES if t.id == "dashboard").builder()
    actions._apply_new(template)
    assert ws.project.name == template.name
    assert len(ws.project.nodes) == len(template.nodes)
    assert not any(isinstance(d, ft.AlertDialog) for d in page.dialogs)


def test_apply_new_asks_before_discarding_changes(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    ws.insert("Text", ws.project.root_ids[0], "controls", 0)  # marks the session dirty
    assert ws.session.dirty is True
    before = set(ws.project.nodes)
    template = next(t for t in TEMPLATES if t.id == "login").builder()

    actions._apply_new(template)

    assert len(page.dialogs) == 1, "a confirmation dialog should be shown"
    assert (
        set(ws.project.nodes) == before
    ), "document must not change before confirmation"


def test_new_document_opens_the_gallery(tmp_path: Path) -> None:
    _, actions, page = make(tmp_path)
    actions.new_document()
    assert len(page.dialogs) == 1
    assert page.dialogs[0].title.value == "New document"


def test_about_and_shortcuts_build(tmp_path: Path) -> None:
    _, actions, page = make(tmp_path)
    actions.about()
    actions.shortcuts()
    titles = [dialog.title.value for dialog in page.dialogs]
    assert titles == ["About Flet Visual Builder", "Keyboard shortcuts"]


def test_save_as_opens_the_in_app_dialog(tmp_path: Path) -> None:
    _, actions, page = make(tmp_path)
    actions.save_as()
    assert len(page.dialogs) == 1
    assert page.dialogs[0].title.value == "Save project"


def test_save_path_writes_the_document(tmp_path: Path) -> None:
    ws, actions, _ = make(tmp_path)
    target = tmp_path / "written.fvb.json"
    actions._save_path(target)
    assert target.exists()
    assert ws.session.path == target
    assert ws.session.dirty is False


def test_open_dialog_lists_recent_projects(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    project = tmp_path / "recent.fvb.json"
    ws.save_to(project)
    actions.open()
    dialog = page.dialogs[-1]
    assert dialog.title.value == "Open project"


def test_export_dialog_and_write(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    actions.export_code()
    assert page.dialogs[-1].title.value == "Export Python"
    target = tmp_path / "out.py"
    actions._export_path(target)
    assert target.read_text(encoding="utf-8").startswith(
        '"""Flet Visual Builder export'
    )


def _prompts(page: FakePage) -> list[ft.AlertDialog]:
    return [dialog for dialog in page.dialogs if isinstance(dialog, ft.AlertDialog)]


def _saved_template(tmp_path: Path, ws: Workspace, template_id: str) -> Path:
    project = next(t for t in TEMPLATES if t.id == template_id).builder()
    target = tmp_path / f"{template_id}.fvb.json"
    assert ws.repository.save(project, target).ok
    return target


def test_open_with_unsaved_changes_asks_before_discarding(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    target = _saved_template(tmp_path, ws, "login")
    ws.insert("Text", ws.project.root_ids[0], "controls", 0)  # marks the session dirty
    before = set(ws.project.nodes)

    actions._open_path(target)

    prompts = _prompts(page)
    assert len(prompts) == 1, "Open must ask before replacing a dirty document"
    assert prompts[0].title.value == "Discard unsaved changes?"
    assert set(ws.project.nodes) == before, "document must survive until Discard"
    assert ws.project.name == "Welcome"


def test_open_keep_editing_leaves_the_document_alone(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    target = _saved_template(tmp_path, ws, "login")
    ws.insert("Text", ws.project.root_ids[0], "controls", 0)
    before = set(ws.project.nodes)

    actions._open_path(target)
    page.dialogs[-1].actions[0].on_click(None)  # Keep editing

    assert set(ws.project.nodes) == before
    assert ws.session.path is None
    assert ws.session.dirty is True


def test_open_discard_replaces_the_document(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    target = _saved_template(tmp_path, ws, "login")
    ws.insert("Text", ws.project.root_ids[0], "controls", 0)

    actions._open_path(target)
    page.dialogs[-1].actions[1].on_click(None)  # Discard

    assert ws.project.name == "Login"
    assert ws.session.path == target.resolve()
    assert ws.session.dirty is False


def test_open_clean_document_skips_the_prompt(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    target = _saved_template(tmp_path, ws, "login")

    actions._open_path(target)

    assert _prompts(page) == []
    assert ws.project.name == "Login"


def test_export_refuses_to_replace_an_existing_file_silently(
    tmp_path: Path,
) -> None:
    ws, actions, page = make(tmp_path)
    target = tmp_path / "hand_edited.py"
    target.write_text("# edited outside the builder\n", encoding="utf-8")

    actions._export_path(target)

    prompts = _prompts(page)
    assert len(prompts) == 1, "Export must ask before overwriting a file"
    assert prompts[0].title.value == "Replace existing file?"
    assert target.read_text(encoding="utf-8") == "# edited outside the builder\n"


def test_export_replace_keeps_the_file_untouched(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    target = tmp_path / "hand_edited.py"
    target.write_text("# edited outside the builder\n", encoding="utf-8")

    actions._export_path(target)
    page.dialogs[-1].actions[0].on_click(None)  # Keep file

    assert target.read_text(encoding="utf-8") == "# edited outside the builder\n"


def test_export_replace_confirms_and_writes(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    target = tmp_path / "hand_edited.py"
    target.write_text("# edited outside the builder\n", encoding="utf-8")

    actions._export_path(target)
    page.dialogs[-1].actions[1].on_click(None)  # Replace

    source = target.read_text(encoding="utf-8")
    assert source.startswith('"""Flet Visual Builder export')
    assert "ft.run(main)" in source


def test_write_export_refuses_existing_files_without_the_prompt(
    tmp_path: Path,
) -> None:
    ws, actions, _ = make(tmp_path)
    target = tmp_path / "taken.py"
    target.write_text("# keep me\n", encoding="utf-8")

    assert actions._write_export(target) is False
    assert target.read_text(encoding="utf-8") == "# keep me\n"


def test_save_as_asks_before_replacing_another_project(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    target = tmp_path / "existing.fvb.json"
    target.write_text('{"keep": true}', encoding="utf-8")

    actions._save_path(tmp_path / "existing")  # Save adds the .fvb.json suffix

    prompts = _prompts(page)
    assert len(prompts) == 1, "Save As must ask before replacing another project"
    assert prompts[0].title.value == "Replace existing project?"
    assert target.read_text(encoding="utf-8") == '{"keep": true}'


def test_save_as_keep_file_leaves_the_other_project_alone(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    target = tmp_path / "existing.fvb.json"
    target.write_text('{"keep": true}', encoding="utf-8")

    actions._save_path(target)
    page.dialogs[-1].actions[0].on_click(None)  # Keep file

    assert target.read_text(encoding="utf-8") == '{"keep": true}'
    assert ws.session.path is None


def test_save_as_replace_writes_the_project(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    target = tmp_path / "existing.fvb.json"
    target.write_text('{"keep": true}', encoding="utf-8")

    actions._save_path(target)
    page.dialogs[-1].actions[1].on_click(None)  # Replace

    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["name"] == "Welcome"
    assert ws.session.path == target.resolve()
    assert ws.session.dirty is False


def test_save_as_to_the_current_file_does_not_prompt(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    target = tmp_path / "current.fvb.json"
    ws.save_to(target)
    ws.insert("Text", ws.project.root_ids[0], "controls", 0)

    actions._save_path(target)

    assert _prompts(page) == []
    assert ws.session.dirty is False


def test_close_with_unsaved_changes_asks_first(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    page.window.prevent_close = True  # installed by build()'s close guard
    ws.insert("Text", ws.project.root_ids[0], "controls", 0)
    before = set(ws.project.nodes)

    actions.close_window()

    prompts = _prompts(page)
    assert len(prompts) == 1, "closing must ask before dropping unsaved edits"
    assert prompts[0].title.value == "Discard unsaved changes?"
    assert prompts[0].actions[1].content == "Discard and close"
    assert set(ws.project.nodes) == before
    assert page.window.prevent_close is True
    assert "destroy" not in page.tasks


def test_close_keep_editing_keeps_the_window_open(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    page.window.prevent_close = True  # installed by build()'s close guard
    ws.insert("Text", ws.project.root_ids[0], "controls", 0)

    actions.close_window()
    page.dialogs[-1].actions[0].on_click(None)  # Keep editing

    assert page.window.prevent_close is True
    assert "destroy" not in page.tasks
    assert ws.session.dirty is True


def test_close_discard_drops_recovery_and_closes(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    ws.insert("Text", ws.project.root_ids[0], "controls", 0)
    ws.flush_autosave()
    assert ws.session.autosave_path.exists()

    actions.close_window()
    page.dialogs[-1].actions[1].on_click(None)  # Discard and close

    assert not ws.session.autosave_path.exists()
    assert page.window.prevent_close is False
    assert page.tasks[-1] == "destroy"


def test_close_clean_document_closes_and_keeps_recovery(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)

    actions.close_window()

    assert _prompts(page) == []
    assert page.window.prevent_close is False
    assert page.tasks[-1] == "destroy"
    assert ws.session.autosave_path.exists()


def test_late_session_close_cannot_restore_discarded_work(tmp_path: Path) -> None:
    ws, actions, page = make(tmp_path)
    ws.insert("Text", ws.project.root_ids[0], "controls", 0)

    actions.close_window()
    page.dialogs[-1].actions[1].on_click(None)  # Discard and close
    ws.flush_autosave()  # a session-close event arriving after the window is gone

    assert not ws.session.autosave_path.exists()
