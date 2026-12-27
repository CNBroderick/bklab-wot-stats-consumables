# -*- coding: utf-8 -*-
import sys,os,zipfile,json,marshal,types,time,tempfile,shutil

pkg=zipfile.ZipFile('dist/release/bklab.wot.consumables_0.0.1.wotmod')
m=types.ModuleType('manager')
updates=types.ModuleType('bklab_consumables_updates')
exec marshal.loads(pkg.read('res/scripts/client/bklab_consumables_updates.pyc')[8:]) in updates.__dict__
sys.modules[updates.__name__]=updates
exec marshal.loads(pkg.read('res/scripts/client/gui/mods/mod_bklab_consumables.pyc')[8:]) in m.__dict__
assert updates.version_key(m.VERSION)
sys.modules['mod_bklab_consumables']=m
from fixtures import Obj,catalog,vehicle
a,b=vehicle(1),vehicle(2)
a.shortUserName=u'演示重坦'
for name,title in zip(('largeMedkit','largeRepairkit','autoExtinguishers','cocacola','excellentFuel'),(u'大急救箱',u'大修理箱',u'自动灭火器',u'可乐',u'优质燃油')):
    catalog[name].userName=title
b.type,b.level,b.roleLabel,b.isPremium,b.shortUserName='SPG',9,'role_SPG',False,u'演示火炮'
sys.modules['CurrentVehicle']=Obj(g_currentVehicle=Obj(item=a,itemsCache=Obj(items=Obj(getItemByCD=lambda cd:b if cd==102 else a))))
folder=tempfile.mkdtemp(prefix=u'履迹实验-')
m.documents=lambda:folder
m.identity=lambda:515
class Model(object):
    def transaction(self):return self
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def _setString(self,i,v):self.data=json.loads(v)
def start():
    manager=m.Manager()
    manager.aid=515
    manager.root_model=Model()
    manager.later=lambda *a:None
    manager.notify=lambda msg:None
    manager.rules.roster=[m.profile(a),m.profile(b)]
    manager.rules.catalog=lambda:catalog
    manager.rules.current=m.pack_plan(m.make_plan(m.base_config(),a,catalog))
    manager.request_config('load')
    return manager
def stop(manager):
    manager.worker.jobs.put(None)
    manager.worker.thread.join(2)
    manager.log.done.set()
    manager.log.thread.join(2)
manager=start()
try:
    print json.dumps({os.path.basename(k):pkg.read(k).decode('utf-8-sig') for k in pkg.namelist() if k.endswith('.js')})
    for line in iter(sys.stdin.readline,''):
        command=json.loads(line)
        if command=='restart':
            stop(manager)
            manager=start()
        elif command=='demoSwitch':
            current=sys.modules['CurrentVehicle'].g_currentVehicle
            current.item=b
            current.itemsCache.items.stats=Obj(credits=35000)
            for key in ('cocacola','excellentFuel'):
                catalog[key].inventoryCount=0
                catalog[key].isInInventory=False
            manager.rules.active_view=1
            manager.rules.last_inv=None
            manager.changed()
            manager.rules.check('changed')
        elif command!='state':
            manager.root_hook=True
            manager.config_event(command)
        for i in range(200):
            if not manager.pending:break
            time.sleep(.01)
            manager.poll(manager.op)
        print json.dumps(manager.root_model.data)
finally:
    stop(manager)
    shutil.rmtree(folder)


