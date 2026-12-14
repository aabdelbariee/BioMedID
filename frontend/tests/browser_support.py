"""Outils Playwright pour les scénarios synthétiques de la Mission 06."""
import os
from pathlib import Path

import pytest


def browser_engine(runtime):
    return runtime[os.getenv("BIOMED_BROWSER", "chromium")]


def setup_checks(page):
    if axe_path := os.getenv("BIOMED_AXE_PATH"):
        page.add_init_script(path=axe_path)


def click(scope, label):
    scope.get_by_role("button", name=label, exact=True).click()


def capture(page, name):
    page.mouse.move(0, 0)
    page.evaluate("document.fonts.ready")
    # Évaluer les contrastes une fois les transitions d'entrée terminées.
    page.evaluate("""Promise.allSettled(document.getAnimations()
        .filter(a => a.effect.getComputedTiming().iterations !== Infinity)
        .map(a => a.finished))""")
    if os.getenv("BIOMED_AXE_PATH"):
        violations = page.evaluate("""async () => (await axe.run(document, {
            runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']}
        })).violations.map(({id, nodes}) => [id, nodes.slice(0, 3).map(
            n => [n.target, n.failureSummary])])""")
        if violations:
            pytest.fail(f"{name} — {violations}")
    folder = os.getenv("BIOMED_SCREENSHOT_DIR")
    if folder:
        page.screenshot(path=Path(folder) / (name + ".png"), animations="disabled", full_page=True)
