# -*- coding: utf-8 -*-
from __future__ import print_function
import sys,copy,types,itertools,os,zipfile,marshal
sys.path.insert(0,'experiment')
import mod_bklab_consumables as m
from fixtures import Obj,item,vehicle,group,catalog
for total in range(1,201):
    for ratio in ([0,100,0],[33,33,34],[60,30,10],[1,98,1]):
        result=m.distribute(total,ratio)
        assert sum(result)==total and all(abs(100*n-p*total)<100 for n,p in zip(result,ratio))
rule=dict(ratio=[60,30,10],threshold=80,fixed=True,order=['standard','premium','he'])
other=dict(ratio=[10,70,20],threshold=100,fixed=True,order=['premium','standard','he'])
cfg=dict(m.base_config(),auto=True,both=True,ammoEnabled=True,ammoBuy=True,
         ammo=dict(same=False,sets=[rule,other]),second=dict(m.secondary(),slots=['small_med','small_repair','food']))
m.validate(cfg)
ported=m.share_task(1,'receive',m.offline_code(cfg))['incoming']
assert ported['ammo']==cfg['ammo'] and not ported.get('ammoBuy') and not ported.get('ammoEnabled') and not ported['auto']
for patch in [dict(threshold=-1),dict(threshold=101),dict(ratio=[30,30,30]),dict(order=['he']*3),dict(fixed=1)]:
    try:m.validate(dict(cfg,ammo=dict(same=True,sets=[dict(rule,**patch),other])))
    except ValueError:pass
    else:raise AssertionError(patch)
def shell(cd,n):
    x=item('shell',cd)
    x.type=['ARMOR_PIERCING','ARMOR_PIERCING_CR','HIGH_EXPLOSIVE'][cd-1]
    x.count=n
    x.descriptor.isGold=cd==2
    x.defaultLayoutValue=(cd,n)
    return x
def row(pairs):
    shells=[shell(*p) for p in pairs]
    return Obj(getItems=lambda:shells)
v=vehicle(1)
v.ammoMaxSize=50
v.isAutoLoad=False
v.descriptor.gun=Obj(compactDescr=77,shots=[Obj(shell=Obj(compactDescr=cd)) for cd in (1,2,3)])
v.shells=Obj(setupLayouts=Obj(groupID=1,setups={0:row([(1,0),(2,0),(3,0)]),1:row([(1,10),(2,0),(3,0)])}))
def activate(i):
    for g in (v.shells,v.consumables):
        g.setupLayouts.layoutIndex=i
        g.layout=g.installed=g.setupLayouts.setups[i]
activate(0)
meta=v.shells.setupLayouts
meta.ammoLoaded=lambda cd:max(dict(m.shell_rows(r))[cd] for r in meta.setups.values())
stock={1:20,2:5,3:5}
items=Obj(getVehicle=lambda inv:v,getItemByCD=lambda cd:Obj(inventoryCount=stock[cd]),stats=Obj(credits=999999))
def plan():return m.ammo_plan(cfg,v,items,0)
assert plan()['buy']==[(2,100000,10)]
cfg['ammoBuy']=False
assert not plan()['change']
stock.update({1:100,2:100,3:100})
assert plan()['change'] and not plan()['cost']
meta.setups[0]=row([(2,10),(1,20),(3,10)])
activate(0)
assert not plan()['refill'] and plan()['target']==[(1,20),(2,10),(3,10)]
rule['threshold']=0
rule['fixed']=False
assert not plan()['change']
rule['fixed']=True
rule['threshold']=81
assert plan()['refill'] and plan()['target']==[(1,30),(2,15),(3,5)]
meta.setups[0].getItems()[0].descriptor.isGold=False
assert not plan()['change']
meta.setups[0].getItems()[0].descriptor.isGold=True
cfg['ammo']['same']=True
assert m.ammo_plan(cfg,v,items,1)['target']==plan()['target']
cfg['ammo']['same']=False

