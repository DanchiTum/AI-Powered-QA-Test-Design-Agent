from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]


def test_code_viewer_rows_preserve_source_and_scroll_correctly():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 900, "height": 700})
        page.set_content(
            """
            <section id="results-section">
              <div class="section-wrap">
                <div class="code-editor">
                  <div class="editor-toolbar"><div id="file-tabs"></div>
                    <button id="copy-btn"></button><button id="download-btn"></button>
                  </div>
                  <div class="editor-body" id="editor-body">
                    <div class="code-empty" id="code-empty"></div>
                    <div class="qa-code-viewer hidden" id="code-viewer"></div>
                  </div>
                </div>
              </div>
            </section>
            """
        )
        page.add_style_tag(path=str(ROOT / "static" / "css" / "style.css"))
        page.add_script_tag(path=str(ROOT / "static" / "js" / "script.js"))

        for line_count in (20, 50, 500):
            source_lines = [f"value_{index} = {index}" for index in range(line_count)]
            source_lines[2] = ""
            source_lines[4] = "    indented = True"
            source_lines[5] = "long_value = '" + ("x" * 400) + "'"
            source = "\n".join(source_lines)
            page.evaluate(
                "({source}) => showCode(source, 'sample.py')",
                {"source": source},
            )

            result = page.locator("#code-viewer").evaluate(
                """viewer => {
                    const rows = [...viewer.querySelectorAll('.qa-code-row')];
                    const numbers = rows.map(row => row.querySelector('.qa-code-number'));
                    const text = rows.map(row => row.querySelector('.qa-code-text'));
                    const firstRange = document.createRange();
                    firstRange.selectNodeContents(text[0]);
                    return {
                        rowCount: rows.length,
                        labels: numbers.map(node => node.textContent),
                        text: text.map(node => node.textContent),
                        numberX: numbers.map(node => node.getBoundingClientRect().x),
                        numberY: numbers.map(node => node.getBoundingClientRect().y),
                        numberWidth: numbers[0].getBoundingClientRect().width,
                        rowHeight: rows[0].getBoundingClientRect().height,
                        textColumnX: text[0].getBoundingClientRect().x,
                        firstTextX: firstRange.getBoundingClientRect().x,
                        viewerLeft: viewer.getBoundingClientRect().left,
                        horizontalOverflow: viewer.scrollWidth > viewer.clientWidth,
                        verticalOverflow: viewer.scrollHeight > viewer.clientHeight,
                        hasLegacyGutter: Boolean(document.querySelector('.line-numbers'))
                    };
                }"""
            )

            assert result["rowCount"] == line_count
            assert result["labels"] == [str(index) for index in range(1, line_count + 1)]
            assert result["text"] == source_lines
            assert len(set(result["numberX"])) == 1
            assert result["numberWidth"] == 52
            assert result["rowHeight"] == 24
            assert result["textColumnX"] - result["numberX"][0] == 52
            assert result["firstTextX"] - result["viewerLeft"] == 68
            assert result["horizontalOverflow"]
            assert result["verticalOverflow"] is (line_count > 20)
            assert not result["hasLegacyGutter"]
            assert all(
                abs((result["numberY"][index] - result["numberY"][index - 1]) - 24) < 0.1
                for index in range(1, line_count)
            )

            copied = page.evaluate(
                """async source => {
                    Object.defineProperty(navigator, 'clipboard', {
                        configurable: true,
                        value: { writeText: async text => { window.copiedSource = text; } }
                    });
                    copyEditorCode();
                    await new Promise(resolve => setTimeout(resolve, 0));
                    return window.copiedSource;
                }""",
                source,
            )
            assert copied == source

            downloaded = page.evaluate(
                """async () => {
                    URL.createObjectURL = blob => {
                        window.downloadBlob = blob;
                        return 'blob:generated-test';
                    };
                    URL.revokeObjectURL = () => {};
                    downloadCode();
                    return window.downloadBlob.text();
                }"""
            )
            assert downloaded == source

        browser.close()


