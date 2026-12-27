# -*- coding: utf-8 -*-
"""Credit-aware loadout rules. Game objects never leave the client thread."""
from __future__ import print_function
import os
import sys
import time
import json
import Queue
import threading

VERSION = '0.0.1'
ALIAS = 0x4c4a434d
ENTRY = 'coui://gui/gameface/_dist/production/mono/bklab_consumables_lab/entry.js'
OPTIONS = (('config', u'本地给养配置'), ('disable', u'关闭切车自动调整'), ('update', u'检查插件更新'))
KINDS = ('small_med', 'large_med', 'small_repair', 'large_repair', 'manual_fire',
         'auto_fire', 'food', 'fuel', 'premium_fuel')
DEFAULT = ('large_med', 'large_repair', 'auto_fire')
PREFIX = 'ljconsumables:'
_lab = None


def note(message):
    try:
        from debug_utils import LOG_NOTE
        LOG_NOTE('[ConsumablesLab] ' + message)
    except Exception:
        print('[ConsumablesLab] ' + message)


def fault():
    # Do not serialize exception text, paths, arguments, URLs or game objects.
    error, _, tb = sys.exc_info()
    frames = []
    while tb:
        frames.append('%s:%d' % (tb.tb_frame.f_code.co_name, tb.tb_lineno))
        tb = tb.tb_next
    return dict(error=error.__name__, frames=frames[-8:])


