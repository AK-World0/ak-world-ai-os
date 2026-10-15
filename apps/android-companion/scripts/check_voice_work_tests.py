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
