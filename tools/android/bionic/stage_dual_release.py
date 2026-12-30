#!/usr/bin/env python3
"""Stage two pinned native-only runtimes, changing only the explicit FPS policy and presenter.

A single launcher chooses one payload and its matching JNI presenter. No
renderer, executable, driver or guest ABI from Snapdragon is replaced.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tarfile
import zipfile
from validate_apk import validate_payload

ROOT = Path(__file__).resolve().parents[3]
SNAP = '46c2ca89400b0f0140bd717eabc1f02b2611f1fec436ba6c89f347194dbc0641'
MALI = '19df16747ad2ffd3feac246437894f406b7effd792d76e681b7369ba1496e542'
SNAP_PAYLOAD = 'c26c5ac254ca932609a54a69a22a71b85128a2c555810fe29de42ace4cd62019'
MALI_PAYLOAD = '968ca8cb7b667c4619df67885e5839c3f02d054417e4e22b4d835b696f2f56c1'
SNAP_COMMIT = 'a87b1894d4ddb8c424aa160bc679dd196f6313ea'
MALI_COMMIT = '13e261fbfbab83847292deb3e8af3fbf0aef2676'
LIB = 'lib/arm64-v8a/'
CPU_SHARED = [
    'gow3port/arm64/lib/libgow3cpu.so',
    'gow3port/arm64/lib/libbbcpu.so',
    'gow3port/arm64/aot/bin/libbbrecomp.so',
    'gow3port/scripts/aot_local.py',
]
PRESENT_MEMBER = 'gow3port/arm64/lib/libgow3present.so'
PRESENT_DIR = ROOT/'out/release-presenters'
# Runtime-specific launch scripts retain the original independent GPU paths.
# Shared FPS policy is the only new runtime member.
def replacements(label):
    mali = label == 'mali'
    variant = ROOT/'tools/android/bionic/release_mali'
    return {
        'gow3port/run-bionic.sh': (variant/'run-bionic.sh' if mali else ROOT/'tools/android/bionic/run-bionic.sh').read_bytes(),
        'gow3port/scripts/launch_env.py': (variant/'launch_env.py' if mali else ROOT/'scripts/launch_env.py').read_bytes(),
        'gow3port/gow3.default.ini': (variant/'gow3-default.ini' if mali else ROOT/'tools/android/config/gow3-default.ini').read_bytes(),
        PRESENT_MEMBER: (PRESENT_DIR/('libgow3present_mali.so' if mali else 'libgow3present.so')).read_bytes(),
    }
NEW_MEMBERS = {'gow3port/scripts/android_fps.py': ROOT/'scripts/android_fps.py'}

def stage_runtime(original, label):
    changes = replacements(label)
    output = io.BytesIO()
    with tarfile.open(fileobj=io.BytesIO(original),mode='r:gz') as old, \
         tarfile.open(fileobj=output,mode='w:gz',compresslevel=4) as new:
        seen=set()
        fps_seen=set()
        for member in old:
            if member.name in changes or member.name in NEW_MEMBERS:
                if not member.isfile() or member.name in seen:
                    raise ValueError('Unexpected runtime replacement: '+member.name)
                data=changes[member.name] if member.name in changes else NEW_MEMBERS[member.name].read_bytes()
                member.size=len(data)
                new.addfile(member,io.BytesIO(data))
                seen.add(member.name)
                if member.name in NEW_MEMBERS:
                    fps_seen.add(member.name)
            else:
                new.addfile(member,old.extractfile(member) if member.isfile() else None)
        if seen.intersection(changes) != set(changes):
            raise ValueError('Missing runtime replacement components: '+str(set(changes)-seen))
        for name,path in NEW_MEMBERS.items():
            if name in fps_seen:
                continue
            data=path.read_bytes()
            member=tarfile.TarInfo(name)
            member.mode=0o644
            member.size=len(data)
            new.addfile(member,io.BytesIO(data))
    return output.getvalue()

def tar_members(data):
    members={}
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as archive:
        for member in archive:
            if member.name in members:
                raise ValueError('Duplicate runtime member: '+member.name)
            content=digest(archive.extractfile(member).read()) if member.isfile() else None
            members[member.name]=(member.mode,member.type,member.linkname,content)
    return members

def verify_runtime(original,current,label):
    old,new=tar_members(original),tar_members(current)
    changes=replacements(label)
    if set(new)!=set(old)|set(NEW_MEMBERS):
        raise ValueError('Unexpected runtime membership change: '+label)
    for name,meta in old.items():
        if name in changes:
            expected=(*meta[:3],digest(changes[name]))
        elif name in NEW_MEMBERS:
            expected=(*meta[:3],digest(NEW_MEMBERS[name].read_bytes()))
        else:
            expected=meta
        if new[name]!=expected:
            raise ValueError(label+' unexpected runtime component changed: '+name)
    for name,path in NEW_MEMBERS.items():
        if name not in old and new[name]!=(0o644,tarfile.REGTYPE,'',digest(path.read_bytes())):
            raise ValueError('Incorrect new FPS policy: '+name)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def pin(path, expected):
    with path.open('rb') as f:
        actual = hashlib.file_digest(f, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError(f'{path.name}: expected {expected}, got {actual}')

def payload(apk, expected):
    data = apk.read('assets/runtime.payload')
    if digest(data) != expected or apk.read('assets/runtime.sha256').decode().strip() != expected:
        raise ValueError('Pinned runtime payload mismatch')
    return data

def fex_runtime(apk_path):
    """Read and validate the generic FEX Bionic runtime used only by Mali-G57."""
    with zipfile.ZipFile(apk_path) as source:
        expected=source.read('assets/runtime.sha256').decode().strip()
        data=payload(source,expected)
    validate_payload(data,expected,native_only=False,application_id='com.gow3.android.bionic')
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as archive:
        identity=json.load(archive.extractfile('runtime-manifest.json'))
        cpu=archive.extractfile('gow3port/arm64/lib/libgow3cpu.so').read()
        probe=archive.extractfile('gow3port/arm64/bin/gow3-probe').read()
        if identity.get('cpu_backend') != 'fex-jit' or b'Guest CPU: ahead-of-time units only' in cpu:
            raise ValueError('G57 runtime must be explicitly identified as FEX/JIT, not native-only AOT')
        if b'FEX Cheats:' not in probe:
            raise ValueError('G57 probe does not contain the FEX cheat-hook installer')
    return data


def verify_inputs(snap, mali, g57=None):
    pin(snap, SNAP)
    pin(mali, MALI)
    with zipfile.ZipFile(snap) as a, zipfile.ZipFile(mali) as b:
        s, m = payload(a, SNAP_PAYLOAD), payload(b, MALI_PAYLOAD)
        validate_payload(s,SNAP_PAYLOAD,native_only=True)
        validate_payload(m,MALI_PAYLOAD,native_only=True,application_id='com.gow3.android.bionic.malitest')
        with tarfile.open(fileobj=io.BytesIO(s),mode='r:gz') as sa, \
             tarfile.open(fileobj=io.BytesIO(m),mode='r:gz') as ma:
            for n in CPU_SHARED:
                if digest(sa.extractfile(n).read()) != digest(ma.extractfile(n).read()):
                    raise ValueError('ARM64 common runtime mismatch: '+n)
            for n in ('gow3port/arm64/bin/gow3-probe','gow3port/arm64/lib/libgow3gpu.so',
                      'gow3port/arm64/lib/libgow3present.so'):
                if digest(sa.extractfile(n).read()) == digest(ma.extractfile(n).read()):
                    raise ValueError('Expected independent renderer component: '+n)
            for source,archive in ((a,sa),(b,ma)):
                if source.read(LIB+'libgow3present.so') != archive.extractfile(
                        'gow3port/arm64/lib/libgow3present.so').read():
                    raise ValueError('JNI presenter does not match its native runtime')
        if a.read(LIB+'libbbrecomp.so') != b.read(LIB+'libbbrecomp.so'):
            raise ValueError('Shared packaged compiler differs')
    if g57 is not None:
        fex_runtime(g57)
    print('Pinned native-only inputs verified; optional G57 FEX runtime is independently validated')

def stage(snap,mali,g57=None):
    verify_inputs(snap,mali,g57)
    assets=ROOT/'out/android-release/assets'
    jni=ROOT/'out/bionic/apk-jni/arm64-v8a'
    assets.mkdir(parents=True,exist_ok=True)
    jni.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(snap) as a, zipfile.ZipFile(mali) as b:
        for label,source,prefix in (('snapdragon',a,'runtime'),('mali',b,'runtime.mali')):
            original=source.read('assets/runtime.payload')
            data=stage_runtime(original,label)
            verify_runtime(original,data,label)
            (assets/(prefix+'.payload')).write_bytes(data)
            (assets/(prefix+'.sha256')).write_text(digest(data)+'\n')
            validate_payload(data,digest(data),native_only=True,application_id=
                'com.gow3.android.bionic.malitest' if label=='mali' else 'com.gow3.android.bionic')
        for source in (a,b):
            for name in source.namelist():
                if not name.startswith('assets/drivers/') or name.endswith('/'):
                    continue
                relative=Path(name).relative_to('assets')
                if '..' in relative.parts: raise ValueError('Unsafe driver name')
                target=assets/relative
                data=source.read(name)
                if target.is_file() and target.read_bytes()!=data:
                    raise ValueError('Refuse replacing Snapdragon driver: '+name)
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(data)
        # Expose the exact original notices before the runtime is extracted.
        notices=[]
        for label,source in (('snapdragon',a),('mali',b)):
            with tarfile.open(fileobj=io.BytesIO(source.read('assets/runtime.payload')),mode='r:gz') as archive:
                for member in archive:
                    prefix='gow3port/licenses/'
                    if not member.isfile() or not member.name.startswith(prefix):
                        continue
                    relative=Path(member.name[len(prefix):])
                    if relative.is_absolute() or '..' in relative.parts:
                        raise ValueError('Invalid license path')
                    name=Path('release-notices')/label/relative
                    target=assets/name
                    target.parent.mkdir(parents=True,exist_ok=True)
                    target.write_bytes(archive.extractfile(member).read())
                    notices.append(name.as_posix())
        (assets/'release-notices/index.txt').write_text('\n'.join(sorted(notices))+'\n',encoding='utf-8')
        (jni/'libbbrecomp.so').write_bytes(a.read(LIB+'libbbrecomp.so'))
        for n in ('libgow3present.so','libgow3present_mali.so'):
            (jni/n).write_bytes((PRESENT_DIR/n).read_bytes())
    if g57 is not None:
        original=fex_runtime(g57)
        data=stage_runtime(original,'snapdragon')
        verify_runtime(original,data,'snapdragon')
        (assets/'runtime.g57.payload').write_bytes(data)
        (assets/'runtime.g57.sha256').write_text(digest(data)+'\n')
        validate_payload(data,digest(data),native_only=False,application_id='com.gow3.android.bionic')
        with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as archive:
            if archive.extractfile(PRESENT_MEMBER).read()!=(PRESENT_DIR/'libgow3present.so').read_bytes():
                raise ValueError('G57 FEX runtime presenter does not match the shared JNI presenter')
        notices=[]
        with tarfile.open(fileobj=io.BytesIO(original),mode='r:gz') as archive:
            for member in archive:
                prefix='gow3port/licenses/'
                if not member.isfile() or not member.name.startswith(prefix):
                    continue
                relative=Path(member.name[len(prefix):])
                if relative.is_absolute() or '..' in relative.parts:
                    raise ValueError('Invalid G57 license path')
                name=Path('release-notices')/'g57'/relative
                target=assets/name
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(archive.extractfile(member).read())
                notices.append(name.as_posix())
        index=assets/'release-notices/index.txt'
        previous=index.read_text(encoding='utf-8').splitlines()
        index.write_text('\n'.join(sorted(set(previous+notices)))+'\n',encoding='utf-8')
    print('Staged Snapdragon, Mali R30 and optional Mali-G57 FEX runtime payloads')

def verify(snap,mali,release,g57=None):
    verify_inputs(snap,mali,g57)
    with zipfile.ZipFile(snap) as a, zipfile.ZipFile(mali) as b, zipfile.ZipFile(release) as c:
        exceptions={'assets/runtime.payload','assets/runtime.sha256',LIB+'libgow3present.so',
                    'assets/runtime.g57.payload','assets/runtime.g57.sha256'}
        for n in a.namelist():
            if n in exceptions or n.endswith('/') or not n.startswith(('assets/','lib/')) or n.startswith('assets/dexopt/'):
                continue
            if digest(a.read(n)) != digest(c.read(n)):
                raise ValueError('Snapdragon asset or native binary replaced: '+n)
        for label,source,prefix,jni in (
                ('snapdragon',a,'runtime','libgow3present.so'),
                ('mali',b,'runtime.mali','libgow3present_mali.so')):
            data=c.read('assets/'+prefix+'.payload')
            if digest(data)!=c.read('assets/'+prefix+'.sha256').decode().strip():
                raise ValueError(label+' payload hash mismatch')
            verify_runtime(source.read('assets/runtime.payload'),data,label)
            if c.read(LIB+jni)!=(PRESENT_DIR/jni).read_bytes():
                raise ValueError(label+' rebuilt JNI presenter mismatch')
            with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as arc:
                if arc.extractfile(PRESENT_MEMBER).read()!=c.read(LIB+jni):
                    raise ValueError(label+' payload/JNI presenter mismatch')
        # All R30 native GPU/CPU/probe files are verified by verify_runtime.
        # Do not silently substitute any Mali-specific driver asset.
        for n in b.namelist():
            if n.startswith('assets/drivers/') and not n.endswith('/'):
                if b.read(n)!=c.read(n):
                    raise ValueError('Mali driver asset differs: '+n)
        if g57 is not None:
            original=fex_runtime(g57)
            current=c.read('assets/runtime.g57.payload')
            current_hash=c.read('assets/runtime.g57.sha256').decode().strip()
            if digest(current)!=current_hash:
                raise ValueError('G57 runtime payload hash mismatch')
            verify_runtime(original,current,'snapdragon')
            validate_payload(current,current_hash,native_only=False,application_id='com.gow3.android.bionic')
            with tarfile.open(fileobj=io.BytesIO(current),mode='r:gz') as archive:
                if archive.extractfile(PRESENT_MEMBER).read()!=c.read(LIB+'libgow3present.so'):
                    raise ValueError('G57 payload/JNI presenter mismatch')
        expected_notices={}
        for label,source in (('snapdragon',a),('mali',b)):
            with tarfile.open(fileobj=io.BytesIO(source.read('assets/runtime.payload')),mode='r:gz') as archive:
                for member in archive:
                    if member.isfile() and member.name.startswith('gow3port/licenses/'):
                        name='release-notices/'+label+'/'+member.name[len('gow3port/licenses/'):]
                        expected_notices[name]=archive.extractfile(member).read()
        if g57 is not None:
            with zipfile.ZipFile(g57) as source:
                original=fex_runtime(g57)
            with tarfile.open(fileobj=io.BytesIO(original),mode='r:gz') as archive:
                for member in archive:
                    if member.isfile() and member.name.startswith('gow3port/licenses/'):
                        name='release-notices/g57/'+member.name[len('gow3port/licenses/'):]
                        expected_notices[name]=archive.extractfile(member).read()
        actual_notices=c.read('assets/release-notices/index.txt').decode('utf-8').splitlines()
        if sorted(expected_notices)!=actual_notices:
            raise ValueError('Release notices index differs')
        for name,data in expected_notices.items():
            if c.read('assets/'+name)!=data:
                raise ValueError('Original license notice changed: '+name)
        if len(c.namelist()) != len(set(c.namelist())):
            raise ValueError('Duplicate APK entries')
        if any(n.startswith('lib/') and 'fex' in Path(n).name.lower() for n in c.namelist()):
            raise ValueError('Unexpected FEX JNI library')
    print('RELEASE_VERIFIED: Snapdragon/Mali AOT runtimes preserved; optional G57 FEX runtime and matching presenter verified')

def verify_g57_inputs(snap,g57):
    pin(snap,SNAP)
    fex_runtime(g57)
    with zipfile.ZipFile(snap) as archive:
        member='lib/arm64-v8a/libbbrecomp.so'
        if member not in archive.namelist():
            raise ValueError('Pinned Snapdragon artifact is missing '+member)
        if not archive.read(member):
            raise ValueError('Pinned Snapdragon AOT bridge is empty')
    print('G57_INPUTS_VERIFIED: pinned Snapdragon ARM64 bridge and FEX/JIT runtime')


def stage_g57_only(snap,g57):
    verify_g57_inputs(snap,g57)
    original=fex_runtime(g57)
    data=stage_runtime(original,'snapdragon')
    verify_runtime(original,data,'snapdragon')
    assets=OUT/'assets'
    jni=OUT/'jniLibs/arm64-v8a'
    assets.mkdir(parents=True,exist_ok=True)
    jni.mkdir(parents=True,exist_ok=True)
    write(assets/'runtime.g57.payload',data)
    write(assets/'runtime.g57.sha256',digest(data)+'\\n')
    with zipfile.ZipFile(snap) as archive:
        write(jni/'libbbrecomp.so',archive.read('lib/arm64-v8a/libbbrecomp.so'))
    for name in ('libgow3present.so','libgow3present_mali.so'):
        write(jni/name,(PRESENT_DIR/name).read_bytes())
    with tarfile.open(fileobj=io.BytesIO(original),mode='r:gz') as archive:
        notices={}
        for member in archive:
            if member.isfile() and member.name.startswith('gow3port/licenses/'):
                name='release-notices/g57/'+member.name[len('gow3port/licenses/'):]
                notices[name]=archive.extractfile(member).read()
    for name,content in notices.items():
        write(assets/name,content)
    write(assets/'release-notices/index.txt','\\n'.join(sorted(notices))+'\\n')
    print('G57_ONLY_STAGED: FEX/JIT runtime, verified FEX cheat installer, ARM64 bridges and notices')


def verify_g57_only(snap,g57,release):
    verify_g57_inputs(snap,g57)
    original=fex_runtime(g57)
    expected=stage_runtime(original,'snapdragon')
    verify_runtime(original,expected,'snapdragon')
    with zipfile.ZipFile(snap) as archive:
        snap_bridge=archive.read('lib/arm64-v8a/libbbrecomp.so')
    with zipfile.ZipFile(release) as apk:
        names=set(apk.namelist())
        required=('assets/runtime.g57.payload','assets/runtime.g57.sha256',
                  'lib/arm64-v8a/libbbrecomp.so','lib/arm64-v8a/libgow3present.so',
                  'lib/arm64-v8a/libgow3present_mali.so','assets/release-notices/index.txt')
        for name in required:
            if name not in names: raise ValueError('G57-only APK is missing '+name)
        forbidden=('assets/runtime.payload','assets/runtime.sha256',
                   'assets/runtime.mali.payload','assets/runtime.mali.sha256')
        for name in forbidden:
            if name in names: raise ValueError('G57-only APK unexpectedly contains '+name)
        current=apk.read('assets/runtime.g57.payload')
        current_hash=apk.read('assets/runtime.g57.sha256').decode().strip()
        if digest(current)!=current_hash: raise ValueError('G57 runtime payload hash mismatch')
        if current!=expected: raise ValueError('G57 runtime payload differs from verified staged payload')
        if apk.read('lib/arm64-v8a/libbbrecomp.so')!=snap_bridge:
            raise ValueError('Snapdragon ARM64 bridge differs from pinned artifact')
        for name in ('libgow3present.so','libgow3present_mali.so'):
            if apk.read('lib/arm64-v8a/'+name)!=(PRESENT_DIR/name).read_bytes():
                raise ValueError(name+' differs from freshly built presenter')
        expected_notices={}
        with tarfile.open(fileobj=io.BytesIO(original),mode='r:gz') as archive:
            for member in archive:
                if member.isfile() and member.name.startswith('gow3port/licenses/'):
                    name='release-notices/g57/'+member.name[len('gow3port/licenses/'):]
                    expected_notices[name]=archive.extractfile(member).read()
        index=apk.read('assets/release-notices/index.txt').decode('utf-8').splitlines()
        if sorted(expected_notices)!=index: raise ValueError('G57 release notices index differs')
        for name,content in expected_notices.items():
            if apk.read('assets/'+name)!=content: raise ValueError('G57 license notice changed: '+name)
        if len(apk.namelist())!=len(set(apk.namelist())):
            raise ValueError('Duplicate APK entries')
    print('G57_ONLY_VERIFIED: only Mali-G57 FEX/JIT runtime is packaged; presenters, bridge, hashes and notices match')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('stage','verify','verify-g57-inputs','stage-g57-only','verify-g57-only'))
    p.add_argument('snap',type=Path)
    p.add_argument('mali_or_g57',type=Path)
    p.add_argument('release',type=Path,nargs='?')
    p.add_argument('--g57',type=Path,help='FEX/JIT Bionic APK used to stage the Mali-G57 runtime')
    args=p.parse_args()
    if args.mode=='verify-g57-inputs': verify_g57_inputs(args.snap,args.mali_or_g57)
    elif args.mode=='stage-g57-only': stage_g57_only(args.snap,args.mali_or_g57)
    elif args.mode=='verify-g57-only':
        if args.release is None: p.error('verify-g57-only requires release APK')
        verify_g57_only(args.snap,args.mali_or_g57,args.release)
    elif args.mode=='stage': stage(args.snap,args.mali_or_g57,args.g57)
    elif args.release is not None: verify(args.snap,args.mali_or_g57,args.release,args.g57)
    else: p.error('verify requires release APK')
