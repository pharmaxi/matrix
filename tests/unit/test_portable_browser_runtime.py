from browser_runtime import browser_launch_options
import pytest


def test_default_application_options_are_preserved(monkeypatch):
    monkeypatch.delenv('MATRIX_PORTABLE_MODE',raising=False)
    options={'channel':'msedge','headless':True,'args':['--no-sandbox','--disable-dev-shm-usage']}
    assert browser_launch_options(**options)==options


def test_portable_bundled_browser_keeps_sandbox_and_site_security(monkeypatch):
    monkeypatch.setenv('MATRIX_PORTABLE_MODE','1')
    monkeypatch.setenv('MATRIX_BROWSER_CHANNEL','chromium')
    args=['--no-sandbox','--disable-setuid-sandbox','--disable-web-security',
          '--ignore-certificate-errors','--disable-features=IsolateOrigins,site-per-process','--window-size=1280,720']
    result=browser_launch_options(channel='msedge',headless=True,args=args)
    assert 'channel' not in result and result['chromium_sandbox'] is True
    assert result['args']==['--window-size=1280,720']
    assert args[0]=='--no-sandbox'


def test_portable_rejects_unrecognized_browser_channel(monkeypatch):
    monkeypatch.setenv('MATRIX_PORTABLE_MODE','1'); monkeypatch.setenv('MATRIX_BROWSER_CHANNEL','../external')
    with pytest.raises(ValueError): browser_launch_options()
