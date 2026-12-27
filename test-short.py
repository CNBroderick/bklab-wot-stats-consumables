# -*- coding: utf-8 -*-
from __future__ import print_function
import sys,os,subprocess,json
sys.path.insert(0,'experiment')
import mod_bklab_consumables_lab as m
from fixtures import Obj,item,vehicle,group,catalog
cfg=m.base_config()
v=vehicle(1)
def plan():return m.make_plan(m.validate(cfg),v,catalog)
for n in (1,2):
    v.consumables=group(*([None]*n))
    v.consumables.setupLayouts.groupID=1
    v.battleBoosters=group()
    assert not plan()['change']
    cfg['short'][str(n)]=['small_med','small_repair'][:n]
    p=plan()
    assert p['change'] and len(p['payload'])==n*2 and p['sources']==['short:'+str(n)]*n
    cfg['exclude']=['101']
    assert not plan()['change']
    cfg['exclude']=[]
v=vehicle(2)
builtin=item('builtinRepairkit',46331)
builtin.isBuiltIn=True
builtin.inventoryCount=0
builtin.isInInventory=False
v.consumables=group(builtin,catalog['largeMedkit'],catalog['autoExtinguishers'])
v.consumables.setupLayouts.setups[1]=group(builtin,None,None).installed
for repair in ('large_repair','small_repair'):
    cfg['slots'][1]=repair
    p=plan()
    assert p['change'] and p['target_ids'][1]==46331 and not p['cost'] and not p['missing']
cfg['slots'][1]='food'
assert not plan()['change']
cfg['slots'][1]='large_repair'
v.consumables.setupLayouts.setups[1]=group(builtin,catalog['largeMedkit'],None).installed
assert plan()['change']
assert m.share_id(m.base_config())=='LJ1-4WTXhbcpMiu3A7HB1yn53P'
cfg['rules']=[dict(name=u'金币车 · 示例',id='r1',enabled=True,slots=['inherit','small_repair','auto_fire'],match={'attr':['premium']})]
cfg.update(auto=True,purchase='auto')
code=m.offline_code(cfg)
doc=m.share_task(1,'receive',code)
assert doc['incoming']==dict(cfg,auto=False,purchase='never')
assert doc['code']==m.share_id(cfg)
for bad in ('LJ0-broken','LJ1-abc',code+'x'):
    try:m.share_task(1,'receive',bad)
    except Exception:pass
    else:raise AssertionError('bad code accepted')
for action,arg in [('publish',cfg),('receive',doc['code'])]:
    try:m.share_task(1,action,arg)
    except ValueError:pass
    else:raise AssertionError('online sharing must be disabled')
print('PASS short setups, builtin repair, portable code and Base62 parity')
