const assert=require('node:assert/strict'),fs=require('node:fs');
const controls=[];
class Element {
    constructor(){this.style={};this.children=[];this.handlers={};}
    appendChild(el){el.parentNode=this;this.children.push(el);}
    removeChild(el){this.children.splice(this.children.indexOf(el),1);}
    get firstChild(){return this.children[0];}
    addEventListener(name,fn){this.handlers[name]=fn;}
    find(text){return this.textContent===text?this:this.children.map(x=>x.find(text)).find(Boolean);}
    click(){this.handlers.click({stopPropagation(){}});}
}
(async()=>{
    const uri=path=>'data:text/javascript;base64,'+Buffer.from(path).toString('base64');
    const local=fs.readFileSync('experiment/local.js','utf8');
    const js=fs.readFileSync('experiment/entry.js','utf8').replace('./local.js',uri(local));
    const entry=(await import(uri(js))).default;
    const elem=(type,props)=>({type,props});
    const ui={jsx:elem,jsxs:elem};
    const state={serial:1,show:0,epoch:7,revision:0,slots:['large_med','large_repair','auto_fire'],loaded:true};
    const model={get ljConfig(){return JSON.stringify(state)},onLJConfig:d=>controls.push(d)};
    const body=new Element();
    global.document={body,createElement:()=>new Element()};
    global.window={module_externals:{jsxRuntime:ui},subViews:{ids:()=>[4],get:()=>({model})}};
    const pushes=[];
    window.model={route:'/hangar/loadout/consumables',navigateTo(args){pushes.push(args.route);}};
    let poll;
    global.setInterval=fn=>{poll=fn;return 1};
    const p=await entry.plugin();
    await p.init();
    function render(type,css='AmmunitionSetup_dealPanel_64ad50ed'){
        const {className}=ui.jsx('Panel',{type,className:css}).props;
        const check=elem('checkbox',{className:'DealPanel_checkbox__active_53e6aee9',onCheckedChange(){throw Error()}});
        const cancel=elem('StockButton',{'data-test-id':'dealPanelCancel',theme:'secondary',size:'small',disabled:true,onClick(){throw Error('cancel');}});
        const actions=elem('actions',{children:[null,elem('div',{children:cancel})]});
        const prices=elem('prices',{className:'DealPanel_leftBlock_e9fb0b4a',children:[null,actions]});
        const result=ui.jsxs('row',{className,children:[check,prices]}).props.children;
        assert.equal(result[1],prices);
        return {check,first:result[0]};
    }
    for(const type of ['shells','equipment','instructions']){
        const {check,first}=render(type);assert.equal(check,first);
    }
    const strip=render('consumables','AmmunitionPanel');assert.equal(strip.first,strip.check);
    const {check,first}=render('consumables');
    assert.equal(first.props.children[0],check);
    const button=first.props.children[1].props.children.props;
    assert.equal(first.props.children[1].props.children.type,'StockButton');
    assert.equal(button.disabled,undefined);
    assert.equal(button.theme,'secondary');
    first.props.children[1].props.onMouseDown({button:0});
    button.onClick();
    assert.deepEqual(pushes,['/hangar/{root}']);
    poll();assert.equal(body.children.length,0);
    await p.destroy();await p.init();
    poll();assert.equal(body.children.length,0);
    window.model.route='/hangar/{root}';
    document.querySelector=()=>({});
    poll();assert.equal(body.children.length,0);
    document.querySelector=()=>null;
    poll();await new Promise(r=>setTimeout(r,150));poll();
    assert.equal(controls.filter(e=>e.action==='opening').length,1);
    assert.equal(controls.find(e=>e.action==='opening').origin,'consumables');
    assert.equal(body.children.length,1);
    assert.equal(body.find('保存到本机').handlers.click,undefined);
    body.find('大急救箱').parentNode.click();
    body.find('小急救包').click();
    assert.ok(body.find('保存到本机').handlers.click);
    body.find('小急救包').parentNode.click();
    body.find('大急救箱').click();
    assert.equal(body.find('保存到本机').handlers.click,undefined);
    body.find('大急救箱').parentNode.click();
    body.find('食物给养').click();
    body.find('保存到本机').click();
    assert.equal(controls.at(-1).slots,'food,large_repair,auto_fire');
    assert.equal(controls.at(-1).action,'save');
    state.serial++;state.slots[0]='food';state.status='plan';state.ack={serial:3,status:'saved'};state.revision=1;poll();
    assert.ok(body.find('已保存并回读本地配置  ·  版本 1'));
    assert.equal(body.find('保存到本机').handlers.click,undefined);
    body.find('关闭').click();
    assert.equal(body.children.length,0);
    state.offer={seq:7,vehicle:'演示车',target:['大急救箱','大修理箱','可乐'],missing:['可乐'],cost:20000};
    state.serial++;poll();
    assert.ok(body.find('履迹给养管理器'));
    assert.ok(body.find('安装预计需要花费 20000 银币，是否购买？'));
    body.find('确认购买').click();
    assert.equal(controls.at(-1).action,'approve');assert.equal(controls.at(-1).seq,'7');
    state.offer={seq:8,ammo:true,vehicle:'110',index:1,draft:['38','0','2'],target:['18','18','4'],missing:[],cost:0};
    state.serial++;poll();
    assert.ok(body.find('原计划：38 / 0 / 2'));
    assert.ok(body.find('新计划：18 / 18 / 4'));
    body.find('确认装填').click();
    assert.equal(controls.at(-1).seq,'8');
    state.offer={...state.offer,seq:9,cost:5000,missing:['银币弹 5 发']};
    state.serial++;poll();
    assert.ok(body.find('需购买：银币弹 5 发'));
    body.find('购买并装填').click();
    assert.equal(controls.at(-1).cost,'5000');
    state.offer=null;
    state.show++;state.serial++;poll(300);
    assert.ok(body.find('食物给养'));
    body.find('恢复默认').click();assert.ok(body.find('大急救箱'));
    await p.destroy();
    assert.equal(body.children.length,0);assert.equal(ui.jsx,elem);
    await p.init();poll();assert.equal(body.children.length,0);
    window.model.route='/hangar/loadout/consumables';
    const stale=render('consumables').first.props.children[1].props.children.props;
    await p.destroy();
    stale.onClick();assert.equal(pushes.length,2);
    window.model.route='/hangar/{root}';await p.init();poll();
    await new Promise(r=>setTimeout(r,150));poll();
    assert.equal(body.children.length,1);
    await p.destroy();
    console.log('PASS native navigation before open, detach, late click, no shortcut replay');
    console.log('OK: native entry scope, local drop-down, save, close, notice reopen, reset');
})().catch(e=>{console.error(String(e));process.exitCode=1});

