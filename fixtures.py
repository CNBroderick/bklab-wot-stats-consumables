# -*- coding: utf-8 -*-
import mod_bklab_consumables_lab as m
class Obj(object):
    def __init__(self,**kw):
        self.__dict__.update(kw)

def item(n,i):
    desc=Obj(checkCompatibilityWithVehicle=lambda v:(True,None),
             checkCompatibilityWithEquipment=lambda o:True,
             checkCompatibilityWithActiveEquipment=lambda o:True)
    return Obj(name=n,userName=n,isHidden=False,defaultLayoutValue=(i,1),getBuyPrice=lambda:Obj(price=Obj(toDict=lambda:dict(credits=10000))),intCD=i,inventoryCount=5,isInInventory=True,isBuiltIn=False,descriptor=desc)
catalog={n:item(n,i+1) for i,n in enumerate(sorted(set(m.ITEM_NAMES.values()+m.FOODS.values())-{None}))}
def group(*values):
    layout=Obj(getItems=lambda compact:list(values))
    other=Obj(getItems=lambda compact:[None]*len(values))
    obj=Obj(layoutCapacity=len(values),installed=layout,layout=layout,
               setupLayouts=Obj(capacity=2,groupID=1 if len(values)>1 else 2,layoutIndex=0,setups={0:layout,1:other}))
    obj.setupLayouts.isInSetup=lambda x:any(x in row.getItems(False) for row in obj.setupLayouts.setups.values())
    return obj
def vehicle(n):
    return Obj(invID=n,intCD=n+100,level=8,shortUserName='test',name='usa:test',roleLabel='role_HT_break',
        isPremium=True,isSpecial=False,type='heavyTank',isOnlyForEpicBattles=False,isInInventory=True,
        isInBattle=False,isInPrebattle=False,isLocked=False,isAwaitingBattle=False,rentalIsOver=False,
        isEvent=False,isOnlyForEventBattles=False,isModeHidden=False,isAutoEquip=True,descriptor=Obj(),
        isSetupSwitchActive=lambda gid:gid==1,consumables=group(catalog['largeRepairkit'],catalog['largeMedkit'],catalog['autoExtinguishers']),
        battleBoosters=group(item('directive',77)))
