let targetUrl = '';
let generatedSuiteCode = '';
let generatedFilename = 'generated_tests.py';
let currentTestCases = [];
let prefersReducedMotion = false;

try {
    prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
} catch (_) {
    prefersReducedMotion = false;
}

function scrollToAgent() {
    const el = document.getElementById('agent-interface');
    if (el) {
        el.scrollIntoView({
            behavior: prefersReducedMotion ? 'auto' : 'smooth',
            block: 'center'
        });
    }
}

function toggleMenu() {
    document.getElementById('mobile-menu').classList.toggle('open');
    document.getElementById('hamburger').classList.toggle('open');
}

function closeMenu() {
    document.getElementById('mobile-menu').classList.remove('open');
    document.getElementById('hamburger').classList.remove('open');
}

function updateGenerateButtonState() {
    const functional = document.getElementById('test-functional').checked;
    const negative = document.getElementById('test-negative').checked;
    const genBtn = document.getElementById('generate-btn');
    genBtn.disabled = !(functional || negative);
}

function hostnameFromUrl(url) {
    try {
        return new URL(url).hostname || url;
    } catch (_) {
        return url.replace(/^https?:\/\//, '').split('/')[0] || url;
    }
}

function setBusy(isBusy) {
    const btn = document.getElementById('generate-btn');
    const label = document.getElementById('generate-btn-label');
    const icon = document.getElementById('generate-btn-icon');
    const status = document.getElementById('agent-status');
    const statusText = document.getElementById('agent-status-text');
    const idle = document.getElementById('agent-idle-copy');

    if (isBusy) {
        btn.disabled = true;
        label.textContent = 'Generating…';
        icon.className = 'fa-solid fa-circle-notch spinner';
        status.classList.remove('hidden');
        statusText.textContent = 'Analyzing the website and generating tests…';
        if (idle) idle.classList.add('hidden');
        setAgentError('');
    } else {
        label.textContent = 'Generate Automation Tests';
        icon.className = 'fa-solid fa-arrow-right';
        status.classList.add('hidden');
        if (idle) idle.classList.remove('hidden');
        updateGenerateButtonState();
    }
}

function showEmptyCodeState() {
    generatedSuiteCode = '';
    document.getElementById('code-empty').classList.remove('hidden');
    const viewer = document.getElementById('code-viewer');
    viewer.classList.add('hidden');
    viewer.replaceChildren();
    document.getElementById('copy-btn').disabled = true;
    document.getElementById('download-btn').disabled = true;
}

function setAgentError(message) {
    const el = document.getElementById('agent-error');
    if (!el) return;
    if (!message) {
        el.textContent = '';
        el.classList.add('hidden');
        return;
    }
    el.textContent = message;
    el.classList.remove('hidden');
}

function showCode(code, filename) {
    generatedSuiteCode = code || '';
    generatedFilename = filename || 'generated_tests.py';
    const empty = document.getElementById('code-empty');
    const viewer = document.getElementById('code-viewer');

    if (!generatedSuiteCode) {
        showEmptyCodeState();
        return;
    }

    empty.classList.add('hidden');
    viewer.classList.remove('hidden');
    viewer.replaceChildren();
    generatedSuiteCode.split('\n').forEach((sourceLine, index) => {
        const row = document.createElement('div');
        row.className = 'qa-code-row';

        const number = document.createElement('span');
        number.className = 'qa-code-number';
        number.textContent = String(index + 1);

        const text = document.createElement('span');
        text.className = 'qa-code-text';
        text.textContent = sourceLine;

        row.append(number, text);
        viewer.appendChild(row);
    });

    document.getElementById('copy-btn').disabled = false;
    document.getElementById('download-btn').disabled = false;

    const tabs = document.getElementById('file-tabs');
    tabs.replaceChildren();
    const tab = document.createElement('span');
    tab.className = 'file-tab active';
    const icon = document.createElement('i');
    icon.className = 'fa-brands fa-python';
    tab.appendChild(icon);
    tab.appendChild(document.createTextNode(' ' + (filename || 'generated_tests.py')));
    tabs.appendChild(tab);
}

function renderTests(tests) {
    const grid = document.getElementById('test-cases-grid');
    currentTestCases = Array.isArray(tests) ? tests : [];

    if (!currentTestCases.length) {
        grid.innerHTML = '<p class="empty-state" id="tests-empty">Generated tests will appear here.</p>';
        return;
    }

    grid.innerHTML = '';
    currentTestCases.forEach((tc) => {
        const card = document.createElement('div');
        card.className = 'tc-card';
        const type = (tc.type || '').toLowerCase();
        const typeBadge = type === 'negative'
            ? '<span class="badge negative">NEGATIVE</span>'
            : '<span class="badge functional">FUNCTIONAL</span>';
        const steps = Array.isArray(tc.steps)
            ? `<ol>${tc.steps.map((s) => `<li>${escapeHtml(s)}</li>`).join('')}</ol>`
            : '';

        card.innerHTML = `
            <div class="tc-header">
                <span class="tc-id">${escapeHtml(tc.id || '')}</span>
                <div class="tc-badges">${typeBadge}</div>
            </div>
            <div class="tc-title">${escapeHtml(tc.title || 'Untitled test')}</div>
            ${tc.description ? `<div class="tc-section"><h4>Description</h4><p>${escapeHtml(tc.description)}</p></div>` : ''}
            ${steps ? `<div class="tc-section"><h4>Steps</h4>${steps}</div>` : ''}
            ${tc.expected || tc.expected_result ? `<div class="tc-section"><h4>Expected</h4><p>${escapeHtml(tc.expected || tc.expected_result)}</p></div>` : ''}
        `;
        grid.appendChild(card);
    });
}

function escapeHtml(str) {
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

function showResultsShell(functional, negative) {
    const host = hostnameFromUrl(targetUrl);
    document.getElementById('meta-target').textContent = host;

    const typesEl = document.getElementById('meta-types');
    const badges = [];
    if (functional) badges.push('<span class="pill functional">Functional</span>');
    if (negative) badges.push('<span class="pill negative">Negative</span>');
    typesEl.innerHTML = badges.join('') || '—';
    document.getElementById('meta-test-count').textContent = '0';
    const warning = document.getElementById('generation-warning');
    warning.textContent = '';
    warning.className = 'agent-error hidden';

    showEmptyCodeState();
    renderTests([]);

    const results = document.getElementById('results-section');
    results.classList.remove('hidden');
    results.scrollIntoView({
        behavior: prefersReducedMotion ? 'auto' : 'smooth',
        block: 'start'
    });
}

/**
 * Apply real agent/API payload when available.
 * Expected optional shape: { code, filename, tests }
 */
function applyGenerationResult(payload) {
    if (!payload || typeof payload !== 'object') {
        showEmptyCodeState();
        renderTests([]);
        return;
    }

    if (payload.code) {
        showCode(payload.code, payload.filename);
    } else {
        showEmptyCodeState();
    }

    const tests = Array.isArray(payload.tests) ? payload.tests : [];
    renderTests(tests);
    document.getElementById('meta-test-count').textContent = String(tests.length);

    const summary = payload.summary || {};
    const ollamaError = summary.ollama_error;
    const notice = document.getElementById('generation-warning');
    if (notice) {
        notice.textContent = '';
        notice.className = 'agent-error hidden';
        if (payload.generation_source === 'rule_based_fallback') {
            notice.textContent = ollamaError
                ? `Ollama failed; rule-based fallback was used. ${ollamaError}`
                : 'No usable AI scenarios were returned; rule-based fallback was used.';
        } else if (ollamaError) {
            notice.textContent = `Ollama reported an error; results may be incomplete. ${ollamaError}`;
        } else if (summary.response_truncated) {
            notice.textContent = 'The Ollama response was truncated; generated results may be incomplete.';
        }
        if (notice.textContent) notice.classList.remove('hidden');
    }
}

async function startGeneration() {
    const urlInput = document.getElementById('website-url').value.trim();
    if (!urlInput) {
        alert('Please enter a website URL.');
        return;
    }

    const wantsFunctional = document.getElementById('test-functional').checked;
    const wantsNegative = document.getElementById('test-negative').checked;
    if (!wantsFunctional && !wantsNegative) return;

    targetUrl = urlInput;
    document.getElementById('results-section').classList.add('hidden');
    setBusy(true);

    const testTypes = [];
    if (wantsFunctional) testTypes.push('functional');
    if (wantsNegative) testTypes.push('negative');

    const controller = new AbortController();
    const abortTimer = setTimeout(() => controller.abort(), 210000);

    try {
        const response = await fetch('/api/generate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                url: urlInput,
                test_types: testTypes
            }),
            signal: controller.signal
        });

        let payload = null;
        try {
            payload = await response.json();
        } catch (_) {
            payload = null;
        }

        if (!response.ok) {
            const statusMessage = response.status === 429
                ? 'The generator is busy or this client reached its request limit. Please try again later.'
                : response.status === 413
                    ? 'The request is too large. Please shorten the website URL or request data.'
                    : 'Generation failed. Check the URL and that Ollama is running locally.';
            let message = (payload && payload.error)
                ? payload.error
                : statusMessage;
            const rejected = payload && payload.details && payload.details.rejected_reasons;
            if (rejected && Object.keys(rejected).length) {
                const reasons = Object.entries(rejected)
                    .map(([reason, count]) => `${reason}: ${count}`)
                    .join(', ');
                message += ` Validation rejections: ${reasons}.`;
            }
            setAgentError(message);
            return;
        }

        showResultsShell(wantsFunctional, wantsNegative);
        applyGenerationResult(payload);
    } catch (err) {
        if (err && err.name === 'AbortError') {
            setAgentError('Generation timed out. The local model may still be loading.');
        } else {
            setAgentError('Could not reach the local API. Is the Flask app running?');
        }
    } finally {
        clearTimeout(abortTimer);
        setBusy(false);
    }
}

