# -*- coding: utf-8 -*-
"""Public release discovery. File and network operations run off the game thread."""
import json
import os
import re
import subprocess
import threading
import time

CDN = 'https://wot-cdn.ly.run/plugin/consumables/'
PACKAGE = 'bklab.wot.consumables.lab_'
LOCK = threading.Lock()


def version_key(version):
    if isinstance(version, basestring):
        match = re.match(r'^([0-9]{1,8})\.([0-9]{1,8})\.([0-9]{1,8})(?:-rc\.([0-9]{1,8}))?\Z', version)
        if match:
            a, b, c, rc = match.groups()
            return int(a), int(b), int(c), rc is None, int(rc or 0)


def download(version):
    return CDN + PACKAGE + version + '.wotmod'


def client_version():
    with open('version.xml', 'rb') as src:
        match = re.search(r'<version>[^<]*?\b([0-9]+(?:\.[0-9]+){3})(?![0-9.])', src.read(8192))
    return match.group(1) if match else None


def fetch():
    exe = os.path.join(os.environ['SystemRoot'], 'System32', 'curl.exe')
    proc = subprocess.Popen([exe, '-q', '-fsS', '--proto', '=https', '--tlsv1.2',
                             '--max-time', '8', '--max-filesize', '16384', CDN+'latest.json'],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=0x08000000)
    body, _ = proc.communicate()
    if proc.returncode or len(body)>16384:
        return None
    return json.loads(body.decode('utf8'))


def read(path):
    for filename in (path, path+'.prev'):
        try:
            with open(filename, 'rb') as src:
                result = json.loads(src.read(4096))
            if isinstance(result, dict):
                return result
        except (IOError, ValueError):
            pass
    return {}


def save(path, data):
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    tmp, prev = path+'.tmp', path+'.prev'
    with open(tmp, 'wb') as out:
        out.write(json.dumps(data, sort_keys=True))
    if os.path.exists(path):
        if os.path.exists(prev):
            os.remove(prev)
        os.rename(path, prev)
    try:
        os.rename(tmp, path)
    except Exception:
        if os.path.exists(prev):
            os.rename(prev, path)
        raise


def check(root, aid, local, manual=False, ignore=None):
    day = time.strftime('%Y-%m-%d')
    pref = os.path.join(root, unicode(aid), 'consumables', 'update.json')
    prefs = read(pref)
    if ignore:
        prefs['ignored'] = ignore
        save(pref, prefs)
        return 'ignored', ignore
    client = client_version()
    if not client:
        return 'unknown_client', None
    cache = os.path.join('mods', 'configs', 'bklab_consumables', 'update.json')
    data = read(cache)
    if manual or data.get('day')!=day or data.get('client')!=client:
        data = dict(day=day, client=client)
        save(cache, data)
        info = fetch()
        if not isinstance(info, dict):
            return 'unavailable', None
        version = info.get('version')
        if not version_key(version) or info.get('downloadUrl')!=download(version):
            return 'invalid', None
        data.update(version=version, wotVersion=info.get('wotVersion'), downloadUrl=download(version))
        save(cache, data)
    version = data.get('version')
    if not version_key(version) or data.get('downloadUrl')!=download(version):
        return 'unavailable', None
    if data.get('wotVersion')!=client:
        return 'incompatible', None
    if version_key(version)<=version_key(local):
        return 'current', None
    if not manual and (prefs.get('ignored')==version or prefs.get('shown')==[day,version]):
        return 'silent', None
    prefs['shown'] = [day,version]
    save(pref,prefs)
    return 'available', str(version)


def background(documents, aid, local, manual, ignore, result):
    def work():
        try:
            with LOCK:
                reply = check(os.path.join(documents(),u'坦克世界战绩'), aid, local, manual, ignore)
        except Exception:
            reply = ('failed',None)
        result.put(reply)
    worker = threading.Thread(target=work, name='LJConsumablesUpdate')
    worker.daemon = True
    worker.start()