# Reproduce both Czech light tank loadouts without changing ordinary APCR classification.
def check_czech(title,capacity,ids,first,second):
    tank=vehicle(2)
    tank.name='czech:test'
    tank.shortUserName=title
    tank.type='lightTank'
    tank.isAutoLoad=True
    tank.ammoMaxSize=capacity
    tank.descriptor.gun=Obj(compactDescr=77,shots=[Obj(shell=Obj(compactDescr=cd)) for cd in ids])
    def load(counts,order=(0,1,2)):
        rounds=[]
        for i in order:
            x=shell(i+1,counts[i])
            x.intCD=ids[i]
            x.defaultLayoutValue=(ids[i],counts[i])
            x.descriptor.isGold=False
            rounds.append(x)
        return Obj(getItems=lambda:rounds)
    layouts=Obj(groupID=1,layoutIndex=1,setups={0:load(first),1:load(second)})
    layouts.ammoLoaded=lambda cd:max(dict(m.shell_rows(r))[cd] for r in layouts.setups.values())
    tank.shells=Obj(setupLayouts=layouts,installed=layouts.setups[1],layout=layouts.setups[1])
    tank.consumables.setupLayouts.layoutIndex=1
    tank.consumables.layout=tank.consumables.installed=tank.consumables.setupLayouts.setups[1]
    depot=dict.fromkeys(ids,0)
    cache=Obj(getItemByCD=lambda cd:Obj(inventoryCount=depot[cd]),stats=Obj(credits=99999999))
    settings=dict(cfg,ammoBuy=True,ammo=dict(same=False,sets=[dict(rule,threshold=100,ratio=[45,45,10]),dict(rule,threshold=100,ratio=[60,30,10])]))
    def calculate(index=1):return m.ammo_plan(settings,tank,cache,index)
    assert not calculate(0)['change'] and calculate(0)['mapping']=='czech_ap_apcr_he'
    plan2=calculate()
    assert plan2['kinds']==['standard','premium','he'] and not plan2['types'][1][2]
    if sum(second)==0:
        assert plan2['target']==list(zip(ids,[960,480,160]))
        assert plan2['buy']==[(ids[0],3600000,360)]
        settings['ammoBuy']=False
        assert not calculate()['change']
        depot[ids[0]]=360
        assert calculate()['change'] and not calculate()['buy']
        tank.shells.layout=load([600,600,400])
        g=m.Garage(Obj())
        g.offer=dict(seq=1,ammo=True,title=title,plan=calculate())
        assert 'APCR' in g.offer_data()['target'][1]
        tank.shells.layout=tank.shells.installed
    else:
        assert not plan2['change'] and plan2['target']==list(zip(ids,second))
    tank.shells.layout=tank.shells.installed=layouts.setups[1]=load(second,(1,2,0))
    assert calculate()['target']==plan2['target']
    settings['ammo']['sets'][1]['order']=['he','standard','premium']
    assert [cd for cd,n in calculate()['target']]==[ids[2],ids[0],ids[1]]
    tank.type='mediumTank'
    assert not calculate()['change']
    tank.type='lightTank'
    layouts.setups[1].getItems()[0].type='ARMOR_PIERCING'
    assert not calculate()['change']
check_czech('Vz.68 S',1600,[23418,23674,28282],[600,600,400],[0,0,0])
check_czech('Vz.71 T',1024,[21882,22138,22394],[384,384,256],[256,640,128])
print('PASS Czech AP/APCR/HE, both layouts, stock deficit, authorization, fixed order and ambiguous rounds')

with zipfile.ZipFile(os.path.join(sys.argv[1],'res','packages','scripts.pkg')) as z:
    code=marshal.loads(z.read('scripts/client/gui/shared/gui_items/processors/vehicle.pyc')[8:])
for name in ('BuyAndInstallShellsProcessor','__getShellsRaw'):
    code=next(k for k in code.co_consts if isinstance(k,types.CodeType) and k.co_name==name)