function copyEditorCode() {
    if (!generatedSuiteCode) return;
    navigator.clipboard.writeText(generatedSuiteCode).then(() => {
        const btn = document.getElementById('copy-btn');
        const original = btn.innerHTML;
        btn.innerHTML = '<i class="fa-solid fa-check"></i> Copied';
        setTimeout(() => { btn.innerHTML = original; }, 2000);
    });
}

function downloadCode() {
    if (!generatedSuiteCode) return;
    const blob = new Blob([generatedSuiteCode], { type: 'text/x-python' });
    const objectUrl = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = objectUrl;
    a.download = generatedFilename || 'generated_tests.py';
    a.click();
    setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}

function initReveal() {
    const els = document.querySelectorAll('.reveal');
    if (prefersReducedMotion) {
        els.forEach((el) => el.classList.add('visible'));
        return;
    }
    const io = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
            if (entry.isIntersecting) {
                entry.target.classList.add('visible');
                io.unobserve(entry.target);
            }
        });
    }, { threshold: 0.12, rootMargin: '0px 0px -40px 0px' });
    els.forEach((el) => io.observe(el));
}

function initNavScroll() {
    const nav = document.getElementById('navbar');
    const onScroll = () => {
        nav.classList.toggle('scrolled', window.scrollY > 12);
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();
}

document.addEventListener('DOMContentLoaded', () => {
    updateGenerateButtonState();
    initReveal();
    initNavScroll();

    document.querySelectorAll('a[href^="#"]').forEach((anchor) => {
        anchor.addEventListener('click', (e) => {
            const id = anchor.getAttribute('href');
            if (id.length > 1) {
                const target = document.querySelector(id);
                if (target) {
                    e.preventDefault();
                    target.scrollIntoView({ behavior: prefersReducedMotion ? 'auto' : 'smooth' });
                    closeMenu();
                }
            }
        });
    });
});
