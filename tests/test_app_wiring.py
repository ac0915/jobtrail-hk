"""Test the real entrypoint in isolated interpreters without loading .env."""
import os
from pathlib import Path
import subprocess
import sys
import textwrap


def check_wiring(flag, enabled):
    env = os.environ.copy()
    env.pop('MULTI_USER_ENABLED', None)
    if flag is not None:
        env['MULTI_USER_ENABLED'] = flag
    code = textwrap.dedent('''
        from unittest.mock import patch
        with patch('dotenv.load_dotenv'):
            import main
        from fastapi.testclient import TestClient
        enabled = EXPECTED
        paths = main.app.openapi()['paths']
        for path in ('/auth/register', '/auth/login', '/auth/me', '/auth/logout'):
            assert (path in paths) == enabled, path
        assert '/jobs' in paths
        assert TestClient(main.app).get('/api-info').json()['multi_user_enabled'] is enabled
    ''').replace('EXPECTED', repr(enabled))
    result = subprocess.run(
        [sys.executable, '-c', code],
        cwd=Path(__file__).resolve().parents[1],
        env=env, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_default_mode_hides_auth_routes():
    check_wiring(None, False)


def test_disabled_mode_hides_auth_routes():
    check_wiring('false', False)


def test_enabled_mode_exposes_auth_routes():
    check_wiring('true', True)


def test_healthz_works_in_multi_user_mode():
    env = os.environ.copy()
    env['MULTI_USER_ENABLED'] = 'true'
    code = textwrap.dedent('''
        from unittest.mock import patch
        with patch('dotenv.load_dotenv'):
            import main
        from fastapi.testclient import TestClient
        response = TestClient(main.app).get('/healthz')
        assert response.status_code == 200
        assert response.json() == {'status': 'ok'}
    ''')
    result = subprocess.run(
        [sys.executable, '-c', code],
        cwd=Path(__file__).resolve().parents[1],
        env=env, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_auth_pages_do_not_depend_on_working_directory(tmp_path):
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env['PYTHONPATH'] = str(root)
    env['MULTI_USER_ENABLED'] = 'true'
    code = textwrap.dedent('''
        from unittest.mock import patch
        with patch('dotenv.load_dotenv'):
            import main
        from fastapi.testclient import TestClient
        client = TestClient(main.app)
        for path in ('/login', '/register'):
            response = client.get(path)
            assert response.status_code == 200, (path, response.status_code)
            assert 'auth-form' in response.text
    ''')
    result = subprocess.run(
        [sys.executable, '-c', code],
        cwd=tmp_path,
        env=env, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_dockerfile_starts_main_app():
    dockerfile = (Path(__file__).resolve().parents[1] / 'Dockerfile').read_text(encoding='utf-8')
    assert 'uvicorn main:app' in dockerfile
    assert 'uvicorn personal:app' not in dockerfile


def test_pwa_share_target_wiring():
    import json

    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / 'web' / 'manifest.webmanifest').read_text(encoding='utf-8'))
    assert manifest['share_target']['action'] == '/profile/my-jobs'
    assert manifest['share_target']['params'] == {
        'title': 'share_title', 'text': 'share_text', 'url': 'share_url',
    }
    assert {icon['sizes'] for icon in manifest['icons']} == {'192x192', '512x512'}
    # Install must work from the landing and auth pages too, not only the
    # jobs page, so every page that links the manifest registers the worker.
    for page in ('index.html', 'landing.html', 'auth.html'):
        html = (root / 'web' / page).read_text(encoding='utf-8')
        assert 'rel="manifest"' in html, page
        assert 'serviceWorker.register("/sw.js")' in html, page
    index = (root / 'web' / 'index.html').read_text(encoding='utf-8')
    # A short app share (title + link) keeps manual mode instead of
    # dropping it into the blocked server-fetch link flow.
    assert 'setMode("manual")' in index
    assert 'function parseSharedJob(shareTitle, shareText, shareUrl)' in index
    assert 'id="share-debug"' in index
    assert '$("job-title").focus()' in index


def _extract_parse_shared_job_js():
    index = (Path(__file__).resolve().parents[1] / 'web' / 'index.html').read_text(encoding='utf-8')
    start_marker = '    function parseSharedJob(shareTitle, shareText, shareUrl) {'
    end_marker = '\n    }\n\n    // PWA share target:'
    start = index.index(start_marker)
    end = index.index(end_marker, start) + len('\n    }')
    return index[start:end]


def test_pwa_share_target_parser():
    import json
    import shutil

    node = shutil.which('node')
    assert node, 'node is required to unit-test parseSharedJob'
    fn_js = _extract_parse_shared_job_js()

    cases = [
        # Real JobsDB app payload (user screenshot 2026-12-20):
        # share_text = 在 Jobsdb 上查看此職位：<title> 從 <company> 至 <url>
        (
            '我在 Jobsdb 上為你找到此職位',
            '在 Jobsdb 上查看此職位：Software Engineer (C / C++ Preferred) '
            '(Fresh Graduate / IANG Holder Is Welcome) 從 ASMPT Technology '
            'Hong Kong Limited 至 https://hk.jobsdb.com/job/91482013'
            '?tracking=SHR-AND-SharedJob-asia-1',
            '',
            {
                'mode': 'manual',
                'title': 'Software Engineer (C / C++ Preferred) '
                         '(Fresh Graduate / IANG Holder Is Welcome)',
                'company': 'ASMPT Technology Hong Kong Limited',
                'url': 'https://hk.jobsdb.com/job/91482013'
                       '?tracking=SHR-AND-SharedJob-asia-1',
                'isGenericOnly': False,
            },
        ),
        # Simulated payload
        (
            '我在 Jobsdb 上為你找到這份工作',
            'Application Developer (welcome fresh graduates) at ZKG International Limited',
            'https://hk.jobsdb.com/job/96018797?tracking=SHR-AND-SharedJob-asia-1',
            {
                'mode': 'manual',
                'title': 'Application Developer (welcome fresh graduates)',
                'company': 'ZKG International Limited',
                'url': 'https://hk.jobsdb.com/job/96018797?tracking=SHR-AND-SharedJob-asia-1',
                'isGenericOnly': False,
            },
        ),
        # TC generic sentence with colon + at + URL
        (
            '',
            '我在 Jobsdb 上為你找到這份工作：Application Developer (welcome fresh graduates) at ZKG International Limited https://hk.jobsdb.com/job/96018797',
            '',
            {
                'mode': 'manual',
                'title': 'Application Developer (welcome fresh graduates)',
                'company': 'ZKG International Limited',
                'url': 'https://hk.jobsdb.com/job/96018797',
                'isGenericOnly': False,
            },
        ),
        # TC generic sentence WITHOUT colon + at + URL
        (
            '我在 Jobsdb 上為你找到這份工作 Application Developer (welcome fresh graduates) at ZKG International Limited',
            'https://hk.jobsdb.com/job/96018797?tracking=SHR-AND-SharedJob-asia-1',
            '',
            {
                'mode': 'manual',
                'title': 'Application Developer (welcome fresh graduates)',
                'company': 'ZKG International Limited',
                'url': 'https://hk.jobsdb.com/job/96018797?tracking=SHR-AND-SharedJob-asia-1',
            },
        ),
        # TC generic sentence with dash separator
        (
            '',
            '我在 Jobsdb 上為你找到這份工作：Application Developer (welcome fresh graduates) - ZKG International Limited\nhttps://hk.jobsdb.com/job/96018797',
            '',
            {
                'mode': 'manual',
                'title': 'Application Developer (welcome fresh graduates)',
                'company': 'ZKG International Limited',
            },
        ),
        # TC generic sentence with pipe separator + trailing site suffix
        (
            '我在 Jobsdb 上為你找到這份工作！Application Developer | ZKG International Limited | JobsDB',
            'https://hk.jobsdb.com/job/96018797',
            '',
            {
                'mode': 'manual',
                'title': 'Application Developer',
                'company': 'ZKG International Limited',
            },
        ),
        # TC ideographic comma separator with company indicator (English & Chinese)
        (
            '我在 Jobsdb 上為你找到這份工作：Application Developer、ZKG International Limited',
            'https://hk.jobsdb.com/job/96018797',
            '',
            {
                'mode': 'manual',
                'title': 'Application Developer',
                'company': 'ZKG International Limited',
            },
        ),
        (
            '軟件工程師、ABC 有限公司',
            'https://hk.jobsdb.com/job/96018797',
            '',
            {
                'mode': 'manual',
                'title': '軟件工程師',
                'company': 'ABC 有限公司',
            },
        ),
        # Ideographic comma inside a job title without company indicator must NOT split
        (
            'Sales、Marketing Executive',
            'https://hk.jobsdb.com/job/96018797',
            '',
            {
                'mode': 'manual',
                'title': 'Sales、Marketing Executive',
                'company': '',
            },
        ),
        # Hyphenated title with spaced dash separator
        (
            'Front-end Developer - ZKG International Limited',
            'https://hk.jobsdb.com/job/96018797',
            '',
            {
                'mode': 'manual',
                'title': 'Front-end Developer',
                'company': 'ZKG International Limited',
            },
        ),
        # Multi-dash where last segment is a company
        (
            'Senior Full-Stack Developer - Fresh Grad - ZKG International Limited',
            'https://hk.jobsdb.com/job/96018797',
            '',
            {
                'mode': 'manual',
                'title': 'Senior Full-Stack Developer - Fresh Grad',
                'company': 'ZKG International Limited',
            },
        ),
        # "at" appearing inside the title (use last "at")
        (
            'Team Lead at Night at Acme Ltd',
            'https://hk.jobsdb.com/job/123',
            '',
            {
                'mode': 'manual',
                'title': 'Team Lead at Night',
                'company': 'Acme Ltd',
            },
        ),
        # Title & company on separate lines after generic intro (CRLF)
        (
            '',
            '我在 Jobsdb 上為你找到這份工作\r\nApplication Developer (welcome fresh graduates)\r\nZKG International Limited\r\nhttps://hk.jobsdb.com/job/96018797',
            '',
            {
                'mode': 'manual',
                'title': 'Application Developer (welcome fresh graduates)',
                'company': 'ZKG International Limited',
            },
        ),
        # Quotes wrapped around title and company
        (
            '',
            '我在 Jobsdb 上為你找到這份工作：「Application Developer (welcome fresh graduates) at ZKG International Limited」',
            'https://hk.jobsdb.com/job/96018797',
            {
                'mode': 'manual',
                'title': 'Application Developer (welcome fresh graduates)',
                'company': 'ZKG International Limited',
            },
        ),
        # Simplified Chinese with colon and without colon
        (
            '',
            '我在 JobsDB 上为你找到这份工作：软件工程师 - 阿里巴巴（香港）有限公司 https://hk.jobsdb.com/job/12345',
            '',
            {
                'mode': 'manual',
                'title': '软件工程师',
                'company': '阿里巴巴（香港）有限公司',
            },
        ),
        (
            '我在 JobsDB 上为你找到这个职位 软件工程师 | ABC 有限公司',
            'https://hk.jobsdb.com/job/12345',
            '',
            {
                'mode': 'manual',
                'title': '软件工程师',
                'company': 'ABC 有限公司',
            },
        ),
        (
            '我在 JobsDB 上为你找到这份工作',
            'https://hk.jobsdb.com/job/96018797?tracking=SHR-AND-SharedJob-asia-1',
            '',
            {
                'mode': 'manual',
                'title': '',
                'company': '',
                'isGenericOnly': True,
            },
        ),
        # English formats
        (
            '',
            'I found this job for you on JobsDB: Application Developer (welcome fresh graduates) at ZKG International Limited\nhttps://hk.jobsdb.com/job/96018797',
            '',
            {
                'mode': 'manual',
                'title': 'Application Developer (welcome fresh graduates)',
                'company': 'ZKG International Limited',
            },
        ),
        (
            'I found this job for you on JobsDB Application Developer at ZKG International Limited',
            'https://hk.jobsdb.com/job/96018797',
            '',
            {
                'mode': 'manual',
                'title': 'Application Developer',
                'company': 'ZKG International Limited',
            },
        ),
        (
            'Check out this job on JobsDB - Application Developer | ZKG International Limited',
            'https://hk.jobsdb.com/job/96018797',
            '',
            {
                'mode': 'manual',
                'title': 'Application Developer',
                'company': 'ZKG International Limited',
            },
        ),
        (
            'I found this job for you on JobsDB',
            'https://hk.jobsdb.com/job/96018797?tracking=SHR-AND-SharedJob-asia-1',
            '',
            {
                'mode': 'manual',
                'title': '',
                'company': '',
                'isGenericOnly': True,
            },
        ),
        # Generic sentence only + numeric URL: title MUST be empty, never generic sentence
        (
            '我在 Jobsdb 上為你找到這份工作',
            'https://hk.jobsdb.com/job/96018797?tracking=SHR-AND-SharedJob-asia-1',
            '',
            {
                'mode': 'manual',
                'title': '',
                'company': '',
                'url': 'https://hk.jobsdb.com/job/96018797?tracking=SHR-AND-SharedJob-asia-1',
                'isGenericOnly': True,
            },
        ),
        # Generic sentence with colon directly before URL
        (
            '',
            '我在 Jobsdb 上為你找到這份工作：https://hk.jobsdb.com/job/96018797。',
            '',
            {
                'mode': 'manual',
                'title': '',
                'company': '',
                'url': 'https://hk.jobsdb.com/job/96018797',
                'isGenericOnly': True,
            },
        ),
        # Alternate TC generic wording + CTA
        (
            '我在 Jobsdb 上為你找了一份工作。快來看看！',
            'https://hk.jobsdb.com/job/96018797',
            '',
            {
                'mode': 'manual',
                'title': '',
                'company': '',
                'isGenericOnly': True,
            },
        ),
        # Long tracking URL must NOT trigger paste mode
        (
            '我在 Jobsdb 上為你找到這份工作',
            'https://hk.jobsdb.com/job/96018797?' + ('tracking=SHR-AND-SharedJob-asia-1&' * 8),
            '',
            {
                'mode': 'manual',
                'title': '',
                'company': '',
                'isGenericOnly': True,
            },
        ),
        # Long non-URL job text routes to paste mode
        (
            'Application Developer',
            'Full job description. ' * 20,
            'https://hk.jobsdb.com/job/96018797',
            {
                'mode': 'paste',
                'url': 'https://hk.jobsdb.com/job/96018797',
            },
        ),
        # Title duplicated in share_text
        (
            'Application Developer',
            'Application Developer\nZKG International Limited\nhttps://hk.jobsdb.com/job/96018797',
            '',
            {
                'mode': 'manual',
                'title': 'Application Developer',
                'company': 'ZKG International Limited',
            },
        ),
        # Slug URL fallback when no text is provided
        (
            '',
            '',
            'https://hk.jobsdb.com/job/application-developer-96018797',
            {
                'mode': 'manual',
                'title': 'Application Developer',
                'company': '',
                'usedSlugFallback': True,
            },
        ),
        # Bare numeric URL with no text stays in link mode
        (
            '',
            '',
            'https://hk.jobsdb.com/job/96018797',
            {
                'mode': 'link',
                'title': '',
                'company': '',
                'url': 'https://hk.jobsdb.com/job/96018797',
            },
        ),
    ]

    script = fn_js + '\n' + textwrap.dedent('''
        const cases = JSON.parse(process.argv[1]);
        for (let i = 0; i < cases.length; i++) {
          const [t, x, u, expected] = cases[i];
          const got = parseSharedJob(t, x, u);
          for (const [k, v] of Object.entries(expected)) {
            if (got[k] !== v) {
              console.error(`Case ${i} failed for key "${k}":`, {input: {t, x, u}, expected, got});
              process.exit(1);
            }
          }
        }
    ''')
    result = subprocess.run(
        [node, '-e', script, json.dumps(cases, ensure_ascii=False)],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
