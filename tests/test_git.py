import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from actions import git


def test_ssl_verify_defaults_to_true_when_unset():
    """no GIT config at all -> verification stays on, no options emitted"""
    git.app.config['GIT'] = {}
    assert git._git_ssl_options('ansible') == []


def test_global_ssl_verify_false_disables_verification():
    git.app.config['GIT'] = {
        'ssl_verify': False,
        'ansible': {}
    }
    assert git._git_ssl_options('ansible') == ['-c', 'http.sslVerify=false']


def test_per_repo_ssl_verify_overrides_global():
    git.app.config['GIT'] = {
        'ssl_verify': True,
        'ansible': {'ssl_verify': False}
    }
    assert git._git_ssl_options('ansible') == ['-c', 'http.sslVerify=false']


def test_per_repo_ssl_verify_true_overrides_global_false():
    git.app.config['GIT'] = {
        'ssl_verify': False,
        'ansible': {'ssl_verify': True}
    }
    # verification enabled for this repo, no ca_info set -> no options
    assert git._git_ssl_options('ansible') == []


def test_global_ca_info_used_when_verification_enabled():
    git.app.config['GIT'] = {
        'ssl_ca_info': '/etc/ssl/certs/custom-ca.pem',
        'ansible': {}
    }
    assert git._git_ssl_options('ansible') == ['-c', 'http.sslCAInfo=/etc/ssl/certs/custom-ca.pem']


def test_per_repo_ca_info_overrides_global_ca_info():
    git.app.config['GIT'] = {
        'ssl_ca_info': '/etc/ssl/certs/global-ca.pem',
        'ansible': {'ssl_ca_info': '/etc/ssl/certs/repo-ca.pem'}
    }
    assert git._git_ssl_options('ansible') == ['-c', 'http.sslCAInfo=/etc/ssl/certs/repo-ca.pem']


def test_ssl_verify_false_wins_over_ca_info():
    """when verification is disabled, ca_info is irrelevant"""
    git.app.config['GIT'] = {
        'ssl_verify': False,
        'ssl_ca_info': '/etc/ssl/certs/custom-ca.pem',
        'ansible': {}
    }
    assert git._git_ssl_options('ansible') == ['-c', 'http.sslVerify=false']


def test_unknown_repo_falls_back_to_global_settings():
    git.app.config['GIT'] = {
        'ssl_verify': False
    }
    assert git._git_ssl_options('does-not-exist') == ['-c', 'http.sslVerify=false']
