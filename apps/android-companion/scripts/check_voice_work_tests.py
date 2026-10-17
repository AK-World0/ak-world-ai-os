"""Require actual JVM voice-work test execution, never infer it from APK compilation."""
import json
from pathlib import Path
from xml.etree import ElementTree

report = Path('app/build/test-results/testDebugUnitTest/TEST-com.akworld.companion.voice.VoiceWorkCoordinatorTest.xml')
if not report.is_file():
    raise SystemExit('Android voice orchestration test report missing')
root = ElementTree.parse(report).getroot()
counts = {key: int(root.attrib.get(key, '0')) for key in ('tests', 'failures', 'errors', 'skipped')}
if counts['tests'] < 1 or any(counts[key] for key in ('failures', 'errors', 'skipped')):
    raise SystemExit('Android voice orchestration tests did not all pass: ' + json.dumps(counts))
print('ANDROID_VOICE_WORK_TESTS=' + json.dumps(counts, sort_keys=True))

wake_report = report.with_name('TEST-com.akworld.companion.voice.VoiceWakeGateTest.xml')
if not wake_report.is_file():
    raise SystemExit('Android wake-name regression test report missing')
wake = ElementTree.parse(wake_report).getroot()
wake_counts = {key: int(wake.attrib.get(key, '0')) for key in ('tests', 'failures', 'errors', 'skipped')}
if wake_counts['tests'] < 3 or any(wake_counts[key] for key in ('failures', 'errors', 'skipped')):
    raise SystemExit('Android wake-name regression tests did not all pass: ' + json.dumps(wake_counts))
print('ANDROID_WAKE_GATE_TESTS=' + json.dumps(wake_counts, sort_keys=True))

stream_report = report.with_name('TEST-com.akworld.companion.voice.VoiceStreamProtocolTest.xml')
if not stream_report.is_file():
    raise SystemExit('Android streaming protocol test report missing')
stream = ElementTree.parse(stream_report).getroot()
stream_counts = {key: int(stream.attrib.get(key, '0')) for key in ('tests', 'failures', 'errors', 'skipped')}
if stream_counts['tests'] < 13 or any(stream_counts[key] for key in ('failures', 'errors', 'skipped')):
    raise SystemExit('Android streaming protocol tests did not all pass: ' + json.dumps(stream_counts))
print('ANDROID_STREAM_PROTOCOL_TESTS=' + json.dumps(stream_counts, sort_keys=True))
