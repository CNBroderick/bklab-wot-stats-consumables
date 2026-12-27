const kinds=["small_med","large_med","small_repair","large_repair","manual_fire","auto_fire","food","fuel","premium_fuel","keep","inherit"];
const names=["小急救包","大急救箱","小修理箱","大修理箱","手动灭火器","自动灭火器","食物给养","高质量燃油","优质燃油","保持原样","继承"];
const defaults=["large_med","large_repair","auto_fire"];
const dims=["vehicle","role","type","attr","level"];
const titles={vehicle:"指定车辆",role:"车辆角色",type:"车辆类型",attr:"车辆属性",level:"车辆等级",exclude:"排除车辆"};
const levels=["I","II","III","IV","V","VI","VII","VIII","IX","X","XI"];
const dict={
    nation:{china:"中国",ussr:"苏联",germany:"德国",usa:"美国",france:"法国",uk:"英国",japan:"日本",czech:"捷克",sweden:"瑞典",poland:"波兰",italy:"意大利"},
    type:{lightTank:"轻型坦克",mediumTank:"中型坦克",heavyTank:"重型坦克","AT-SPG":"自行反坦克炮",SPG:"自行火炮"},
    attr:{premium:"金币车",special:"特种车",standard:"银币车"},
    level:levels.reduce((d,n,i)=>{d[i+1]=n+" 级";return d;},{}),
    role:{role_HT_assault:"突击型重坦",role_HT_break:"突破型重坦",role_HT_support:"支援型重坦",role_HT_universal:"全能型重坦",
        role_MT_assault:"突击型中坦",role_MT_support:"支援型中坦",role_MT_universal:"全能型中坦",role_MT_sniper:"狙击型中坦",
        role_LT_scout:"侦察型轻坦",role_LT_universal:"全能型轻坦",role_LT_support:"支援型轻坦",
        role_ATSPG_assault:"突击型反坦克炮",role_ATSPG_universal:"全能型反坦克炮",role_ATSPG_sniper:"狙击型反坦克炮",role_ATSPG_support:"支援型反坦克炮",role_SPG:"自行火炮"}
};
const label=id=>names[kinds.indexOf(id)]||"未知";
const clone=obj=>JSON.parse(JSON.stringify(obj));
const trim=(text,n)=>text.length>n?text.slice(0,n-1)+"…":text;
const rank=r=>dims.findIndex(key=>r.match[key]?.length);
function findModel(accept=m=>m?.ljConfig&&typeof m.onLJConfig==='function'){
    const roots=[window],views=window.subViews;
    try{const ids=views.ids();for(let i=0;i<ids.length;i++){try{roots.push(views.get(ids[i]));}catch(_){}}}catch(_){}
    for(const root of roots){
        try{const m=root?.model;if(accept(m))return m;}catch(_){}
    }
}
const GARAGE="/hangar/{root}",SUPPLIES="/hangar/loadout/consumables";
function routerModel(){
    return findModel(m=>typeof m?.route==="string"&&m.route.startsWith("/hangar/")&&typeof m.navigateTo==="function");
}
function routeOf(router){return router?.route?.replace(/\/$/,"");}
// The user missions widget can be destroyed while the loadout is on screen.
// Keep only the handoff ticket on the hangar window, not the old widget model.
function navigation(){
    return window.__ljConsumablesNavigation??=( {ticket:null,shortcut:"",epoch:null} );
}
function el(parent,tag,css,text){
    const n=document.createElement(tag);
    for(const rule of css.split(";")){
        const i=rule.indexOf(":");if(i<1)continue;
        n.style[rule.slice(0,i).replace(/-([a-z])/g,(_,c)=>c.toUpperCase())]=rule.slice(i+1);
    }
    if(text!==undefined)n.textContent=text;
    parent.appendChild(n);return n;
}
const div=(parent,css="",text)=>el(parent,"div",css,text);
const row="display:flex;flex-direction:row;align-items:center;";
const between=row+"justify-content:space-between;";
const col="display:flex;flex-direction:column;";
const base="background-color:#34404a;color:#eae6db;border:1rem solid #535f66;";
const gold="background-color:#edb35c;color:#241c14;border:1rem solid #ffd18a;";
const active="background-color:#4b4031;color:#ffd38c;border:1rem solid #b48647;";
const dim="font-size:15rem;color:#acbac4;";
const h="font-size:20rem;font-weight:bold;";
const mask="position:absolute;left:0;top:0;right:0;bottom:0;width:100%;height:100%;pointer-events:auto;background-color:rgba(4,9,14,0.78);display:flex;align-items:center;justify-content:center;";
function listen(n,fn){
    if(!fn){n.style.opacity="0.42";return;}
    n.addEventListener("click",e=>{e.stopPropagation?.();fn();});
    n.addEventListener("mouseenter",()=>{n.style.opacity="0.76";});
    n.addEventListener("mouseleave",()=>{n.style.opacity="1";});
}
function button(p,t,fn,style=base,width=100){
    const n=div(p,row+"justify-content:center;height:34rem;cursor:pointer;font-size:16rem;width:"+width+"rem;"+style,t);
    listen(n,fn);return n;
}
function input(p,placeholder,value,fn,width){
    const n=el(p,"input",base+"height:34rem;width:"+width+"rem;padding:0 10rem;font-size:16rem;");
    n.type="text";n.placeholder=placeholder;n.value=value;
    // Match the native carousel search box. Leave the default text and IME
    // actions intact, but keep both halves of the shortcut inside the input.
    const isolate=e=>{
        if(e.keyCode!==27&&e.key!=="Escape")e.stopPropagation();
    };
    for(const event of ["keydown","keypress","keyup"])n.addEventListener(event,isolate);
    n.addEventListener("input",()=>fn(n.value));return n;
}
function empty(n){while(n.firstChild)n.removeChild(n.firstChild);}
function problem(c){
    for(const r of [c,...c.rules]){
        const a=r.slots.filter(k=>k!=="keep"&&k!=="inherit");
        if(new Set(a).size!==a.length)return "同一条规则不能重复指定相同给养";
        if(r===c)continue;
        if(rank(r)<0)return "请给新规则至少选择一项条件";
        if(r.slots.every(k=>k==="inherit"))return "请至少覆盖一个栏位";
        if(r.name.length>40)return "规则名称最多 40 字";
    }
    return "";
}
function match(r,v){return r.enabled&&dims.every(k=>!r.match[k]?.length||r.match[k].includes(v[k]));}
export function counts(c,vehicles){
    const totals=c.rules.map(()=>[0,0]);
    for(const v of vehicles){
        if((v.capacity!=null&&v.capacity!==3)||c.exclude.includes(v.vehicle))continue;
        let taken=0;
        c.rules.forEach((r,i)=>{
            if(!match(r,v))return;
            totals[i][0]++;
            const bits=r.slots.reduce((m,k,j)=>k==="inherit"?m:m|(1<<j),0);
            if(bits&~taken)totals[i][1]++;
            taken|=bits;
        });
    }
    return totals;
}
export function createPanel(){
    let layer,host,model,state,config,roster=[],vehicles={},prevRoster,dirty=false;
    let selected=-1,tab=0,page=0,shown=0,waiting="",deadline=0,modal=null,notice="",counter=0;
    let verified=null,previewId="",syncFail=false,lastRaw="";
    let layout=0;
    const blank=()=>({slots:["keep","keep","keep"],short:{"1":["keep"],"2":["keep","keep"]},rules:[]});
    const editor=()=>layout?config.second:config;
    const current=()=>selected<0?editor():editor().rules[selected]||editor();
    const autoName=r=>{
        if(!r?.match)return "默认规则";
        const parts=["vehicle","level","attr","type","role"].filter(k=>r.match[k]?.length).map(k=>{
            const values=r.match[k];
            const labels=values.slice(0,2).map(x=>pretty(k,x));
            return labels.join("、")+(values.length>2?" 等 "+values.length+" 项":"");
        });
        return r.name.trim()||parts.join(" · ")||"新规则";
    };
    const pretty=(k,id)=>k==="vehicle"||k==="exclude"||k==="preview"?vehicles[id]?.title||("#"+id):dict[k]?.[id]||id;
    function send(action,origin="panel",detail="",extra={}){
        if(!state&&action==="link")poll(true);
        if(!model||!state)return false;
        try{
            const msg={action,origin,detail,change:String(state.change),epoch:String(state.epoch),revision:String(state.revision),
                       slots:(config?current().slots:defaults).join(","),show:String(state.show),...extra};
            model.onLJConfig(msg);return true;
        }catch(_){return false;}
    }
    let baseline="",footerNode,quoteLayer,quoteId=0;
    function signature(c){
        const sorted=a=>(a||[]).slice().sort();
        return JSON.stringify([!!c.both,!!c.ammoEnabled,!!c.ammoBuy,c.ammo,!!c.firstOnSwitch,c.second?signature(c.second):null,c.auto,c.purchase||"never",c.slots,c.short["1"],c.short["2"],sorted(c.exclude),
            c.rules.map(r=>[r.id,r.enabled,r.name,r.slots,dims.map(k=>sorted(r.match[k]))])]);
    }
    function removeQuote(){
        if(quoteLayer)quoteLayer.parentNode?.removeChild(quoteLayer);
        quoteLayer=null;
    }
    function quote(q){
        if(!q){removeQuote();quoteId=0;return;}
        if(quoteId===q.seq)return;
        removeQuote();quoteId=q.seq;
        quoteLayer=div(document.body||document.documentElement,mask+"z-index:21000;");
        const panel=div(quoteLayer,col+"width:570rem;padding:28rem;background-color:#202a32;color:#eae7dc;border:1rem solid #697881;font-size:18rem;");
        div(panel,h+"color:#ffd189;","履迹给养管理器");
        if(q.ammo){
            div(panel,"margin:14rem 0;",q.vehicle+" · 方案 "+q.index+" 当前实装 0 发，是否替换游戏配弹计划？");
            div(panel,dim,"原计划："+q.draft.join(" / "));
            div(panel,"margin:12rem 0;","新计划："+q.target.join(" / "));
            div(panel,dim,q.cost?"需购买："+q.missing.join("、"):"可用库存充足，无需购买。");
            div(panel,"margin:14rem 0;color:#ffd189;","预计花费 "+q.cost+" 银币");
        }else{
            div(panel,"margin:20rem 0;line-height:26rem;",q.vehicle+" 应安装 "+q.target.join(" / ")+"。");
            div(panel,dim,"库存不足："+q.missing.join("、"));
            div(panel,"margin:14rem 0;color:#ffd189;","安装预计需要花费 "+q.cost+" 银币，是否购买？");
        }
        div(panel,dim+"margin-bottom:20rem;","切换车辆或 30 秒内未确认将取消本次操作。");
        const bar=div(panel,between);
        const answer=action=>{
            if(!quoteLayer||quoteId!==q.seq)return;
            removeQuote();send(action,"panel","",{seq:String(q.seq),cost:String(q.cost)});
        };
        button(bar,"取消",()=>answer("decline"),base,140);
        button(bar,q.ammo?(q.cost?"购买并装填":"确认装填"):"确认购买",()=>answer("approve"),gold,160);
    }
    function reset(){
        config=clone(state?.config||{slots:state?.slots||defaults,rules:[],exclude:[],auto:false});
        if(!config.short)config.short={"1":["keep"],"2":["keep","keep"]};
        if(!config.second)config.second=blank();
        shareResult="";baseline=signature(config);dirty=false;notice="";modal=null;verified=null;waiting="";
        if(selected>=editor().rules.length)selected=-1;
    }
    function edit(redraw=true){
        dirty=signature(config)!==baseline;verified=null;notice="";
        if(redraw)draw();else if(footerNode){empty(footerNode);drawFooter(footerNode);}
    }
    function request(action,payload,vehicle=""){
        if(waiting||state?.pending||(action==="save"&&!dirty))return;
        if(action==="save"||action==="preview"){
            const warning=ammoError()||problem(config)||problem(config.second);
            if(warning){notice=warning;draw();return;}
            payload=config;
        }
        waiting=action;deadline=Date.now()+5500;modal=null;
        const raw=payload?JSON.stringify(payload).replace(/[^\x00-\x7f]/g,c=>"\\u"+("000"+c.charCodeAt(0).toString(16)).slice(-4)):"";
        if(!send(action,"panel","",{payload:raw,vehicle})){waiting="";notice="通信未连接，请返回车库重试";}
        draw();
    }
    function close(user=false){
        if(!layer)return;
        send("close","panel",user?"user":"lifecycle");layer.parentNode?.removeChild(layer);layer=host=null;modal=null;waiting="";
    }
    function leaveLoadout(stage,origin="consumables"){
        const navigationState=navigation();
        if(navigationState.ticket&&navigationState.ticket.until>Date.now())return;
        const router=routerModel();
        if(routeOf(router)!==SUPPLIES){
            send("link",origin,"route-missing");
            console.warn("[LJCM] consumables route unavailable");
            return;
        }
        navigationState.ticket={origin,stage,epoch:state?.epoch??navigationState.epoch,until:Date.now()+8000};
        send("link",origin,"back-request:"+stage);
        try{
            // Same route and command as the native loadout Escape action.
            router.navigateTo({route:GARAGE});
        }catch(e){
            navigationState.ticket=null;
            send("link",origin,"back-failed:"+e.name);
        }
    }
    function resume(){
        const nav=navigation(),ticket=nav.ticket;
        if(!ticket||!state)return;
        if(ticket.until<=Date.now()||state.status==="inactive"||
           (ticket.epoch!=null&&ticket.epoch!==state.epoch)){
            nav.ticket=null;send("link",ticket.origin,"back-expired");return;
        }
        const route=routeOf(routerModel());
        if(route&&route!==GARAGE&&route!==SUPPLIES){
            nav.ticket=null;send("link",ticket.origin,"back-interrupted");return;
        }
        if(route!==GARAGE||document.querySelector?.(".lj-consumables-open")||!state.loaded||state.pending){
            ticket.readyAt=null;return;
        }
        if(!ticket.readyAt){ticket.readyAt=Date.now()+120;return;}
        if(Date.now()<ticket.readyAt)return;
        nav.ticket=null;
        send("link",ticket.origin,"back-ready:"+ticket.stage);
        open(ticket.origin);
    }
    function open(origin){
        if(routeOf(routerModel())===SUPPLIES)return leaveLoadout("shortcut",origin);
        send("opening",origin);
        if(layer&&host){
            if(origin==="shortcut"&&!waiting){tab=0;modal=null;draw();}
            send("open",origin);return;
        }
        try{
            selected=-1;tab=page=0;previewId="";shareText=shareResult="";reset();
            layer=div(document.body||document.documentElement,mask+"z-index:20000;");
            host=div(layer,col+"position:relative;box-sizing:border-box;width:1000rem;height:616rem;padding:24rem;background-color:#1d262e;color:#eae7dc;border:1rem solid #646a6d;font-size:16rem;");
            draw();
            const first=host;
            setTimeout(()=>{
                if(!host||host!==first)return;
                const rect=host.getBoundingClientRect?.();
                if(rect&&(rect.width<10||rect.height<10)){send("hidden",origin);close();return;}
                send("open",origin);
            },180);
        }catch(e){send("render_error",origin,"open "+e.name);close();}
    }
    function confirm(text,run){
        modal=p=>{
            div(p,h,"确认操作");
            div(p,"margin:20rem 0;width:580rem;line-height:24rem;",text);
            const r=div(p,between);
            button(r,"返回",dismiss);
            button(r,"确认",()=>{modal=null;run();},gold);
        };draw();
    }
    function dismiss(){modal=null;draw();}
    function makeRule(source){
        const r={name:"",enabled:true,match:{},slots:["inherit","inherit","inherit"],...source,id:"r"+Date.now()+String(++counter)};
        const pos=editor().rules.findIndex(o=>rank(o)>rank(r));
        selected=pos<0?editor().rules.length:pos;
        editor().rules.splice(selected,0,r);page=Math.floor(selected/6);edit();
    }
    function add(){
        modal=p=>{
            const header=div(p,between);
            div(header,h,"添加规则");button(header,"返回",dismiss);
            const line=(text,fn)=>button(p,text,()=>{modal=null;fn();},base,580);
            div(p,dim+"margin:16rem 0;","模板创建后，可以再添加条件和调整优先级。");
            line("空白规则",()=>makeRule({}));
            if(state?.current)line("当前车辆 · "+state.current.info.title,()=>makeRule({match:{vehicle:[state.current.info.vehicle]}}));
            line("自行火炮 · 食物与优质燃油",()=>makeRule({match:{type:["SPG"]},slots:["food","inherit","premium_fuel"]}));
            line("金币车 · 经济搭配",()=>makeRule({match:{attr:["premium"]},slots:["small_med","small_repair","auto_fire"]}));
            line("创建食物白名单或黑名单",foodTemplate);
        };draw();
    }
    function foodTemplate(){
        let slot=2,replace="auto_fire",black=false;
        modal=p=>{
            const header=div(p,between);div(header,h,"食物名单模板");button(header,"返回",dismiss);
            div(p,dim+"margin:18rem 0;","白名单只给指定车辆装食物。黑名单只给指定车辆换灭火器。");
            let r=div(p,between);
            [0,1,2].forEach(i=>button(r,(4+i)+" 号键",()=>{slot=i;draw();},i===slot?active:base,184));
            r=div(p,between+"margin:12rem 0;");
            ["manual_fire","auto_fire"].forEach(k=>button(r,label(k),()=>{replace=k;draw();},replace===k?active:base,280));
            r=div(p,between);
            [false,true].forEach(v=>button(r,v?"黑名单":"白名单",()=>{black=v;draw();},v===black?active:base,280));
            div(p,"margin:18rem 0;color:#ffce85;","默认第 "+(slot+4)+" 键 → "+label(black?"food":replace)+"，指定车辆 → "+label(black?replace:"food"));
            const conflict=editor().slots.findIndex((x,i)=>i!==slot&&(x==="food"||x===replace));
            if(conflict!==-1)div(p,dim+"margin-bottom:10rem;","同时将原 "+(slot+4)+" 号键的 "+label(editor().slots[slot])+" 移至 "+(conflict+4)+" 号键。");
            button(p,"更新默认栏位并选择车辆",()=>{
                const next=black?"food":replace;
                const old=editor().slots[slot];
                const other=editor().slots.findIndex((x,i)=>i!==slot&&(x==="food"||x===replace));
                if(other!==-1)editor().slots[other]=old;
                editor().slots[slot]=next;
                const slots=["inherit","inherit","inherit"];slots[slot]=black?replace:"food";
                modal=null;makeRule({slots});pick("vehicle");
            },gold,580);
        };draw();
    }
    function pick(key){
        const car=["vehicle","exclude","preview"].includes(key);
        const original=key==="exclude"?config.exclude:key==="preview"?[previewId]:current().match[key]||[];
        let values=original.slice(),search="",index=0;
        const fields=["level","nation","role"];
        const filters={level:[],nation:[],role:[]};
        const choices=Array.from(new Set([...(car?roster.map(v=>v.vehicle):Object.keys(dict[key])),...original.filter(Boolean)]));
        const text=id=>car&&vehicles[id]?levels[Number(vehicles[id].level)-1]+"  "+pretty(key,id):pretty(key,id);
        const normalize=s=>s.toLowerCase().split(/\s+/).join("");
        const results=f=>{
            const query=normalize(search);
            return choices.filter(id=>normalize(text(id)).includes(query)&&(!car||fields.every(k=>
                !f[k].length||(vehicles[id]&&f[k].includes(vehicles[id][k]||"unknown")))));
        };
        const resetFilters=f=>{for(const k of fields)f[k]=[];};
        function filterDialog(){
            const draft=clone(filters);
            const options={level:dict.level,nation:{...dict.nation},role:{...dict.role,unknown:"无角色"}};
            for(const v of roster)if(v.nation&&!options.nation[v.nation])options.nation[v.nation]=v.nation;
            modal=p=>{
                const header=div(p,between);
                div(header,h,"筛选坦克");
                button(header,"重置筛选",()=>{resetFilters(draft);draw();},base,122);
                button(header,"返回",()=>{modal=picker;draw();},base,84);
                fields.forEach(k=>{
                    div(p,dim+"margin:8rem 0 4rem;",({level:"等级",nation:"国籍",role:"角色"})[k]+"　"+(draft[k].length?"已选 "+draft[k].length:"不限"));
                    const cols=k==="role"?4:6;
                    let line;
                    Object.keys(options[k]).forEach((id,i)=>{
                        if(i%cols===0)line=div(p,row+"margin-bottom:4rem;");
                        const on=draft[k].includes(id);
                        const option=button(line,options[k][id],()=>{
                            draft[k]=on?draft[k].filter(x=>x!==id):draft[k].concat(id);
                            draw();
                        },on?active:base,cols===4?139:90);
                        option.style.marginRight="5rem";
                        option.style.height="29rem";
                        option.style.fontSize="15rem";
                    });
                });
                const footer=div(p,between+"margin-top:10rem;");
                div(footer,dim,"同类任选，跨类同时满足　·　匹配 "+results(draft).length+" 辆");
                button(footer,"应用筛选",()=>{
                    for(const k of fields)filters[k]=draft[k];
                    index=0;modal=picker;draw();
                },gold,144);
            };
            draw();
        }
        function picker(p){
            const header=div(p,between);
            div(header,h,key==="preview"?"选择试算车辆":titles[key]);button(header,"取消",dismiss);
            const filter=div(p,between+"margin:12rem 0;");
            if(car){
                const bar=div(p,between+"margin-bottom:10rem;");
                const summary=fields.filter(k=>filters[k].length).map(k=>filters[k].map(id=>id==="unknown"?"无角色":pretty(k,id)).join("、"));
                button(bar,summary.length?"修改筛选":"筛选坦克",filterDialog,summary.length?active:base,106);
                div(bar,dim,summary.length?trim(summary.join(" / "),21):"等级　国籍　角色");
                button(bar,"重置筛选",()=>{resetFilters(filters);search="";index=0;draw();},base,106);
            }
            const box=div(p,col+"height:286rem;");
            const footer=div(p,between);
            let visible=[];
            function list(){
                empty(box);empty(footer);
                const ids=results(filters);
                index=Math.min(index,Math.max(0,Math.ceil(ids.length/14)-1));
                let line;
                visible=ids.slice(index*14,index*14+14);
                visible.forEach((id,i)=>{
                    if(i%2===0)line=div(box,between+"margin-bottom:5rem;");
                    const chosen=values.includes(id);
                    button(line,(chosen?"✓  ":"")+trim(text(id),17),()=>{
                        if(key==="preview"){previewId=id;verified=null;modal=null;request("preview",null,id);return;}
                        values=chosen?values.filter(x=>x!==id):values.concat(id);list();
                    },chosen?active:base,282);
                });
                if(!ids.length)div(box,dim,"没有匹配项，请调整搜索或筛选条件。");
                button(footer,"上页",index?()=>{index--;list();}:null,base,74);
                div(footer,dim,(index+1)+" / "+Math.max(1,Math.ceil(ids.length/14))+"　共 "+ids.length+" 项"+(key==="preview"?"":"　已选 "+values.length));
                button(footer,"下页",(index+1)*14<ids.length?()=>{index++;list();}:null,base,74);
                if(key!=="preview")button(footer,"确认选择",()=>{
                    if(key==="exclude")config.exclude=values;
                    else{
                        const r=current(),before=rank(r);r.match[key]=values;
                        if(before<0&&rank(r)>=0){
                            editor().rules.splice(selected,1);
                            selected=editor().rules.findIndex(o=>rank(o)>rank(r));
                            if(selected<0)selected=editor().rules.length;
                            editor().rules.splice(selected,0,r);page=Math.floor(selected/6);
                        }
                    }
                    modal=null;edit();
                },gold,150);
            }
            input(filter,"搜索",search,s=>{search=s;index=0;list();},290);
            if(key!=="preview"){
                button(filter,"全选本页",()=>{values=Array.from(new Set(values.concat(visible)));list();},base,122);
                button(filter,"清空已选",()=>{values=[];list();},base,110);
            }
            list();
        }
        modal=picker;draw();
    }
    function choose(i,capacity=3){
        const slots=capacity===3?current().slots:editor().short[String(capacity)];
        modal=p=>{
            const header=div(p,between);div(header,h,(4+i)+" 号键 · 选择给养");button(header,"取消",dismiss);
            div(p,dim+"margin:15rem 0;","保持原样锁定现有物品。继承会继续匹配下一条规则。");
            let line;
            kinds.slice(0,selected<0?10:11).forEach((k,j)=>{
                if(j%3===0)line=div(p,between+"margin-bottom:8rem;");
                button(line,label(k),()=>{
                    const r={slots},other=slots.indexOf(k);
                    if(other>=0&&other!==i&&!["inherit","keep"].includes(k))r.slots[other]=r.slots[i];
                    r.slots[i]=k;modal=null;edit();
                    send("select");
                },slots[i]===k?active:base,184);
            });
        };draw();
    }
    function rules(p){
        const left=div(p,col+"box-sizing:border-box;width:305rem;height:410rem;background-color:#161e25;padding:14rem;");
        const right=div(p,col+"width:620rem;height:410rem;");
        let bar=div(left,between);div(bar,dim,"优先级从上到下");
        button(bar,"＋ 添加",editor().rules.length<128?add:null,gold,96);
        const totals=counts({...editor(),exclude:config.exclude},roster);
        page=Math.min(page,Math.max(0,Math.ceil(editor().rules.length/6)-1));
        const entries=div(left,col+"height:245rem;margin:8rem 0;");
        editor().rules.slice(page*6,page*6+6).forEach((r,i)=>{
            const idx=page*6+i;
            const line=div(entries,between+"margin-bottom:6rem;");
            button(line,(idx+1)+"  "+(r.enabled?"":"[停] ")+trim(autoName(r),12),()=>{selected=idx;draw();},idx===selected?active:base,271);
        });
        if(!editor().rules.length)div(entries,dim+"margin:30rem 0;","当前仅使用默认规则。");
        bar=div(left,between);
        button(bar,"上页",page?()=>{page--;draw();}:null,base,75);
        div(bar,dim,(page+1)+" / "+Math.max(1,Math.ceil(editor().rules.length/6)));
        button(bar,"下页",page*6+6<editor().rules.length?()=>{page++;draw();}:null,base,75);
        div(left,"height:12rem;");
        button(left,"默认规则  ·  最低优先级",()=>{selected=-1;draw();},selected===-1?active:base,271);
        const r=current();
        if(r===editor()){
            div(right,h,"三栏车辆 · 默认给养");
            div(right,dim+"margin:15rem 0;","没有被上级规则覆盖的栏位，使用以下搭配。");
        }else{
            const move=delta=>{const i=selected;selected+=delta;editor().rules.splice(i,1);editor().rules.splice(selected,0,r);page=Math.floor(selected/6);edit();};
            bar=div(right,between);
            input(bar,"留空自动命名",r.name,v=>{r.name=v;edit(false);},242);
            button(bar,r.enabled?"已启用":"已停用",()=>{r.enabled=!r.enabled;edit();},r.enabled?active:base,83);
            button(bar,"上移",selected>0?()=>move(-1):null,base,64);
            button(bar,"下移",selected+1<editor().rules.length?()=>move(1):null,base,64);
            button(bar,"复制",editor().rules.length<128?()=>makeRule(clone(r)):null,base,64);
            button(bar,"删除",()=>confirm("删除这条规则？保存后生效。",()=>{editor().rules.splice(selected,1);selected=-1;edit();}),base,64);
            div(right,dim+"margin:9rem 0;",trim(autoName(r),24)+"　匹配 "+totals[selected][0]+" 辆 · 实际贡献 "+totals[selected][1]+" 辆");
            dims.forEach(k=>{
                const values=r.match[k]||[];
                const line=div(right,between+"margin-bottom:5rem;");
                div(line,dim,titles[k]);
                button(line,values.length?trim(values.map(x=>pretty(k,x)).join("、"),22)+"  ("+values.length+")":"不限",()=>pick(k),values.length?active:base,490);
            });
        }
        bar=div(right,between+"margin-top:14rem;");
        r.slots.forEach((k,i)=>{
            const cell=div(bar,col);
            div(cell,"font-size:16rem;color:#efb35a;margin-bottom:5rem;",(i+4)+" 号键");
            const n=button(cell,"",()=>choose(i),base,198);
            div(n,"",label(k));div(n,"margin-left:14rem;","▼");
        });
        if(r===editor()){
            for(const cap of [1,2]){
                div(right,h+"margin:18rem 0 6rem;",cap===1?"一栏车辆":"两栏车辆");
                const line=div(right,row);
                editor().short[String(cap)].forEach((k,i)=>{
                    const btn=button(line,(4+i)+" 号键　"+label(k),()=>choose(i,cap),base,235);
                    btn.style.marginRight="10rem";
                });
            }
            div(right,dim+"margin-top:18rem;","一栏、两栏独立配置，不套用三栏规则。排除名单始终优先。");
            div(right,dim+"margin-top:6rem;","自带标准大修理箱的车辆优先沿用内置修理箱，不另购修理箱。");
        }else div(right,dim+"margin-top:12rem;","同一条件多选取并集，不同条件同时满足。");
    }
    function preview(p){
        const block=div(p,col+"width:945rem;height:406rem;");
        let r=div(block,between);
        div(r,h,dirty?"未保存规则试算":"规则预览");
        button(r,"选择车辆",()=>pick("preview"),base,146);
        button(r,"试算当前车辆",()=>{previewId="";request("preview");},active,164);
        const v=verified||(dirty||previewId?null:state?.current);
        if(!v){div(block,dim+"margin-top:36rem;","等待车库数据，请点击试算当前车辆。");return;}
        const info=v.info;
        div(block,"margin:15rem 0;color:#ffce86;",info.title+"　当前方案 "+(v.index?"II":"I")+"　"+[levels[Number(info.level)-1],pretty("type",info.type),pretty("role",info.role)||"无角色",pretty("attr",info.attr)||"未知属性"].join("  /  "));
        const source=id=>id==="short:1"?"一栏车辆":id==="short:2"?"两栏车辆":id==="default"?"默认规则":autoName((v.index?config.second:config).rules.find(x=>x.id===id));
        if(!v.excluded){
            r=div(block,between);
            v.slots.forEach((kind,i)=>{
                const card=div(r,col+"box-sizing:border-box;width:300rem;height:141rem;padding:14rem;background-color:#141c23;");
                div(card,dim,(4+i)+" 号键  ·  "+(v.before[i]||"空"));
                div(card,h+"margin:8rem 0;",v.target[i]||label(kind));
                div(card,dim,"来源  "+trim(source(v.sources[i]),13));
                div(card,dim,"仓库  "+(v.builtin&&v.targetIds?.[i]===v.builtin?"内置 · 无限":v.stock[i]??"—"));
            });
        }
        div(block,"margin-top:15rem;color:#eec991;",v.reason);
        div(block,dim+"margin:8rem 0;",v.excluded?"优先于所有规则":trim("命中  "+(v.matches.map(id=>source(id)+(v.sources.includes(id)?"":"（被覆盖）")).join(" → ")||source(v.sources[0])),52));
        const can=state?.loaded&&!state.pending&&!dirty&&!waiting&&verified&&v.change&&state?.current?.info.vehicle===info.vehicle&&!state?.applying&&!state?.halted;
        const apply=()=>request("apply",[info.vehicle,v.targetIds,v.before,v.prices||[],v.index||0]);
        const applyText=v.cost?info.title+" 将安装 "+v.target.join(" / ")+"，预计花费 "+v.cost+" 银币，确认购买并装配？":"确认从库存装配当前车辆的给养？自动补给开关保持原样。";
        button(block,"应用到当前车辆",can?()=>v.cost&&config.purchase==="ask"?apply():confirm(applyText,apply):null,gold,210);
        div(block,dim+"margin-top:8rem;",dirty?"保存后才能应用。":info.vehicle!==state?.current?.info.vehicle?"只能应用到车库当前车辆。":state?.result||"试算不会更改车库。");
    }
    let ammoIndex=0;
    function blankAmmo(){
        const rule=()=>({threshold:80,ratio:[70,20,10],fixed:false,order:["standard","premium","he"]});
        return {same:true,sets:[rule(),rule()]};
    }
    function ammoError(){
        if(!config.ammo)return "";
        for(const [i,r] of config.ammo.sets.entries()){
            if(![r.threshold,...r.ratio].every(x=>Number.isInteger(x)&&x>=0&&x<=100))return "方案 "+(i+1)+" 请填写 0 到 100 的整数";
            if(r.ratio.reduce((a,b)=>a+b,0)!==100)return "方案 "+(i+1)+" 三种炮弹的比例之和须为 100%";
        }
        return "";
    }
    function ammunition(p){
        const a=config.ammo||blankAmmo();
        const update=(redraw=true)=>{config.ammo=a;edit(redraw);};
        const block=div(p,col+"width:945rem;height:410rem;");
        let line=div(block,between);
        button(line,config.both?"双方案检查 · 开":"双方案检查 · 关",()=>{
            if(config.both){config.both=false;config.ammoEnabled=config.ammoBuy=false;edit();}
            else confirm("打开切车自动调整后，会检查两套给养，必要时临时切换炮弹与给养，完成后恢复原方案或回到第一套。已有给养购买设置仍生效。",()=>{config.both=true;edit();});
        },config.both?active:base,210);
        button(line,config.ammoEnabled?"自动配弹 · 开":"自动配弹 · 关",()=>{
            if(config.ammoEnabled){config.ammoEnabled=config.ammoBuy=false;update();}
            else confirm("切车自动调整将检查两套给养和炮弹。默认只用现有炮弹，原给养购买权限不变。",()=>{config.both=config.ammoEnabled=true;update();});
        },config.ammoEnabled?active:base,200);
        button(line,config.ammoBuy?"银币买弹 · 开":"银币买弹 · 关",config.ammoEnabled?()=>{
            if(config.ammoBuy){config.ammoBuy=false;update();}
            else confirm("允许自动花费银币补足两套缺少的炮弹，包括高价金币弹。每次切车都可能扣费，空弹架与原生自动补给计划冲突时会单独确认。不会使用金币。",()=>{config.ammoBuy=true;update();});
        }:null,config.ammoBuy?active:base,210);
        div(block,dim+"margin:10rem 0;",config.auto?"换车时检查，优先用库存和另一套已装炮弹。排除车辆跳过。":"手动模式。请在「自动调整与排除」开启切车自动调整。");
        line=div(block,between);
        for(const i of [0,1])button(line,i?"第二套炮弹":"第一套炮弹",()=>{ammoIndex=i;draw();},ammoIndex===i?active:base,175);
        button(line,a.same?"第二套沿用第一套":"第二套独立设置",()=>{
            if(a.same&&JSON.stringify(a.sets[1])===JSON.stringify(blankAmmo().sets[1]))a.sets[1]=clone(a.sets[0]);
            a.same=!a.same;ammoIndex=1;update();
        },a.same?active:base,255);
        const locked=ammoIndex===1&&a.same,r=a.sets[locked?0:ammoIndex];
        const names={standard:"银币弹",premium:"金币弹",he:"高爆弹"};
        function number(parent,title,n,write){
            div(parent,dim,title);
            if(locked){div(parent,h,n+"%");return;}
            input(parent,title,n==null?"":String(n),s=>{
                write(/^\d{1,3}$/.test(s)?Number(s):null);update(false);
                total.textContent=ammoError()||"合计 100%";
            },70);
            div(parent,dim,"%");
        }
        line=div(block,between+"margin:20rem 0 14rem;");
        number(line,"剩余低于",r.threshold,n=>r.threshold=n);
        div(line,dim,"时按以下比例补满。等于阈值不补，0% 关闭补充。");
        line=div(block,between);
        Object.keys(names).forEach((key,i)=>number(line,names[key],r.ratio[i],n=>r.ratio[i]=n));
        line=div(block,between+"margin:12rem 0 4rem;");
        div(line,dim,"比例预设");
        for(const preset of [[70,20,10],[60,30,10],[45,45,10]]){
            button(line,preset.join(" / "),locked?null:()=>{r.ratio=preset.slice();update();},
                   r.ratio.join()===preset.join()?active:base,137);
        }
        const total=div(line,dim+"width:318rem;",ammoError()||"合计 100%");
        line=div(block,between+"margin:10rem 0;");
        button(line,r.fixed?"固定弹序 · 开":"固定弹序 · 关",locked?null:()=>{r.fixed=!r.fixed;update();},r.fixed?active:base,168);
        r.order.forEach((k,i)=>button(line,(i+1)+" 号键 · "+names[k],locked||!r.fixed?null:()=>{
            modal=box=>{
                div(box,h+"margin-bottom:18rem;",(i+1)+" 号键 · 选择炮弹");
                const row=div(box,between);
                Object.keys(names).forEach(key=>button(row,names[key],()=>{
                    const other=r.order.indexOf(key);r.order[other]=k;r.order[i]=key;modal=null;update();
                },key===k?active:base,166));
                button(box,"返回",dismiss);
            };draw();
        },base,182));
        div(block,dim+"margin:8rem 0;",locked?"当前沿用第一套。点「第二套沿用第一套」可改为独立设置。":"点位置交换弹种。捷克轻坦无金币弹时，AP / APCR / HE 分别对应三类比例。");
    }

    function settings(p){
        const block=div(p,col+"width:945rem;height:410rem;");
        let r=div(block,between);div(r,h,"切车时");
        button(r,config.firstOnSwitch?"优先第一套 · 开":"优先第一套 · 关",()=>{
            if(config.firstOnSwitch){config.firstOnSwitch=false;edit();}
            else confirm("开启自动调整后，每次切车优先切回第一套给养，同时切换至第一套炮弹。不会切换战斗指令。",()=>{config.firstOnSwitch=true;edit();});
        },config.firstOnSwitch?active:base,224);
        button(r,config.auto?"自动调整已开启":"自动调整已关闭",()=>{
            if(config.auto){config.auto=false;edit();}
            else confirm("确认保存后，进车库或切车时允许真实装配。库存不足时按下方购买设置处理。",()=>{config.auto=true;edit();});
        },config.auto?active:base,220);
        div(block,dim+"margin:16rem 0;","优先第一套仅在自动调整开启时生效，同时切换炮弹。手动切到第二套后按第二套调整。");
        r=div(block,between+"margin:4rem 0 10rem;");
        div(r,h,"给养库存不足时");
        for(const [mode,title] of [["never","禁止自动购买"],["ask","提示确认后购买"],["auto","允许自动购买"]]){
            const choose=()=>{config.purchase=mode;edit();};
            button(r,(config.purchase===mode?"✓  ":"")+title,()=>{
                if(config.purchase===mode)return;
                if(mode==="auto")confirm("保存后，自动调整时可直接花费银币购买缺少的给养。每次切车均可能产生费用，空弹架与原生自动补给计划冲突时会单独确认。",choose);
                else choose();
            },config.purchase===mode?active:base,202);
        }
        div(block,dim,"仅支持银币。金额按商店当前价格估算，实际以游戏结算为准。");
        r=div(block,between+"margin:12rem 0;");
        div(r,h,"排除名单  ·  "+config.exclude.length+" 辆");
        button(r,"管理排除车辆",()=>pick("exclude"),base,220);
        div(block,dim,trim(config.exclude.map(id=>pretty("vehicle",id)).join("、")||"排除车辆不会被任何规则调整。",54));
        div(block,h+"margin-top:30rem;","配置文件");
        div(block,dim+"margin:10rem 0;","文档 / 坦克世界战绩 / 当前账号 / consumables / lab-config");
        div(block,dim+"margin-bottom:12rem;","导出已保存规则至 export-时间戳.json。导入读取 import.json 并新增版本，自动调整与购买关闭。");
        r=div(block,row);
        button(r,"导出规则",()=>request("export"),base,164);div(r,"width:16rem;");
        button(r,"导入规则",()=>confirm("从 lab-config/import.json 导入。成功后替换当前规则、丢弃草稿并关闭自动调整和购买。编辑现有规则请直接点「保存到本机」。",()=>request("import")),base,164);
        div(r,"width:16rem;");button(r,"刷新车辆列表",()=>send("refresh"),base,180);
    }
    let shareText="",shareResult="";
    function transfer(action){
        if(waiting||state?.pending)return;
        if(dirty&&action!=="receive"){notice="请先保存规则再分享";draw();return;}
        if(action==="receive"&&!shareText.trim()){notice="请粘贴离线分享码";draw();return;}
        waiting=action;deadline=Date.now()+12000;notice="";shareResult="";
        if(!send(action,"panel","",{code:action==="receive"?shareText.trim():""})){
            waiting="";notice="本机通信不可用";
        }
        draw();
    }
    function sharing(p){
        const block=div(p,col+"width:945rem;height:410rem;");
        div(block,h,"分享已保存的配置");
        div(block,dim+"margin:12rem 0;","包括给养规则、炮弹比例与顺序、指定和排除车辆。不含账号、自动调整或购买授权。");
        let r=div(block,between);
        const enabled=!dirty&&!waiting&&state?.loaded&&!state.pending;
        button(r,"复制本地 ID",enabled?()=>transfer("identify"):null,base,280);
        button(r,"复制离线分享码",enabled?()=>transfer("offline"):null,gold,280);
        div(block,dim+"margin:12rem 0;",dirty?"保存后可生成分享码。":"本地 ID 用于核对规则是否一致。请发送完整的 LJ0- 离线分享码。");
        if(shareResult){
            const out=input(block,"分享结果",shareResult,()=>{},910);
            out.readOnly=true;
        }
        div(block,h+"margin-top:24rem;","导入配置");
        div(block,dim+"margin:10rem 0;","导入后先查看草稿，保存后才会替换现有配置并关闭自动调整和购买。");
        r=div(block,between);
        input(r,"粘贴 LJ0- 离线分享码",shareText,s=>{shareText=s;},714);
        button(r,"导入为草稿",!waiting&&state?.loaded&&!state.pending?()=>{
            if(dirty)confirm("导入成功后将替换未保存的草稿，是否继续？",()=>transfer("receive"));
            else transfer("receive");
        }:null,gold,176);
        div(block,dim+"margin-top:16rem;","分享码仅在本机解析。");
    }
    function transferred(result){
        if(!result||result.action!==waiting)return;
        waiting="";
        if(result.failed){
            notice="离线码无效，原配置已保留";
        }else if(result.incoming){
            config=clone(result.incoming);if(!config.second)config.second=blank();layout=0;selected=-1;page=tab=0;modal=null;shareText="";edit(false);
            notice=dirty?"已导入草稿，请核对后保存":"导入内容与现有配置一致";
        }else{
            shareResult=result.code;
            notice=result.copied?"已复制到剪贴板":"请复制面板中的分享结果";
        }
    }
    function dismissPanel(){
        if(dirty)confirm("关闭将放弃尚未保存的修改。",()=>close(true));else close(true);
    }
    const tabs=[
        ["给养规则",rules],["炮弹设置",ammunition],["规则预览",preview],
        ["自动调整与排除",settings],["分享配置",sharing]
    ];
    function draw(){
        if(!host)return;
        empty(host);
        const header=div(host,between);div(header,h+"color:#ffd189;","履迹给养管理器　/　0.0.1");
        tabs.forEach(([text,render],i)=>button(header,text,()=>{
            tab=i;draw();if(render===preview){previewId="";request("preview");}
        },tab===i?active:base,render===settings?152:104));
        button(header,"关闭",dismissPanel,base,84);
        const summary=div(host,between+"margin:4rem 0 5rem;");
        if(tabs[tab][1]===rules){
            for(const i of [0,1])button(summary,i?"第二套给养":"第一套给养",()=>{layout=i;selected=-1;page=0;draw();},layout===i?active:base,134);
        }
        div(summary,dim,"车库 "+roster.length+" 辆 · "+(config.auto?"切车自动调整":"手动模式")+" · "+(state?.current?.info.title||"等待车辆")+" · 当前 "+(state?.current?.index?"II":"I")+" · 版本 "+(state?.revision||0));
        const main=div(host,between+"height:410rem;");
        tabs[tab][1](main);
        const footer=div(host,between+"margin-top:16rem;");
        footerNode=footer;drawFooter(footer);
        if(modal){
            const cover=div(host,mask+"z-index:10;");
            const box=div(cover,col+"box-sizing:border-box;width:632rem;padding:24rem;background-color:#202a32;border:1rem solid #697881;");
            modal(box);
        }
    }
    function drawFooter(footer){
        const msg=!model?"通信未连接，请返回车库重试":waiting||state?.pending?"等待本机处理…":!state?.loaded?"配置未加载，请检查文件后重新读取":notice||(dirty?"未保存的修改":"已读取本地配置");
        div(footer,"width:475rem;color:#ead2a5;",trim(msg,32));
        button(footer,"恢复默认",()=>{if(tabs[tab][1]===ammunition){config.ammo=blankAmmo();config.ammoBuy=config.ammoEnabled=config.both=false;edit();return;}editor().slots=layout?blank().slots:defaults.slice();editor().short={"1":["keep"],"2":["keep","keep"]};selected=-1;tab=0;edit();},base,125);
        button(footer,"重新读取",()=>dirty?confirm("重新读取将放弃未保存的修改。",()=>request("load")):request("load"),base,125);
        button(footer,"保存到本机",dirty&&model&&state?.loaded&&!state.pending&&!waiting?()=>request("save"):null,gold,155);
    }
    function poll(manual=false){
        try{
            const next=findModel();
            if(!next){if(model){quote(null);close();state=model=null;shown=0;}return;}
            const incoming=next.ljConfig;
            if(!manual&&model===next&&incoming===lastRaw&&!waiting){resume();return;}
            const data=JSON.parse(incoming);
            lastRaw=incoming;
            if(state&&state.epoch!==data.epoch){quote(null);close();state=null;shown=0;roster=[];vehicles={};prevRoster=null;}
            model=next;
            if(!state||state.serial!==data.serial){
                const first=!state;
                const ack=data.ack&&data.ack.serial!==state?.ack?.serial?data.ack.status:data.status;
                state=data;navigation().epoch=state.epoch;
                if(state.status==="inactive"){quote(null);close();return;}
                quote(state.offer);
                if(first){reset();send("mount");}
                const raw=next.ljVehicles||"[]";
                if(raw!==prevRoster){
                    roster=JSON.parse(raw);prevRoster=raw;vehicles={};
                    for(const v of roster){vehicles[v.vehicle]=v;if(v.role&&!dict.role[v.role])dict.role[v.role]=v.role;}
                }
                if(state.current)vehicles[state.current.info.vehicle]=state.current.info;
                if(!state.pending){
                    const failure={import_missing:"未找到 import.json，仍可保存当前规则",import_invalid:"导入文件格式或规则无效，草稿已保留",import_failed:"无法读取导入文件，草稿已保留",export_failed:"导出失败，草稿已保留"}[ack];
                    if(failure){
                        waiting="";notice=failure;
                    }else if(["saved","loaded","imported"].includes(ack)){
                        reset();notice=ack==="saved"?"已保存并回读本地配置  ·  版本 "+state.revision:"已读取本地配置";
                    }else if(ack==="preview"){
                        verified=state.preview;waiting="";notice="试算完成";
                    }else if(["rejected","error","exported"].includes(ack)){
                        waiting="";notice=ack==="exported"?"已导出规则":"操作未通过，请检查配置或重新读取";
                    }else if(ack==="equip"||ack==="plan"){
                        if(waiting==="apply"){waiting="";previewId="";}
                        if(!dirty&&!previewId)verified=state.current;
                    }
                }
                if(!state.pending&&state.transfer)transferred(state.transfer);
                if(state.show!==shown){
                    shown=state.show;
                    const nav=navigation(),key=state.epoch+"/"+shown;
                    if(!manual&&shown&&state.openSeen!==shown&&nav.shortcut!==key&&!nav.ticket){
                        nav.shortcut=key;
                        open("shortcut");
                    }
                }
                if(!modal&&!((dirty||tabs[tab][1]===sharing)&&document.activeElement?.tagName==="INPUT"&&!waiting))draw();
            }
            resume();
            if(waiting&&Date.now()>deadline){waiting="";notice="未收到回执，请重新读取";send("timeout");draw();}
        }catch(e){if(!syncFail)send("sync_error","panel",e.name);syncFail=true;}
    }
    const timer=setInterval(()=>poll(false),300);
    return {leaveLoadout,send,destroy(){clearInterval(timer);quote(null);close();}};
}

