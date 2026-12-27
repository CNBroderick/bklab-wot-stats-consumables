# -*- coding: utf-8 -*-
from __future__ import print_function
import json, os, sys, imp, zipfile, marshal, types, hashlib, subprocess, glob
import xml.etree.ElementTree as ET

assert sys.version_info[:2] == (2, 7)
os.chdir(os.path.dirname(os.path.abspath(__file__)))
game = sys.argv[1]
version = ET.parse(os.path.join(game, 'version.xml')).findtext('version').strip()
assert version == 'v.2.4.2.2 #1019', version
checks = {
    'gui/impl/lobby/hangar/presenters/user_missions_presenter': ['_updatePlugins','viewModel'],
    'gui/impl/gen/view_models/views/lobby/hangar/user_missions_plugin_model': ['commands','setUrl'],
    'CurrentVehicle': ['g_currentVehicle', 'onChanged', 'onChangeStarted', 'itemsCache'],
    'PlayerEvents': ['onAccountShowGUI', 'onDisconnected', 'onAvatarBecomePlayer', 'onAccountBecomeNonPlayer'],
    'gui/impl/gen/view_models/views/lobby/hangar/user_missions_widget_model': ['_initialize','_addStringProperty','onSlideChanged'],
    'frameworks/wulf/view/view_model': ['_setString','_addCommand','_addStringProperty'],
    'frameworks/wulf/view/command': ['_cNotify'],
    'gui/shared/gui_items/vehicle_equipment': ['installed','layout','setupLayouts','getItems','layoutCapacity'],
    'gui/shared/utils/requesters/ItemsRequester': ['getItems','getItemByCD'],
    'account_helpers/Inventory': ['setAndFillLayouts','changeVehicleSetupGroup','CMD_SWITCH_LAYOUT'],
    'gui/shared/gui_items/gui_item_economics':['getVehicleConsumablesLayoutPrice','isInSetup','getVehicleShellsLayoutPrice','ammoLoaded'],
    'gui/shared/gui_items/Vehicle':['isSetupSwitchActive','ammoMaxSize','isAutoLoad'],
    'gui/shared/gui_items/processors/veh_post_progression':['ChangeVehicleSetupEquipments','changeVehicleSetupGroup'],
    'account_helpers/Shop': ['waitForSync'],
    'gui/impl/gen/view_models/views/lobby/common/router_model': ['navigateTo','navigateBack'],
    'gui/shared/gui_items/processors/vehicle': ['BuyAndInstallShellsProcessor','BuyAndInstallConsumablesProcessor','EQUIPMENT_TYPES','regular','defaultLayoutValue'],
    'gui/shared/gui_items/fitting_item': ['getBuyPrice','isHidden'],
    'gui/shared/money': ['makeFromMoneyTuple','toDict']
}
def symbols(code):
    result = set(code.co_names + code.co_varnames)
    for x in code.co_consts:
        if isinstance(x, types.CodeType):
            result.update(symbols(x))
    return result

with zipfile.ZipFile(os.path.join(game, 'res', 'packages', 'scripts.pkg')) as client:
    for path, keys in checks.items():
        raw = client.read('scripts/client/'+path+'.pyc')
        missing = set(keys) - symbols(marshal.loads(raw[8:]))
        assert not missing, (path, missing)
print(version, 'client modules checked:', len(checks))
for pkg in glob.glob(os.path.join(game,'res','packages','gui*.pkg')):
    with zipfile.ZipFile(pkg) as archive:
        bundle = 'gui/gameface/_dist/production/mono/hangar/main/bundle.js'
        if bundle in archive.namelist():
            js = archive.read(bundle)
            assert all(k in js for k in ('AmmunitionSetup_dealPanel_', 'DealPanel_checkbox__active_',
                                         'DealPanel_leftBlock_', 'onCheckedChange:', 'dealPanelCancel', '/hangar/loadout/consumables', '/hangar/{root}', '"consumables"'))
            break
else:
    raise RuntimeError('missing hangar bundle')
