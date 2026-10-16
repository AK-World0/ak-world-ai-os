"""Prepare an exact-source companion candidate without shared database/routing writes."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tarfile
import time
from urllib.parse import urlsplit

SOURCE = 'ed0db86d5e2bf31fd22f11060f4a1c1fd12be82a'
REPO = '/opt/ak-world-ai-os/current'
ORIGINAL = 'ak-world-ai-os-staging-api-1'
CANDIDATE = 'ak-companion-api-candidate-3a316e3'
PROXY = 'ak-world-ai-os-staging-proxy-1'
BASELINE = 'sha256:03f220efeb58d91aca617472f3ff8d0150bd41429544f20e37aac1545c67e666'
CHECKOUT = '35884aa2830d8331a30e2572a9fbd0528e202a25'
BRANCH = 'feature/executive-companion-completion-checkpoint-20261015'


def run(args, timeout=60):
    result = subprocess.run(args, capture_output=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError('Command failed; diagnostic output withheld')
    return result.stdout


def inspect(name):
    return json.loads(run(['docker', 'inspect', name]))[0]


def git(*args):
    return run(['sudo', '-Hu', 'akadmin', 'env', 'GIT_TERMINAL_PROMPT=0',
                'git', '-C', REPO, *args], timeout=180)


def environment(container):
    values = {}
    for item in container['Config'].get('Env', []):
        key, separator, value = item.partition('=')
        if not separator or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', key):
            raise ValueError('Invalid runtime environment format')
        if '\n' in value or '\r' in value or '\x00' in value:
            raise ValueError('Multiline runtime environment needs protected review')
        values[key] = value
    return values


def database_target(values):
    parsed = urlsplit(values.get('DATABASE_URL', ''))
    if not parsed.hostname or not parsed.path.strip('/'):
        raise ValueError('Database target unavailable')
    return parsed.hostname.lower(), parsed.port or 5432, parsed.path


def unchanged(before, after):
    return (before['Id'], before['Image'], before['State']['StartedAt']) == (
        after['Id'], after['Image'], after['State']['StartedAt'])


def main():
    os.umask(0o077)
    if os.geteuid() != 0 or socket.gethostname() != 'srv1909543':
        raise ValueError('Expected existing owner VPS root terminal')
    before = {name: inspect(name) for name in (ORIGINAL, CANDIDATE, PROXY)}
    if before[ORIGINAL]['Image'] != BASELINE:
        raise ValueError('Original API baseline changed; no deployment attempted')
    old = before[CANDIDATE]
    if not old['State']['Running'] or old['Config'].get('Labels', {}).get('ak.source') != '3a316e301cc09c113183340d37397738fecd0578':
        raise ValueError('Existing candidate identity/state changed')
    if git('rev-parse', 'HEAD').decode().strip() != CHECKOUT or git('status', '--porcelain').strip():
        raise ValueError('Protected checkout baseline changed')
    if shutil.disk_usage('/opt/ak-world-ai-os').free < 7 * 1024 ** 3:
        raise ValueError('Insufficient free space for reversible candidate build')
    edge = Path('/opt/ak-shared-edge/Caddyfile')
    edge_hash = hashlib.sha256(edge.read_bytes()).hexdigest()
    env = environment(old)
    shared_target = database_target(env) == database_target(environment(before[ORIGINAL]))
    common_networks = set(old['NetworkSettings']['Networks']) & set(before[ORIGINAL]['NetworkSettings']['Networks'])
    # Distinct names alone do not establish safe isolation. Never migrate from this script.
    isolation = 'SHARED' if shared_target and common_networks else 'UNVERIFIED'
    folder = Path('/home/akadmin/AK_COMPANION_PREPARED_ed0db86')
    if folder.exists():
        raise ValueError('Preparation folder already exists; nothing overwritten')
    folder.mkdir(mode=0o700)
    (folder / 'baseline.private.json').write_text(json.dumps(before, indent=2))
    (folder / 'Caddyfile.before').write_bytes(edge.read_bytes())
    (folder / 'runtime.private.env').write_text(''.join(k + '=' + v + '\n' for k, v in sorted(env.items())))
    print('PRIVATE_RECOVERY_RECORD=CREATED', flush=True)
    print('TESTED_SOURCE_FETCH=RUNNING', flush=True)
    git('fetch', 'origin', BRANCH)
    if git('rev-parse', SOURCE + '^{commit}').decode().strip() != SOURCE:
        raise ValueError('Tested source commit unavailable')
    archive = git('archive', SOURCE, 'apps/api', 'infra/companion-speech-relay/Dockerfile.api-candidate')
    (folder / 'source.tar').write_bytes(archive)
    source = folder / 'source'
    source.mkdir(mode=0o700)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar.getmembers():
            path = Path(member.name)
            if path.is_absolute() or '..' in path.parts or not (member.isfile() or member.isdir()):
                raise ValueError('Unexpected archive entry')
        tar.extractall(source, filter='data')
    image = 'ak-companion-api-candidate:ed0db86'
    base_tag = 'ak-companion-base:ed0db86-03f220efeb58'
    run(['docker', 'image', 'tag', BASELINE, base_tag])
    if inspect(base_tag)['Id'] != BASELINE:
        raise ValueError('Immutable base image verification failed')
    # A separate base tag is created; no original image tag/container is replaced.
    print('CANDIDATE_BUILD=RUNNING (existing services stay online)', flush=True)
    build = subprocess.run(['docker', 'build', '--build-arg', 'AK_COMPANION_BASE_IMAGE=' + base_tag,
        '-f', str(source / 'infra/companion-speech-relay/Dockerfile.api-candidate'),
        '-t', image, str(source)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1200)
    (folder / 'build.private.log').write_bytes(build.stdout)
    if build.returncode:
        raise RuntimeError('Candidate build failed; private build log retained')
    command = ['docker', 'run', '--rm', '--network', 'none', '--env-file', str(folder / 'runtime.private.env'),
        '--env', 'DATABASE_URL=postgresql+psycopg://blocked:blocked@127.0.0.1:1/blocked',
        '--env', 'REDIS_URL=redis://127.0.0.1:1/15', '--read-only', '--security-opt', 'no-new-privileges:true', '--cap-drop', 'ALL', '--tmpfs', '/tmp:rw,nosuid,size=128m']
    mounts = [m for m in old.get('Mounts', []) if m.get('Destination') == '/run/secrets/ak_fcm_relay_hmac']
    if len(mounts) != 1 or mounts[0].get('Type') != 'bind':
        raise ValueError('Existing protected relay mount unavailable')
    command += ['--mount', 'type=bind,src=' + mounts[0]['Source'] + ',dst=/run/secrets/ak_fcm_relay_hmac,readonly', image,
        'python', '-c', 'import os,shutil; import app.main,app.companion_worker; '
        'from app.core.config import get_settings; '
        'assert os.getuid()==999; assert os.access(get_settings().fcm_relay_hmac_file,os.R_OK); '
        'assert shutil.which("ffmpeg"); '
        'assert os.path.isfile(os.environ["SPEECH_RHUBARB_BIN"]); print("CANDIDATE_OFFLINE_RUNTIME=PASS")']
    print(run(command, timeout=90).decode().strip())
    if any(not unchanged(value, inspect(name)) for name, value in before.items()):
        raise ValueError('Protected container changed concurrently; stop for review')
    if hashlib.sha256(edge.read_bytes()).hexdigest() != edge_hash:
        raise ValueError('Shared routing changed concurrently; stop for review')
    result = {'source_commit': SOURCE, 'image': image, 'image_id': inspect(image)['Id'],
        'database_isolation': isolation, 'source_archive_sha256': hashlib.sha256(archive).hexdigest(),
        'protected_runtime_unchanged': True, 'deployment': False, 'migration': False,
        'signing_identity_present': Path('/root/ak-world-android-signing/ak-world-executive-companion-release.jks').is_file()}
    # docker inspect image and container shapes differ; image ID is the only image field used.
    (folder / 'prepared.json').write_text(json.dumps(result, indent=2))
    print('TESTED_SOURCE=' + SOURCE)
    print('CANDIDATE_IMAGE=' + image)
    print('DATABASE_ISOLATION=' + isolation)
    print('PRIVATE_RECOVERY_RECORD=CREATED')
    print('PROTECTED_RUNTIME_UNCHANGED=PASS')
    print('EXISTING_ANDROID_SIGNER=' + ('PRESENT' if result['signing_identity_present'] else 'UNAVAILABLE'))
    print('DEPLOYMENT=BLOCKED_PENDING_ISOLATED_DATABASE_PLAN')
    print('DATABASE_MIGRATION=NO PUBLIC_ROUTING_CHANGED=NO PAIRING_CHANGED=NO SECRET_PRINTED=NO')
    print('PHYSICAL_ACCEPTANCE=NOT_TESTED')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print('STOP=' + str(error) if isinstance(error, (ValueError, RuntimeError)) else 'STOP=' + type(error).__name__)
        raise SystemExit(1)
