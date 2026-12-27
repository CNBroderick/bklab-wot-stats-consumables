# -*- coding: utf-8 -*-
from __future__ import print_function
import sys,os,types,marshal,zipfile,itertools
sys.path.insert(0,'experiment')
import mod_bklab_consumables as m
from fixtures import Obj,vehicle,group,item,catalog

with zipfile.ZipFile(os.path.join(sys.argv[1],'res','packages','scripts.pkg')) as z:
    code=marshal.loads(z.read('scripts/client/gui/shared/gui_items/processors/vehicle.pyc')[8:])
def nested(c,name):
    return next(k for k in c.co_consts if isinstance(k,types.CodeType) and k.co_name==name)
processor=nested(code,'BuyAndInstallConsumablesProcessor')
native=types.FunctionType(nested(processor,'__getLayoutRaw'),{'chain':itertools.chain,'list':list})

def activate(g,i):
    g.setupLayouts.layoutIndex=i
    g.installed=g.layout=g.setupLayouts.setups[i]
def install(g,*items):
    g.setupLayouts.setups[g.setupLayouts.layoutIndex]=group(*items).installed
    activate(g,g.setupLayouts.layoutIndex)

switches=[]
requests=[]
events=[]
cfg=dict(m.base_config(),auto=True,second=m.secondary())
cfg['second']['slots']=['small_med','small_repair','food']
cfg['firstOnSwitch']=True
m.validate(cfg)
received=m.share_task(1,'receive',m.offline_code(cfg))['incoming']
assert received['second']==cfg['second'] and not received.get('firstOnSwitch') and not received['auto']
manager=Obj(config=cfg,change=0,revision=1,epoch=1,pending=False,loaded=True,active=lambda e:True,
        record=lambda e,**kw:events.append(e),later=lambda *a:None,sync_state=lambda s:None,
        notify=lambda msg:None,delayed_check=lambda *a:None)
v=vehicle(1)
v.battleBoosters=group(item('camouflageBattleBooster',28155))
v.battleBoosters.setupLayouts.setups[1]=group(item('rammerBattleBooster',27131)).installed
v.consumables.setupLayouts.setups[1]=group(None,None,catalog['autoExtinguishers']).installed
cur=Obj(item=v,itemsCache=Obj(items=Obj(getVehicle=lambda inv:v)))
sys.modules['CurrentVehicle']=Obj(g_currentVehicle=cur)
sys.modules['items']=Obj(EQUIPMENT_TYPES=Obj(regular=0))
inventory=Obj(setAndFillLayouts=lambda *a:requests.append(a),changeVehicleSetupGroup=lambda *a:switches.append(a))
player=Obj(shop=Obj(waitForSync=lambda fn:fn(0,123)),inventory=inventory)
sys.modules['BigWorld']=Obj(player=lambda:player)
def garage():
    g=m.Garage(manager)
    g.active_view=1
    g.catalog=lambda:catalog
    return g
for i in (0,1):
    activate(v.consumables,i)
    for j in (0,1):
        activate(v.battleBoosters,j)
        p=m.make_plan(cfg,v,catalog)
        assert p['index']==i and p['slots']==(cfg if not i else cfg['second'])['slots']
        fake=Obj(invID=1,consumables=Obj(layout=[catalog[x] for x in p['target']]),
                 battleBoosters=Obj(installed=v.battleBoosters.installed.getItems(False)))
        mock=Obj(_vehicle=fake)
        mock._BuyAndInstallConsumablesProcessor__getLayoutRaw=lambda:native(mock)
        calls=[]
        request=types.FunctionType(nested(processor,'_request'),dict(BigWorld=Obj(player=lambda:Obj(
            inventory=Obj(setAndFillLayouts=lambda *a:calls.append(a)))),EQUIPMENT_TYPES=Obj(regular=0)))
        request(mock,None)
        assert calls[0][:4]==(1,None,p['payload'],0) and p['payload'][-2:]==[(28155,27131)[j],1]
food=catalog['cocacola']
food.inventoryCount=0
food.isInInventory=False
first=v.consumables.setupLayouts.setups[0]
v.consumables.setupLayouts.setups[0]=group(food,None,None).installed
plan=m.make_plan(cfg,v,catalog)
assert plan['change'] and not plan['cost'] and food.intCD in plan['shared']
v.consumables.setupLayouts.setups[0]=first
food.inventoryCount=5
food.isInInventory=True
v.battleBoosters.layout=group(None).layout
assert not m.make_plan(cfg,v,catalog)['change']
activate(v.battleBoosters,1)
cfg['exclude']=['101']
garage().check('changed')
assert not switches
cfg['exclude']=[]
g=garage()
g.check('changed')
assert len(switches)==1 and switches[0][:3]==(1,1,0) and not requests
job=g.pending
switches[0][-1](0)
activate(v.consumables,0)
g.verify_switch(job,0)
assert g.pending['plan']['index']==0
g.submit(g.sequence)
assert len(requests)==1 and requests[0][2][-2:]==[27131,1]
requests[0][-1](0)
install(v.consumables,*[catalog[n] for n in g.pending['plan']['target']])
g.verify(g.sequence,0)
assert g.pending and 'equip.verified' not in events
g.verify(g.sequence,1)
assert not g.pending and 'equip.verified' in events
activate(v.consumables,1)
g.check('layout')
assert len(switches)==1 and g.pending['plan']['index']==1
activate(v.battleBoosters,0)
g.submit(g.sequence)
assert len(requests)==1 and 'equip.cancel' in events
cfg['firstOnSwitch']=False
g=garage()
g.check('changed')
g.submit(g.sequence)
assert len(switches)==1 and len(requests)==2 and requests[-1][2][-2:]==[28155,1]
requests[-1][-1](0)
v.battleBoosters.setupLayouts.setups[1]=group(None).installed
g.verify(g.sequence,0)
assert g.halted and 'equip.directive_mismatch' in events
cfg['firstOnSwitch']=True
g=garage()
g.check('changed')
job=g.pending
manager.change+=1
cur.item=vehicle(2)
switches[-1][-1](0)
activate(v.consumables,0)
g.verify_switch(job,0)
assert not g.pending and len(requests)==2
print('PASS native payload x4, independent layouts, sharing, active-only switch, stale selection, directive drift and delayed verification')
