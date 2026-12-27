# -*- coding: utf-8 -*-
from __future__ import print_function
import os,sys,tempfile,shutil
sys.path.insert(0,'experiment')
import bklab_consumables_updates as u
import mod_bklab_consumables_lab as m
original=os.getcwd()
game=os.path.abspath(sys.argv[1])
tmp=tempfile.mkdtemp(prefix=u'履迹更新-')
try:
    os.chdir(game)
    client=u.client_version()
    assert client=='2.4.2.2'
    os.chdir(tmp)
    u.client_version=lambda:client
    calls=[]
    def fetch():
        calls.append(1)
        return data
    u.fetch=fetch
    def check(uid=1,manual=False,ignore=None):
        return u.check(tmp,uid,m.VERSION,manual,ignore)
    stable='0.1.0'
    data=dict(version=stable,downloadUrl=u.download(stable),wotVersion=client)
    assert check()==('available',stable)
    assert check()[0]=='silent' and check(2)[0]=='available' and len(calls)==1
    assert check(ignore=stable)[0]=='ignored'
    assert check()[0]=='silent' and check(manual=True)[0]=='available'
    data['downloadUrl']='https://example.org/anything'
    assert check(manual=True)[0]=='invalid'
    data.update(version=m.VERSION,downloadUrl=u.download(m.VERSION))
    assert check(manual=True)[0]=='current'
    data.update(wotVersion='2.4.2.3')
    assert check(manual=True)[0]=='incompatible'
    data=None
    assert check(manual=True)[0]=='unavailable'
    assert u.version_key('0.1.0-rc.2')>u.version_key(m.VERSION)
    assert not u.version_key('0.1.0\n')
    print('PASS manual and daily update, account separation, ignore, client check, RC ordering, URL and offline guard')
finally:
    os.chdir(original)
    shutil.rmtree(tmp)
