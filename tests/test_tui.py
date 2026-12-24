import asyncio
import json

from textual.widgets import DataTable, Input, Select, Static

from uvlo_ovp.tui import Designer


def test_terminal_workflow(tmp_path):
    async def scenario():
        app = Designer()
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            await app.workers.wait_for_complete()
            assert app.query_one("#results", DataTable).row_count == 20
            await pilot.press("f5")
            await app.workers.wait_for_complete()
            await pilot.pause()
            table = app.query_one("#results", DataTable)
            assert table.row_count == 20
            screen = "\n".join(line.text for line in app.screen._compositor.render_strips())
            assert "OVP FALL" in screen and "Compare" in screen.splitlines()[-1]
            await pilot.press("space")
            assert "Pin #1" in str(app.query_one("#table_title").content)
            await pilot.press("down")
            assert table.cursor_row == 1
            await pilot.press("f7")
            graph = str(app.screen.query_one("#detail", Static).content)
            assert "Recovery" in graph and "UVLO FALL" in graph
            assert "●" in graph and "OVP RISE" in graph and "35.000" in graph
            await pilot.press("f7", "f8")
            comparison = str(app.screen.query_one("#detail", Static).content)
            assert "Pinned #1" in comparison and "Active #2" in comparison
            assert "UVLO error" in comparison and "OVP FALL max" in comparison
            await pilot.press("right", "escape")
            assert table.cursor_row == 2
            assert "UVLO" in str(app.query_one("#analysis", Static).content)
            await pilot.press("f6")
            target = tmp_path / "results.json"
            app.screen.query_one("#path", Input).value = str(target)
            await pilot.press("enter")
            assert len(json.loads(target.read_text(encoding="utf8"))[0]["results"]) == 20
            await pilot.press("f3")
            app.screen.query_one("#path", Input).value = "~__uvlo_unknown_user__/missing.json"
            await pilot.press("enter")
            assert app.query_one("#status").has_class("problem")
            assert table.row_count == 20
            app.query_one("#uvlo", Input).value = "oops"
            await pilot.press("f5")
            assert "uvlo" in str(app.query_one("#status", Static).content).lower()
            assert table.row_count == 0 and app.pinned is None
            await pilot.resize_terminal(124, 38)
            await pilot.press("f1")
            assert app.query_one("#help_view").display
            await pilot.press("escape")
            assert app.query_one("#workspace").display
            assert app.focused is app.nav
            await pilot.press("right")
            assert app.nav.active == "evaluate"

    asyncio.run(scenario())


def test_profile_and_cancel(tmp_path):
    from uvlo_ovp import storage
    from uvlo_ovp.models import Design
    from uvlo_ovp.profiles import DEFAULT

    async def scenario():
        app = Designer()
        async with app.run_test(size=(120, 36)) as pilot:
            assert app.query("#devices") and not app.query("#profiles")
            await pilot.click("#devices")
            await pilot.pause()
            assert app.query_one("#devices_view").display
            assert len(app.query("#devices_view Input")) >= 19
            assert not app.query_one("#editor").display
            await pilot.click("#duplicate")
            assert app.query_one("#editor").display
            app.query_one("#name", Input).value = "Bench"
            app.query_one("#uvlo_leak_typ", Input).value = "0.008"
            app.query_one("#uvlo_fall_typ", Input).value = "1.12"
            await pilot.press("f4")
            target = tmp_path / "bench.json"
            app.screen.query_one("#path", Input).value = str(target)
            await pilot.press("enter")
            assert storage.load_profile(target).uvlo_fall.typ == 1.12
            assert storage.load_profile(target).uvlo_leak.typ == 8e-9
            await pilot.click("#apply_profile")
            assert app.profile.name == "Bench" and DEFAULT.uvlo_fall.typ == 1.17
            assert not app.query("#batch") and not app.query("#csv_path")
            await pilot.pause()
            app.action_calculate()
            assert app.calculation is not None
            app.action_cancel()
            await pilot.pause()
            assert app.report is None and "cancelled" in str(app.query_one("#status").content)
            await pilot.press("f5")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert app.table.row_count == 20
            assert app.report.design.profile.name == "Bench"
            design = Design(app.profile, i_min=57.6e-6, tolerance=0.0007)
            saved = tmp_path / "design.json"
            storage.save(saved, design)
            await pilot.press("f3")
            app.screen.query_one("#path", Input).value = str(saved)
            await pilot.press("enter")
            assert app.form.read(app.mode(), app.profile) == design

    asyncio.run(scenario())


def test_select_device_and_edges():
    async def scenario():
        app = Designer()
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            await app.workers.wait_for_complete()
            assert app.query("#model") and app.query("#uvlo_edge")
            await pilot.click("#devices")
            app.query_one("#model", Select).value = "tps3701"
            await pilot.pause()
            assert "SBVS240C" in str(app.query_one("#spec", Static).content)
            await pilot.click("#apply_profile")
            assert app.profile.name == "TPS3701" and app.report is None
            assert app.focused is app.query_one("#uvlo")
            assert app.query_one("#vdd").parent.display
            assert app.query_one("#ovp_max").disabled
            app.query_one("#vdd", Input).value = "5"
            app.query_one("#uvlo_edge", Select).value = "rising"
            app.query_one("#ovp_edge", Select).value = "falling"
            await pilot.pause()
            await pilot.press("f5")
            await app.workers.wait_for_complete()
            await pilot.pause()
            d = app.report.design
            assert d.edges == ("uvlo_rise", "ovp_fall") and d.vdd == 5
            result = app.report.results[0]
            assert f"{result.uvlo_rise.typ:.3f}" in app.table.get_row_at(0)
            assert f"{result.ovp_fall.typ:.3f}" in app.table.get_row_at(0)
            circuit = str(app.query_one("#circuit", Static).content)
            assert "INA" in circuit and "VMON" in circuit
            assert "Estimated" in str(app.query_one("#device").content)

    asyncio.run(scenario())