native=types.FunctionType(code,{'chain':itertools.chain,'list':list})
fake=Obj(_BuyAndInstallShellsProcessor__vehicle=Obj(shells=Obj(layout=row(plan()['target']).getItems())))
assert native(fake)==plan()['payload']

events=[]
queue=[]
switches=[]
sent=[]
cur=Obj(item=v,itemsCache=Obj(items=items))
sys.modules['CurrentVehicle']=Obj(g_currentVehicle=cur)
sys.modules['items']=Obj(EQUIPMENT_TYPES=Obj(regular=0))
def switch(inv,gid,i,cb):
    assert gid==1 and i!=meta.layoutIndex
    switches.append(i)
    activate(i)
    manager.change+=1
    cb(0)
def submit(inv,shells,cons,mode,cb):
    i=meta.layoutIndex
    assert (shells is None)!=(cons is None)
    sent.append((i,'ammo' if shells else 'equip'))
    if shells:
        meta.setups[i]=row(list(zip(shells[::2],shells[1::2])))
    else:
        bycd={x.intCD:x for x in catalog.values()}
        v.consumables.setupLayouts.setups[i]=group(*[bycd[n] for n in cons[:6:2]]).installed
    activate(i)
    manager.change+=1
    cb(0)
inventory=Obj(setAndFillLayouts=submit,changeVehicleSetupGroup=switch)
sys.modules['BigWorld']=Obj(player=lambda:Obj(shop=Obj(waitForSync=lambda fn:fn(0,1)),inventory=inventory))
manager=Obj(config=cfg,change=0,revision=1,epoch=1,pending=False,loaded=True,active=lambda e:True,
        record=lambda e,**kw:events.append(e),later=lambda d,f,*args:queue.append((d,f,args)),
        sync_state=lambda s:None,notify=lambda msg:None,delayed_check=lambda *a:None)
def run(cause="changed"):
    g=m.Garage(manager)
    g.active_view=1
    g.catalog=lambda:catalog
    if cause=='closed':
        g.last_inv=v.invID
        g.last_layout=meta.layoutIndex
    g.check(cause)
    for n in range(60):
        if not queue:break
        queue.sort(key=lambda x:x[0])
        d,f,args=queue.pop(0)
        f(*args)
    assert not queue and not g.pending and not g.run and not g.halted and events.count('cycle.complete')==1,events
    del events[:]
run()
assert sent==[(0,'equip'),(0,'ammo'),(1,'equip'),(1,'ammo')],sent
assert switches==[1,0] and meta.layoutIndex==0
assert m.shell_rows(meta.setups[1])==[(2,35),(1,5),(3,10)]
run()
assert switches==[1,0] and len(sent)==4
activate(1)
cfg['firstOnSwitch']=True
run()
assert switches==[1,0,0] and meta.layoutIndex==0
cfg['firstOnSwitch']=False
activate(1)
rule['order']=['premium','he','standard']
run('closed')
assert switches[-2:]==[0,1] and meta.layoutIndex==1
assert m.shell_rows(meta.setups[0])==[(2,15),(3,5),(1,30)]
cfg['firstOnSwitch']=True
run('closed')
assert meta.layoutIndex==0
rule['order']=['standard','premium','he']
print('PASS close with unchanged selection, fixed order on full rack, restore II and prefer I')
print('PASS native shells, percentages, threshold, ordering, shared ammo, credit permission, offline transfer, both layouts, restore and prefer first')
sys.modules['gui']=Obj(__path__=[])
sys.modules['gui.shared']=Obj(__path__=[])
sys.modules['gui.shared.money']=Obj(Money=Obj(makeFromMoneyTuple=lambda x:Obj(toDict=lambda:dict(credits=x))))
cfg['ammoBuy']=True
stock[1]=0
for wrong in (False,True):
    meta.setups[0]=row([(1,0),(2,0),(3,0)])
    activate(0)
    p=plan()
    assert p['buy']==[(1,250000,25)]
    def paid(inv,shells,cons,mode,cb):
        assert not cons and mode==0 and shells==p['payload']
        meta.setups[0]=row(p['target'])
        activate(0)
        cb(0,'',dict(shells=[(1,250001 if wrong else 250000,25)]))
    inventory.setAndFillLayouts=paid
    g=m.Garage(manager)
    g.active_view=1
    g.run=dict(inv=1)
    g.queue_ammo(v,p)
    g.verify_ammo(g.pending,0)
    assert g.halted==wrong and ('equip.unexpected' if wrong else 'equip.ammo_verified') in events,events
