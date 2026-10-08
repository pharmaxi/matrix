from pathlib import Path
import pytest
from scripts.build_portable_windows import build, copy_tree


def test_missing_frontend_stops_before_any_release_directory(tmp_path):
    output=tmp_path/'new-release'
    with pytest.raises(ValueError,match='frontend'):
        build(tmp_path,tmp_path,tmp_path/'missing-dist',output,'a'*40)
    assert not output.exists()


def test_missing_copy_directory_cannot_silently_create_incomplete_package(tmp_path):
    with pytest.raises(ValueError,match='missing'):
        copy_tree(tmp_path/'missing',tmp_path/'destination')
    assert not (tmp_path/'destination').exists()


def test_used_release_copy_is_never_overwritten(tmp_path):
    release=tmp_path/'used'; release.mkdir()
    saved=release/'personal.txt'; saved.write_text('SYNTHETIC personal fixture')
    with pytest.raises(ValueError,match='never overwrite'):
        build(tmp_path,tmp_path,tmp_path,release,'a'*40)
    assert saved.read_text()=='SYNTHETIC personal fixture'