def test_simplified_interface_has_only_basic_generation_controls(client):
    response = client.get("/")
    page = BeautifulSoup(response.data, "html.parser")
    agent = page.select_one("#agent-interface")
    results = page.select_one("#results-section")

    assert agent is not None
    assert agent.select_one("#website-url") is not None
    assert agent.select_one("#test-functional") is not None
    assert agent.select_one("#test-negative") is not None
    assert agent.select_one("#generate-btn") is not None
    assert len(agent.select("input")) == 3
    assert agent.select("select, textarea, details") == []
    assert page.select_one("#generation-mode") is None
    assert page.select_one("#test-requirements") is None
    assert page.select_one("#success-url") is None
    assert page.select_one("#success-indicator") is None
    assert page.select_one("#error-indicators") is None

    assert results is not None
    assert results.select_one("#meta-target") is not None
    assert results.select_one("#meta-types") is not None
    assert results.select_one("#meta-test-count") is not None
    assert results.select_one("#meta-generation") is None
    assert results.select_one("#meta-model") is None
    assert results.select_one("#generation-summary") is None
    assert results.select_one("#code-viewer") is not None
    assert results.select_one("#copy-btn") is not None
    assert results.select_one("#download-btn") is not None
    assert results.select_one("#test-cases-grid") is not None


def test_results_show_test_count_and_real_failures_but_hide_origins_and_diagnostics():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(
            """
            <div id="code-empty"></div>
            <div id="code-viewer"></div>
            <div id="file-tabs"></div>
            <button id="copy-btn"></button>
            <button id="download-btn"></button>
            <div id="test-cases-grid"></div>
            <span id="meta-test-count"></span>
            <p id="generation-warning" class="hidden"></p>
            """
        )
        page.add_script_tag(path=str(ROOT / "static" / "js" / "script.js"))
        page.evaluate(
            """() => applyGenerationResult({
                code: 'from playwright.sync_api import Page, expect\\\\n',
                filename: 'generated_tests.py',
                generation_source: 'rule_based_fallback',
                model: null,
                duration_seconds: 1.25,
                summary: {
                    fallback_reason: 'Ollama is unavailable.',
                    ollama_error: 'Ollama is unavailable.'
                },
                tests: [
                    {id: 'TC-001', type: 'functional', title: 'AI case', origin: 'ai'},
                    {id: 'TC-002', type: 'functional', title: 'Fallback case', origin: 'rule_based_fallback'},
                    {id: 'TC-003', type: 'negative', title: 'Hybrid case', origin: 'hybrid'}
                ]
            })"""
        )

        assert page.locator("#meta-test-count").text_content() == "3"
        assert "Ollama failed; rule-based fallback was used." in page.locator(
            "#generation-warning"
        ).text_content()
        assert page.locator(".generation-origin").count() == 0
        assert page.locator("#meta-model").count() == 0
        assert page.locator("#meta-generation").count() == 0
        page.evaluate(
            """() => applyGenerationResult({
                generation_source: 'hybrid',
                duration_seconds: 2,
                summary: {accepted_ai_scenarios: 2, rule_based_scenarios: 1, total: 3},
                tests: [
                    {id: 'TC-001', type: 'functional', title: 'Mixed case', origin: 'hybrid'},
                    {id: 'TC-002', type: 'negative', title: 'Second case', origin: 'ai'}
                ]
            })"""
        )
        assert page.locator("#meta-test-count").text_content() == "2"
        assert "hidden" in page.locator("#generation-warning").get_attribute("class")
        page.evaluate(
            """() => applyGenerationResult({
                generation_source: 'ai',
                summary: {response_truncated: true},
                tests: [{id: 'TC-001', type: 'functional', title: 'Partial case'}]
            })"""
        )
        assert "incomplete" in page.locator("#generation-warning").text_content()
        browser.close()


def test_generation_displays_rate_limit_errors_without_changing_the_ui():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(
            """
            <input id="website-url" value="https://example.com">
            <input id="test-functional" type="checkbox" checked>
            <input id="test-negative" type="checkbox">
            <button id="generate-btn"></button>
            <span id="generate-btn-label"></span>
            <i id="generate-btn-icon"></i>
            <div id="agent-status" class="hidden"></div>
            <span id="agent-status-text"></span>
            <div id="agent-idle-copy"></div>
            <div id="agent-error" class="hidden"></div>
            <div id="results-section"></div>
            """
        )
        page.add_script_tag(path=str(ROOT / "static" / "js" / "script.js"))
        message = page.evaluate(
            """async () => {
                window.fetch = async () => new Response('', {status: 429});
                await startGeneration();
                return document.getElementById('agent-error').textContent;
            }"""
        )
        assert "busy or this client reached its request limit" in message
        browser.close()