def documents():
    try:
        import _winreg as reg
        key = reg.OpenKey(reg.HKEY_CURRENT_USER,
                          r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders')
        try:
            return os.path.expandvars(reg.QueryValueEx(key, 'Personal')[0])
        finally:
            reg.CloseKey(key)
    except Exception:
        note('Documents registry unavailable, using profile fallback')
        return os.path.join(os.path.expanduser(u'~'), u'Documents')


class Journal(object):
    def __init__(self):
        self.queue = Queue.Queue(512)
        self.lost = self.seq = 0
        self.done = threading.Event()
        self.run = '%s-%d-%d' % (time.strftime('%Y%m%d-%H%M%S'), os.getpid(),
                                 int(time.time() * 1000) % 1000)
        self.thread = threading.Thread(target=self.write, name='ConsumablesLab')
        self.thread.daemon = True
        self.thread.start()

    def put(self, aid, event, **fields):
        self.seq += 1
        fields.update(seq=self.seq, ts=time.time(), event=event, version=VERSION,
                      dropped=self.lost)
        try:
            self.queue.put_nowait((aid, fields))
            self.lost = 0
        except Queue.Full:
            self.lost += 1

    def write(self):
        root = None
        warned = False
        while not self.done.is_set() or not self.queue.empty():
            try:
                aid, row = self.queue.get(timeout=.3)
            except Queue.Empty:
                continue
            try:
                if root is None:
                    root = documents()
                rows = [(aid, row)]
                until = time.time() + .08
                while len(rows) < 128:
                    try:
                        remaining = max(0, until - time.time())
                        rows.append(self.queue.get(timeout=0 if self.done.is_set() else remaining))
                    except Queue.Empty:
                        break
                groups = {}
                for owner, entry in rows:
                    groups.setdefault(owner, []).append(entry)
                for owner, entries in groups.items():
                    self.publish(root, owner, entries)
            except Exception:
                if not warned:
                    print('[ConsumablesLab] journal error ' + sys.exc_info()[0].__name__)
                    warned = True

    def publish(self, root, owner, entries):
        folder = os.path.join(root, u'坦克世界战绩', unicode(owner), u'consumables', u'lab')
        if not os.path.isdir(folder):
            os.makedirs(folder)
        path = os.path.join(folder, self.run + '-%06d.jsonl' % entries[0]['seq'])
        with open(path + '.tmp', 'wb') as stream:
            for entry in entries:
                stream.write(json.dumps(entry, ensure_ascii=False, sort_keys=True).encode('utf8') + '\n')
        os.rename(path + '.tmp', path)


def value(v):
    if isinstance(v, str):
        return v.decode('utf8', 'replace')[:120]
    if isinstance(v, unicode):
        return v[:120]
    if v is None or isinstance(v, (int, long, float, bool)):
        return v
    return {'type': type(v).__name__}


def fields(obj, names):
    result = {}
    for name in names.split():
        try:
            result[name] = value(getattr(obj, name))
        except Exception:
            result[name] = fault()
    return result


def item(obj):
    if obj is None or isinstance(obj, (int, long)):
        return obj
    return fields(obj, 'intCD name userName inventoryCount isInInventory isBuiltIn')


def layout(obj):
    try:
        entries = obj.getItems(False) if hasattr(obj, 'getItems') else obj
        return [item(x) for x in entries]
    except Exception:
        return fault()


def equipment(obj):
    data = fields(obj, 'layoutCapacity')
    data['class'] = type(obj).__name__
    data['has_getIntCDs'] = callable(getattr(obj, 'getIntCDs', None))
    for key in ('installed', 'layout'):
        try:
            data[key] = layout(getattr(obj, key))
        except Exception:
            data[key] = fault()
    try:
        setups = obj.setupLayouts
        data.update(fields(setups, 'layoutIndex capacity groupID'))
        data['setups'] = dict((str(i), layout(s)) for i, s in setups.setups.items())
    except Exception:
        data['setups'] = fault()
    return data


def inspect_vehicle(vehicle):
    data = fields(vehicle, 'intCD name shortUserName type level role roleLabel nationID '
                  'isPremium isSpecial isOnlyForEpicBattles isAutoEquip isLocked '
                  'isInBattle isRented rentalIsOver isInInventory isInPrebattle isAwaitingBattle isEvent isModeHidden isOnlyForEventBattles')
    for name in ('consumables', 'battleBoosters'):
        try:
            data[name] = equipment(getattr(vehicle, name))
        except Exception:
            data[name] = fault()
    return data


def listen(bucket, obj, name, fn):
    event = getattr(obj, name)
    event += fn
    bucket.append((event, fn))


def clear(bucket):
    while bucket:
        event, fn = bucket.pop()
        try:
            event -= fn
        except Exception:
            note('unsubscribe failed: ' + fn.__name__)


def identity():
    import BigWorld
    aid = getattr(BigWorld.player(), 'databaseID', None)
    return long(aid) if isinstance(aid, (int, long)) and aid > 0 else None


def valid_slots(slots):
    return (isinstance(slots, (tuple, list)) and len(slots) == 3
            and all(x in KINDS for x in slots) and len(set(slots)) == 3)


# Rule values are portable. Item IDs are resolved from the client's current catalog.
TYPES = ('lightTank','mediumTank','heavyTank','AT-SPG','SPG')
ATTRS = ('premium','special','standard')
DIMENSIONS = ('vehicle','role','type','attr','level')
ITEM_NAMES = dict(zip(KINDS, ('smallMedkit','largeMedkit','smallRepairkit','largeRepairkit',
                             'handExtinguishers','autoExtinguishers',None,'qualityFuel','excellentFuel')))
FOODS = {'ussr':'ration','germany':'chocolate','usa':'cocacola','china':'ration_china',
         'france':'hotCoffee','uk':'ration_uk','japan':'ration_japan','czech':'ration_czech',
         'sweden':'ration_sweden','poland':'ration_poland','italy':'ration_italy'}


def base_config(slots=DEFAULT):
    return dict(slots=list(slots), short={'1':['keep'],'2':['keep','keep']}, rules=[], exclude=[], auto=False, purchase='never')


def require(test):
    if not test:
        raise ValueError('invalid rule')


def secondary():
    return dict(slots=['keep']*3,short=base_config()['short'],rules=[])


def layout_config(config,index):
    require(index in (0,1))
    return config if not index else dict(config,**config.get('second',secondary()))


def validate_ammo(a):
    require(type(a) is dict and set(a)=={'same','sets'} and type(a['same']) is bool)
    require(type(a['sets']) is list and len(a['sets'])==2)
    for r in a['sets']:
        require(type(r) is dict and set(r)=={'threshold','ratio','order','fixed'})
        require(type(r['fixed']) is bool and type(r['order']) is list and len(r['order'])==3
                and set(r['order'])=={'standard','premium','he'})
        require(type(r['ratio']) is list and len(r['ratio'])==3)
        require(all(type(n) is int and 0<=n<=100 for n in r['ratio']+[r['threshold']])
                and sum(r['ratio'])==100)


def distribute(total,ratio):
    counts=[total*p//100 for p in ratio]
    for i in sorted(range(3),key=lambda i:-(total*ratio[i]%100))[:total-sum(counts)]:
        counts[i]+=1
    return counts


def shell_rows(layout):
    return [tuple(x.defaultLayoutValue) for x in layout.getItems()]


def ammo_snapshot(v):
    g=v.shells
    meta=g.setupLayouts
    return dict(index=meta.layoutIndex,capacity=v.ammoMaxSize,gun=v.descriptor.gun.compactDescr,
                group=meta.groupID,auto=v.isAutoLoad,installed=shell_rows(g.installed),draft=shell_rows(g.layout),
                sets={i:shell_rows(row) for i,row in meta.setups.items()})


def shell_class(x):
    if x.descriptor.isGold:
        return 'premium'
    if x.type in ('HIGH_EXPLOSIVE','HIGH_EXPLOSIVE_MODERN'):
        return 'he'
    if x.type in ('ARMOR_PIERCING','ARMOR_PIERCING_CR','ARMOR_PIERCING_HE','HOLLOW_CHARGE'):
        return 'standard'


def ammo_plan(config,v,items,index):
    a=config['ammo']
    r=a['sets'][0 if a['same'] else index]
    snap=ammo_snapshot(v)
    p=dict(snapshot=snap,index=index,rule=r,change=False,cost=0,buy=[],stock=[],target=[])
    def skip(reason):
        p['reason']=reason
        return p
    if (not config.get('ammoEnabled') or str(v.intCD) in config['exclude'] or
        vehicle_problem(v,profile(v)) or not checked_groups(v)):
        return skip(u'禁用、排除或车辆状态异常')
    cap=snap['capacity']
    if (snap['group']!=1 or snap['index']!=v.consumables.setupLayouts.layoutIndex or
        set(snap['sets'])!=set(v.consumables.setupLayouts.setups) or
        snap['installed']!=snap['sets'][snap['index']] or not 0<cap<=10000):
        return skip(u'炮弹方案未同步')
    row=snap['sets'][index]
    shells=v.shells.setupLayouts.setups[index].getItems()
    kinds=[shell_class(x) for x in shells]
    p['kinds']=kinds
    p['types']=[(x.intCD,value(x.type),x.descriptor.isGold) for x in shells]
    if len(kinds)!=3 or set(kinds)!={'standard','premium','he'}:
        return skip(u'无法唯一识别银币弹、金币弹和高爆弹')
    cds=set(x.intCD for x in shells)
    if (len(cds)!=3 or cds!=set(s.shell.compactDescr for s in v.descriptor.gun.shots)
        or any(len(data)!=3 or set(cd for cd,n in data)!=cds or any(n<0 for cd,n in data)
               or sum(n for cd,n in data)>cap for data in list(snap['sets'].values())+[snap['draft']])):
        return skip(u'特殊弹种、购买货币或容量异常')
    # Native layout can exceed installed counts after a battle with auto-load off.
    if (any(cd!=new or count>planned for (cd,count),(new,planned) in zip(snap['installed'],snap['draft']))
        or (snap['auto'] and snap['installed']!=snap['draft'])):
        return skip(u'炮弹编辑中或等待原生补给')
    amount=sum(n for cd,n in row)
    refill=amount*100<cap*r['threshold']
    p.update(remaining=amount,refill=refill)
    numbers=dict(zip(('standard','premium','he'),distribute(cap,r['ratio']))) if refill else dict(zip(kinds,[n for cd,n in row]))
    if not refill and not r['fixed']:
        return skip(u'未低于阈值')
    if not refill and snap['installed']!=snap['draft']:
        return skip(u'保留未补齐的原生配弹计划')
    lookup=dict(zip(kinds,shells))
    for key in (r['order'] if r['fixed'] else kinds):
        x=lookup[key]
        cd=x.intCD
        count=numbers[key]
        p['target'].append((cd,count))
        loaded=v.shells.setupLayouts.ammoLoaded(cd)
        stock=items.getItemByCD(cd).inventoryCount
        if (loaded!=max(dict(layout)[cd] for layout in snap['sets'].values())
            or type(stock) not in (int,long) or stock<0):
            return skip(u'共享弹药未同步')
        p['stock'].append((cd,loaded,stock))
        need=max(0,count-loaded-stock)
        if need:
            prices=x.getBuyPrice().price.toDict()
            unit=prices.get('credits')
            if (x.isHidden or type(unit) not in (int,long) or unit<=0 or
                any(n for k,n in prices.items() if k!='credits')):
                return skip(u'仅允许纯银币价格')
            p['buy'].append((cd,unit*need,need))
            p['cost']+=unit*need
    if p['target']==row:
        return skip(u'未低于阈值，弹序已符合' if not refill else u'已符合配弹')
    if p['cost'] and not config.get('ammoBuy'):
        return skip(u'库存不足，未授权用银币买弹')
    if p['cost'] and items.stats.credits<p['cost']:
        return skip(u'买弹银币不足')
    p.update(change=True,reason=u'按比例补满' if refill else u'只调整弹序',
             payload=[n for pair in p['target'] for n in pair])
    return p

def validate(config):
    require(type(config) is dict)
    config.setdefault('purchase','never')
    config.setdefault('short',base_config()['short'])
    require(set(config)-{'second','firstOnSwitch','ammo','ammoBuy','ammoEnabled','both'}==set(('slots','short','rules','exclude','auto','purchase')))
    for key in ('firstOnSwitch','ammoBuy','ammoEnabled','both'):
        require(type(config.get(key,False)) is bool)
    if 'ammo' in config:
        validate_ammo(config['ammo'])
    require(not config.get('ammoEnabled') or 'ammo' in config)
    if 'second' in config:
        other=config['second']
        require(type(other) is dict and set(other)=={'slots','rules','short'})
        validate(dict(base_config(),**other))
    require(config['purchase'] in ('never','ask','auto'))
    require(type(config['auto']) is bool and type(config['rules']) is list and len(config['rules'])<=128)
    def check_slots(slots, inherit, capacity=3):
        choices = KINDS + ('keep',) + (('inherit',) if inherit else ())
        require(type(slots) is list and len(slots)==capacity and all(k in choices for k in slots))
        concrete = [k for k in slots if k in KINDS]
        require(len(set(concrete))==len(concrete) and slots!=['inherit']*3)
    def check_values(key, values):
        require(type(values) is list and len(values)<=4096)
        for v in values:
            require(isinstance(v,basestring) and 0<len(v)<=64)
            if key=='vehicle':
                require(v.isdigit() and len(v)<=10 and int(v)>0)
            elif key=='role':
                require(v.startswith('role_') and v.replace('_','').isalnum())
            else:
                require(v in dict(type=TYPES, attr=ATTRS, level=tuple(map(str,range(1,12))))[key])
        require(len(set(values))==len(values))
    require(type(config['short']) is dict and set(config['short'])=={'1','2'})
    for cap in (1,2):
        check_slots(config['short'][str(cap)],False,cap)
    check_slots(config['slots'],False)
    check_values('vehicle',config['exclude'])
    seen=set()
    for rule in config['rules']:
        require(type(rule) is dict and set(rule)==set(('name','id','match','enabled','slots')))
        key=rule['id']
        require(isinstance(key,basestring) and key!='default' and 0<len(key)<=32 and key.isalnum() and key not in seen)
        seen.add(key)
        require(type(rule['enabled']) is bool and isinstance(rule['name'],basestring) and len(rule['name'])<=40)
        require(type(rule['match']) is dict and any(rule['match'].values()))
        for k,values in rule['match'].items():
            require(k in DIMENSIONS)
            check_values(k,values)
        check_slots(rule['slots'],True)
    require(len(json.dumps(config))<=196608)
    return config


def profile(v):
    special, premium = v.isSpecial, v.isPremium
    attr = 'special' if special else ('premium' if premium else 'standard')
    if special is None or premium is None or v.isOnlyForEpicBattles:
        attr = ''
    role = value(v.roleLabel) or ''
    return dict(vehicle=str(v.intCD), capacity=v.consumables.layoutCapacity, level=str(v.level), type=value(v.type), attr=attr,
                title=value(v.shortUserName), role=role if role.startswith('role_') else '',
                nation=value(v.name).split(':')[0])


def resolve(config, info):
    capacity=info.get('capacity',3)
    if capacity in (1,2):
        return dict(slots=list(config['short'][str(capacity)]),sources=['short:'+str(capacity)]*capacity,
                    matches=[],excluded=info['vehicle'] in config['exclude'])
    slots, sources = list(config['slots']), ['default']*3
    matches = []
    for rule in config['rules']:
        if rule['enabled'] and all(not values or info.get(k) in values for k,values in rule['match'].items()):
            matches.append(rule['id'])
            for i,kind in enumerate(rule['slots']):
                if sources[i]=='default' and kind!='inherit':
                    slots[i],sources[i]=kind,rule['id']
    return dict(slots=slots, sources=sources, matches=matches, excluded=info['vehicle'] in config['exclude'])


RULE_LABELS = dict(attr={'premium':u'金币车', 'special':u'特种车', 'standard':u'银币车'},
    type={'lightTank':u'轻型坦克', 'mediumTank':u'中型坦克', 'heavyTank':u'重型坦克', 'AT-SPG':u'自行反坦克炮', 'SPG':u'自行火炮'},
    role={'role_HT_assault':u'突击型重坦', 'role_HT_break':u'突破型重坦', 'role_HT_support':u'支援型重坦', 'role_HT_universal':u'全能型重坦', 'role_MT_assault':u'突击型中坦', 'role_MT_support':u'支援型中坦', 'role_MT_universal':u'全能型中坦', 'role_MT_sniper':u'狙击型中坦', 'role_LT_scout':u'侦察型轻坦', 'role_LT_universal':u'全能型轻坦', 'role_LT_support':u'支援型轻坦', 'role_ATSPG_assault':u'突击型反坦克炮', 'role_ATSPG_universal':u'全能型反坦克炮', 'role_ATSPG_sniper':u'狙击型反坦克炮', 'role_ATSPG_support':u'支援型反坦克炮', 'role_SPG':u'自行火炮'},
    level=dict((str(n+1),u'%s 级'%s) for n,s in enumerate('I II III IV V VI VII VIII IX X XI'.split())))

def source_names(config,plan,roster):
    names={'default':u'默认规则','short:1':u'一栏车辆','short:2':u'两栏车辆'}
    by_vehicle={row['vehicle']:row['title'] for row in roster}
    by_vehicle[plan['info']['vehicle']]=plan['info']['title']
    for rule in config['rules']:
        if rule['id'] not in plan['sources']:
            continue
        parts=[]
        for key in ('vehicle','level','attr','type','role'):
            values=rule['match'].get(key,[])
            if not values:
                continue
            mapping=by_vehicle if key=='vehicle' else RULE_LABELS[key]
            part=u'、'.join(mapping.get(x) or x for x in values[:2])
            if len(values)>2:
                part+=u' 等 %d 项'%len(values)
            parts.append(part)
        names[rule['id']]=rule['name'].strip() or u' · '.join(parts)
    return [names.get(key,u'默认规则') for key in plan['sources']]


def safe_text(s):
    return u' '.join(s.split()).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')


def success_notice(job):
    plan=job['plan']
    lines=[u'已调整「%s」的给养'%safe_text(plan['info']['title'])]
    if 'index' in plan:
        lines.append(u'给养方案 %s'%('I','II')[plan['index']])
    if plan.get('distinct'):
        lines.append(u'两套战斗指令均已核对，未变化')
    same=len(set(plan['sources']))==1
    if same:
        lines.append(u'匹配规则：%s'%safe_text(job['names'][0]))
    for i,(item,name) in enumerate(zip(plan['target'],job['names'])):
        suffix=u'' if same else u'  ·  '+safe_text(name)
        lines.append(u'%d 号键　%s%s'%(4+i,safe_text(item),suffix))
    if job.get('paid') is not None:
        lines.append(u'本次花费：%s 银币'%format(job['paid'],',d'))
    elif plan['cost']:
        lines.append(u'预计 %s 银币，实际花费请查看游戏账单'%format(plan['cost'],',d'))
    else:
        lines.append(u'库存装配，预计花费 0 银币')
    lines.append(u'')
    lines.append(u'<a href="event:%sconfig"><b>[点此设置规则]</b></a>'%PREFIX)
    return u'\n'.join(lines)


def ids(layout):
    return [x.intCD if x is not None else 0 for x in layout.getItems(False)]


def setup_snapshot(group):
    return (group.setupLayouts.layoutIndex, ids(group.installed), ids(group.layout),
            dict((idx,ids(items)) for idx,items in group.setupLayouts.setups.items()))


def choice_names(info):
    return dict(ITEM_NAMES,food=FOODS.get(info['nation']))


def vehicle_problem(v,info):
    if (not v.isInInventory or v.isLocked or v.isInBattle or v.isInPrebattle or v.isAwaitingBattle
        or v.rentalIsOver or v.isOnlyForEpicBattles or v.isEvent or v.isOnlyForEventBattles
        or v.isModeHidden or info['type'] not in TYPES):
        return u'车辆状态或模式不支持'


def checked_groups(v):
    groups=[]
    for group,gid in ((v.consumables,1),(v.battleBoosters,2)):
        meta=group.setupLayouts
        snap=setup_snapshot(group)
        idx,active,draft,layouts=snap
        if (meta.groupID!=gid or meta.capacity not in (1,2) or set(layouts)!=set(range(meta.capacity))
            or active!=draft or layouts.get(idx)!=active or
            any(len(row)!=group.layoutCapacity or any(type(n) not in (int,long) or n<0 for n in row)
                for row in layouts.values())):
            return None
        groups.append(snap)
    return groups


def make_plan(config, v, catalog):
    info=profile(v)
    index=v.consumables.setupLayouts.layoutIndex
    config=layout_config(config,index)
    plan=resolve(config,info)
    plan['index']=index
    plan.update(cost=0,prices=[],info=info, before=[],target=[],stock=[],missing=[],reason='',change=False)
    def skip(reason):
        plan['reason']=reason
        return plan
    if plan['excluded']:
        return skip(u'车辆已排除')
    current=v.consumables
    installed=current.installed.getItems(False)
    plan['before']=[value(x.userName) if x is not None else u'空' for x in installed]
    if current.layoutCapacity==0 and not installed:
        return skip(u'该车辆没有给养栏位')
    if current.layoutCapacity not in (1,2,3) or len(installed)!=current.layoutCapacity:
        return skip(u'给养栏位数量异常')
    built=[x for x in installed if x is not None and x.isBuiltIn]
    if built and (len(built)!=1 or built[0].name!='builtinRepairkit'):
        return skip(u'暂不支持此内置给养')
    repair=built[0] if built else None
    if repair:
        plan['builtin']=repair.intCD
    names=choice_names(info)
    selected=[]
    for i,kind in enumerate(plan['slots']):
        obj=installed[i] if kind=='keep' else catalog.get(names.get(kind))
        if repair is not None and kind in ('large_repair','small_repair'):
            obj=repair
        if obj is None and kind!='keep':
            return skip(u'未找到该系别食物或给养')
        selected.append(obj)
        plan['target'].append(value(obj.userName) if obj is not None else u'空')
        plan['stock'].append(obj.inventoryCount if obj is not None else None)
    target=[x.intCD if x is not None else 0 for x in selected]
    if repair is not None and target.count(repair.intCD)!=1:
        return skip(u'需要保留一个标准大修理箱，请设置一个修理栏位')
    nonempty=[x for x in target if x]
    if len(nonempty)!=len(set(nonempty)):
        return skip(u'合并规则后给养重复')
    before=ids(current.installed)
    plan['target_ids']=target
    if target==before:
        return skip(u'已符合规则')
    problem=vehicle_problem(v,info)
    if problem:
        return skip(problem)
    groups=checked_groups(v)
    if not groups:
        return skip(u'存在编辑草稿或配置尚未同步')
    cons,boosters=groups
    plan.update(directives=boosters,layouts=cons,distinct=len(set(tuple(row) for row in boosters[3].values() if any(row)))>1)
    if len(boosters[1]) not in (0,1) or len(boosters[1])!=v.battleBoosters.layoutCapacity:
        return skip(u'特殊栏位或内置给养')
    # getVehicleConsumablesLayoutPrice excludes items installed in either setup.
    shared=set(n for row in cons[3].values() for n in row if n)
    plan['shared']=sorted(shared-set(before))
    for i,obj in enumerate(selected):
        if obj is None:
            continue
        if obj.isBuiltIn and obj is not repair:
            return skip(u'内置给养受保护')
        if obj.intCD in plan['shared'] and not current.setupLayouts.isInSetup(obj):
            return skip(u'备用给养库存尚未同步')
        if obj.intCD not in shared:
            if obj.inventoryCount is None or obj.inventoryCount<0 or bool(obj.isInInventory)!=(obj.inventoryCount>0):
                return skip(u'库存数据尚未同步')
            if not obj.isInInventory:
                plan['missing'].append(plan['target'][i])
        check=obj.descriptor.checkCompatibilityWithVehicle(v.descriptor)
        if not (check[0] if isinstance(check,(list,tuple)) else check):
            return skip(u'车辆不兼容')
        for other in selected:
            if other is not None and other is not obj:
                if not (other.descriptor.checkCompatibilityWithActiveEquipment(obj.descriptor) and
                        obj.descriptor.checkCompatibilityWithEquipment(other.descriptor)):
                    return skip(u'给养组合不兼容')
    # Match BuyAndInstallConsumablesProcessor.__getLayoutRaw. Never include
    # the booster draft or mutate the live vehicle's proposed layout.
    payload=[]
    try:
        for obj in selected+list(v.battleBoosters.installed.getItems(False)):
            pair=obj.defaultLayoutValue if obj is not None else (0,0)
            if obj is not None and tuple(pair)!=(obj.intCD,1):
                return skip(u'不支持替代货币或特殊给养')
            payload.extend(pair)
    except Exception:
        return skip(u'无法确认装配参数')
    tail=[n for cd in boosters[1] for n in (cd,int(bool(cd)))]
    if payload[2*len(selected):]!=tail or checked_groups(v)!=groups:
        return skip(u'战斗指令或给养配置发生变化')
    reason=u'仅交换位置' if sorted(before)==sorted(target) else u'库存可用'
    if plan['missing']:
        missing=u'库存不足：'+u'、'.join(plan['missing'])
        try:
            for obj in selected:
                if obj is None or obj.intCD in shared or obj.isInInventory:
                    continue
                amounts=obj.getBuyPrice().price.toDict()
                credit=amounts.get('credits')
                if (obj.isHidden or type(credit) not in (int,long) or credit<=0 or
                    any(n for k,n in amounts.items() if k!='credits')):
                    return skip(missing+u'，没有可用的纯银币价格')
                plan['prices'].append([obj.intCD,credit])
            plan['cost']=sum(n for _,n in plan['prices'])
            if config['purchase']=='never':
                return skip(missing+u'，需 %d 银币，已禁止购买'%plan['cost'])
            from CurrentVehicle import g_currentVehicle
            if g_currentVehicle.itemsCache.items.stats.credits<plan['cost']:
                return skip(missing+u'，银币不足（需 %d）'%plan['cost'])
        except Exception:
            return skip(missing+u'，无法核实银币价格或余额')
        reason=u'缺少%s，需 %d 银币'% (u'、'.join(plan['missing']),plan['cost'])
    plan.update(change=True,reason=reason,payload=payload, fingerprint=(v.invID,cons,boosters,v.isAutoEquip))
    return plan


def pack_plan(plan):
    return dict(dict((k,v) for k,v in plan.items() if k not in ('payload','fingerprint','target_ids')),targetIds=plan.get('target_ids'))


def atomic_json(path, data):
    tmp = path + '.%d.%d.tmp' % (os.getpid(), int(time.time()*1000))
    fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0))
    try:
        with os.fdopen(fd,'wb') as out:
            out.write(json.dumps(data,sort_keys=True))
            out.flush()
            if hasattr(os,'fsync'):
                os.fsync(out.fileno())
        os.rename(tmp,path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def read_json(path):
    with open(path,'rb') as f:
        raw=f.read(262145)
    require(len(raw)<=262144)
    return json.loads(raw.decode('utf-8-sig'))


class TransferError(Exception):
    # Raised only before any revision file has been touched.
    pass


def config_io(aid, action, config, expected):
    folder=os.path.join(documents(),u'坦克世界战绩',unicode(aid),u'consumables',u'lab-config')
    if not os.path.isdir(folder):
        os.makedirs(folder)
    versions=sorted(n for n in os.listdir(folder) if len(n)==13 and n.endswith('.json') and n[:8].isdigit())
    rev=int(versions[-1][:8]) if versions else 0
    def read(version):
        if not version:
            return base_config()
        data=read_json(os.path.join(folder,'%08d.json'%version))
        require(data['revision']==version)
        if data['schema']==1:
            require(valid_slots(data['slots']))
            return base_config(data['slots'])
        require(data['schema'] in (2,3,4,5,6))
        if data['schema']==2:
            data['config']['purchase']='never'
        return validate(data['config'])
    saved=read(rev)
    if action=='export':
        out=dict(saved,auto=False,purchase='never')
        for key in ('firstOnSwitch','ammoBuy','ammoEnabled','both'): out.pop(key,None)
        try:
            atomic_json(os.path.join(folder,'export-%d.json'%int(time.time()*1000)),out)
        except Exception:
            raise TransferError('export_failed',fault())
    if action=='import':
        try:
            config=read_json(os.path.join(folder,'import.json'))
            require(type(config) is dict)
            for key in ('firstOnSwitch','ammoBuy','ammoEnabled','both'): config.pop(key,None)
            config['auto']=False
            config['purchase']='never'
            validate(config)
        except (IOError,OSError) as exc:
            raise TransferError('import_missing' if exc.errno==2 else 'import_failed',fault())
        except Exception:
            raise TransferError('import_invalid',fault())
        action='save'
    if action=='save':
        validate(config)
        require(expected==rev and rev<99999999)
        if config!=saved or not rev:
            rev+=1
            atomic_json(os.path.join(folder,'%08d.json'%rev),dict(schema=6,revision=rev,config=config))
            saved=read(rev)
            require(saved==config)
    return rev,saved


class Garage(object):
    def __init__(self, lab):
        self.lab=lab
        self.hooks=[]
        self.active_view=None
        self.reset()

    def reset(self):
        self.roster=[]
        self.current=None
        self.selected=None
        self.pending=None
        self.halted=False
        self.list_gen=0
        self.panel_open=False
        self.run=None
        self.last_inv=None
        self.last_layout=None
        self.result=''
        self.sequence=0
        self.offer=None

    def install(self, cls):
        garage=self
        def bind(name,enter):
            original=getattr(cls,name)
            def hooked(view,*a,**kw):
                if not enter and garage.active_view==id(view):
                    garage.active_view=None
                    garage.abort_offer('leave')
                result=original(view,*a,**kw)
                if enter and garage.hooks:
                    garage.active_view=id(view)
                    garage.lab.record('garage.random')
                    if garage.lab.aid:
                        garage.lab.later(1,garage.check,'login')
                return result
            self.hooks.append((cls,name,hooked,cls.__dict__.get(name)))
            setattr(cls,name,hooked)
        bind('_onLoading',True)
        bind('_finalize',False)

    def uninstall(self):
        while self.hooks:
            cls,key,fn,old=self.hooks.pop()
            if cls.__dict__.get(key) is fn:
                if old is None:
                    delattr(cls,key)
                else:
                    setattr(cls,key,old)

    def catalog(self):
        from CurrentVehicle import g_currentVehicle
        from gui.shared.gui_items import GUI_ITEM_TYPE
        items=g_currentVehicle.itemsCache.items.getItems(GUI_ITEM_TYPE.EQUIPMENT)
        return dict((o.name,o) for o in items.values() if o.name in ITEM_NAMES.values() or o.name in FOODS.values())

    def refresh(self):
        from CurrentVehicle import g_currentVehicle
        from gui.shared.utils.requesters.ItemsRequester import REQ_CRITERIA
        self.list_gen+=1
        vehicles=g_currentVehicle.itemsCache.items.getVehicles(REQ_CRITERIA.INVENTORY)
        self.fill(self.list_gen,list(vehicles.values()),0,[])

    def fill(self,gen,vehicles,pos,rows):
        if gen!=self.list_gen:
            return
        for v in vehicles[pos:pos+18]:
            try:
                if v.isInInventory and not v.isOnlyForEpicBattles and not v.isEvent:
                    rows.append(profile(v))
            except Exception:
                self.lab.record('roster.skip',**fault())
        if pos+18<len(vehicles):
            self.lab.later(.03,self.fill,gen,vehicles,pos+18,rows)
        else:
            self.roster=sorted(rows,key=lambda r:(-int(r['level']),r['title'] or ''))
            self.lab.record('roster.ready',count=len(rows))
            self.lab.sync_state('roster')

    def preview(self, config, vid):
        from CurrentVehicle import g_currentVehicle
        v=g_currentVehicle.item
        if vid and (not v or str(v.intCD)!=vid):
            require(any(row['vehicle']==vid for row in self.roster))
            v=g_currentVehicle.itemsCache.items.getItemByCD(int(vid))
        if v and v.isInInventory:
            self.selected=pack_plan(make_plan(config,v,self.catalog()))
            self.lab.record('rule.preview',plan=self.selected)
            self.lab.sync_state('preview')
        else:
            self.lab.sync_state('rejected')

    def check(self, cause, manual=None):
        from CurrentVehicle import g_currentVehicle
        lab=self.lab
        v=g_currentVehicle.item
        if not v or not lab.loaded or lab.pending or not lab.active(lab.epoch):
            lab.record('rule.skip',cause=cause,loaded=lab.loaded,pending=lab.pending,vehicle_ready=bool(v))
            return
        try:
            plan=make_plan(lab.config,v,self.catalog())
        except Exception:
            self.current=None
            self.result=u'无法核对给养，请查看日志'
            lab.record('rule.error',cause=cause,**fault())
            lab.sync_state('plan')
            return
        self.current=pack_plan(plan)
        changed=self.last_inv!=v.invID
        index=plan['index']
        switched=not changed and self.last_layout!=index
        closed=cause=='closed'
        arrival=closed or cause in ('initial','settled','changed','login','layout')
        if changed or switched:
            self.result=''
        if self.run and changed and not self.pending:
            lab.record('cycle.cancel',reason='vehicle')
            self.run=None
        if arrival and self.active_view and not self.pending and not self.run:
            self.last_layout=index
            self.last_inv=v.invID
        lab.record('rule.plan',cause=cause,vehicle_changed=changed,layout_changed=switched,first=lab.config.get('firstOnSwitch',False),plan=self.current,auto=lab.config['auto'],revision=lab.revision)
        if manual is not None:
            if manual!=[str(v.intCD),plan.get('target_ids'),plan['before'],plan['prices'],index] or not plan['change']:
                self.result=u'车辆或方案已变化，请重新预览'
                lab.record('equip.skip',reason=self.result,manual=True)
                lab.sync_state('plan')
                return
        elif not (lab.config['auto'] and (arrival and (changed or switched or closed) or cause in ('first_ready','cycle'))):
            lab.sync_state('plan')
            return
        if self.halted:
            self.result=u'本次车库会话已暂停装配，请检查车辆'
        elif not self.active_view or self.pending or self.offer or (self.panel_open and manual is None):
            self.result=u'当前不在普通车库、正在编辑或有装配请求待确认'
        elif self.run and cause!='cycle':
            self.result=u'正在核对两套配置'
        elif (manual is None and arrival and not plan['excluded'] and
              (lab.config.get('both') or lab.config.get('ammoEnabled'))):
            return self.start_cycle(v,changed or closed)
        elif (manual is None and (changed or closed) and arrival and index==1 and lab.config.get('firstOnSwitch')
              and not plan['excluded']):
            return self.switch_layout(v,plan)
        elif not plan['change']:
            self.result=plan['reason']
            if plan['reason'] not in (u'已符合规则',u'该车辆没有给养栏位') and not plan['excluded']:
                lab.notify(u'%s 未调整，%s' % (plan['info']['title'], self.result))
        else:
            self.sequence+=1
            job=dict(seq=self.sequence,change=lab.change,rev=lab.revision,plan=plan,manual=manual is not None,
                     mode=lab.config['purchase'],approved=False)
            if plan['cost'] and job['mode']=='ask':
                self.offer=job
                self.result=u'等待确认购买'
                lab.record('purchase.prompt',seq_id=self.sequence,cost=plan['cost'],prices=plan['prices'])
                lab.later(30,self.abort_offer,'timeout',self.sequence)
                lab.sync_state('plan')
                return
            self.queue(job)
        if self.pending is None:
            lab.record('equip.skip',reason=self.result,manual=manual is not None)
        lab.sync_state('plan')

    def start_cycle(self,v,arrival):
        lab=self.lab
        idx=v.consumables.setupLayouts.layoutIndex
        if vehicle_problem(v,profile(v)) or not checked_groups(v):
            lab.record('cycle.skip',reason='vehicle_or_draft')
            return
        end=0 if arrival and lab.config.get('firstOnSwitch') else idx
        tasks=[('equip',idx),('ammo',idx)]
        if arrival and v.consumables.setupLayouts.capacity==2:
            tasks.append(('inspect',1-idx))
        tasks.append(('restore',end))
        self.run=dict(inv=v.invID,rev=lab.revision,expected=idx,tasks=tasks,end=end)
        lab.record('cycle.start',vehicle=profile(v),index=idx,end=end,rev=lab.revision,arrival=arrival)
        self.advance(self.run)

    def inspect_other(self,v,idx):
        from CurrentVehicle import g_currentVehicle
        cfg=self.lab.config
        info=profile(v)
        slots=resolve(layout_config(cfg,idx),info)['slots']
        row=v.consumables.setupLayouts.setups[idx].getItems(False)
        names=choice_names(info)
        builtin=any(x and x.name=='builtinRepairkit' for x in row)
        needs=any(k!='keep' and (not x or x.name!=('builtinRepairkit' if builtin and
                  k in ('large_repair','small_repair') else names.get(k))) for k,x in zip(slots,row))
        ammo=None
        if cfg.get('ammoEnabled'):
            try:
                ammo=ammo_plan(cfg,v,g_currentVehicle.itemsCache.items,idx)
            except Exception:
                self.lab.record('ammo.inspect.error',**fault())
        self.lab.record('cycle.inspect',index=idx,slots=slots,needs=needs,ammo=ammo)
        return needs or (ammo and ammo['change'])

    def advance(self,run):
        from CurrentVehicle import g_currentVehicle
        if not run or self.run is not run or self.pending or self.offer:
            return
        lab=self.lab
        v=g_currentVehicle.item
        try:
            if (not v or v.invID!=run['inv'] or lab.revision!=run['rev'] or not self.active_view or
                self.panel_open or lab.pending or not lab.loaded or self.halted or not lab.config['auto']
                or v.consumables.setupLayouts.layoutIndex!=run['expected'] or not lab.active(lab.epoch)
                or vehicle_problem(v,profile(v)) or not checked_groups(v)):
                self.run=None
                lab.record('cycle.cancel',reason='selection_or_state',expected=run['expected'])
                if v and v.invID!=run['inv']:
                    lab.later(.4,lab.delayed_check,lab.change,'changed')
                return
            while run['tasks']:
                action,idx=run['tasks'].pop(0)
                lab.record('cycle.step',action=action,index=idx,current=run['expected'])
                if action=='inspect':
                    if not self.inspect_other(v,idx):
                        continue
                    run['tasks'][:0]=[('equip',idx),('ammo',idx)]
                if action in ('inspect','restore'):
                    if idx!=run['expected']:
                        if not v.isSetupSwitchActive(1):
                            lab.record('cycle.skip',reason='switch_locked')
                            self.run=None
                            return
                        run['expected']=idx
                        self.switch_layout(v,dict(info=profile(v)),idx)
                        if not self.pending:
                            self.run=None
                        return
                elif action=='equip':
                    self.check('cycle')
                elif action=='ammo' and lab.config.get('ammoEnabled'):
                    try:
                        p=ammo_plan(lab.config,v,g_currentVehicle.itemsCache.items,idx)
                        lab.record('ammo.plan',vehicle=profile(v),plan=p)
                        if p['change']:
                            self.queue_ammo(v,p)
                        elif p['cost']:
                            lab.notify(u'%s 方案 %d：%s'%(value(v.shortUserName),idx+1,p['reason']))
                    except Exception:
                        lab.record('ammo.plan.error',**fault())
                if self.pending or self.offer:
                    return
            self.run=None
            self.last_layout=run['end']
            lab.record('cycle.complete',index=run['end'],groups=checked_groups(v))
            self.check('preview')
        except Exception:
            self.run=None
            lab.record('cycle.error',**fault())

    def queue_ammo(self,v,p):
        import BigWorld
        lab=self.lab
        self.sequence+=1
        job=self.pending=dict(seq=self.sequence,change=lab.change,rev=lab.revision,inv=v.invID,
                              groups=checked_groups(v),renew=v.isAutoEquip,manual=False,plan=p,ammo=True)
        self.result=u'复核炮弹、库存和银币价格'
        lab.sync_state('plan')
        def timeout():
            if self.pending is job:
                self.finish('timeout',u'炮弹装配未确认，已暂停' if job.get('sent') else u'商店同步超时，未提交',bool(job.get('sent')))
        def ready(code,revision):
            if self.pending is not job or job.get('sent'):
                return
            try:
                from CurrentVehicle import g_currentVehicle
                live=g_currentVehicle.item
                if (code<0 or revision is None or not live or live.invID!=job['inv'] or not self.run or
                    not self.active_view or self.panel_open or lab.pending or not lab.active(lab.epoch) or
                    lab.revision!=job['rev'] or lab.change!=job['change'] or not lab.config['auto'] or
                    checked_groups(live)!=job['groups'] or live.isAutoEquip!=job['renew']):
                    return self.finish('cancel',u'车辆或配置已变化，取消配弹')
                fresh=ammo_plan(lab.config,live,g_currentVehicle.itemsCache.items,p['index'])
                lab.record('ammo.preflight',seq_id=job['seq'],plan=fresh)
                if fresh!=p or fresh['snapshot']['index']!=p['index'] or (fresh['cost'] and not lab.config.get('ammoBuy')):
                    return self.finish('cancel',u'弹药或价格变化，已取消')
                def reply(result,err='',ext=None):
                    if self.pending is not job or 'reply' in job:
                        return
                    job['reply']=result
                    try:
                        receipt=[]
                        for cd,raw,n in (ext or {}).get('shells',[]):
                            from gui.shared.money import Money
                            price=Money.makeFromMoneyTuple(raw).toDict()
                            require(not any(x for k,x in price.items() if k!='credits'))
                            receipt.append((cd,price.get('credits',0),n))
                        lab.record('ammo.reply',seq_id=job['seq'],code=result,receipt=receipt,quote=p['buy'])
                        job['unexpected']=sorted(receipt)!=sorted(p['buy'] if result>=0 else []) or bool((ext or {}).get('eqs'))
                    except Exception:
                        job['unexpected']=True
                        lab.record('ammo.receipt.error',**fault())
                    lab.later(.6,self.verify_ammo,job,0)
                lab.record('ammo.submit',seq_id=job['seq'],payload=p['payload'],cost=p['cost'],index=p['index'])
                job['sent']=True
                BigWorld.player().inventory.setAndFillLayouts(live.invID,list(p['payload']),None,0,reply)
            except Exception:
                lab.record('ammo.request.error',**fault())
                self.finish('exception',u'炮弹提交异常，请检查车辆',bool(job.get('sent')))
        lab.later(15,timeout)
        try:
            BigWorld.player().shop.waitForSync(ready)
        except Exception:
            lab.record('ammo.sync.error',**fault())
            self.finish('cancel',u'商店未同步，已取消配弹')

    def verify_ammo(self,job,attempt):
        if self.pending is not job:
            return
        from CurrentVehicle import g_currentVehicle
        try:
            v=g_currentVehicle.itemsCache.items.getVehicle(job['inv'])
            p=job['plan']
            now=ammo_snapshot(v)
            before=p['snapshot']
            groups=checked_groups(v)
            self.lab.record('ammo.readback',seq_id=job['seq'],attempt=attempt,actual=now,groups=groups)
            if (groups!=job['groups'] or job.get('unexpected') or v.isAutoEquip!=job['renew'] or
                any(now[k]!=before[k] for k in ('auto','index','capacity','gun','group')) or
                set(now['sets'])!=set(before['sets']) or
                any(row!=before['sets'][i] for i,row in now['sets'].items() if i!=p['index'])):
                return self.finish('unexpected',u'配弹回执或其他方案发生变化，已暂停，请检查车辆',True)
            if job['reply']<0 and now==before:
                return self.finish('rejected',u'炮弹装配被拒绝，未重试')
            if job['reply']>=0 and now['installed']==now['draft']==now['sets'][p['index']]==p['target']:
                msg=u'%s 方案 %d 炮弹已调整，1/2/3 号位 %s 发，花费 %d 银币'%(value(v.shortUserName),
                     p['index']+1,u' / '.join(str(n) for cd,n in p['target']),p['cost'])
                self.finish('ammo_verified',msg)
                self.lab.notify(msg)
                return
            if attempt<3:
                return self.lab.later(.7,self.verify_ammo,job,attempt+1)
        except Exception:
            self.lab.record('ammo.readback.error',**fault())
        self.finish('unconfirmed',u'未确认配弹结果，已暂停，请检查车辆',True)

    def switch_layout(self,v,plan,target=0):
        import BigWorld
        lab=self.lab
        job=None
        try:
            groups=checked_groups(v)
            if (not groups or vehicle_problem(v,plan['info']) or groups[0][0]==target or target not in groups[0][3]
                or not v.isSetupSwitchActive(v.consumables.setupLayouts.groupID)):
                lab.record('layout.skip',vehicle=plan['info'],groups=groups)
                self.result=u'无法安全切换给养与炮弹方案，已跳过'
                lab.sync_state('plan')
                return
            self.sequence+=1
            shells=ammo_snapshot(v) if hasattr(v,'shells') else None
            if shells and (shells['group']!=1 or shells['index']!=groups[0][0] or target not in shells['sets']):
                lab.record('layout.skip',reason='shells_not_ready',ammo=shells)
                return
            job=self.pending=dict(seq=self.sequence,change=lab.change,rev=lab.revision,inv=v.invID,
                                  shells=shells,groups=groups,renew=v.isAutoEquip,manual=False,plan=plan,switch=True,target=target)
            self.result=u'正在切换给养与炮弹方案 %d'%(target+1)
            def reply(code,*args):
                if self.pending is job and 'reply' not in job:
                    job['reply']=code
                    lab.record('layout.reply',seq_id=job['seq'],code=value(code))
                    lab.later(.5,self.verify_switch,job,0)
            lab.record('layout.submit',seq_id=self.sequence,vehicle=plan['info'],groups=groups,groupID=1,target=target,ammo=shells)
            lab.later(10,self.verify_switch,job,4)
            BigWorld.player().inventory.changeVehicleSetupGroup(v.invID,v.consumables.setupLayouts.groupID,target,reply)
        except Exception:
            lab.record('layout.error',**fault())
            if job is not None:
                return self.finish('exception',u'方案切换结果未知，已暂停自动调整',True)
            self.result=u'无法核实方案，未切换'
        lab.sync_state('plan')

    def verify_switch(self,job,attempt):
        if self.pending is not job:
            return
        from CurrentVehicle import g_currentVehicle
        lab=self.lab
        try:
            v=g_currentVehicle.itemsCache.items.getVehicle(job['inv'])
            cons,boosters=job['groups']
            now=setup_snapshot(v.consumables)
            actual=setup_snapshot(v.battleBoosters)
            shells=ammo_snapshot(v) if job['shells'] else None
            lab.record('layout.readback',ammo=shells,seq_id=job['seq'],attempt=attempt,actual=now,directives=actual,
                       reply=job.get('reply'),renew=v.isAutoEquip,revision=lab.revision)
            if shells and any(shells[k]!=job['shells'][k] for k in ('sets','auto','group','gun','capacity')):
                return self.finish('mismatch',u'切换后炮弹方案发生变化，已暂停，请核对车辆',True)
            if actual!=boosters or v.isAutoEquip!=job['renew'] or now[3]!=cons[3]:
                return self.finish('mismatch',u'切换后给养、自动补给或战斗指令异常，已暂停装配',True)
            if job.get('reply',0)<0 and now==cons:
                return self.finish('rejected',u'客户端拒绝切换方案，未装配')
            if job.get('reply',-1)>=0 and now[0]==job['target'] and checked_groups(v) and (not shells or shells['index']==now[0]):
                current=g_currentVehicle.item
                if self.run:
                    self.last_layout=job['target']
                    self.finish('switched',u'已切换给养与炮弹方案 %d'%(job['target']+1))
                    return
                resume=(current and current.invID==job['inv'] and current.invID==self.last_inv
                        and lab.revision==job['rev'] and current.consumables.setupLayouts.layoutIndex==0)
                if current and current.invID==job['inv']:
                    self.last_layout=0
                self.finish('switched',u'已切换至第一套给养与炮弹')
                if resume:
                    self.check('first_ready')
                return
            if attempt<4:
                return lab.later(.6,self.verify_switch,job,attempt+1)
        except Exception:
            lab.record('layout.readback.error',**fault())
        self.finish('unconfirmed',u'未确认切换结果，已暂停装配，请检查车辆',True)

    def offer_data(self):
        if self.offer is None:
            return None
        plan=self.offer['plan']
        return dict(seq=self.offer['seq'],vehicle=plan['info']['title'],target=plan['target'],
                    cost=plan['cost'],missing=plan['missing'])

    def abort_offer(self,reason,seq=None):
        if not self.offer or (seq is not None and self.offer['seq']!=seq):
            return
        self.lab.record('purchase.cancel',seq_id=self.offer['seq'],reason=reason)
        self.offer=None
        if self.run:
            self.lab.later(.4,self.advance,self.run)
        self.result=u'未购买，已取消本次装配'
        self.lab.sync_state('equip')

    def answer(self,data):
        job=self.offer
        if not job or int(data.get('seq',-1))!=job['seq']:
            return
        if (data.get('action')!='approve' or data.get('cost')!=str(job['plan']['cost'])
            or job['rev']!=self.lab.revision or job['change']!=self.lab.change):
            return self.abort_offer('declined')
        self.offer=None
        job['approved']=True
        self.lab.record('purchase.approved',seq_id=job['seq'],cost=job['plan']['cost'])
        self.queue(job)
        self.lab.sync_state('plan')

    def queue(self,job):
        job['names']=source_names(layout_config(self.lab.config,job['plan']['index']),job['plan'],self.roster)
        self.pending=job
        self.result=u'正在复核车辆、库存和价格'
        self.lab.record('equip.queued',seq_id=job['seq'],manual=job['manual'],revision=job['rev'],cost=job['plan']['cost'])
        self.lab.later(.35,self.submit,job['seq'])

    def finish(self, status, msg, halt=False):
        job=self.pending
        self.pending=None
        self.halted=halt
        self.result=msg
        self.lab.record('equip.'+status,seq_id=job['seq'],halted=halt,result=msg)
        self.lab.sync_state('equip')
        if self.run:
            if halt or (job.get('switch') and status!='switched'):
                self.lab.record('cycle.stop',reason=status)
                self.run=None
            else:
                self.lab.later(.45,self.advance,self.run)
        if not halt and self.last_inv is not None and job['change']!=self.lab.change:
            self.lab.later(.5,self.lab.delayed_check,self.lab.change,'changed')
        if status=='verified':
            self.lab.record('notice.adjusted',seq_id=job['seq'],sources=job['plan']['sources'],
                            estimated=job['plan']['cost'],paid=job.get('paid'))
            try:
                self.lab.notify(success_notice(job))
            except Exception:
                self.lab.record('notice.format.error',**fault())
                self.lab.notify(msg)
        elif halt or status in ('rejected','cancel') or job['manual']:
            self.lab.notify(msg)

    def submit(self,seq):
        import BigWorld
        job=self.pending
        if not job or job['seq']!=seq or job.get('syncing'):
            return
        job['syncing']=True
        def ready(code,revision):
            if self.pending is not job or job.get('sent'):
                return
            if code<0 or revision is None:
                return self.finish('cancel',u'商店未同步，取消装配')
            self.commit(seq)
        def timeout():
            if self.pending is job and not job.get('sent'):
                self.finish('cancel',u'商店同步超时，取消装配')
        try:
            self.lab.later(8,timeout)
            BigWorld.player().shop.waitForSync(ready)
        except Exception:
            self.lab.record('equip.sync.error',**fault())
            if self.pending is job:
                self.finish('cancel',u'无法同步商店，取消装配')

    def commit(self, seq):
        from CurrentVehicle import g_currentVehicle
        import BigWorld
        lab=self.lab
        job=self.pending
        if not job or job['seq']!=seq:
            return
        sent=False
        try:
            v=g_currentVehicle.item
            if (not self.active_view or not lab.active(lab.epoch) or not v or not lab.loaded or lab.pending or
                job['rev']!=lab.revision or job['change']!=lab.change or
                (not job['manual'] and (not lab.config['auto'] or self.panel_open))):
                return self.finish('cancel',u'已取消过期操作')
            new=make_plan(lab.config,v,self.catalog())
            old=job['plan']
            lab.record('directive.preflight',seq_id=seq,expected=old['fingerprint'],live=checked_groups(v),
                       reason=new['reason'],target=new.get('target_ids'),revision=lab.revision)
            if (not new['change'] or new['fingerprint']!=old['fingerprint'] or new['payload']!=old['payload']
                or new['prices']!=old['prices'] or job['mode']!=lab.config['purchase']):
                return self.finish('cancel',u'车辆、配置、库存或价格已变化，已取消')
            if new['cost'] and not (job['mode']=='auto' or (job['mode']=='ask' and job['approved'])):
                return self.finish('cancel',u'未授权购买，已取消')
            from items import EQUIPMENT_TYPES
            inventory=BigWorld.player().inventory
            epoch=lab.epoch
            def result(code,err='',ext=None):
                if lab.epoch!=epoch or self.pending is not job or 'reply' in job:
                    return
                job['reply']=code
                lab.record('equip.reply',seq_id=seq,code=value(code))
                try:
                    bought=[]
                    for cd,raw,count in (ext or {}).get('eqs',[]):
                        from gui.shared.money import Money
                        price=Money.makeFromMoneyTuple(raw).toDict()
                        bought.append([cd,price,count])
                    if bought or (not new['cost'] and code>=0):
                        job['paid']=sum(p.get('credits',0)*n for _,p,n in bought)
                    lab.record('purchase.receipt',seq_id=seq,bought=bought,estimated=new['cost'])
                    if bought and (sorted([[cd,p.get('credits',0)*n] for cd,p,n in bought])!=sorted(new['prices'])
                        or any(a for _,p,_ in bought for k,a in p.items() if k!='credits')):
                        job['unexpected']=True
                except Exception:
                    lab.record('purchase.receipt.error',**fault())
                    job['unexpected']=True
                lab.later(.6,self.verify,seq,0)
            lab.record('equip.submit',seq_id=seq,manual=job['manual'],payload=new['payload'],index=new['index'],directive_tail=new['payload'][len(new['target_ids'])*2:],
                       cost=new['cost'],mode=job['mode'],approved=job['approved'])
            lab.later(10,self.verify,seq,3)
            job['sent']=sent=True
            inventory.setAndFillLayouts(v.invID,None,list(new['payload']),EQUIPMENT_TYPES.regular,result)
        except Exception:
            lab.record('equip.error',**fault())
            self.finish('exception',u'装配异常，已暂停自动调整' if sent else u'校验失败，未提交',sent)

    def verify(self,seq,attempt):
        job=self.pending
        if not job or job['seq']!=seq:
            return
        try:
            from CurrentVehicle import g_currentVehicle
            plan=job['plan']
            inv,cons,boosters,renew=plan['fingerprint']
            v=g_currentVehicle.itemsCache.items.getVehicle(inv)
            now=setup_snapshot(v.consumables)
            alt=lambda data:dict((i,x) for i,x in data[3].items() if i!=data[0])
            directives=setup_snapshot(v.battleBoosters)
            self.lab.record('directive.readback',seq_id=seq,attempt=attempt,expected=boosters,actual=directives,
                            layouts=now,original=cons,renew=v.isAutoEquip,reply=job.get('reply'))
            if directives!=boosters:
                return self.finish('directive_mismatch',u'战斗指令与提交前不同，已暂停装配，请核对两套配置',True)
            stable=(str(v.intCD)==plan['info']['vehicle'] and now[0]==cons[0] and
                    alt(now)==alt(cons) and setup_snapshot(v.battleBoosters)==boosters and v.isAutoEquip==renew)
            self.lab.record('equip.readback',seq_id=seq,attempt=attempt,actual=now[1],stable=stable)
            if job.get('unexpected'):
                return self.finish('unexpected',u'购买回执与预计不一致，已暂停，请检查账单和车辆',True)
            if stable and job.get('reply',0)<0 and now==cons:
                return self.finish('rejected',u'%s 装配请求被拒绝（%s），未重试'%(plan['info']['title'],job['reply']))
            if stable and job.get('reply',-1)>=0 and now[1]==plan['target_ids'] and now[2]==now[1] and now[3].get(now[0])==now[1]:
                if plan.get('distinct') and not job.get('confirmedOnce'):
                    job['confirmedOnce']=True
                    return self.lab.later(.8,self.verify,seq,attempt+1)
                if g_currentVehicle.item and g_currentVehicle.item.invID==inv:
                    self.current=pack_plan(make_plan(self.lab.config,v,self.catalog()))
                return self.finish('verified',u'%s 给养已调整并回读' % plan['info']['title'])
            if stable and attempt<3:
                return self.lab.later(1,self.verify,seq,attempt+1)
        except Exception:
            self.lab.record('equip.readback.error',**fault())
        self.finish('unconfirmed',u'未确认装配结果，本次车库会话已暂停自动调整，请检查车辆',True)


ALPHABET='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'


def portable(config):
    # Only these fields are shared. Never include account, spending or auto settings.
    out=dict((k,config[k]) for k in ('slots','short','rules','exclude'))
    if 'ammo' in config:
        out['ammo']=config['ammo']
    if config.get('second',secondary())!=secondary():
        out['second']=config['second']
    return out


def canonical(config):
    return json.dumps(portable(config),ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf8')


def share_id(config):
    import hashlib
    n=long(hashlib.sha256(canonical(config)).hexdigest()[:32],16)
    digits=''
    for _ in xrange(22):
        n,i=divmod(n,62)
        digits=ALPHABET[i]+digits
    return 'LJ1-'+digits


def offline_code(config):
    import base64,zlib
    return 'LJ0-'+base64.urlsafe_b64encode(zlib.compress(canonical(config),9)).rstrip('=')


def decode_offline(code):
    import base64,zlib
    raw=code[4:].encode('ascii')
    require(0<len(raw)<=262144 and all(x in ALPHABET+'-_' for x in raw))
    compressed=base64.urlsafe_b64decode(raw+'='*(-len(raw)%4))
    stream=zlib.decompressobj()
    data=stream.decompress(compressed+'!',196609)
    require(len(data)<=196608 and stream.unused_data=='!' and not stream.unconsumed_tail)
    return json.loads(data.decode('utf8'))


def share_task(aid,action,arg):
    require(action in ('identify','offline','receive'))
    if action=='receive':
        code=arg.strip()
        require(code.startswith('LJ0-'))
        incoming=decode_offline(code)
        require(type(incoming) is dict and set(incoming)-{'second','ammo'}==set(('slots','short','rules','exclude')))
        config=validate(dict(incoming,auto=False,purchase='never'))
        return dict(incoming=config,code=share_id(config),localCode=True)
    ident=share_id(arg)
    return dict(code=offline_code(arg) if action=='offline' else ident)


class ConfigWorker(object):
    def __init__(self):
        self.jobs, self.results = Queue.Queue(16), Queue.Queue()
        self.thread = threading.Thread(target=self.work, name='LJConfig')
        self.thread.daemon = True
        self.thread.start()

    def work(self):
        while True:
            job = self.jobs.get()
            if job is None:
                return
            aid, epoch, op, action, slots, expected = job
            start = time.time()
            try:
                if action in ('identify','offline','receive'):
                    details=share_task(aid,action,slots)
                else:
                    rev, saved = config_io(aid, action, slots, expected)
                    details = dict(revision=rev, config=saved)
            except TransferError as exc:
                reason,details=exc.args
                details['transfer']=reason
            except Exception:
                details = fault()
            details['ms'] = int(1000*(time.time()-start))
            self.results.put((aid, epoch, op, action, details))


class Lab(object):
    def __init__(self):
        self.log = Journal()
        self.aid = None
        self.life, self.garage = [], []
        self.epoch = self.change = self.scan = 0
        self.last_key = 0
        self.hook = None
        self.panel_hook = None
        self.root_hook = None
        self.root_command = self.root_model = None
        self.worker = ConfigWorker()
        self.rules = Garage(self)
        self.config = base_config()
        self.revision = self.op = self.serial = self.show = 0
        self.slots = DEFAULT
        self.pending = False
        self.loaded = False
        self.connected = False
        self.open_seen = 0
        self.ack = None
        self.transfer = None
        self.update_busy = False
        self.release_version = None
        self.close_token = 0
        self.prev = None

    def record(self, event, **kw):
        if self.aid:
            self.log.put(self.aid, event, epoch=self.epoch, **kw)

    def bind(self, bucket, obj, name, fn):
        try:
            listen(bucket, obj, name, fn)
            self.record('subscribe', signal=name)
        except Exception:
            note('cannot subscribe ' + name)
            self.record('subscribe.error', signal=name, **fault())

    def active(self, epoch):
        return self.aid and self.epoch == epoch and identity() == self.aid

    def later(self, delay, fn, *args):
        import BigWorld
        epoch = self.epoch

        def guarded():
            try:
                if self.active(epoch):
                    fn(*args)
            except Exception:
                self.record('callback.error', method=fn.__name__, **fault())
        BigWorld.callback(delay, guarded)

    def start(self):
        from PlayerEvents import g_playerEvents
        try:
            from gui.impl.lobby.hangar.presenters.user_missions_presenter import UserMissionsPresenter
            from gui.impl.gen.view_models.views.lobby.hangar.user_missions_plugin_model import UserMissionsPluginModel
            self.install_panel(UserMissionsPresenter, UserMissionsPluginModel)
            from gui.impl.gen.view_models.views.lobby.hangar.user_missions_widget_model import UserMissionsWidgetModel
            self.install_root(UserMissionsWidgetModel)
        except Exception:
            note('panel hook unavailable: ' + sys.exc_info()[0].__name__)
        try:
            from notification.actions_handlers import NotificationsActionsHandlers
            self.install_actions(NotificationsActionsHandlers)
        except Exception:
            note('notification hook unavailable: ' + sys.exc_info()[0].__name__)
        try:
            from gui.impl.lobby.hangar.random.random_hangar import RandomHangar
            self.rules.install(RandomHangar)
        except Exception:
            note('ordinary hangar unavailable; auto disabled')
        for name in ('onAccountBecomeNonPlayer', 'onAvatarBecomePlayer', 'onDisconnected'):
            self.bind(self.life, g_playerEvents, name, self.leave)
        self.bind(self.life, g_playerEvents, 'onAccountShowGUI', self.enter)
        note('v%s ready; inventory rules; LCtrl+LAlt+7/8/9' % VERSION)

    def install_root(self, cls):
        # Reserve the extra field and command before Wulf publishes the model.
        original, setup = cls.__init__, cls._initialize
        initializing = set()
        lab = self
        def initialize(model, properties=4, commands=1):
            if not lab.root_hook or (properties, commands) != (4, 1):
                return original(model, properties, commands)
            initializing.add(id(model))
            try:
                return original(model, 6, 2)
            finally:
                initializing.discard(id(model))
        def configure(model):
            setup(model)
            if not lab.root_hook or id(model) not in initializing:
                return
            try:
                model._addStringProperty('ljConfig', '')
                model._addStringProperty('ljVehicles', '[]')
                cmd = model._addCommand('onLJConfig')
                cmd += lab.config_event
                lab.root_command = cmd
                lab.root_model = model
                lab.connected = False
                lab.record('panel.root_ready')
                note('local model ready')
            except Exception:
                lab.record('panel.root.error', **fault())
                note('local model unavailable ' + sys.exc_info()[0].__name__)
        cls.__init__, cls._initialize = initialize, configure
        self.root_hook = cls, original, initialize, setup, configure

    def sync_state(self, status):
        self.serial += 1
        if status in ('saved','loaded','imported','error','rejected','exported','preview',
                      'import_missing','import_failed','import_invalid','export_failed'):
            self.ack=dict(serial=self.serial,status=status)
        if self.root_model is None:
            self.record('panel.unavailable', status=status)
            return
        data = dict(serial=self.serial, epoch=self.epoch, show=self.show, status=status,
                    revision=self.revision, slots=self.slots, loaded=self.loaded, pending=self.pending)
        try:
            with self.root_model.transaction() as vm:
                if status in ('roster','attached','inactive','loaded'):
                    vm._setString(5,json.dumps(self.rules.roster,separators=(',',':')))
                vm._setString(4,json.dumps(dict(data,openSeen=self.open_seen,ack=self.ack,change=self.change,config=self.config,current=self.rules.current,
                    preview=self.rules.selected,result=self.rules.result,halted=self.rules.halted,
                    transfer=self.transfer,offer=self.rules.offer_data(),applying=bool(self.rules.pending)),separators=(',',':')))
        except Exception:
            self.record('panel.sync.error', **fault())
            return
        data.pop('epoch')
        self.record('panel.sync', **data)

    def request_config(self, action, slots=None):
        if self.pending:
            self.record('config.busy', action=action)
            return
        self.transfer=None
        self.rules.abort_offer('config')
        self.op += 1
        if action == 'load':
            self.loaded = False
        if action=='save':
            if not isinstance(slots,dict):
                slots=dict(self.config,slots=list(slots))
            validate(slots)
        self.worker.jobs.put_nowait((self.aid, self.epoch, self.op, action, slots, self.revision))
        self.pending = True
        self.record('config.request', action=action, op=self.op, revision=self.revision)
        self.sync_state('pending')
        self.later(.08, self.poll, self.op)

    def poll(self, op):
        if not self.pending or op != self.op:
            return
        while True:
            try:
                owner, epoch, request_id, action, details = self.worker.results.get_nowait()
            except Queue.Empty:
                self.later(.1, self.poll, op)
                return
            if owner==self.aid and epoch==self.epoch and request_id==op:
                break
        self.pending = False
        if action in ('identify','offline','receive'):
            self.transfer=dict(op=op,action=action)
            if 'error' in details:
                self.transfer['failed']=details.get('transfer','share_failed')
                self.record('share.error',action=action,**details)
            else:
                self.transfer.update(details)
                if action!='receive':
                    try:
                        import BigWorld
                        self.transfer['copied']=BigWorld.wg_copyToClipboard(str(details['code'])) is not False
                    except Exception:
                        self.transfer['copied']=False
                self.record('share.ready',action=action,ms=details['ms'],copied=self.transfer.get('copied'),
                            offline=action=='offline' or (action=='receive' and self.transfer.get('localCode',False)),
                            draft=action=='receive',rule_count=len(details.get('incoming',{}).get('rules',[])))
            self.sync_state('shared')
            return
        if 'error' in details:
            reason=details.get('transfer')
            if reason:
                self.record('config.error',op=op,action=action,loaded=self.loaded,**details)
                self.sync_state(reason)
                self.notify(dict(import_missing=u'没有找到 lab-config/import.json，未更改当前规则。',
                                 import_failed=u'无法读取 import.json，未更改当前规则。',
                                 import_invalid=u'import.json 格式或规则无效，未更改当前规则。',
                                 export_failed=u'导出失败，未更改当前规则。')[reason])
                return
            self.loaded = False
            self.record('config.error', op=op, action=action, **details)
            self.sync_state('error')
            self.notify(u'配置读写失败，请检查插件日志。')
            return
        self.config = details.pop('config')
        self.slots = tuple(self.config['slots'])
        second=layout_config(self.config,1)
        details.update(second_slots=second['slots'],second_rules=len(second['rules']),
                       first_on_switch=self.config.get('firstOnSwitch',False),both=self.config.get('both',False),
                       ammo=self.config.get('ammo'),ammo_enabled=self.config.get('ammoEnabled'),ammo_buy=self.config.get('ammoBuy'))
        details.update(slots=self.slots,purchase=self.config['purchase'],rule_count=len(self.config['rules']),auto=self.config['auto'])
        self.revision = details['revision']
        self.loaded = True
        self.record('config.verified', op=op, action=action, **details)
        self.sync_state(dict(save='saved',export='exported',load='loaded',import_='imported').get(action,'imported'))
        if action=='save':
            self.notify(u'规则已保存并回读。切车自动调整' + (u'已启用' if self.config['auto'] else u'已关闭')
                        + u'，' + {'auto':u'允许自动购买','ask':u'提示确认后购买','never':u'禁止自动购买'}[self.config['purchase']])
        if action in ('save','import'):
            self.later(.25,self.rules.check,'saved')

    def config_event(self, data=None, *args):
        try:
            if not self.root_hook or not self.active(self.epoch):
                return
            action = data.get('action')
            if action not in ('identify','offline','receive','mount','open','close','select','save','load','duplicate','timeout','preview','apply','refresh','export','import','ui',
                              'approve','decline','link','opening','render','render_error','sync_error','hidden','detached'):
                self.record('panel.invalid')
                return
            if int(data.get('epoch',-1)) != self.epoch:
                self.record('panel.stale', action=action)
                return
            slots = tuple(data.get('slots','').split(','))
            self.connected = True
            if action == 'open' and int(data.get('show', -1)) == self.show:
                self.open_seen = self.show
                self.sync_state('opened')
            source = data.get('origin')
            self.record('panel.command', action=action, origin=source if source in ('consumables','shortcut','panel') else 'unknown',
                        slots=slots if len(slots)==3 and all(x in KINDS+('keep','inherit') for x in slots) else None,
                        valid=len(slots)==3 and all(x in KINDS+('keep','inherit') for x in slots)
                        and len(set(slots).intersection(KINDS))==sum(x in KINDS for x in slots))
            if action in ('approve','decline'):
                return self.rules.answer(data)
            if action in ('detached','close','opening'):
                self.rules.abort_offer(action)
            if action in ('link','ui','detached'):
                self.record('panel.entry',stage=action,detail=value(data.get('detail',''))[:80])
                if action=='detached':
                    self.rules.panel_open=False
            if action=='opening':
                self.close_token+=1
                self.rules.panel_open=True
            if action in ('render_error','sync_error','hidden'):
                self.rules.panel_open=False
                self.record('panel.ui_error', stage=action, detail=value(data.get('detail','')))
                if action != 'sync_error':
                    self.notify(u'本地配置窗口未就绪，请返回普通车库重试。')
            if action in ('mount','open','refresh'):
                if action=='open':
                    self.rules.panel_open=True
                if action=='refresh' or not self.rules.roster:
                    self.later(.05,self.rules.refresh)
                self.later(.1,self.rules.check,'preview')
            elif action=='close':
                opened=self.rules.panel_open
                self.rules.panel_open=False
                if opened and data.get('detail')=='user':
                    self.close_token+=1
                    self.later(0,self.after_close,self.close_token,self.change,0)
            elif action in ('identify','offline','receive'):
                require(self.loaded and not self.pending and int(data.get('revision',-1))==self.revision)
                arg=self.config
                if action=='receive':
                    arg=data.get('code','')
                    require(isinstance(arg,basestring) and 0<len(arg)<=262160)
                self.request_config(action,arg)
            elif action in ('load','export','import'):
                self.request_config(action)
            elif action in ('save','preview','apply'):
                if not self.loaded or self.pending or int(data.get('revision',-1))!=self.revision:
                    self.record('config.rejected')
                    self.sync_state('rejected')
                    return
                raw=data.get('payload','')
                require(len(raw)<=196608)
                if action=='apply':
                    require(self.rules.panel_open and int(data.get('change',-1))==self.change)
                    manual=json.loads(raw)
                    require(type(manual) is list and len(manual)==5)
                    self.rules.check('manual',manual)
                    return
                config=validate(json.loads(raw) if raw else dict(self.config,slots=list(slots)))
                if action=='save':
                    self.request_config('save',config)
                else:
                    self.rules.preview(config,data.get('vehicle',''))
        except Exception:
            self.record('panel.command.error', **fault())
            self.sync_state('rejected')

    def after_close(self, token, change, attempt):
        if token!=self.close_token or self.rules.panel_open or change!=self.change:
            self.record('panel.close.skip',reason='superseded')
            return
        if self.pending or self.rules.pending or self.rules.offer or self.rules.run:
            if attempt<100:
                return self.later(.1,self.after_close,token,change,attempt+1)
            self.record('panel.close.skip',reason='busy')
            return
        self.record('panel.close.check',revision=self.revision,auto=self.config['auto'])
        self.rules.check('closed')

    def check_update(self,manual=False,ignore=None):
        if self.update_busy:
            if manual:
                self.notify(u'正在检查插件更新，请稍候。')
            return
        try:
            import bklab_consumables_updates as updates
            result=Queue.Queue(1)
            self.update_busy=True
            self.record('update.start',manual=manual,ignore=ignore)
            updates.background(documents,self.aid,VERSION,manual,ignore,result)
            if manual and not ignore:
                self.notify(u'正在检查插件更新…')
            self.later(.2,self.poll_update,result,manual,0)
        except Exception:
            self.update_busy=False
            self.record('update.error',**fault())
            if manual:
                self.notify(u'暂时无法检查更新。')

    def poll_update(self,result,manual,attempt):
        try:
            status,version=result.get_nowait()
        except Queue.Empty:
            if attempt<60:
                return self.later(.2,self.poll_update,result,manual,attempt+1)
            status,version='timeout',None
        self.update_busy=False
        self.record('update.result',status=status,release=version,manual=manual)
        if status=='available':
            self.release_version=version
            links=[u'<a href="event:%srelease:%s:%s"><b>[%s]</b></a>'%(PREFIX,k,version,title)
                   for k,title in [('download',u'下载新版'),('ignore',u'忽略此版本')]]
            self.notify(u'发现适配当前客户端的 v%s，当前 v%s。\n\n%s'%(version,VERSION,u'　'.join(links)))
        elif status=='ignored':
            self.release_version=None
            self.notify(u'已忽略 v%s，新版本仍会提醒。'%version)
        elif manual:
            text={'current':u'当前已是最新版本。',
                  'incompatible':u'暂无适配当前游戏版本的更新。',
                  'unknown_client':u'无法识别当前游戏版本。'}
            self.notify(text.get(status,u'暂时无法获取版本清单，请稍后再试。'))

    def release_action(self,action):
        import BigWorld
        import bklab_consumables_updates as updates
        v=self.release_version
        if not v or not self.active(self.epoch):
            return
        if action==PREFIX+'release:ignore:'+v:
            self.check_update(True,v)
        elif action==PREFIX+'release:download:'+v:
            if BigWorld.wg_openWebBrowser(updates.download(v)) is False:
                self.notify(u'无法打开浏览器，请稍后重试。')

    def check_panel(self, ticket=None):
        if ticket is None:
            self.record('panel.handshake', connected=self.connected, model=self.root_model is not None)
        elif ticket==self.show and self.open_seen!=ticket:
            self.record('panel.open_timeout', connected=self.connected, show=ticket)
            self.notify(u'本地配置窗口未就绪，请返回普通车库重试。')

    def install_panel(self, cls, model_type):
        previous = cls._updatePlugins
        lab = self

        def update(presenter, *args, **kwargs):
            result = previous(presenter, *args, **kwargs)
            if lab.panel_hook:
                try:
                    with presenter.viewModel.transaction() as vm:
                        plugins = vm.getPlugins()
                        if ALIAS not in plugins:
                            model = model_type()
                            model.setUrl(ENTRY)
                            plugins.set(ALIAS, model)
                            lab.record('panel.registered')
                            note('panel registered')
                    if lab.aid and lab.root_model is not None:
                        lab.later(.05, lab.sync_state, 'attached')
                        lab.later(5, lab.check_panel)
                except Exception:
                    lab.record('panel.error', **fault())
                    note('panel error ' + sys.exc_info()[0].__name__)
            return result
        cls._updatePlugins = update
        self.panel_hook = cls, previous, update

    def uninstall_panel(self):
        if self.root_hook:
            cls, original, init_fn, setup, configure = self.root_hook
            self.root_hook = self.root_command = self.root_model = None
            if getattr(cls._initialize, 'im_func', cls._initialize) is configure:
                cls._initialize = getattr(setup, 'im_func', setup)
            if getattr(cls.__init__, 'im_func', cls.__init__) is init_fn:
                cls.__init__ = getattr(original, 'im_func', original)
        if self.panel_hook:
            cls, previous, update = self.panel_hook
            self.panel_hook = None
            if getattr(cls._updatePlugins, 'im_func', cls._updatePlugins) is update:
                cls._updatePlugins = getattr(previous, 'im_func', previous)

    def install_actions(self, cls):
        if self.hook:
            return
        previous = cls.handleAction
        actions = dict((PREFIX + key, key) for key, label in OPTIONS)

        def handle(handler, model, typeID, entityID, actionName):
            if self.hook and isinstance(actionName, basestring) and actionName in actions:
                self.run_option(actions[actionName], 'notification')
                return
            if self.hook and isinstance(actionName,basestring) and actionName.startswith(PREFIX+'release:'):
                try:
                    self.release_action(actionName)
                except Exception:
                    self.record('update.action.error',**fault())
                return
            return previous(handler, model, typeID, entityID, actionName)

        cls.handleAction = handle
        self.hook = cls, previous, handle

    def uninstall_actions(self):
        if self.hook:
            cls, previous, handle = self.hook
            self.hook = None
            if getattr(cls.handleAction, 'im_func', cls.handleAction) is handle:
                cls.handleAction = getattr(previous, 'im_func', previous)

    def notify(self, message):
        try:
            from gui import SystemMessages
            SystemMessages.pushMessage(u'履迹给养管理器 · ' + message,
                                       type=SystemMessages.SM_TYPE.Information)
        except Exception:
            self.record('notice.error', **fault())

    def leave(self, *args, **kwargs):
        self.update_busy = False
        self.release_version = None
        self.close_token += 1
        if self.aid:
            self.record('garage.leave', pending=self.pending)
        self.epoch += 1
        self.scan += 1
        self.aid = self.prev = None
        self.pending = self.loaded = False
        self.revision = self.show = 0
        self.open_seen = 0
        self.ack = None
        self.transfer = None
        self.connected = False
        self.slots = DEFAULT
        self.config = base_config()
        self.rules.reset()
        if self.root_model is not None:
            self.sync_state('inactive')
        clear(self.garage)

    def enter(self, *args, **kwargs):
        self.leave()
        self.attach(self.epoch, 0)

    def attach(self, epoch, attempt):
        if epoch != self.epoch:
            return
        try:
            import BigWorld
            self.aid = identity()
            if not self.aid:
                if attempt < 10:
                    BigWorld.callback(.5, lambda: self.attach(epoch, attempt + 1))
                else:
                    note('account unavailable')
                return
            self.record('garage.enter', attempt=attempt, python=list(sys.version_info[:3]))
            from CurrentVehicle import g_currentVehicle
            self.bind(self.garage, g_currentVehicle, 'onChanged', self.changed)
            self.bind(self.garage, g_currentVehicle, 'onChangeStarted', self.changing)
            self.request_config('load')
            self.later(1.5, self.initial)
            self.later(2,self.watch_layout,epoch)
            self.later(4, self.snapshot, 'settled')
            self.later(12, self.check_update)
        except Exception:
            note('garage attach error ' + sys.exc_info()[0].__name__)
            self.record('garage.error', **fault())

    def watch_layout(self,epoch):
        if not self.active(epoch):
            return
        try:
            from CurrentVehicle import g_currentVehicle
            v=g_currentVehicle.item
            r=self.rules
            if (v and r.active_view and not r.pending and not r.panel_open and r.last_inv==v.invID
                and r.last_layout!=v.consumables.setupLayouts.layoutIndex):
                r.abort_offer('layout')
                r.check('layout')
        except Exception:
            self.record('layout.watch.error',**fault())
        self.later(1,self.watch_layout,epoch)

    def initial(self):
        import BigWorld
        try:
            from gui import InputHandler
            self.bind(self.garage, InputHandler.g_instance, 'onKeyDown', self.key)
        except Exception:
            self.record('input.error', **fault())
        menu = u'左 Ctrl + 左 Alt + 7 本地配置'
        if self.hook:
            menu = u'\n\n'.join(u'<a href="event:%s%s"><b>[%s]</b></a>' %
                               (PREFIX, key, label) for key, label in OPTIONS)
        self.notify(u'v%s\n切车自动调整%s\n\n%s' % (VERSION, (u'已开启' if self.config['auto'] else u'已关闭') if self.loaded else u'加载中', menu))
        self.record('notice.menu', buttons=bool(self.hook), root_bound=self.root_command is not None)
        inv = getattr(BigWorld.player(), 'inventory', None)
        self.record('capabilities', **dict((k, callable(getattr(inv, k, None)))
                    for k in ('equipEquipments', 'setAndFillLayouts')))
        self.snapshot('initial')

    def changing(self, *args, **kw):
        self.change += 1
        self.rules.abort_offer('vehicle')
        self.record('vehicle.start', change=self.change)

    def changed(self, *args, **kw):
        self.change += 1
        self.rules.abort_offer('vehicle')
        self.record('vehicle.changed', change=self.change)
        try:
            self.later(.3, self.snapshot, 'changed', self.change)
        except Exception:
            self.record('schedule.error', **fault())

    def snapshot(self, reason, change=None):
        if change is not None and change != self.change:
            self.record('snapshot.superseded', change=change)
            return
        from CurrentVehicle import g_currentVehicle
        start = time.clock()
        vehicle = g_currentVehicle.item
        if vehicle is None:
            self.record('snapshot.empty', reason=reason)
            if reason == 'manual':
                self.notify(u'当前车辆尚未就绪，请稍后再试。')
            return
        data = inspect_vehicle(vehicle)
        try:
            data['ammo']=ammo_snapshot(vehicle)
            data['shell_types']=[(x.intCD,value(x.type),x.descriptor.isGold) for x in vehicle.shells.installed.getItems()]
        except Exception:
            data['ammo_error']=fault()
        diff = sorted(k for k in data if not self.prev or data[k] != self.prev.get(k))
        self.prev = data
        self.later(.2, self.delayed_check, self.change, reason)
        self.record('snapshot', reason=reason, change=self.change, vehicle=data,
                    changed=diff, ms=round(1000 * (time.clock() - start), 3))
        if reason == 'manual':
            self.notify(u'已采集当前车辆的给养信息。')

    def delayed_check(self, change, reason):
        if change==self.change:
            self.rules.check(reason)

    def key(self, event):
        try:
            import BigWorld, Keys
            if event.key not in (Keys.KEY_7, Keys.KEY_8, Keys.KEY_9):
                return
            if not (BigWorld.isKeyDown(Keys.KEY_LCONTROL) and BigWorld.isKeyDown(Keys.KEY_LALT)
                    and self.active(self.epoch) and time.time() - self.last_key > 1):
                return
            self.last_key = time.time()
            self.run_option({Keys.KEY_7:'config', Keys.KEY_8:'vehicle',
                             Keys.KEY_9:'catalog'}[event.key], 'keyboard')
        except Exception:
            self.record('key.error', **fault())

    def run_option(self, option, source):
        try:
            if not self.active(self.epoch):
                return
            self.record('option', option=option, source=source)
            if option == 'config':
                self.show += 1
                self.sync_state('open')
                self.later(3, self.check_panel, self.show)
                if not self.root_model:
                    self.notify(u'请进入普通车库后重试。')
            elif option == 'disable':
                if not self.loaded or self.pending:
                    self.notify(u'配置尚未就绪，请稍后重试。')
                elif not self.config['auto']:
                    self.notify(u'切车自动调整已经关闭。')
                else:
                    self.request_config('save',dict(self.config,auto=False))
            elif option == 'update':
                self.check_update(True)
            elif option == 'vehicle':
                self.snapshot('manual')
            elif option == 'catalog':
                self.catalog()
        except Exception:
            self.record('option.error', option=option, **fault())
            self.notify(u'操作失败，详情请查看插件日志。')

    def catalog(self):
        from CurrentVehicle import g_currentVehicle
        from gui.shared.gui_items import GUI_ITEM_TYPE
        self.scan += 1
        self.record('catalog.request', scan=self.scan)
        start = time.clock()
        found = g_currentVehicle.itemsCache.items.getItems(GUI_ITEM_TYPE.EQUIPMENT)
        items = list(found.values())
        self.record('catalog.begin', scan=self.scan, count=len(items), ms=round(1000*(time.clock()-start), 3))
        self.batch(self.scan, items, 0)

    def batch(self, scan, items, pos):
        if scan != self.scan:
            return
        self.record('catalog.items', scan=scan, offset=pos,
                    items=[item(obj) for obj in items[pos:pos+10]])
        if pos + 10 < len(items):
            self.later(.05, self.batch, scan, items, pos+10)
        else:
            self.record('catalog.end', scan=scan, count=len(items))
            self.notify(u'已读取库存目录，共 %d 项。' % len(items))


def init():
    global _lab
    if _lab is None:
        try:
            _lab = Lab()
            _lab.start()
        except Exception:
            note('init error ' + sys.exc_info()[0].__name__)
            fini()


def fini():
    global _lab
    if _lab is not None:
        _lab.rules.uninstall()
        _lab.uninstall_panel()
        _lab.uninstall_actions()
        _lab.leave()
        clear(_lab.life)
        _lab.worker.jobs.put_nowait(None)
        _lab.log.done.set()
        _lab = None




