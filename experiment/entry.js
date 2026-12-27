import {createPanel} from "./local.js";
const TAG = " lj-consumables-deal";
function attach() {
    const panel=createPanel();
    const ui = window.module_externals.jsxRuntime;
    const {jsx, jsxs} = ui;
    let active = true, reported = false, last = 0;
    function launch(stage){
        if(Date.now()-last<500)return;
        last=Date.now();
        panel.send("link","consumables",stage);
        try{panel.leaveLoadout(stage);}catch(e){panel.send("render_error","consumables",e.name);}
    }
    function inspectEntry(native){
        if(!active)return;
        let status=native?"native":"fallback";
        try{
            const node=document.querySelector?.(".lj-consumables-open");
            if(node){
                const box=node.getBoundingClientRect();
                status+=":"+Math.round(box.width)+"x"+Math.round(box.height);
                const top=document.elementFromPoint?.(box.left+box.width/2,box.top+box.height/2);
                if(top)status+=node.contains(top)?":hit":":covered";
            }else status+=":no-node";
        }catch(_){status+=":inspect-unavailable";}
        panel.send("link","consumables",status);
    }
    function capture(e){
        if(e.button===2)return;
        for(let n=e.target;n;n=n.parentNode){
            const id=n.getAttribute?.("data-test-id");
            if(id==="lj-consumables-open-wrap"||id==="lj-consumables-open"){
                launch("capture");
                return;
            }
        }
    }
    document.addEventListener?.("click",capture,true);
    function single(type, props, key) {
        if (active && props?.type === "consumables" &&
            props.className?.startsWith?.("AmmunitionSetup_dealPanel_")) {
            return jsx(type, {...props, className:props.className + TAG}, key);
        }
        return jsx(type, props, key);
    }
    function many(type, props, key) {
        if (active && props?.className?.endsWith?.(TAG) && Array.isArray(props.children)) {
            const [check, prices] = props.children;
            const p = check?.props;
            if (props.children.length === 2 && p?.className?.includes("DealPanel_checkbox__active_")
                && typeof p.onCheckedChange === "function" &&
                prices?.props?.className?.includes("DealPanel_leftBlock_")) {
                const cancel=prices.props.children?.[1]?.props?.children?.[1]?.props?.children;
                const native=cancel?.props?.["data-test-id"]==="dealPanelCancel";
                const propsBtn=native?{theme:cancel.props.theme,size:cancel.props.size}:{};
                const id="lj-consumables-open";
                if(!reported){
                    reported=true;
                    setTimeout(()=>inspectEntry(native),350);
                }
                const link=jsx(native?cancel.type:"div",{...propsBtn,"data-test-id":id,
                    onClick:()=>launch(native?"native-click":"fallback-click"),
                    children:"履迹给养管理器"});
                const wrap=jsx("div",{"data-test-id":id+"-wrap",className:"lj-consumables-open",
                    ref:node=>{
                        if(node&&!node.__ljBound){
                            node.__ljBound=true;
                            node.addEventListener("mousedown",e=>{if(e.button!==2)launch("dom-press");});
                            node.addEventListener("click",()=>launch("dom-click"));
                        }
                    },
                    style:{marginLeft:"20rem",position:"relative",zIndex:5,pointerEvents:"auto",
                        cursor:"pointer",color:"#ffcb76",fontSize:"18rem",whiteSpace:"nowrap"},
                    onMouseDown:e=>{if(e?.button!==2)launch("press");},children:link});
                const row = jsxs("div", {style:{display:"flex",alignItems:"center",pointerEvents:"auto"},children:[check,wrap]});
                return jsxs(type, {...props,children:[row,prices]},key);
            }
        }
        return jsxs(type,props,key);
    }
    ui.jsx=single;
    ui.jsxs=many;
    return () => {
        active=false;
        document.removeEventListener?.("click",capture,true);
        panel.send("detached");
        panel.destroy();
        if (ui.jsx===single) ui.jsx=jsx;
        if (ui.jsxs===many) ui.jsxs=jsxs;
    };
}

export default {
    async plugin() {
        let detach;
        return {
            async init() {
                try {detach ??= attach();} catch(e) {console.warn("[LJCM] UI unavailable");}
                return function Empty(){return null;};
            },
            async destroy(){detach?.();detach=undefined;}
        };
    }
};

