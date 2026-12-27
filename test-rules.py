# -*- coding: utf-8 -*-
from __future__ import print_function
import sys,os,tempfile,shutil,json
sys.path.insert(0,'experiment')
import mod_bklab_consumables as m

from fixtures import Obj,group,item,catalog,vehicle
v=vehicle(1)
cfg=m.base_config()
def plan():return m.make_plan(cfg,v,catalog)
assert plan()['change'] and plan()['payload'][-2:]==[77,1]
catalog['largeRepairkit'].inventoryCount=0
assert plan()['change']
def rule(key,cond,slots):
    return dict(id=key,enabled=True,name=u'',match=cond,slots=slots.split())
cfg['rules']=[rule('one',{'vehicle':['101']},'inherit small_repair inherit'),
              rule('role',{'role':['role_HT_break']},'food inherit inherit'),
              rule('multi',{'level':['8','9'],'type':['heavyTank','mediumTank'],'attr':['premium']},'small_med inherit premium_fuel')]
m.validate(cfg)
p=plan()
assert p['sources']==['role','one','multi'] and p['target']==['cocacola','smallRepairkit','excellentFuel']
v.isSpecial=True
assert plan()['sources'][2]=='default'
v.isSpecial=False
v.level=11
assert plan()['sources'][2]=='default'
v.level=8
cfg['exclude']=['101']
assert not plan()['change'] and plan()['excluded']
cfg['exclude']=[]
catalog['cocacola'].inventoryCount=0
catalog['cocacola'].isInInventory=False
assert not plan()['change'] and plan()['missing']==['cocacola']
catalog['cocacola'].inventoryCount=3
catalog['cocacola'].isInInventory=True
v.battleBoosters.setupLayouts.setups[1]=v.battleBoosters.installed
v.battleBoosters.setupLayouts.layoutIndex=1
assert plan()['change'] and plan()['payload'][-2:]==[77,1]
v.battleBoosters.setupLayouts.setups[0]=group(item('other',78)).installed
assert plan()['payload'][-2:]==[77,1]
v=vehicle(1)
v.consumables.setupLayouts.setups[1]=v.consumables.installed
assert plan()['change']
v=vehicle(1)
v.isLocked=True
assert not plan()['change']
v.isLocked=False
v.consumables.layout=group(None,None,None).layout
assert not plan()['change']
v=vehicle(1)
cfg['rules'][0]['slots'][1]='food'
assert not plan()['change']
cfg['rules'][0]['slots'][1]='keep'
assert plan()['target'][1]=='largeMedkit'
v.consumables=group(None,None)
assert not plan()['change']
v=vehicle(1)
cfg['rules'][0]['slots'][1]='small_repair'
for bad in [dict(cfg,auto=1),dict(cfg,slots=['food']*3),dict(cfg,rules=[rule('x',{},'food keep keep')])]:
    try:m.validate(bad)
    except ValueError:pass
    else:raise AssertionError('invalid rule accepted')

events=[]
messages=[]
sent=[]
cur=Obj(item=v,itemsCache=Obj(items=Obj(getVehicle=lambda inv:v)))
sys.modules['CurrentVehicle']=Obj(g_currentVehicle=cur)
sys.modules['items']=Obj(EQUIPMENT_TYPES=Obj(regular=0))
sys.modules['BigWorld']=Obj(player=lambda:Obj(shop=Obj(waitForSync=lambda fn:fn(0,123)),inventory=Obj(setAndFillLayouts=lambda *a:sent.append(a))))
manager=Obj(config=cfg,change=0,revision=1,epoch=1,pending=False,loaded=True,active=lambda e:True,
        record=lambda e,**kw:events.append(e),later=lambda *a:None,sync_state=lambda s:None,
        notify=messages.append,delayed_check=lambda *a:None)
g=m.Garage(manager)
g.active_view=1
g.catalog=lambda:catalog
g.check('changed')
assert not g.pending and not sent
cfg['auto']=True
cur.item=vehicle(2)
g.check('changed')
assert g.pending
manager.change+=1
cur.item=v
g.submit(g.sequence)
assert not sent and 'equip.cancel' in events
assert not any(u'点此设置规则' in x for x in messages)
del messages[:]
g.check('changed')
g.submit(g.sequence)
assert len(sent)==1 and sent[0][1] is None and sent[0][2]==plan()['payload']
sent[0][4](0)
v.consumables=group(*[catalog[k] for k in plan()['target']])
g.verify(g.sequence,0)
assert 'equip.verified' in events and not g.pending
assert len(messages)==1 and 'event:ljconsumables:config' in messages[0] and u'0 银币' in messages[0]
assert u'突破型重坦' in messages[0] and u'金币车' in messages[0] and u'4 号键' in messages[0]
assert 'notice.format.error' not in events
v=cur.item=vehicle(3)
g.check('preview')
assert not g.pending
g.check('manual',[str(v.intCD),g.current['targetIds'],g.current['before'],[],0])
g.submit(g.sequence)
g.verify(g.sequence,3)
assert g.halted and not g.pending and len(sent)==2
cur.item=vehicle(4)
g.check('changed')
assert not g.pending

