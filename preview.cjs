const {chromium}=require('playwright')
const fs=require('node:fs')
;(async()=>{
  const b=await chromium.launch({channel:'msedge',headless:true})
  try{
    const page=await b.newPage({viewport:{width:700,height:700},offline:true})
    const src=fs.readFileSync('dist/capture/panel.png').toString('base64')
    await page.setContent(`<style>*{box-sizing:border-box}body{margin:0;background:#101b24;color:#f6f6f4;font:26px 'Microsoft YaHei';padding:44px 40px;border-top:10px solid #ffae46}b{color:#ffba62;letter-spacing:4px}h1{font-size:56px;margin:15px 0 8px}p{margin:0;color:#b2c9dd}img{width:620px;margin-top:35px;box-shadow:0 15px 40px #0006}</style><b>履迹　/　车库插件</b><h1>履迹给养管理器</h1><p>双方案检查　·　固定弹序　·　离线分享</p><img src="data:image/png;base64,${src}">`)
    await page.screenshot({path:'wbpimg.jpg',quality:94})
  }finally{await b.close()}
})()