name = 'mod_bklab_consumables'
source = open('experiment/'+name+'.py','rb').read()
code = compile(source, name+'.py','exec')
assert not {'_doCmdIntArr','buy','request','navigate','showBrowserOverlayView','webbrowser'} & symbols(code)
mod = types.ModuleType(name)
exec code in mod.__dict__
assert not any(x in source for x in ('/v1/consumables/', 'sign_plugin_headers', 'share_call', 'mod_bklab_wot_stats'))
assert source.count('.setAndFillLayouts(')==2 and source.count('.changeVehicleSetupGroup(')==1
subprocess.check_call([sys.executable, '-B', 'test.py'])
subprocess.check_call([sys.executable, '-B', 'test-rules.py'])
subprocess.check_call([sys.executable, '-B', 'test-short.py'])
subprocess.check_call([sys.executable, '-B', 'test-layouts.py',game])
subprocess.check_call([sys.executable, '-B', 'test-ammo.py',game])
subprocess.check_call([sys.executable, '-B', 'test-updates.py',game])
sys.path.insert(0,'experiment')
import bklab_consumables_updates as release
assert release.version_key(mod.VERSION)
assert mod.VERSION=='0.0.1', 'Version pinned until explicitly changed'
if not os.path.isdir('dist/release'):
    os.makedirs('dist/release')
uid = release.PACKAGE.rstrip('_')
meta = '<root><id>%s</id><version>%s</version><name>履迹给养管理器</name><description>本地给养与炮弹管理，支持双方案检查和可选银币购买</description></root>' % (uid, mod.VERSION)
target = 'dist/release/'+uid+'_'+mod.VERSION+'.wotmod'
key = 'res/scripts/client/gui/mods/'+name+'.pyc'
entry = 'res/' + mod.ENTRY.split('://')[1]
local = entry.replace('entry.js','local.js')
def minified(filename):
    source = open('experiment/'+filename,'rb').read()
    assert not any(k in source for k in ('https:', 'http:', 'fetch(', 'XMLHttpRequest','WebSocket'))
    js = subprocess.check_output(['node','minify.cjs',filename])
    assert 0 < len(js) < len(source)
    return js
scripts = dict((f,minified(f)) for f in ('entry.js','local.js'))
assert mod.VERSION in scripts['local.js']
assert './local.js' in scripts['entry.js']
for js in scripts.values():
    assert not any(k in js for k in ('https:', 'http:', 'fetch(', 'XMLHttpRequest','WebSocket'))
update_key='res/scripts/client/bklab_consumables_updates.pyc'
updates=compile(open('experiment/bklab_consumables_updates.py','rb').read(),'bklab_consumables_updates.py','exec')
with zipfile.ZipFile(target,'w',zipfile.ZIP_STORED) as out:
    out.writestr(zipfile.ZipInfo('meta.xml'), meta)
    out.writestr(zipfile.ZipInfo(key), imp.get_magic() + '\0'*4 + marshal.dumps(code))
    out.writestr(zipfile.ZipInfo(update_key), imp.get_magic() + '\0'*4 + marshal.dumps(updates))
    out.writestr(zipfile.ZipInfo(entry), scripts['entry.js'])
    out.writestr(zipfile.ZipInfo(local), scripts['local.js'])
with zipfile.ZipFile(target) as package:
    assert package.testzip() is None
    assert not any('_lab' in path or '_lab' in package.read(path) for path in package.namelist())
    assert package.namelist() == ['meta.xml',key,update_key,entry,local]
    assert all(e.compress_type == zipfile.ZIP_STORED for e in package.infolist())
    assert ET.fromstring(package.read('meta.xml')).findtext('id') == uid
    assert package.read(key)[:4] == imp.get_magic()
    assert marshal.loads(package.read(key)[8:]).co_code == code.co_code
digest=hashlib.sha256(open(target,'rb').read()).hexdigest()
import packaging_wbp
packaging_wbp.package(game)
print(target,digest)

