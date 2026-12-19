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
    # A short app share (title + link) keeps the title in manual mode
    # instead of dropping it into the blocked server-fetch link flow.
    assert 'setMode("manual")' in index
    # JobsDB app share text prefix is stripped and title/company split.
    assert '我在\\s*Jobsdb\\s*上為你找到' in index
    assert '$("job-company").value = atMatch[2]' in index