# Test credit quotes with fake money and no live inventory.
cur.itemsCache.items.stats=Obj(credits=50000)
cfg=m.base_config(['food','small_repair','auto_fire'])
manager.config=cfg
cfg['auto']=True
food=catalog['cocacola']
repair=catalog['smallRepairkit']
for x in (food,repair):
    x.inventoryCount=0
    x.isInInventory=False
v=cur.item=vehicle(5)
g.reset()
assert plan()['cost']==20000 and not plan()['change']
g.check('changed')
assert not g.offer and not g.pending
cfg['purchase']='ask'
cur.itemsCache.items.stats.credits=19999
assert not plan()['change']
cur.itemsCache.items.stats.credits=50000
normal=food.getBuyPrice
food.getBuyPrice=lambda:Obj(price=Obj(toDict=lambda:dict(credits=10000,gold=1)))
assert not plan()['change']
food.getBuyPrice=normal
def prompt(n):
    global v
    v=cur.item=vehicle(n)
    g.check('changed')
    assert g.offer_data()['cost']==20000 and not g.pending
    return dict(seq=str(g.sequence),cost='20000',action='approve')
a=prompt(6)
g.answer(dict(a,action='decline'))
g.answer(a)
assert not g.pending and not g.offer
a=prompt(7)
manager.change+=1
g.answer(a)
assert not g.pending and not g.offer
a=prompt(8)
g.answer(a)
food.getBuyPrice=lambda:Obj(price=Obj(toDict=lambda:dict(credits=12000)))
g.submit(g.sequence)
assert not g.pending and len(sent)==2
food.getBuyPrice=normal
a=prompt(9)
g.answer(a)
g.submit(g.sequence)
g.answer(a)
g.submit(g.sequence)
assert len(sent)==3 and sent[-1][2]==[food.intCD,1,repair.intCD,1,catalog['autoExtinguishers'].intCD,1,77,1]
sent[-1][-1](-1,'',{})
g.verify(g.sequence,0)
assert not g.halted and not g.pending and 'equip.rejected' in events
cfg['purchase']='auto'
v=cur.item=vehicle(10)
g.check('changed')
assert not g.offer and g.pending
g.submit(g.sequence)
assert len(sent)==4
sys.modules['gui']=Obj(__path__=[])
sys.modules['gui.shared']=Obj(__path__=[])
sys.modules['gui.shared.money']=Obj(Money=Obj(makeFromMoneyTuple=lambda raw:Obj(toDict=lambda:dict(credits=raw))))
before=len(messages)
sent[-1][-1](0,'',dict(eqs=[(food.intCD,10000,1),(repair.intCD,10000,1)]))
assert before==len(messages)
v.consumables=group(food,repair,catalog['autoExtinguishers'])
g.verify(g.sequence,0)
g.verify(g.sequence,1)
assert len(messages)==before+1 and u'20,000 银币' in messages[-1] and u'默认规则' in messages[-1]
assert u'点此设置规则' in messages[-1] and u'6 号键' in messages[-1]
assert m.safe_text(u'<b>自定义&</b>')==u'&lt;b&gt;自定义&amp;&lt;/b&gt;'
print('PASS verified-only notices, names, credit receipt, settings action')
cfg['purchase']='never'
print('PASS no-buy, credit only, balance, confirmation, stale quotes, reprice, rejection and auto')
d=tempfile.mkdtemp()
try:
    m.documents=lambda:unicode(d,sys.getfilesystemencoding())
    m.config_io(1,'load',None,0)
    folder=os.path.join(m.documents(),u'坦克世界战绩/1/consumables/lab-config')
    m.atomic_json(os.path.join(folder,'00000001.json'),dict(schema=1,revision=1,slots=['small_med','food','auto_fire']))
    rev,old=m.config_io(1,'load',None,0)
    assert old['slots'][1]=='food' and not old['auto']
    assert m.config_io(1,'save',cfg,rev)==(2,cfg)
    m.config_io(1,'export',None,2)
    out=m.read_json(os.path.join(folder,next(n for n in os.listdir(folder) if n.startswith('export-'))))
    assert out==dict(cfg,auto=False)
    m.atomic_json(os.path.join(folder,'import.json'),cfg)
    assert m.config_io(1,'import',None,2)==(3,out)
finally:shutil.rmtree(d)
print('PASS rules, guard checks, race, directive, readback, timeout, migration and transfer')