print('PASS shell receipt exact line total and unexpected charge stop')

# 110: empty installed rack, native auto-load still holds 38/0/2.
v.ammoMaxSize=40
v.isAutoLoad=True
rule.update(ratio=[45,45,10],threshold=100,order=['standard','premium','he'])
meta.setups={0:row([(1,0),(2,0),(3,0)])}
v.consumables.setupLayouts.setups={0:v.consumables.setupLayouts.setups[0]}
v.consumables.setupLayouts.capacity=1
activate(0)
v.shells.layout=row([(1,38),(2,0),(3,2)])
stock.update({1:18,2:18,3:4})
assert plan()['target']==[(1,18),(2,18),(3,4)] and plan()['confirmEmpty']
rule['threshold']=0
assert not plan()['change']
rule['threshold']=100
v.shells.layout=row([(2,0),(1,38),(3,2)])
assert not plan()['change']
v.shells.layout=row([(1,38),(2,0),(3,2)])
stock[2]=17
cfg['ammoBuy']=False
assert not plan()['change']
cfg['ammoBuy']=True
inventory.setAndFillLayouts=submit
del sent[:]
for action in ('decline','timeout','reprice','free'):
    g=m.Garage(manager)
    g.active_view=1
    g.run=dict(inv=v.invID)
    p=plan()
    assert p['change'] and p['cost']==(0 if action=='free' else 10000),p
    g.queue_ammo(v,p)
    data=g.offer_data()
    assert data['ammo'] and data['draft'][0].endswith(u'38 发') and not sent
    if action=='timeout':
        g.abort_offer('timeout',data['seq'])
    else:
        if action=='reprice':stock[2]=18
        g.answer(dict(action='decline' if action=='decline' else 'approve',seq=str(data['seq']),cost=str(p['cost'])))
    assert not g.offer
    if action!='free':
        assert not sent and not g.pending
    else:
        assert sent==[(0,'ammo')]
        g.verify_ammo(g.pending,0)
        assert not g.pending and not g.halted and m.shell_rows(v.shells.installed)==p['target']
print('PASS 110 empty rack, retained native plan, decline/timeout, changed quote, free fill and readback')

# Confirmed purchase of one missing premium round, with silver only.
meta.setups[0]=row([(1,0),(2,0),(3,0)])
activate(0)
v.shells.layout=row([(1,38),(2,0),(3,2)])
stock[2]=17
def pay110(inv,shells,cons,mode,cb):
    assert shells==[1,18,2,18,3,4] and cons is None and mode==0
    meta.setups[0]=row([(1,18),(2,18),(3,4)])
    activate(0)
    cb(0,'',dict(shells=[(2,10000,1)]))
inventory.setAndFillLayouts=pay110
g=m.Garage(manager)
g.active_view=1
g.run=dict(inv=v.invID)
g.queue_ammo(v,plan())
data=g.offer_data()
assert data['cost']==10000 and data['missing']==[u'金币弹 1 发']
g.answer(dict(action='approve',seq=str(data['seq']),cost='10000'))
g.verify_ammo(g.pending,0)
assert not g.pending and not g.halted and events[-1]=='equip.ammo_verified'
print('PASS 110 silver purchase after confirmation and exact receipt')
