"""Strict server counterpart for controlled-browser steps inside existing approved GUI workflows."""
import re
from urllib.parse import parse_qsl, urlsplit


def browser_url(value):
    if not isinstance(value, str) or not value or len(value) > 2000 or re.search(r'[\x00-\x1f]', value):
        raise ValueError('Exact HTTPS page URL required')
    url = urlsplit(value)
    if url.scheme != 'https' or not url.hostname or url.username or url.password:
        raise ValueError('Browser URL rejected')
    if any(re.fullmatch(r'access_token|refresh_token|password|secret|authorization', key, re.I) for key, _ in parse_qsl(url.query)):
        raise ValueError('Credential-bearing browser URL rejected')
    return (url.hostname.lower(), url.port or 443)


def validate_browser_step(step):
    keys = {'app', 'session_id', 'page_url', 'operation', 'selector', 'text', 'url', 'expected_selector', 'expected_text', 'after_url'}
    if set(step) - keys or step.get('app') != 'browser' or not isinstance(step.get('session_id'), str) or not re.fullmatch(r'[a-f0-9-]{36}', step['session_id']):
        raise ValueError('Invalid browser scope')
    operation = step.get('operation')
    if operation not in {'navigate', 'inspect', 'read', 'fill', 'click'}:
        raise ValueError('Invalid browser operation')
    origin = browser_url(step.get('page_url'))
    def selector(value):
        return isinstance(value, str) and bool(value.strip()) and len(value) <= 240 and not re.search(r'[\x00-\x1f]', value)
    if operation in {'read', 'fill', 'click'} and not selector(step.get('selector')):
        raise ValueError('Exact browser selector required')
    if operation == 'navigate':
        if browser_url(step.get('url')) != origin:
            raise ValueError('Navigation must remain in the approved origin')
    elif 'url' in step:
        raise ValueError('Unexpected browser navigation')
    if operation == 'fill':
        if not isinstance(step.get('text'), str) or len(step['text'].encode()) > 2000:
            raise ValueError('Bounded browser fill text required')
    elif 'text' in step:
        raise ValueError('Unexpected browser text')
    if operation == 'click':
        if not selector(step.get('expected_selector')) or not isinstance(step.get('expected_text'), str) or not 1 <= len(step['expected_text']) <= 500:
            raise ValueError('Click requires an explicit visible-text postcondition')
        if browser_url(step.get('after_url')) != origin:
            raise ValueError('Click must remain in the approved origin')
    elif {'after_url', 'expected_selector', 'expected_text'} & set(step):
        raise ValueError('Unexpected browser postcondition')
    if operation in {'navigate', 'inspect'} and 'selector' in step:
        raise ValueError('Unexpected browser selector')
    capabilities = {'device.commands.execute', 'device.screen.read'}
    if operation == 'fill':
        capabilities.add('device.keyboard.control')
    if operation in {'navigate', 'click'}:
        capabilities.add('device.pointer.control')
    return capabilities
