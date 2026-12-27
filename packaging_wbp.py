# -*- coding: utf-8 -*-
import hashlib
import json
import os
import re
import time
import xml.etree.ElementTree as ET
import zipfile

WBP_ID = '78A1A605FDBA4A048D7830756927DFF3'
MOD_ID = 'bklab.wot.consumables.lab'
VERSION = '0.0.1'
OUT = 'dist/release/%s_%s.wotmod' % (MOD_ID, VERSION)
BASE = 'https://wot-cdn.ly.run/plugin/consumables/'


def artifact(path):
    name = os.path.basename(path)
    with open(path, 'rb') as f:
        data = f.read()
    return dict(fileName=name, size=len(data), sha256=hashlib.sha256(data).hexdigest(),
                downloadUrl=BASE + name)


def write_entry(out, name, data):
    info = zipfile.ZipInfo(name)
    info.compress_type = out.compression
    out.writestr(info, data)


def package(game):
    version = ET.parse(os.path.join(game, 'version.xml')).findtext('version')
    client = re.search(r'\b(\d+(?:\.\d+){3})\b', version).group(1)
    with zipfile.ZipFile(OUT) as inner:
        meta=ET.fromstring(inner.read('meta.xml'))
        assert meta.findtext('version')==VERSION and meta.findtext('id')==MOD_ID
        assert inner.testzip() is None and all(x.compress_type==0 for x in inner.infolist())
    mod = os.path.basename(OUT)
    path = OUT[:-7] + '_' + client + '.wbp'
    xml = u"""<?xml version="1.0" encoding="gb2312"?>
<Package>
  <ID>{0}</ID>
  <Name>履迹给养管理器 v{1}</Name>
  <Version>{2}</Version>
  <Author>Broderick</Author>
  <Url><![CDATA[https://wot.ly.run/consumables]]></Url>
  <Summary><![CDATA[按车辆规则调整给养与炮弹，支持双方案、固定弹序和离线分享。自动购买默认关闭，开启后会花费银币。安装前请移走旧版给养管理器。
更新网址：https://wot.ly.run/consumables
源码网址：https://github.com/CNBroderick/bklab-wot-stats-consumables]]></Summary>
  <EscapePath><File Name="mods\\{2}\\{3}"/></EscapePath>
  <KeepPath></KeepPath>
  <FileList></FileList>
</Package>
""".format(WBP_ID, VERSION, client, mod)
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as out:
        with open(OUT,'rb') as f:
            write_entry(out,'Files/'+mod,f.read())
        with open('wbpimg.jpg','rb') as f:
            write_entry(out,'wbpimg.jpg',f.read())
        write_entry(out,'wbpinfo',xml.replace('\n','\r\n').encode('gb2312'))
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        assert archive.namelist()==['Files/'+mod,'wbpimg.jpg','wbpinfo']
        with open(OUT,'rb') as f:
            assert archive.read('Files/'+mod)==f.read()
        assert archive.read('wbpinfo').decode('gb2312').replace('\r\n','\n')==xml
    manifest = artifact(OUT)
    manifest.update(version=VERSION,wotVersion=client,wbp=artifact(path),
                    builtAt=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(os.path.getmtime(OUT))),
                    repoUrl='https://github.com/CNBroderick/bklab-wot-stats-consumables')
    with open('dist/release/latest.json','wb') as f:
        json.dump(manifest,f,indent=2,sort_keys=True)
    print(path)
