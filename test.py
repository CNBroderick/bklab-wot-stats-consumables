# -*- coding: utf-8 -*-
from __future__ import print_function
import sys, os, json, tempfile, shutil, subprocess
sys.path.insert(0, 'experiment')
import mod_bklab_consumables as m


class Obj(object):
    def __init__(self, **kw):
        self.__dict__.update(kw)


class Signal(list):
    def __iadd__(self, fn):
        self.append(fn)
        return self

    def __isub__(self, fn):
        self.remove(fn)
        return self

    def fire(self, *a):
        for fn in list(self):
            fn(*a)


def run():
    path = tempfile.mkdtemp(prefix=u'给养测试-')
    m.documents = lambda: path
    tasks = []
    p = Obj(databaseID=101, name='NEVER_LOG', inventory=Obj())
    sys.modules['BigWorld'] = Obj(player=lambda: p, callback=lambda d,f: tasks.append(f))
    entry = Obj(intCD=55, inventoryCount=3, userName=u'小急救箱')
    slots = Obj(getItems=lambda ignore: [entry,None,entry])
    collector = Obj(installed=slots, layout=slots, layoutCapacity=3,
                    setupLayouts=Obj(setups={0:slots,1:[None]*3},layoutIndex=0))
    v = Obj(intCD=67, name='fake', consumables=collector, battleBoosters=collector)
    current = Obj(item=v, onChanged=Signal(), onChangeStarted=Signal(),
                  itemsCache=Obj(items=Obj(getItems=lambda k: dict.fromkeys(range(21),entry))))
    sys.modules['CurrentVehicle'] = Obj(g_currentVehicle=current)
    sys.modules['gui'] = Obj(__path__=[])
    sys.modules['gui.shared'] = Obj(__path__=[])
    sys.modules['gui.shared.gui_items'] = Obj(GUI_ITEM_TYPE=Obj(EQUIPMENT=2))
    manager = m.Manager()
    class Handler(object):
        def handleAction(self, model, typeID, entityID, actionName):
            return 'forwarded:' + actionName
    def click(action):
        return Handler().handleAction(None,1,2,action)
    messages = []
    sys.modules['gui'].SystemMessages = Obj(SM_TYPE=Obj(Information=1),
        pushMessage=lambda text, **kwargs: messages.append(text))
    import time
    class Root(object):
        def __init__(self, properties=4, commands=1):
            self.size=(properties,commands)
            self._initialize()
        def _initialize(self): self.data=''
        def _addStringProperty(self,k,v): assert k in ('ljConfig','ljVehicles')
        def _addCommand(self,k):
            assert k=='onLJConfig'
            self.cmd=Signal()
            return self.cmd
        def transaction(self): return self
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def _setString(self,index,data):
            if index==5: return
            self.data=json.loads(data)
    def wait():
        for i in range(100):
            if not manager.pending: return
            time.sleep(.01)
            manager.poll(manager.op)
        raise RuntimeError('config timeout')
    def submit(action,items,epoch=None):
        model.cmd.fire(dict(action=action,slots=','.join(items),epoch=str(epoch or manager.epoch),revision=str(manager.revision)))
        wait()
    try:
        manager.install_root(Root)
        manager.install_actions(Handler)
        model=Root()
        assert model.size==(6,2)
        manager.enter()
        wait()
        manager.initial()
        assert manager.slots==m.DEFAULT and manager.revision==0
        assert messages[0].count('event:ljconsumables:')==3 and 'event:ljconsumables:disable' in messages[0]
        assert click('bklab:open_dir')=='forwarded:bklab:open_dir'
        click('ljconsumables:config')
        assert model.data['show']==1
        manager.check_panel(1)
        assert click('ljconsumables:quick')=='forwarded:ljconsumables:quick'
        assert 'event:ljconsumables:update' in messages[0]
        checks=[]
        original=manager.rules.check
        manager.rules.check=checks.append
        for detail in ('lifecycle','user'):
            manager.rules.panel_open=True
            model.cmd.fire(dict(action='close',detail=detail,epoch=str(manager.epoch)))
            if detail=='user':
                tasks.pop()()
        assert checks==['closed']
        manager.rules.check=original
        submit('save',['food']*3)
        assert not manager.revision
        a=('food','small_repair','premium_fuel')
        submit('save',a)
        assert manager.slots==a and manager.revision==1 and model.data['status']=='saved'
        submit('save',a)
        assert manager.revision==1
        submit('save',m.DEFAULT)
        assert manager.revision==2
        submit('load',())
        assert manager.slots==m.DEFAULT
        old=manager.epoch
        p.databaseID=202
        manager.enter()
        wait()
        assert manager.revision==0
        submit('save',a,old)
        assert not manager.revision
        submit('save',a)
        assert manager.revision==1 and manager.slots==a
        assert m.config_io(101,'load',None,None)==(2,m.base_config())
        assert m.config_io(202,'load',None,None)==(1,m.base_config(a))
        folder=os.path.join(path,u'坦克世界战绩','202','consumables','lab-config')
        submit('import',())
        assert manager.loaded and model.data['status']=='import_missing' and manager.slots==a
        with open(os.path.join(folder,'import.json'),'wb') as f:f.write('{"invalid":true}')
        submit('import',())
        assert manager.loaded and model.data['status']=='import_invalid' and manager.revision==1
        with open(os.path.join(folder,'00000002.json.tmp'),'wb') as f: f.write('x')
        assert m.config_io(202,'load',None,None)==(1,m.base_config(a))
        with open(os.path.join(folder,'00000002.json'),'wb') as f: f.write('x')
        submit('load',())
        assert not manager.loaded and model.data['status']=='error'
        checks=[]
        manager.rules.check=checks.append
        count=len(tasks)
        manager.schedule_check('changed',manager.change-1)
        assert len(tasks)==count
        manager.schedule_check('changed',manager.change)
        tasks.pop()()
        assert checks==['changed'], checks
        manager.leave()
        manager.uninstall_actions()
        manager.uninstall_panel()
        assert Root().size==(4,1)
        manager.log.done.set()
        manager.log.thread.join(3)
        events=[]
        for root,_,files in os.walk(path):
            for name in files:
                if name.endswith('.jsonl'):
                    data=open(os.path.join(root,name),'rb').read()
                    assert 'NEVER_LOG' not in data
                    events.extend(map(json.loads,data.splitlines()))
        assert set(['config.verified','panel.command.error','config.error','panel.stale']).issubset(set(x['event'] for x in events))
        assert any(x['event']=='panel.sync' for x in events)
        assert not any(x['event'] in ('panel.sync.error','update.error') for x in events)
        subprocess.check_call(['node','test-panel.cjs'])
        print('OK: atomic readback, account isolation, stale command, corrupt file, diagnostics')
    finally:
        manager.log.done.set()
        manager.worker.jobs.put(None)
        manager.worker.thread.join(3)
        manager.log.thread.join(3)
        shutil.rmtree(path)

run()

